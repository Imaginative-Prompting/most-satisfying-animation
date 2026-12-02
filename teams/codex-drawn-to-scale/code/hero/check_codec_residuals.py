"""Measure spatial and temporal luma errors against the uncompressed Rec.709 reference."""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from encode import TO_709, media_info


def decoder(stack, source_args, filters):
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", *source_args,
           "-map", "0:v:0", "-an", "-filter_threads", "1", "-vf", filters, "-frames:v", "720",
           "-c:v", "rawvideo", "-threads:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"]
    return stack.enter_context(subprocess.Popen(cmd, stdout=subprocess.PIPE))


def read_picture(process, count):
    data = process.stdout.read(count)
    if len(data) != count:
        raise ValueError(f"Truncated luma picture ({len(data)} of {count} bytes)")
    return np.frombuffer(data, dtype=np.uint8)


def measure(movie, plates):
    video = next(s for s in media_info(movie)["streams"] if s["codec_type"] == "video")
    count = video["width"] * video["height"]
    if int(video["nb_frames"]) != 720:
        raise ValueError("Expected a full 720-picture loop")
    with movie.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    spatial, temporal = [], []
    first = last = None
    # Use a consistent transfer and nearest rounding to 8-bit video-range Y for all candidates.
    # Subtract before comparing adjacent frames so source motion cancels pixel by pixel.
    transfer = TO_709.replace("dither=fsb", "dither=none") + ",extractplanes=y"
    with ExitStack() as opened:
        ref = decoder(opened, ["-framerate", "60", "-start_number", "1", "-i", str(plates / "frame-%04d.png")], transfer)
        film = decoder(opened, ["-i", str(movie)], "extractplanes=y")
        try:
            for _ in range(720):
                source = read_picture(ref, count)
                picture = read_picture(film, count)
                error = np.subtract(picture, source, dtype=np.int16)
                spatial.append(float(np.abs(error).mean()))
                if first is None:
                    first = error
                else:
                    temporal.append(float(np.abs(error - last).mean()))
                last = error
            temporal.insert(0, float(np.abs(first - last).mean()))
            for proc in (ref, film):
                if proc.stdout.read(1) or proc.wait():
                    raise ValueError("Could not decode exactly 720 complete luma planes")
        finally:
            for proc in (ref, film):
                if proc.poll() is None:
                    proc.kill()
    def distribution(values):
        return {k: round(float(v), 6) for k, v in zip(
            ("mean", "median", "p95", "maximum"),
            (np.mean(values), np.median(values), np.percentile(values, 95), max(values)))}
    return {"movie": str(movie), "sha256": digest, "pictures": 720, "dimensions": [video["width"], video["height"]],
            "reference": "Native Blender frames, sRGB to BT.709, deterministic rounding to 8-bit video-range luma.",
            "spatial_mean_absolute_error": distribution(spatial),
            "temporal_mean_absolute_error": distribution(temporal),
            "temporal_error_around_join_by_destination": {
                str(frame): round(temporal[frame - 1], 6) for frame in (718, 719, 720, 1, 2, 3, 4)},
            "temporal_error_at_strike": round(temporal[416], 6),
            "largest_temporal_error_destination": int(np.argmax(temporal)) + 1}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path)
    parser.add_argument("plates", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    result = measure(args.movie, args.plates)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2) + "\n")
    print(args.report, result["temporal_mean_absolute_error"], flush=True)
