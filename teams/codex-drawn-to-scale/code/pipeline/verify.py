"""Audit the encoded movie, its circular picture/sound seam and the source mix."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import signal

from encode import FROM_709, media_info


def run(command):
    return subprocess.check_output(command)


def decode_audio(path, channels, rate):
    bits = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-f", "f32le",
                "-c:a", "pcm_f32le", "-ac", str(channels), "-ar", str(rate), "pipe:1"])
    return np.frombuffer(bits, dtype="<f4").reshape(-1, channels)


def number(x):
    value = float(x)
    return round(value, 6) if math.isfinite(value) else None


def db(value):
    return number(20 * np.log10(max(value, 1e-12)))


def loudness(path):
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-map", "0:a:0",
           "-af", "loudnorm=I=-16:TP=-1.6:LRA=11:print_format=json", "-f", "null", "-"]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    measure = json.loads(re.search(r'\{\s*"input_i".*?\}', result.stderr, re.S).group(0))
    return {"integrated_LUFS": number(measure["input_i"]), "true_peak_dBTP": number(measure["input_tp"]),
            "loudness_range_LU": number(measure["input_lra"])}


def audio_qc(movie, wav, audio_stream, count, fps, payoff):
    rate = int(audio_stream["sample_rate"])
    channels = audio_stream["channels"]
    encoded = decode_audio(movie, channels, rate)
    exact = count * rate * fps.denominator // fps.numerator
    if len(encoded) < exact:
        raise ValueError(f"Decoded audio is short: got {len(encoded)}, expected {exact} samples")
    data = encoded[:exact]
    edge = max(64, rate // 20)
    local = np.concatenate((data[-edge:], data[:edge]))
    jump = np.max(np.abs(data[0] - data[-1]))
    reference_jump = np.quantile(np.abs(np.diff(local, axis=0)), 0.999)
    report = {"stream_sample_count": int(Fraction(audio_stream["duration_ts"]) * Fraction(audio_stream["time_base"]) * rate),
              "decoded_samples_including_codec_padding": len(encoded), "presentation_samples": exact,
              "edge_jump_peak_dBFS": db(jump), "edge_neighborhood_derivative_p99_9_dBFS": db(reference_jump),
              **loudness(movie)}
    if wav:
        original = decode_audio(wav, channels, rate)
        if len(original) != exact:
            raise ValueError(f"Source WAV returns {len(original)} samples; expected {exact}")
        # Compare across the strongest passage to locate any AAC priming offset.
        mono_a = data.mean(axis=1)
        mono_b = original.mean(axis=1)
        center = int(np.argmax(abs(mono_b)))
        span = min(rate, len(data) // 2)
        anchor = min(max(0, center - span // 2), len(data) - span)
        end = anchor + span
        lag_limit = min(rate // 10, span // 5)
        a, b = mono_a[anchor:end], mono_b[anchor:end]
        cs = signal.correlate(a, b, mode="full", method="fft")
        center_lag = len(a) - 1
        part = cs[center_lag - lag_limit:center_lag + lag_limit + 1]
        lag = int(np.argmax(part) - lag_limit)
        peak = np.max(abs(b))
        report.update({"source_to_AAC_sample_lag": lag if peak > 1e-8 else None,
                       "source_to_AAC_correlation": number(np.max(part) / max(np.linalg.norm(a)*np.linalg.norm(b), 1e-20)) if peak > 1e-8 else None,
                       "source_edge_jump_peak_dBFS": db(np.max(abs(original[0]-original[-1])))})
    if payoff:
        anchor = int((payoff - 1) / fps * rate)
        width = max(1, int(rate / float(fps)))
        lo, hi = max(0, anchor - width), min(exact, anchor + 2 * width)
        window = data[lo:hi]
        peak_at = np.unravel_index(np.argmax(abs(window)), window.shape)[0] + lo
        report.update({"payoff_frame": payoff, "local_peak_position_seconds": number(peak_at / rate),
                       "local_peak_offset_frames": number((peak_at - anchor) * float(fps) / rate)})
    return report


def decoded_stills(movie, indexes, output):
    selector = "+".join(f"eq(n\\,{n-1})" for n in indexes)
    with tempfile.TemporaryDirectory(dir=output) as d:
        pattern = Path(d) / "still-%04d.png"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-filter_threads", "4", "-i", str(movie),
                        "-map", "0:v:0", "-vf", f"select={selector},{FROM_709}", "-fps_mode", "vfr",
                        "-compression_level", "1", str(pattern)], check=True)
        for n, f in enumerate(indexes, 1):
            (Path(d) / f"still-{n:04}.png").replace(output / f"decoded-{f:04}.png")


def contact_sheet(indexes, output, name):
    labels = []
    for index in indexes:
        image = Image.open(output / f"decoded-{index:04}.png").convert("RGB")
        image.thumbnail((320, 260), Image.Resampling.LANCZOS)
        labels.append((index, image))
    w, h = labels[0][1].size
    margin, gap = 10, 8
    columns = min(5, len(labels))
    rows = math.ceil(len(labels) / columns)
    sheet = Image.new("RGB", ((w+gap)*columns+2*margin-gap, (h+30)*rows+2*margin), "#16191b")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=15)
    for i, (n, image) in enumerate(labels):
        x, y = margin+(i%columns)*(w+gap), margin+(i//columns)*(h+30)
        sheet.paste(image, (x, y))
        draw.text((x+2, y+h+3), f"{n}", fill="#d9e1dc", font=font)
    sheet.save(output / name)


def picture_qc(movie, video, count, payoff, output):
    width, height = video["width"], video["height"]
    if max(width, height) > 320:
        w, h = (round(size * 320 / max(width, height)) for size in (width, height))
    else:
        w, h = width, height
    bits = run(["ffmpeg", "-v", "error", "-i", str(movie), "-map", "0:v:0", "-vf", f"scale={w}:{h}:flags=area,format=gray",
                "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"])
    frames = np.frombuffer(bits, np.uint8).reshape(-1, h, w)
    if len(frames) != count:
        raise ValueError(f"Decoded {len(frames)} display frames but expected {count}")
    prev = np.roll(frames, 1, 0)
    # Use a frame at a time so the full decoded sequence fits in a small RAM budget.
    motion = [float(np.mean(abs(a.astype(np.int16)-b.astype(np.int16)))) for a,b in zip(frames,prev)]
    neighbor_indexes = sorted({i%count for i in [-3,-2,-1,1,2,3] if i%count})
    seam = [((x-1)%count)+1 for x in [count-3,count-1,count,1,2,4]]
    group = [((payoff+x-1)%count)+1 for x in [-4,-2,-1,0,1,2,4]] if payoff else []
    fps = Fraction(video["avg_frame_rate"])
    # One view per second gives the director a quick way to read the whole
    # movement and see whether the hook and framing survive at phone size.
    storyboard = [1+round(second*fps) for second in range(math.ceil(count/fps))]
    storyboard = [index for index in storyboard if index <= count]
    selected = sorted(set(seam+group+storyboard))
    decoded_stills(movie, selected, output)
    contact_sheet(seam, output, "seam.jpg")
    contact_sheet(storyboard, output, "whole-loop.jpg")
    if group:
        contact_sheet(group, output, "payoff.jpg")
    return {"decoded_count": len(frames), "seam_mean_abs_luma_difference_of_255": number(motion[0]),
            "around_seam_mean_abs_luma_differences": {str(i+1): number(motion[i]) for i in neighbor_indexes},
            "motion_p95": number(np.percentile(motion,95)), "motion_max": number(max(motion)),
            "highest_motion_frame": int(np.argmax(motion))+1,
            "still_change_threshold": 0.001, "nearly_identical_adjacent_thumbnails": sum(x<0.001 for x in motion),
            "selected_frames": selected, "source_resolution": [width,height], "comparison_resolution": [w,h]}


def compare_plate(first, duplicate):
    with Image.open(first) as a, Image.open(duplicate) as b:
        xa, xb = np.asarray(a.convert("RGB")).astype(np.int16), np.asarray(b.convert("RGB")).astype(np.int16)
    if xa.shape != xb.shape:
        raise ValueError("Closure plates have different dimensions")
    delta = np.abs(xa-xb)
    return {"mean_abs_rgb_8bit": number(delta.mean()), "max_abs_rgb_8bit": int(delta.max()),
            "fraction_pixels_different": number(np.any(delta>0,axis=2).mean())}


def compression_checks(sequence,decoded_dir,frames,source_stride=1):
    rows=[]
    for n in frames:
        source_frame=1+(n-1)*source_stride
        with Image.open(sequence/f"frame-{source_frame:04}.png") as im:
            source=np.asarray(im.convert("RGB"),dtype=np.int16)
        with Image.open(decoded_dir/f"decoded-{n:04}.png") as im:
            actual=np.asarray(im.convert("RGB"),dtype=np.int16)
        if source.shape!=actual.shape:
            raise ValueError("Source/compression comparison needs final-resolution Blender plates")
        error=actual-source
        rmse=np.sqrt(np.mean(np.square(error.astype(np.float32))))
        rows.append({"frame":n,"source_frame":source_frame,"mean_signed_channel_error_8bit":[number(v) for v in error.mean(axis=(0,1))],
                     "mean_abs_rgb_error_8bit":number(np.mean(abs(error))),
                     "p95_abs_rgb_error_8bit":number(np.percentile(abs(error),95)),
                     "p99_abs_rgb_error_8bit":number(np.percentile(abs(error),99)),
                     "RGB_PSNR_dB":number(20*np.log10(255/max(rmse,1e-9)))})
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("movie", type=Path)
    p.add_argument("--wav", type=Path)
    p.add_argument("--source",type=Path,help="final-resolution original PNG directory for common-color-space compression checks")
    p.add_argument("--source-stride",type=int,choices=(1,2),default=1,help="2 compares a 30 fps master with odd frames of its 60 fps source")
    p.add_argument("--frames", type=int, default=360)
    p.add_argument("--payoff", type=int, help="one-based frame where the end hook seats")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--closure", nargs=2, type=Path, metavar=("FRAME1_PNG", "FRAME_N_PLUS_1_PNG"))
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    info = media_info(args.movie)
    v = next(s for s in info["streams"] if s["codec_type"]=="video")
    a = next(s for s in info["streams"] if s["codec_type"]=="audio")
    frame_data = json.loads(run(["ffprobe","-v","error","-select_streams","v:0","-read_intervals","%+#4",
                                 "-show_frames","-show_entries","frame=color_space,color_transfer,color_primaries",
                                 "-of","json",str(args.movie)]))["frames"]
    fps = Fraction(v["avg_frame_rate"])
    report = {"path": str(args.movie), "video_stream": {k:v.get(k) for k in ("codec_name","profile","width","height","pix_fmt","r_frame_rate","avg_frame_rate","duration","nb_frames","bit_rate","color_range","color_space","color_transfer","color_primaries")},
              "first_decoded_frame_tags": frame_data[0] if frame_data else None,
              "audio_stream": {k:a.get(k) for k in ("codec_name","channels","sample_rate","duration","duration_ts","time_base","bit_rate")},
              "picture": picture_qc(args.movie,v,args.frames,args.payoff,args.out),
              "sound": audio_qc(args.movie,args.wav,a,args.frames,fps,args.payoff)}
    if args.source:
        report["source_to_decoded_sRGB"]=compression_checks(args.source,args.out,report["picture"]["selected_frames"],args.source_stride)
    if args.closure:
        report["rendered_first_and_virtual_duplicate"] = compare_plate(*args.closure)
    (args.out/"report.json").write_text(json.dumps(report,indent=2) + "\n")
    print(json.dumps(report,indent=2))
