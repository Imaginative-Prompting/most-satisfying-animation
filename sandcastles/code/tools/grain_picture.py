#!/usr/bin/env python3
# python3 tools/grain_picture.py <follow.json> <frames_dir> <plate_dir> <crop_dir> <first> <last> <out_prefix> [brush_frame]
# Revision 3, checks 2 and 3, on the rendered pictures.
#  (2) Census in the picture: sand on the floor = pixels whose warmth (R - B) is higher than in the clean-floor plate
#      of the same frame; its area divided by the square of the picture's scale (the lens pushes in) must never fall
#      from the first landing until the bristles reach the sand.
#  (3) Ten grains at the scatter's outer edge (tools/grain_follow.py), each followed in the close crop: a strip of
#      windows centred on where the cache says the grain is, and a presence test there (warmer than the floor round it).
import sys, os, json
import numpy as np
from PIL import Image, ImageDraw
fj, fdir, pdir, cdir, f0, f1, outp = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]), sys.argv[7]
fbrush = int(sys.argv[8]) if len(sys.argv) > 8 else None
J = json.load(open(fj))
rows = {r["f"]: r for r in J["frames"]}
name = lambda d, f: os.path.join(d, f"seg0_{f:04d}.png")
warm = lambda im: im[:, :, 0].astype(np.int32) - im[:, :, 2].astype(np.int32)
# ---- (2)
area = {}
for f in range(f0, f1 + 1):
    if not (os.path.exists(name(fdir, f)) and os.path.exists(name(pdir, f))):
        continue
    a = np.asarray(Image.open(name(fdir, f)).convert("RGB"))
    p = np.asarray(Image.open(name(pdir, f)).convert("RGB"))
    m = ((warm(a) - warm(p)) > 14) & (warm(p) < 58)     # warmer than the plate, on FLOOR pixels (marble 41, castle 83-103)
    # in units of floor: pixels of sand / pixels that 0.01 of floor at the heap's middle covers on this frame
    area[f] = float(m.sum()) / rows[f]["ref_px"] * 0.01 if f in rows and "ref_px" in rows[f] else float(m.sum())
fs = sorted(area)
if fs:
    first = next((f for f in fs if area[f] > 1e-4), None)
    stop = fbrush if fbrush else fs[-1]
    seq = [(f, area[f]) for f in fs if first is not None and first <= f <= stop]
    drops = [(f, round(a1 / a0, 4)) for (f0_, a0), (f, a1) in zip(seq, seq[1:]) if a1 < a0 * 0.995]
    peak = max(a for _, a in seq) if seq else 0
    print(f"PICTURE CENSUS: first sand on the floor f{first}; sand seen on the floor, in floor units^2, f{first}..f{stop}: "
          + " ".join(f"f{f}:{a:.4f}" for f, a in seq[::6]) + f" | peak {peak:.4f} | frames where it falls by more than 0.5 %: {drops if drops else 'none'}")
    if fbrush:
        after = [(f, round(area[f], 4)) for f in fs if f > stop][::6]
        print(f"   after the bristles reach it (they cover sand; not part of the test): {after}")
# ---- (3)
cell, n = 96, len(J["grains"])
step = 2
ff = [f for f in range(f0, f1 + 1, step) if f in rows and os.path.exists(name(cdir, f))]
if ff:
    sheet = Image.new("RGB", (cell * len(ff) + 60, cell * n + 14), (20, 20, 20))
    dr = ImageDraw.Draw(sheet)
    report = []
    for ci, f in enumerate(ff):
        im = Image.open(name(cdir, f)).convert("RGB")
        W, H = im.size
        arr = np.asarray(im)
        w = warm(arr)
        x0, y0, cw = rows[f]["win"]
        dr.text((60 + ci * cell + 2, 1), str(f), fill=(200, 200, 200))
        for gi in range(n):
            gx, gy, gz, bd = rows[f]["g"][gi]
            u, v = (gx - x0) / cw * W, (gy - y0) / cw * H
            if not (0 <= u < W and 0 <= v < H):
                report.append((gi, f, "out"))
                continue
            box = (int(u) - cell // 2, int(v) - cell // 2, int(u) + cell // 2, int(v) + cell // 2)
            sheet.paste(im.crop(box), (60 + ci * cell, 14 + gi * cell))
            xa, ya = 60 + ci * cell, 14 + gi * cell                      # ticks on the cell's edges point at the grain
            for (p0, p1) in (((xa + cell // 2, ya), (xa + cell // 2, ya + 5)), ((xa, ya + cell // 2), (xa + 5, ya + cell // 2))):
                dr.line([p0, p1], fill=(0, 114, 178))
            ui, vi = int(u), int(v)
            core = w[max(vi - 4, 0):vi + 5, max(ui - 4, 0):ui + 5]
            ring = w[max(vi - 24, 0):vi + 25, max(ui - 24, 0):ui + 25]
            present = core.size and (core.max() - np.median(ring) > 10 or np.median(ring) > 45)   # a speck, or it lies in sand
            report.append((gi, f, "in" if present else "ABSENT", bd, gz))
    for gi in range(n):
        dr.text((2, 14 + gi * cell + cell // 2 - 5), f"g{J['grains'][gi]}", fill=(230, 159, 0))
    sheet.save(outp + "_follow.png")
    for gi in range(n):
        rs = [r for r in report if r[0] == gi]
        ab = [r[1] for r in rs if r[2] == "ABSENT"]
        ou = [r[1] for r in rs if r[2] == "out"]
        took = next((r[1] for r in rs if len(r) > 3 and r[3] is not None and r[3] < 0.17), None)
        print(f"GRAIN {J['grains'][gi]} (at rest {J['rest_dist'][gi]:.3f} from the heap's middle): seen on {sum(r[2] == 'in' for r in rs)} of {len(rs)} "
              f"sampled frames; absent {ab if ab else 'never'}; outside the crop {ou[:1] + ou[-1:] if ou else 'never'}; brush within 0.17 of it from f{took}")
    print("strip ->", outp + "_follow.png", sheet.size)
