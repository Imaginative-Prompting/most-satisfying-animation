#!/usr/bin/env python3
"""Compare two renders of the loop that differ only in the set (CPU only, no queue):

    python3 scene/env_compare.py renders/v2 renders/v2b [--frames 0,200,556,600] [--start 200 --end 230]

For each shape (<a>_16x9 / <a>_9x16 against <b>_...): runs tools/flicker.py over the same calm window on both and
prints the whole-frame score and the worst cells OUTSIDE the pond (the pond's rings are real motion and are the
hero's), then writes side-by-sides progress/f-18-<a>-vs-<b>-<shape>-<frame>.png (a left, b right).
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POND_FROM = {"16x9": 0.62, "9x16": 0.60}   # cells whose centre is below this height of the frame are pond


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def flicker(folder, shape, start, end):
    tag = os.path.basename(folder)
    out = os.path.join(ROOT, "progress", f"f-flicker-{tag}-{start}-{end}")
    cmd = ["python3", os.path.join(ROOT, "tools", "flicker.py"), folder, "--start", str(start), "--end", str(end),
           "--out", out] + (["--grid", "9x16"] if shape == "9x16" else [])
    subprocess.run(cmd, check=True, capture_output=True)
    d = json.load(open(out + ".json"))
    cells = [c for c in d["worst_cells"] if c["y"] < POND_FROM[shape]]
    flips = [c for c in d.get("flip_worst_cells", []) if c["y"] < POND_FROM[shape]]
    return d, cells, flips, out


def main():
    a, b = sys.argv[1], sys.argv[2]
    frames = [int(x) for x in arg("--frames", "0,200,556,600").split(",")]
    start, end = int(arg("--start", "200")), int(arg("--end", "230"))
    for shape in ("16x9", "9x16"):
        fa, fb = os.path.join(ROOT, f"{a}_{shape}"), os.path.join(ROOT, f"{b}_{shape}")
        for folder in (fa, fb):
            if not os.path.isdir(folder) or not os.path.exists(os.path.join(folder, f"f_{start:04d}.png")):
                print(f"{shape} {os.path.basename(folder)}: frames {start}-{end} not there yet")
                continue
            d, cells, flips, out = flicker(folder, shape, start, end)
            top = ", ".join(f"({c['x']:.2f},{c['y']:.2f}) {c['mean']:.2f}" for c in cells[:4]) or "none listed"
            ftop = ", ".join(f"({c['x']:.2f},{c['y']:.2f}) {c['mean']:.2f}" for c in flips[:3]) or "none listed"
            print(f"{shape} {os.path.basename(folder):10s} frames {start}-{end}: whole-frame mean {d['mean_x1000']:.2f}, "
                  f"flip rate {d.get('flip_rate_mean', 0):.4f} | worst cells off the pond: {top} | flips off the pond: {ftop}"
                  f" | {os.path.relpath(out, ROOT)}-heat.png")
        for fr in frames:
            pa, pb = os.path.join(fa, f"f_{fr:04d}.png"), os.path.join(fb, f"f_{fr:04d}.png")
            if not (os.path.exists(pa) and os.path.exists(pb)):
                continue
            out = os.path.join(ROOT, "progress", f"f-18-{os.path.basename(a)}-vs-{os.path.basename(b)}-{shape}-{fr:04d}.png")
            scale = "960:-1" if shape == "16x9" else "810:-1"
            stack = "vstack=2" if shape == "16x9" else "hstack=2"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", pa, "-i", pb, "-filter_complex",
                            f"[0]scale={scale}[x];[1]scale={scale}[y];[x][y]{stack}", out], check=True)
            print(f"{shape} side by side frame {fr}: {os.path.relpath(out, ROOT)}")


if __name__ == "__main__":
    main()
