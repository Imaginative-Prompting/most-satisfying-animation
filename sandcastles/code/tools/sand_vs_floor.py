#!/usr/bin/env python3
# python3 tools/sand_vs_floor.py <frame.png> <plate.png> <grain_pixels.npy> [label]
# The sand lying on the floor against the floor it lies on, the same way on every station: pixels within 1.5 px of a
# lying grain's centre (tools/sand_floor_mask.py) that the grains changed (the frame differs from the clean plate by
# more than 12 levels summed); mean colour of those pixels in the frame (sand) and in the plate (the floor under it);
# their CIE76 colour difference in L*a*b* (D65) and the lightness difference alone.
import sys
import numpy as np
from PIL import Image


def lab(rgb):
    c = rgb / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)
a = np.asarray(Image.open(sys.argv[1]).convert("RGB")).astype(float)
p = np.asarray(Image.open(sys.argv[2]).convert("RGB")).astype(float)
pix = np.load(sys.argv[3])
H, W = a.shape[:2]
near = np.zeros((H, W), bool)
for dx in (-1, 0, 1):
    for dy in (-1, 0, 1):
        x = np.clip(np.round(pix[:, 0]).astype(int) + dx, 0, W - 1)
        y = np.clip(np.round(pix[:, 1]).astype(int) + dy, 0, H - 1)
        near[y, x] = True
changed = np.abs(a - p).sum(2) > 12
m = near & changed
sand, floor = a[m].mean(0), p[m].mean(0)
Ls, Lf = lab(sand), lab(floor)
dE = float(np.linalg.norm(Ls - Lf))
# the floor's own busyness round the sand: the spread of the plate's colours over the same pixels (mean distance
# from their mean, in dE76), so a sand that differs from a patterned floor by less than its own pattern hides in it
pf = lab(p[m])
busy = float(np.linalg.norm(pf - pf.mean(0), axis=1).mean())
# ... and pixel by pixel: each sand pixel against the floor right under it (a checker's sand is seen against a white
# or a black tile, never against their average)
pp = float(np.linalg.norm(lab(a[m]) - pf, axis=1).mean())
pl = float((lab(a[m])[:, 0] - pf[:, 0]).mean())
print(f"{sys.argv[4] if len(sys.argv) > 4 else ''}: {int(m.sum())} px of lying sand; sand RGB {np.round(sand, 1)} vs floor RGB "
      f"{np.round(floor, 1)}; dE76 {dE:.1f}; dL* {Ls[0] - Lf[0]:+.1f}; da* {Ls[1] - Lf[1]:+.1f}; db* {Ls[2] - Lf[2]:+.1f}; "
      f"floor's own spread {busy:.1f}; ratio {dE / max(busy, 1e-6):.2f}; PER PIXEL mean dE76 {pp:.1f}, dL* {pl:+.1f}")
