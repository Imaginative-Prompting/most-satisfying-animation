"""Measure native PNG and post-codec movement immediately around the loop join."""
import argparse
from datetime import datetime, timezone
from fractions import Fraction
import json
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from encode import TO_709, media_info
from pair_check import digest


PICTURES = (717, 718, 719, 720, 1, 2, 3, 4)
FORMATS = {
    "landscape": ("loop-16x9.mp4", (1920, 1080)),
    "portrait": ("loop-9x16.mp4", (1080, 1920)),
}


def hevc_details(movie, native, decoded, size):
    trace = subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "info", "-i", str(movie),
        "-map", "0:v:0", "-frames:v", "1", "-c:v", "copy", "-bsf:v", "trace_headers",
        "-f", "null", "-",
    ], check=True, stderr=subprocess.PIPE, text=True).stderr
    tiers = set(re.findall(r"general_tier_flag\s+[01]+\s+=\s+([01])", trace))
    if len(tiers) != 1:
        raise ValueError(f"No consistent HEVC tier in {movie}")

    # Compare the same display-range gray obtained from the raw encoder input
    # against the decoded gray, keeping the native sRGB comparison alongside it.
    indices = sorted(PICTURES)
    source_pngs = b"".join((native / f"frame-{i:04d}.png").read_bytes() for i in indices)
    payload = subprocess.run([
        "ffmpeg", "-v", "error", "-threads", "2", "-f", "image2pipe", "-c:v", "png",
        "-i", "pipe:0", "-an", "-filter_threads", "1", "-vf",
        TO_709.replace("dither=fsb", "dither=none") + ",format=gray",
        "-threads:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1",
    ], input=source_pngs, stdout=subprocess.PIPE, check=True).stdout
    source = np.frombuffer(payload, dtype=np.uint8).reshape(len(indices), size[1], size[0])
    return {
        "hevc_tier": "High" if tiers == {"1"} else "Main",
        "nearest_rounded_rec709_source_ffmpeg_gray": movements(dict(zip(indices, source))),
        "different_decoded_gray_pixels_by_picture": {
            str(i): int(np.count_nonzero(a != b)) for i, a, b in zip(indices, source, decoded)
        },
    }


def movements(pictures):
    steps = {}
    for left, right in zip(PICTURES, PICTURES[1:]):
        delta = np.subtract(pictures[right], pictures[left], dtype=np.int16)
        steps[f"{left}->{right}"] = float(np.abs(delta).mean())
    adjacent = (steps["719->720"] + steps["1->2"]) / 2
    return {
        "steps": {step: round(value, 6) for step, value in steps.items()},
        "immediate_neighbor_mean": round(adjacent, 6),
        "join_over_immediate_neighbor_mean": round(steps["720->1"] / adjacent, 6),
    }


def measure(movie, native, expected_size):
    fingerprint = digest(movie)
    stream = next(s for s in media_info(movie)["streams"] if s["codec_type"] == "video")
    size = (stream["width"], stream["height"])
    if size != expected_size or int(stream["nb_frames"]) != 720 or Fraction(stream["avg_frame_rate"]) != 60:
        raise ValueError(f"{movie} must contain 720 native-resolution frames at 60 fps")

    # Leave gray conversion to FFmpeg's normal codec path, as in the organizer's check.
    payload = subprocess.check_output([
        "ffmpeg", "-v", "error", "-threads", "2", "-i", str(movie), "-map", "0:v:0",
        "-an", "-filter_threads", "1", "-vf", r"select=lte(n\,3)+gte(n\,716)",
        "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "-",
    ])
    decoded = np.frombuffer(payload, dtype=np.uint8).reshape(len(PICTURES), size[1], size[0])
    video = movements(dict(zip(sorted(PICTURES), decoded)))

    source = {}
    plate_hashes = {}
    for index in PICTURES:
        plate = native / f"frame-{index:04d}.png"
        with Image.open(plate) as image:
            if image.size != size:
                raise ValueError(f"{plate} dimensions differ from the movie")
            source[index] = np.asarray(image.convert("L"))
        plate_hashes[str(index)] = digest(plate)

    codec = {name: stream[name] for name in ("codec_name", "codec_tag_string", "profile", "level", "pix_fmt")}
    details = hevc_details(movie, native, decoded, size) if stream["codec_name"] == "hevc" else {}
    if details:
        codec["hevc_level"] = f"{stream['level'] / 30:g}"
    if digest(movie) != fingerprint:
        raise RuntimeError(f"{movie} changed during measurement")
    return {
        "movie": str(movie), "movie_sha256": fingerprint, "native_sequence": str(native),
        "size": size, "fps": 60, "frames": 720, "plate_sha256": plate_hashes,
        "codec": codec, "source_png_gray": movements(source), "decoded_ffmpeg_gray": video,
        **details,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie_dir", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--plates", type=Path, default=ROOT / "pipeline/final/revised")
    args = parser.parse_args()
    report = {
        "measured_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "method": ("Whole-frame mean absolute differences on an 8-bit 0–255 grayscale scale. "
                   "Source PNGs use Pillow L. Movies use FFmpeg gray directly from the video stream. "
                   "For HEVC, the reference also applies the encoder's nearest-rounded BT.709 conversion "
                   "to the PNGs and compares the resulting FFmpeg gray bytes to the decode. "
                   "Every difference uses the original pixel dimensions and consecutive presentation frames."),
    }
    for shape, (filename, size) in FORMATS.items():
        report[shape] = measure(args.movie_dir / filename, args.plates / shape, size)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    for shape in FORMATS:
        result = report[shape]
        print(shape, result["movie_sha256"], "PNG", result["source_png_gray"]["steps"]["720->1"],
              "decoded", result["decoded_ffmpeg_gray"]["steps"]["720->1"])


if __name__ == "__main__":
    main()
