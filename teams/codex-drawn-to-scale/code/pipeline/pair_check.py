"""Check that the two encoded masters are one exactly timed film with identical audio."""
import argparse
from fractions import Fraction
import hashlib
import json
import mmap
import struct
from pathlib import Path
import subprocess

from encode import media_info


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def mp4_video_color(path):
    """Read colr from the actual ISO BMFF video sample description."""
    def boxes(data, start, end):
        while start + 8 <= end:
            size, kind = struct.unpack_from('>I4s', data, start)
            header = 8
            if size == 1:
                size = struct.unpack_from('>Q', data, start + 8)[0]
                header = 16
            elif size == 0:
                size = end - start
            if size < header or start + size > end:
                raise ValueError(f'Invalid MP4 box at {start}')
            yield kind, start + header, start + size
            start += size

    def find(data, start, end):
        tags = []
        for kind, content, limit in boxes(data, start, end):
            if kind in (b'moov', b'trak', b'mdia', b'minf', b'stbl'):
                tags.extend(find(data, content, limit))
            elif kind == b'stsd':
                tags.extend(find(data, content + 8, limit))
            elif kind in (b'avc1', b'avc3', b'hvc1', b'hev1'):
                tags.extend(find(data, content + 78, limit))
            elif kind == b'colr' and data[content:content+4] == b'nclx':
                values = struct.unpack_from('>HHHB', data, content + 4)
                tags.append({'primaries':values[0], 'transfer':values[1],
                             'matrix':values[2], 'full_range':bool(values[3] & 128)})
        return tags

    with path.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
        return find(data, 0, len(data))


def raw_video_color(path, codec):
    # Probe an elementary stream without the MP4 wrapper, so these fields
    # can only come from that codec’s parameter sets.
    picture = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path), '-map', '0:v:0',
                                       '-frames:v', '1', '-c', 'copy', '-bsf:v', f'{codec}_mp4toannexb',
                                       '-f', codec, 'pipe:1'])
    raw = json.loads(subprocess.check_output(['ffprobe','-v','error','-f',codec,'-show_streams',
                                               '-of','json','pipe:0'], input=picture))['streams'][0]
    return [raw.get(k) for k in ('color_space','color_transfer','color_primaries','color_range')]


def inspect_movie(path):
    info=media_info(path)
    video=next(v for v in info["streams"] if v["codec_type"]=="video")
    audio=next(a for a in info["streams"] if a["codec_type"]=="audio")
    # Include AAC framing in the hash and discard unrelated container metadata.
    packets=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-map","0:a:0","-c","copy","-f","adts","pipe:1"])
    frames=int(video["nb_frames"]);fps=Fraction(video["avg_frame_rate"])
    codec=video['codec_name']
    if codec not in ('h264','hevc'):
        raise ValueError(f'Unsupported delivery codec: {codec}')
    return {"file":str(path),"video_codec":codec,"sample_entry":video['codec_tag_string'],"file_sha256":digest(path),"size":[video["width"],video["height"]],
            "frames":frames,"fps":str(fps),"video_seconds":float(Fraction(video["duration_ts"])*Fraction(video["time_base"])),
            "video_bit_rate":int(video["bit_rate"]),"color_tags":[video.get(k) for k in ("color_space","color_transfer","color_primaries")],
            "mp4_colr":mp4_video_color(path),f"raw_{codec}_tags":raw_video_color(path,codec),
            "audio_codec":audio["codec_name"],"audio_seconds":float(Fraction(audio["duration_ts"])*Fraction(audio["time_base"])),
            "audio_packet_sha256":hashlib.sha256(packets).hexdigest(),"sample_rate":int(audio["sample_rate"]),"channels":audio["channels"]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wide",type=Path);p.add_argument("tall",type=Path);p.add_argument("wav",type=Path)
    p.add_argument("--fps",type=int,default=60);p.add_argument("--frames",type=int,default=720);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    wide,tall=inspect_movie(a.wide),inspect_movie(a.tall)
    wav=next(s for s in media_info(a.wav)["streams"] if s["codec_type"]=="audio")
    samples=int(Fraction(wav["duration_ts"])*Fraction(wav["time_base"])*int(wav["sample_rate"]))
    errors=[]
    for movie,shape in [(wide,[1920,1080]),(tall,[1080,1920])]:
        if movie["size"]!=shape:errors.append(f"{movie['file']} is the wrong shape")
        if movie["frames"]!=a.frames or Fraction(movie["fps"])!=a.fps:errors.append(f"{movie['file']} cadence/count mismatch")
        if movie["audio_seconds"]!=movie["video_seconds"] or movie["video_seconds"]!=a.frames/a.fps:errors.append(f"{movie['file']} presentation lengths differ")
        if movie["video_bit_rate"]<15_000_000:errors.append(f"{movie['file']} is below 15 Mbit/s")
        if movie["color_tags"]!=["bt709"]*3:errors.append(f"{movie['file']} has conflicting color metadata")
        if movie[f"raw_{movie['video_codec']}_tags"] != ['bt709','bt709','bt709','tv']:
            errors.append(f"{movie['file']} elementary stream lacks the requested BT.709 limited-range tags")
        if movie['mp4_colr'] != [{'primaries':1,'transfer':1,'matrix':1,'full_range':False}]:
            errors.append(f"{movie['file']} MP4 color box differs from the encoded picture")
        if (movie['audio_codec'], movie['channels'], movie['sample_rate']) != ('aac', 2, 48000):
            errors.append(f"{movie['file']} does not have 48 kHz stereo AAC")
    if (wav['codec_name'], wav['channels'], int(wav['sample_rate'])) != ('pcm_s24le', 2, 48000):
        errors.append('The original audio is not 24-bit 48 kHz stereo PCM')
    if wide["audio_packet_sha256"]!=tall["audio_packet_sha256"]:errors.append("The two movies have different AAC packets")
    if samples*a.fps!=a.frames*int(wav["sample_rate"]):errors.append("The WAV has a different duration from the video")
    report={"landscape":wide,"portrait":tall,"wav":{"file":str(a.wav),"sha256":digest(a.wav),"sample_rate":int(wav["sample_rate"]),
            "samples":samples,"channels":wav["channels"],"codec":wav["codec_name"]},"errors":errors}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    if errors:raise SystemExit(1)
