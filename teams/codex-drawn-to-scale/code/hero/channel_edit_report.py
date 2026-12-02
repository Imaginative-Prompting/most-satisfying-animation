"""Test the actual twelve-second lap plus a one-second repeat in AVFoundation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def check(movie, probe):
    report = json.loads(subprocess.check_output([str(probe), str(movie)]))
    with movie.open("rb") as stream:
        report["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    ffmpeg = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-threads", "4", "-i", str(movie),
        "-map", "0:v:0", "-vf", "extractplanes=y", "-pix_fmt", "gray",
        "-hash", "sha256", "-f", "hash", "-"
    ], text=True).strip().split("=")[-1]
    if report["decoded_first_lap_luma_sha256"] != ffmpeg:
        raise ValueError(f"The Mac editor and FFmpeg disagree on decoded pixel values in {movie}")
    report["ffmpeg_first_lap_luma_sha256"] = ffmpeg
    report["movie"] = str(movie)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--label", default="public")
    args = parser.parse_args()
    output = ROOT / "progress/channel-edit"
    output.mkdir(parents=True, exist_ok=True)
    scratch = ROOT / "pipeline/.temporary"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as work:
        exe = Path(work) / "channel-edit"
        subprocess.run(["xcrun", "--sdk", "macosx", "clang", "-O2", "-fobjc-arc", "-Werror",
                        "-Wno-deprecated-declarations", "-framework", "AVFoundation", "-framework", "CoreVideo",
                        "-framework", "CoreMedia", "-framework", "Foundation", str(ROOT/"hero/check_channel_edit.m"),
                        "-o", str(exe)], check=True)
        for aspect in ("16x9", "9x16"):
            result = check(args.directory / f"loop-{aspect}.mp4", exe)
            path = output / f"{args.label}-{aspect}.json"
            path.write_text(json.dumps(result, indent=2) + "\n")
            print(path, result["join_to_immediate_neighbor_mean"], flush=True)
