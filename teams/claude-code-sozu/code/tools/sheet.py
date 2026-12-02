#!/usr/bin/env python3
"""Contact sheet: python3 tools/sheet.py out.jpg COLS WIDTH img1 img2 ...  (ffmpeg only)"""
import subprocess, sys
out, cols, width, imgs = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
n = len(imgs); rows = (n + cols - 1) // cols
cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
for i in imgs:
    cmd += ["-i", i]
cw = width // cols
f = "".join(f"[{i}]scale={cw}:-2[s{i}];" for i in range(n))
f += "".join(f"[s{i}]" for i in range(n)) + f"xstack=inputs={n}:fill=black:layout="
lay = []
for i in range(n):
    c, r = i % cols, i // cols
    x = "+".join(["w0"] * c) if c else "0"
    y = "+".join(["h0"] * r) if r else "0"
    lay.append(f"{x}_{y}")
f += "|".join(lay)
cmd += ["-filter_complex", f, "-frames:v", "1", "-update", "1", out]
sys.exit(subprocess.call(cmd))
