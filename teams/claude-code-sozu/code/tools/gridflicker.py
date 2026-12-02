#!/usr/bin/env python3
"""Scan a whole loop for regions that blink: per cell (16 x 9 or 9 x 16 grid), the frame-to-frame second difference of
the cell's mean brightness over all frames, wrapping. Blinking light or popping detail shows as a large max; smooth
motion does not.   python3 tools/gridflicker.py <frame folder | mp4>"""
import subprocess, sys, os, json
import numpy as np
src = sys.argv[1]
if os.path.isdir(src):
    w, h = (1920, 1080) if "16x9" in src else (1080, 1920)
    cmd = ["ffmpeg", "-v", "error", "-framerate", "60", "-i", os.path.join(src, "f_%04d.png")]
else:
    pr = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", src]))["streams"][0]
    w, h = pr["width"], pr["height"]
    cmd = ["ffmpeg", "-v", "error", "-i", src]
gx, gy = (16, 9) if w > h else (9, 16)
sw, sh = gx * 8, gy * 8
raw = subprocess.check_output(cmd + ["-vf", f"scale={sw}:{sh}:flags=area", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
a = np.frombuffer(raw, np.uint8).reshape(-1, sh, sw).astype(np.float32)
c = a.reshape(len(a), gy, 8, gx, 8).mean(axis=(2, 4))
d2 = np.abs(np.roll(c, -1, 0) - 2 * c + np.roll(c, 1, 0))
rms = np.sqrt((d2 ** 2).mean(0)); mx = d2.max(0); arg = d2.argmax(0)
print(f"{src}: {len(a)} frames, grid {gx}x{gy}; cell-mean 2nd difference (grey levels): rms / max")
for y in range(gy):
    print("  " + " ".join(f"{rms[y,x]:4.2f}/{mx[y,x]:4.1f}" for x in range(gx)))
order = np.dstack(np.unravel_index(np.argsort(-mx, axis=None), mx.shape))[0][:8]
print("worst cells (col,row from top-left): " + "; ".join(f"({x},{y}) max {mx[y,x]:.1f} at f{arg[y,x]}" for y, x in order))
