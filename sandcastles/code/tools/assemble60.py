#!/usr/bin/env python3
"""tools/assemble60.py <shape>  -- build renders/final60/<shape>/f000000..f002099.png (hard links) in play order:
even = the 30 fps frame renders/final/<shape>/seg{k}_{n/2:04d}.png, odd = the in-between
renders/final60h/<shape>/seg{k}_{n:04d}.png (time-remapped x2, so new frame n is old frame n/2). Refuses if any is missing."""
import os, sys
shape = sys.argv[1]
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "renders")
out = os.path.join(root, "final60", shape)
os.makedirs(out, exist_ok=True)
pairs, missing = [], []
for k in range(5):
    for n in range(420):
        src = os.path.join(root, "final", shape, f"seg{k}_{n // 2:04d}.png") if n % 2 == 0 else \
              os.path.join(root, "final60h", shape, f"seg{k}_{n:04d}.png")
        if not os.path.exists(src):
            missing.append(src)
        pairs.append((src, os.path.join(out, f"f{k * 420 + n:06d}.png")))
if missing:
    sys.exit(f"{len(missing)} frames missing, e.g. {missing[:3]}")
for src, dst in pairs:
    if os.path.lexists(dst):
        os.remove(dst)
    os.link(src, dst)
print(f"{shape}: {len(pairs)} frames -> {out}")
