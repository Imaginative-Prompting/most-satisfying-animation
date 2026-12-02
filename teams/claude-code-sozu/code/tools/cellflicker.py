#!/usr/bin/env python3
"""Brightness of one region over time and its frame-to-frame second difference (a blinking light shaft shows as a
large value). Works on a frame folder or an mp4.
  python3 tools/cellflicker.py <folder|file.mp4> x0 x1 y0 y1   (fractions of width/height)"""
import subprocess, sys, os, json
import numpy as np
src, x0, x1, y0, y1 = sys.argv[1], *map(float, sys.argv[2:6])
if os.path.isdir(src):
    w, h = (1920, 1080) if "16x9" in src else (1080, 1920)
    cmd = ["ffmpeg", "-v", "error", "-framerate", "60", "-i", os.path.join(src, "f_%04d.png")]
else:
    pr = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", src]))["streams"][0]
    w, h = pr["width"], pr["height"]
    cmd = ["ffmpeg", "-v", "error", "-i", src]
cw, ch, cx, cy = int((x1 - x0) * w) // 2 * 2, int((y1 - y0) * h) // 2 * 2, int(x0 * w), int(y0 * h)
raw = subprocess.check_output(cmd + ["-vf", f"crop={cw}:{ch}:{cx}:{cy},scale=64:64:flags=area", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
a = np.frombuffer(raw, np.uint8).reshape(-1, 64, 64).astype(np.float32)
m = a.mean(axis=(1, 2))
d2 = np.abs(np.roll(m, -1) - 2 * m + np.roll(m, 1))          # wraps: it is a loop
# also the worst small patch (8x8 blocks of the 64x64 reduction)
b = a.reshape(len(a), 8, 8, 8, 8).mean(axis=(2, 4))
bd2 = np.abs(np.roll(b, -1, 0) - 2 * b + np.roll(b, 1, 0))
print(f"{src} region x{x0}-{x1} y{y0}-{y1}: {len(m)} frames | region mean 2nd diff rms {np.sqrt((d2**2).mean()):.3f} max {d2.max():.2f} "
      f"(frames >2 levels: {(d2 > 2).sum()}) | worst 1/8 patch rms {np.sqrt((bd2**2).mean(0)).max():.3f} max {bd2.max():.2f} at frame {int(bd2.max(axis=(1,2)).argmax())}")
