"""Assemble one numbered Blender PNG sequence and its exact-length PCM mix."""
import argparse
import json
import mmap
import struct
import os
from pathlib import Path
import subprocess
import tempfile
import sys
from fractions import Fraction

from PIL import Image

from ledger import GPU, WHO, render_allowance


HERE = Path(__file__).resolve().parent
# Blender writes display-referred sRGB PNGs. First convert RGB to 12-bit
# BT.709 YCbCr with the source transfer intact, then change sRGB -> BT.709.
# Both the H.264 bitstream and MP4 container receive the same three color tags.
TO_709 = ("scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,"
          "format=yuv444p12le,colorspace=ispace=bt709:itrc=srgb:iprimaries=bt709:irange=tv:"
          "all=bt709:range=tv:format=yuv420p:dither=fsb")
FROM_709 = ("colorspace=iall=bt709:irange=tv:space=bt709:trc=srgb:primaries=bt709:range=tv:"
            "format=yuv444p12,scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=accurate_rnd+full_chroma_int,"
            "format=rgb24")


def media_info(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    return json.loads(out)


def finalize_hevc_tier(path):
    """Signal HEVC Main, High tier 6.1 in hvcC and its VPS and SPS headers.

    x265's lossless mode cannot accept a rate-constrained decoder level.
    The picture payload, sample layout, timestamps and audio remain exact.
    """
    packets = json.loads(subprocess.check_output([
        "ffprobe","-v","error","-select_streams","v:0","-show_packets",
        "-show_entries","packet=pos,size","-of","json",str(path)
    ]))["packets"]
    with path.open("r+b") as file, mmap.mmap(file.fileno(),0) as data:
        def boxes(start,end):
            while start+8 <= end:
                size,kind = struct.unpack_from(">I4s",data,start)
                head = 8
                if size == 1:
                    size = struct.unpack_from(">Q",data,start+8)[0]
                    head = 16
                elif size == 0:
                    size = end-start
                if size<head or start+size>end:
                    raise ValueError("Invalid ISO BMFF box in HEVC master")
                content,limit = start+head,start+size
                if kind in (b'moov',b'trak',b'mdia',b'minf',b'stbl'):
                    yield from boxes(content,limit)
                elif kind==b'stsd':
                    yield from boxes(content+8,limit)
                elif kind==b'hvc1':
                    yield from boxes(content+78,limit)
                elif kind==b'hvcC':
                    yield content,limit
                start=limit

        configs=list(boxes(0,len(data)))
        if len(configs)!=1:raise ValueError("Expected a single hvc1 decoder configuration")
        base,end=configs[0]
        if data[base]!=1 or data[base+1]&31!=1:
            raise ValueError("Expected an 8-bit HEVC Main profile configuration")
        data[base+1] |= 32
        data[base+12]=183  # general_level_idc is thirty times the indicated level.
        length_bytes=(data[base+21]&3)+1

        def set_parameter_tier(i,n,kind):
            if kind not in (32,33):return
            if (data[i]>>1)&63!=kind:raise ValueError("Unexpected HEVC parameter-set type")
            # profile_tier_level starts after four VPS bytes or one SPS byte.
            # Map RBSP byte positions back into the escaped NAL unit.
            head=4 if kind==32 else 1
            offsets=[];zeros=0
            for k in range(i+2,i+n):
                val=data[k]
                if zeros>=2 and val==3:
                    zeros=0
                    continue
                offsets.append(k)
                zeros=zeros+1 if val==0 else 0
                if len(offsets)>head+11:break
            tier,level=offsets[head],offsets[head+11]
            if data[tier]&31!=1 or data[level] not in (183,186):
                raise ValueError("Unexpected source profile or level in HEVC parameter set")
            data[tier] |= 32
            data[level]=183

        i=base+23;types=set()
        for _ in range(data[base+22]):
            kind=data[i]&63;count=int.from_bytes(data[i+1:i+3],"big");i+=3
            for _ in range(count):
                n=int.from_bytes(data[i:i+2],"big");i+=2
                if i+n>end:raise ValueError("Invalid HEVC configuration NAL extent")
                set_parameter_tier(i,n,kind);types.add(kind);i+=n
        if not {32,33}.issubset(types):raise ValueError("Missing VPS or SPS")
        # hvc1 carries these headers out of band. Check all access units so
        # a future encoder setting cannot introduce conflicting in-band copies.
        for packet in packets:
            i=int(packet["pos"]);limit=i+int(packet["size"])
            while i<limit:
                n=int.from_bytes(data[i:i+length_bytes],"big");i+=length_bytes
                if n<2 or i+n>limit:raise ValueError("Invalid HEVC sample NAL extent")
                kind=(data[i]>>1)&63
                set_parameter_tier(i,n,kind);i+=n
        data.flush()


def assemble(sequence, audio, output, fps, frames, first, held_rough, mbps, delivery_size=False, source_stride=1, post_contest=False, intra_qp=None, predictive_qp=None, nearest_color=False, avc_level=None, hevc_lossless=False, max_encode_seconds=660):
    sequence = sequence.resolve()
    wav_stream = next(s for s in media_info(audio)["streams"] if s["codec_type"] == "audio")
    sample_rate = int(wav_stream["sample_rate"])
    sample_count = int(Fraction(wav_stream["duration_ts"]) * Fraction(wav_stream["time_base"]) * sample_rate)
    if sample_count * fps != frames * sample_rate:
        raise ValueError(f"The WAV has {sample_count} samples at {sample_rate} Hz. Its length must equal {frames}/{fps}s.")
    checked = {}
    previous = None
    mapped = []
    if source_stride<1:
        raise ValueError("source-stride must be positive")
    for index in range(first,first+frames*source_stride,source_stride):
        src = sequence / f"frame-{index:04}.png"
        if src.exists():
            with Image.open(src) as image:
                checked[index] = image.size
            previous = src
        elif not held_rough or previous is None:
            raise FileNotFoundError(src)
        mapped.append(previous)
    sizes = set(checked.values())
    if len(sizes) != 1:
        raise ValueError(f"Sequence dimensions change: {sizes}")
    width, height = sizes.pop()
    encode_filter = TO_709.replace("dither=fsb","dither=none") if nearest_color or hevc_lossless or predictive_qp is not None else TO_709
    if delivery_size:
        width, height = (1920,1080) if width > height else (1080,1920)
        encode_filter = encode_filter.replace("scale=",f"scale=w={width}:h={height}:",1).replace("flags=accurate_rnd","flags=lanczos+accurate_rnd",1)
    if width % 2 or height % 2:
        raise ValueError(f"The H.264 delivery requires an even width and height, got {width} by {height}")
    output.parent.mkdir(parents=True, exist_ok=True)
    scratch = HERE / ".temporary"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as d:
        work = Path(d)
        if held_rough or source_stride!=1:
            for number, source in enumerate(mapped, 1):
                (work / f"frame-{number:04}.png").symlink_to(source)
            first = 1
            source_dir = work
        else:
            source_dir = sequence
        # Stage next to the destination, allowing a verified atomic replacement.
        fd, name = tempfile.mkstemp(prefix=f".{output.stem}-", suffix=".mp4", dir=output.parent)
        os.close(fd)
        candidate = Path(name)
        try:
            codec = ["-c:v","libx264","-preset","fast","-threads","8","-profile:v","high"]
            if hevc_lossless:
                codec = ["-c:v","libx265","-preset","ultrafast","-threads","8","-profile:v","main"]
                rate_control = ["-tag:v","hvc1","-x265-params",
                                "lossless=1:pools=12:frame-threads=4:keyint=120:min-keyint=120:scenecut=0:bframes=0:log-level=warning",
                                "-bsf:v","hevc_metadata=level=6.1"]
            elif predictive_qp is not None:
                rate_control = ["-qp",str(predictive_qp),"-g","120","-bf","0","-x264-params",
                                "keyint=120:min-keyint=120:scenecut=0:aq-mode=0:ipratio=1:force-cfr=1"]
            elif intra_qp is None:
                rate_control = ["-b:v",f"{mbps}M","-minrate",f"{mbps}M","-maxrate",f"{mbps}M",
                                "-bufsize",f"{mbps}M","-x264-params","nal-hrd=cbr:force-cfr=1","-g",str(fps*2)]
            else:
                rate_control = ["-qp",str(intra_qp),"-g","1","-x264-params",
                                "keyint=1:min-keyint=1:scenecut=0:aq-mode=0:ipratio=1:force-cfr=1"]
            level = avc_level or ("5.2" if predictive_qp is not None else None)
            if level:
                rate_control.extend(["-level:v",level])
            cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "warning", "-y", "-filter_threads", "1",
                   "-framerate", str(fps), "-start_number", str(first), "-i", str(source_dir / "frame-%04d.png"),
                   "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-vf", encode_filter,
                   "-t", f"{frames / fps:.12f}", *codec, "-pix_fmt", "yuv420p", *rate_control, "-color_range", "tv", "-colorspace", "bt709",
                   "-color_trc", "bt709", "-color_primaries", "bt709",
                   "-c:a", "aac", "-b:a", "320k", "-ar", str(sample_rate),
                   "-movflags", "+faststart+write_colr", "-video_track_timescale", str(fps * 1000),
                   str(candidate)]
            if os.environ.get("GPU_WHO") == WHO:
                remaining = render_allowance(post_contest)
                if remaining < 10:
                    raise RuntimeError("The remaining loop render allowance is under ten seconds.")
                timeout = min(max_encode_seconds, int(remaining))
            else:
                timeout = max_encode_seconds
            subprocess.run(cmd, check=True, timeout=timeout)
            if hevc_lossless:
                finalize_hevc_tier(candidate)
            info = media_info(candidate)
            video = next(s for s in info["streams"] if s["codec_type"] == "video")
            sound = next(s for s in info["streams"] if s["codec_type"] == "audio")
            if int(video["nb_frames"]) != frames or (video["width"], video["height"]) != (width, height):
                raise ValueError(f"Encoded video count/dimensions do not match source: {video}")
            if abs(float(sound["duration"]) - frames / fps) > 1 / sample_rate:
                raise ValueError(f"Encoded audio duration does not match source: {sound['duration']}")
            candidate.chmod(0o644)
            os.replace(candidate, output)
        finally:
            candidate.unlink(missing_ok=True)
    return {"path": str(output), "rendered_frames": len(checked), "video_frames": frames, "fps": fps,
            "width": width, "height": height, "video_bps": int(video["bit_rate"]), "sample_rate": sample_rate,
            "audio_samples": sample_count, "seconds": frames / fps, "source_stride": source_stride}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sequence", type=Path)
    p.add_argument("audio", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--frames", type=int, default=360)
    p.add_argument("--first", type=int, default=1)
    p.add_argument("--held-rough", action="store_true", help="for rough cuts only, hold the most recent available frame")
    group=p.add_mutually_exclusive_group()
    group.add_argument("--hevc-lossless",action="store_true",help="use 8-bit HEVC Main, exact converted pixel planes, hvc1 MP4")
    group.add_argument("--predictive-qp",type=int,choices=range(1,52),metavar="1..51",help="fixed-QP High 5.2, I/P pictures and deterministic color quantization")
    group.add_argument("--intra-qp",type=int,choices=range(1,52),metavar="1..51",help="encode each frame independently at fixed H.264 quantization")
    p.add_argument("--max-encode-seconds",type=int,default=660)
    p.add_argument("--nearest-color",action="store_true",help="round the 8-bit color conversion without error-diffusion dither")
    p.add_argument("--avc-level",choices=("4.2","5.1","5.2","6.0","6.1","6.2"))
    p.add_argument("--mbps", type=int, default=22)
    p.add_argument("--source-stride",type=int,default=1,help="2 reads source frames 1,3,5,... as a genuine half-rate sequence")
    p.add_argument("--reproduce",action="store_true",help="post-deadline reproduction through the same machine queue")
    p.add_argument("--delivery-size", action="store_true", help="upscale a rough sequence to its standard 1080p delivery shape")
    p.add_argument("--label", help="name in the official render-time ledger")
    a = p.parse_args()
    render_allowance(a.reproduce)
    if os.environ.get("GPU_WHO") != WHO:
        label=a.label or f"loop encode {a.output.stem}"
        if a.reproduce:label="reproduce "+label
        cmd = [sys.executable, str(GPU), "run", "--who", WHO, "--kind", "render",
               "--label", label, "--",
               sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]]
        sys.exit(subprocess.call(cmd))
    print(json.dumps(assemble(a.sequence, a.audio, a.output, a.fps, a.frames, a.first, a.held_rough, a.mbps,a.delivery_size,a.source_stride,a.reproduce,a.intra_qp,a.predictive_qp,a.nearest_color,a.avc_level,a.hevc_lossless,a.max_encode_seconds), indent=2))
