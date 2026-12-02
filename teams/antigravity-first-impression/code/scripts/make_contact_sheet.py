#!/usr/bin/env python3
"""
Make a thumbnail-test strip or comparison contact sheet from image files using ffmpeg,
so we can inspect full-res stills AND thumbnail readability (`BRIEF.md`: "shrink it to
the size of a thumbnail. Does it still read?").

Usage:
  python3 scripts/make_contact_sheet.py out.png img1.png img2.png ... [--cols 2] [--cell-w 640]
"""
import argparse
import math
import subprocess
import sys


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("inputs", nargs="+")
    p.add_argument("--cols", type=int, default=2)
    p.add_argument("--cell-w", type=int, default=640)
    args = p.parse_args()

    n = len(args.inputs)
    cols = min(args.cols, n)
    rows = math.ceil(n / cols)

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for inp in args.inputs:
        cmd += ["-i", inp]

    parts = []
    for i in range(n):
        parts.append(f"[{i}:v]scale={args.cell_w}:-2:flags=lanczos[s{i}]")
    labels = "".join(f"[s{i}]" for i in range(n))
    parts.append(f"{labels}xstack=inputs={n}:layout=" + "|".join(
        f"{(i % cols)}*w0_{(i // cols)}*h0" for i in range(n)
    ) + "[out]")
    # Simpler reliable tile filter when inputs share aspect, or hstack/vstack
    if n == 1:
        vf = f"[0:v]scale={args.cell_w}:-2:flags=lanczos[out]"
    else:
        vf = ";".join(parts)

    # Note: xstack layout syntax uses explicit arithmetic with w0/h0; easier to use pad+tile when same size,
    # or explicit xstack with 0, w0, w0+w1 etc. Let's compute exact layout cleanly.
    if n > 1:
        layout_items = []
        for i in range(n):
            c = i % cols
            r = i // cols
            x = "0" if c == 0 else "+".join(f"w{k}" for k in range(c))
            y = "0" if r == 0 else "+".join(f"h{k*cols}" for k in range(r))
            layout_items.append(f"{x}_{y}")
        parts[-1] = f"{labels}xstack=inputs={n}:layout={'|'.join(layout_items)}:fill=0x111111[out]"
        vf = ";".join(parts)

    cmd += ["-filter_complex", vf, "-map", "[out]", args.out]
    subprocess.run(cmd, check=True)
    print(f"Saved contact sheet: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
