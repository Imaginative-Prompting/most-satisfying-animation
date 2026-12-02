#!/usr/bin/env python3
"""Lay a re-rendered rectangle (top-left of the frame) over a finished frame sequence, with a feathered edge.

The rectangle was rendered on even frames only; its odd frames are the average of their two neighbours (round the
loop). Used once: the 9:16's maple boughs, re-rendered from the set with the four shade clumps removed that had put
them in shadow; they flutter slowly, so the average of two frames 33 ms apart is indistinguishable from a render.

  python3 tools/region_merge.py <base folder> <region folder> <out folder> <solid_x> <solid_y> [solid_x_at_top] [feather]
      solid_x, solid_y: fractions of the FULL frame up to which the patch is used whole; from there to the
      rectangle's own right/bottom edge it fades out.
"""
import os, subprocess, sys, tempfile, json
import numpy as np
base, reg, out = sys.argv[1], sys.argv[2], sys.argv[3]
sx, sy = float(sys.argv[4]), float(sys.argv[5])
W, H = (1920, 1080) if "16x9" in base else (1080, 1920)
N = 900
pr = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height", "-of", "json", os.path.join(reg, "f_0000.png")]))["streams"][0]
rw, rh = pr["width"], pr["height"]
os.makedirs(out, exist_ok=True)
xs, ys = np.arange(rw) + 0.5, np.arange(rh) + 0.5
def fade(v, a, b):
    t = np.clip((b - v) / max(b - a, 1e-6), 0, 1)
    return t * t * (3 - 2 * t)
# the right-hand edge of the patch leans the way the sun's shafts lean (top-left to bottom-right), so the join
# reads as the edge of a shaft in the haze rather than as an upright line
sx_top = float(sys.argv[6]) if len(sys.argv) > 6 else sx
fw = float(sys.argv[7]) * W if len(sys.argv) > 7 else 0.06 * W
xb = (sx_top + (sx - sx_top) * (ys / rh))[:, None] * W            # boundary x per row
mx = np.clip((xb + fw - xs[None, :]) / (2 * fw), 0, 1)
mx = mx * mx * (3 - 2 * mx)
mx[:, -2:] = 0
m = fade(ys, sy * H, rh - 2)[:, None] * mx
mp = os.path.join(out, "_patchmask.pgm")
with open(mp, "wb") as f:
    f.write(f"P5 {rw} {rh} 255\n".encode()); f.write((m * 255 + 0.5).astype(np.uint8).tobytes())
def lst(paths):
    t = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    for p in paths:
        t.write(f"file '{os.path.abspath(p)}'\nduration 0.0166666667\n")
    t.close(); return t.name
R = lambda k: os.path.join(reg, f"f_{(k % N):04d}.png")
have = lambda k: os.path.exists(R(k)) and os.path.getsize(R(k)) > 1000
# a frame of the patch that was rendered is used as it is; one that was not is the average of its two neighbours
A = lst([R(k) if have(k) else R(k - 1) for k in range(N)])
B = lst([R(k) if have(k) else R(k + 1) for k in range(N)])
print("patch frames rendered:", sum(have(k) for k in range(N)), "of", N)
Bs = lst([os.path.join(base, f"f_{k:04d}.png") for k in range(N)])
fc = ("[1:v]format=gbrp[a];[2:v]format=gbrp[b];[a][b]blend=all_mode=average[r];[3:v]format=gray[m];"
      "[r][m]alphamerge[ra];[0:v]format=gbrp[bs];[bs][ra]overlay=0:0:format=gbrp,format=rgb24[out]")
cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-r", "60", "-f", "concat", "-safe", "0", "-i", Bs,
       "-r", "60", "-f", "concat", "-safe", "0", "-i", A, "-r", "60", "-f", "concat", "-safe", "0", "-i", B,
       "-loop", "1", "-r", "60", "-i", mp, "-filter_complex", fc, "-map", "[out]", "-frames:v", str(N),
       "-start_number", "0", "-compression_level", "1", os.path.join(out, "f_%04d.png")]
rc = subprocess.call(cmd)
for t in (A, B, Bs):
    os.unlink(t)
print("REGION MERGE", base, "+", reg, "->", out, "rc", rc, "frames", len([f for f in os.listdir(out) if f.startswith("f_")]))
sys.exit(rc)
