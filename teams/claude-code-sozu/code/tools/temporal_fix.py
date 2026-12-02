#!/usr/bin/env python3
"""Post fix for one flickering region: a 5-frame temporal average (weights 1 2 3 2 1, wrapping round the loop),
applied only inside a feathered rectangle; everything outside it is untouched, bit for bit.

Used for the 9:16's top-right corner, where one thin sun shaft through the haze in front of the fence blinked from
frame to frame (volumetric sampling noise) and there was no render time left to cure it in the scene. Nothing else in
that corner moves faster than a tenth of a pixel a frame, so the average changes nothing but the blink.

  python3 tools/temporal_fix.py <in folder> <out folder> x0 x1 y0 y1 [feather=0.05]     (fractions of the frame)
"""
import os, subprocess, sys, tempfile
import numpy as np
src, dst = sys.argv[1], sys.argv[2]
x0, x1, y0, y1 = map(float, sys.argv[3:7])
fe = float(sys.argv[7]) if len(sys.argv) > 7 else 0.05
w, h = (1920, 1080) if "16x9" in src else (1080, 1920)
N = 900
os.makedirs(dst, exist_ok=True)
# mask: 1 inside the rectangle, smooth fall-off over `fe` of the frame width outside it
xs = (np.arange(w) + 0.5) / w
ys = (np.arange(h) + 0.5) / h
def ramp(v, a, b, f):
    f = max(f, 1e-6)
    up = np.clip((v - (a - f)) / f, 0, 1) if a > 0 else np.ones_like(v)
    dn = np.clip(((b + f) - v) / f, 0, 1) if b < 1 else np.ones_like(v)
    r = np.minimum(up, dn)
    return r * r * (3 - 2 * r)
m = np.outer(ramp(ys, y0, y1, fe * w / h), ramp(xs, x0, x1, fe))
mp = os.path.join(dst, "_mask.pgm")
with open(mp, "wb") as f:
    f.write(f"P5 {w} {h} 255\n".encode())
    f.write((m * 255 + 0.5).astype(np.uint8).tobytes())
lst = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
order = [N - 2, N - 1] + list(range(N)) + [0, 1]
for i in order:
    lst.write(f"file '{os.path.abspath(os.path.join(src, f'f_{i:04d}.png'))}'\nduration 0.0166666667\n")
lst.close()
fc = ("[0:v]format=gbrp,split[a][b];[b]tmix=frames=5:weights='1 2 3 2 1'[bm];"
      "[a]trim=start_frame=2:end_frame=902,setpts=PTS-STARTPTS[orig];"
      "[bm]trim=start_frame=4:end_frame=904,setpts=PTS-STARTPTS[sm];"
      "[1:v]format=gbrp[mk];[orig][sm][mk]maskedmerge,format=rgb24[out]")
cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-r", "60", "-f", "concat", "-safe", "0", "-i", lst.name,
       "-loop", "1", "-r", "60", "-i", mp, "-filter_complex", fc, "-map", "[out]", "-frames:v", str(N),
       "-start_number", "0", "-compression_level", "1", os.path.join(dst, "f_%04d.png")]
rc = subprocess.call(cmd)
os.unlink(lst.name)
print("TEMPORAL FIX", src, "->", dst, "rc", rc, "frames", len([f for f in os.listdir(dst) if f.startswith("f_")]))
sys.exit(rc)
