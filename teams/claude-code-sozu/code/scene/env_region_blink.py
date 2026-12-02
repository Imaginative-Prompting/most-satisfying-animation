#!/usr/bin/env python3
"""Blink of one region of the frame over time, on whatever frames of a folder exist (CPU only):

    python3 scene/env_region_blink.py <frames folder> x0 x1 y0 y1 [--step 2] [--start 0 --end 898]

Region as fractions of width/height. Takes the region's mean grey level per frame and its second difference
|m[n-1] - 2 m[n] + m[n+1]| over frames `step` apart (step 2 = the even frames only, while the odd ones are still
rendering). Same measure as tools/cellflicker.py, which needs every frame. A steady or smoothly changing light scores
near 0; a shaft that blinks scores whole grey levels.
"""
import os
import sys

import numpy as np
from PIL import Image


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


folder = sys.argv[1]
x0, x1, y0, y1 = map(float, sys.argv[2:6])
step, start, end = int(arg("--step", "1")), int(arg("--start", "0")), int(arg("--end", "898"))
means, used = [], []
for fr in range(start, end + 1, step):
    p = os.path.join(folder, f"f_{fr:04d}.png")
    if not os.path.exists(p):
        break
    im = Image.open(p).convert("L")
    w, h = im.size
    a = np.asarray(im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))), dtype=np.float32)
    means.append(a.mean())
    used.append(fr)
m = np.array(means)
if len(m) < 3:
    sys.exit(f"{folder}: fewer than 3 frames at step {step} from {start}")
d2 = np.abs(m[:-2] - 2 * m[1:-1] + m[2:])
worst = used[1 + int(d2.argmax())]
print(f"{folder} x{x0}-{x1} y{y0}-{y1} frames {used[0]}-{used[-1]} step {step} ({len(m)}): "
      f"2nd difference rms {np.sqrt((d2 ** 2).mean()):.3f}, max {d2.max():.2f} grey levels at frame {worst}, "
      f"frames over 2 levels: {int((d2 > 2).sum())}")
