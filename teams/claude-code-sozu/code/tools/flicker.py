#!/usr/bin/env python3
"""Temporal stability check: see shimmer instead of guessing. CPU only (numpy + PIL), no GPU queue.

  python3 tools/flicker.py <frames_dir> [--start N --end M] [--grid 16x9] [--scale 0.02] [--out progress/flicker-x]
  python3 tools/flicker.py --pair a.png b.png [--out ...]          # e.g. last frame vs first frame at the loop point

Frames: every image in the folder (png/jpg/webp), sorted by the number in the name; --start/--end select by that
number. For each run of three consecutive frames it takes the per-pixel second difference of luminance
|f[n] - 2 f[n+1] + f[n+2]|: smooth motion (a slow camera move, a steady fade) cancels, frame-to-frame jitter
(sparkle, noise, dithering, aliasing crawl, flicker) does not. Outputs:
  <out>-heat.png    mean second difference per pixel over the window, over a dimmed frame, with a labelled grid
  <out>-time.png    the whole-frame score per frame triple (spikes = a flicker in time) and the worst cell's
  <out>.json        per-cell scores (mean and p99, x 1000 in 0..1 luma), worst cells first, worst frames
Score guide (x1000 luma, mean |d2|): < 2 clean; 2-5 visible on large flat areas; > 5 shimmer you will see.
Note: with every-2nd-frame inputs the step is 2 frames, so fast real motion also scores; use calm windows.
"""
import argparse, json, os, re, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = "/System/Library/Fonts/SFNSMono.ttf"


def num(p):
    m = re.findall(r"(\d+)", os.path.basename(p))
    return int(m[-1]) if m else -1


def luma(path, size=None):
    im = Image.open(path).convert("RGB")
    if size and im.size != size:
        im = im.resize(size, Image.BILINEAR)
    a = np.asarray(im, dtype=np.float32) / 255.0
    return a @ np.array([0.2126, 0.7152, 0.0722], np.float32), im


def cividis(v):
    """v in 0..1 -> RGB uint8, cividis-like (colorblind-safe), dark blue to yellow"""
    stops = np.array([[0, 32, 76], [56, 66, 107], [104, 104, 112], [151, 146, 116], [203, 192, 104], [255, 233, 69]],
                     np.float32)
    x = np.clip(v, 0, 1) * (len(stops) - 1)
    i = np.minimum(x.astype(int), len(stops) - 2)
    f = (x - i)[..., None]
    return (stops[i] * (1 - f) + stops[i + 1] * f).astype(np.uint8)


def font(sz):
    try:
        return ImageFont.truetype(FONT, sz)
    except OSError:
        return ImageFont.load_default()


def heat_png(heat, base, scale, grid, cells, out, title):
    h, w = heat.shape
    v = np.clip(heat / scale, 0, 1)
    col = cividis(v)
    b = np.asarray(base.convert("L").resize((w, h)), np.float32)[..., None] / 255.0 * 0.55
    a = np.clip(v * 1.6, 0, 1)[..., None]
    img = (np.repeat(b * 255, 3, 2) * (1 - a) + col * a).astype(np.uint8)
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    gx, gy = grid
    f = font(max(10, w // 90))
    for j in range(gy):
        for i in range(gx):
            x0, y0 = i * w / gx, j * h / gy
            d.rectangle((x0, y0, x0 + w / gx, y0 + h / gy), outline=(255, 255, 255, 60))
    for c in cells[:8]:
        i, j = c["cell"]
        x0, y0 = i * w / gx, j * h / gy
        d.rectangle((x0, y0, x0 + w / gx, y0 + h / gy), outline=(230, 159, 0), width=3)
        d.text((x0 + 4, y0 + 2), f"{c['mean']:.1f}", font=f, fill=(255, 255, 255))
    # legend
    lw = min(300, w // 3)
    leg = cividis(np.linspace(0, 1, lw))[None].repeat(14, 0)
    im.paste(Image.fromarray(leg), (10, h - 40))
    d.text((10, h - 24), f"0 .. {scale * 1000:.0f}  (x1000 luma)  {title}", font=f, fill=(255, 255, 255))
    im.save(out)


def cell_scores(heat, grid):
    h, w = heat.shape
    gx, gy = grid
    out = []
    for j in range(gy):
        for i in range(gx):
            c = heat[int(j * h / gy):int((j + 1) * h / gy), int(i * w / gx):int((i + 1) * w / gx)]
            out.append({"cell": [i, j], "x": round((i + 0.5) / gx, 3), "y": round((j + 0.5) / gy, 3),
                        "mean": round(float(c.mean()) * 1000, 2), "p99": round(float(np.quantile(c, 0.99)) * 1000, 2)})
    return sorted(out, key=lambda c: -c["mean"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames", nargs="?")
    ap.add_argument("--pair", nargs=2)
    ap.add_argument("--start", type=int, default=None)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--grid", default="16x9")
    ap.add_argument("--scale", type=float, default=0.02, help="luma |d2| mapped to the top of the colour scale")
    ap.add_argument("--max-width", type=int, default=1920)
    ap.add_argument("--out", default=None)
    ap.add_argument("--alt-t", type=float, default=1.5, help="min step (of 255) both sides of a direction flip")
    a = ap.parse_args()
    gx, gy = (int(v) for v in a.grid.split("x"))

    if a.pair:
        A, base = luma(a.pair[0]); B, _ = luma(a.pair[1], (A.shape[1], A.shape[0]))
        heat = np.abs(A - B)
        out = a.out or os.path.join("progress", "flicker-pair")
        cells = cell_scores(heat, (gx, gy))
        heat_png(heat, base, a.scale, (gx, gy), cells, out + "-heat.png",
                 f"|{os.path.basename(a.pair[0])} - {os.path.basename(a.pair[1])}|")
        rep = {"pair": a.pair, "mean_x1000": round(float(heat.mean()) * 1000, 3),
               "p99_x1000": round(float(np.quantile(heat, 0.99)) * 1000, 2),
               "max_x1000": round(float(heat.max()) * 1000, 1), "worst_cells": cells[:12]}
        json.dump(rep, open(out + ".json", "w"), indent=1)
        print(json.dumps({k: rep[k] for k in ("mean_x1000", "p99_x1000", "max_x1000")}), "worst:",
              [(c["x"], c["y"], c["mean"]) for c in cells[:5]])
        return

    files = [os.path.join(a.frames, f) for f in os.listdir(a.frames)
             if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and ".thumb." not in f.lower()]
    files = sorted(files, key=num)
    if a.start is not None:
        files = [f for f in files if num(f) >= a.start]
    if a.end is not None:
        files = [f for f in files if num(f) <= a.end]
    if len(files) < 3:
        sys.exit("need at least 3 frames")
    first, base = luma(files[0])
    if first.shape[1] > a.max_width:
        s = a.max_width / first.shape[1]
        size = (a.max_width, int(round(first.shape[0] * s)))
    else:
        size = (first.shape[1], first.shape[0])
    prev2, _ = luma(files[0], size); prev1, base = luma(files[1], size)
    acc = np.zeros_like(prev1)
    alt = np.zeros_like(prev1)          # frames where the change reverses direction, both steps > ALT_T
    ALT_T = a.alt_t / 255.0
    per_frame = []
    hh, ww = prev1.shape
    cell_t = []
    cm = lambda x: x[: hh // gy * gy, : ww // gx * gx].reshape(gy, hh // gy, gx, ww // gx).mean((1, 3))
    cell_mean = [cm(prev2), cm(prev1)]  # per-cell mean brightness per frame: catches soft area blinks (light, haze)
    for k, f in enumerate(files[2:]):
        cur, _ = luma(f, size)
        d2 = np.abs(prev2 - 2 * prev1 + cur)
        acc += d2
        da, db = prev1 - prev2, cur - prev1
        alt += ((da * db) < 0) & (np.abs(da) > ALT_T) & (np.abs(db) > ALT_T)
        per_frame.append((num(files[k + 1]), float(d2.mean()) * 1000))
        cell_t.append(d2[: hh // gy * gy, : ww // gx * gx].reshape(gy, hh // gy, gx, ww // gx).mean((1, 3)) * 1000)
        cell_mean.append(cm(cur))
        prev2, prev1 = prev1, cur
    heat = acc / len(per_frame)
    altr = alt / len(per_frame)
    tag = os.path.basename(os.path.normpath(a.frames))
    out = a.out or os.path.join("progress", f"flicker-{tag}")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    cells = cell_scores(heat, (gx, gy))
    heat_png(heat, base, a.scale, (gx, gy), cells, out + "-heat.png",
             f"{tag} frames {num(files[0])}-{num(files[-1])} ({len(files)})")
    # time plot: whole frame and the worst cell
    ct = np.array(cell_t)
    wi, wj = cells[0]["cell"]
    W, H = 1200, 300
    im = Image.new("RGB", (W, H), (22, 22, 26)); d = ImageDraw.Draw(im)
    pf = np.array([v for _, v in per_frame]); wc = ct[:, wj, wi]
    top = max(pf.max(), wc.max(), 1e-6) * 1.1
    for series, colr in ((wc, (230, 159, 0)), (pf, (86, 180, 233))):
        pts = [(i * W / max(len(series) - 1, 1), H - 30 - (H - 50) * v / top) for i, v in enumerate(series)]
        d.line(pts, fill=colr, width=2)
    f = font(14)
    d.text((8, 6), f"blue: whole frame   orange: worst cell ({cells[0]['x']},{cells[0]['y']})   top {top:.1f} x1000",
           font=f, fill=(230, 230, 230))
    d.text((8, H - 22), f"frame {per_frame[0][0]}", font=f, fill=(200, 200, 200))
    d.text((W - 110, H - 22), f"frame {per_frame[-1][0]}", font=f, fill=(200, 200, 200))
    im.save(out + "-time.png")
    # flicker proper: how often a pixel's change flips direction from one frame to the next (noise, sparkle,
    # popping); smooth motion and passing ripples flip only at their crests. 0..1, shown 0..0.5
    acells = cell_scores(altr / 1000.0, (gx, gy))
    for c in acells:
        c["mean"] = round(c["mean"], 3); c["p99"] = round(c["p99"], 3)
    heat_png(altr, base, 0.5, (gx, gy), [dict(c, mean=c["mean"] * 1) for c in acells], out + "-alt.png",
             f"direction flips per frame (>{a.alt_t:g}/255)  {tag}")
    # area blink: 2nd difference of each cell's mean brightness (grey levels 0..255); smooth light changes cancel
    cmn = np.array(cell_mean) * 255.0
    hp = cmn[1:-1] - 0.5 * (cmn[:-2] + cmn[2:])
    brms = np.sqrt((hp ** 2).mean(0)); bmax = np.abs(hp).max(0)
    order = np.dstack(np.unravel_index(np.argsort(-brms.ravel()), brms.shape))[0][:8]
    blinks = [{"x": round((i + 0.5) / gx, 3), "y": round((j + 0.5) / gy, 3), "rms": round(float(brms[j, i]), 3),
               "max": round(float(bmax[j, i]), 2),
               "frames_over_2": [int(num(files[k + 1])) for k in np.where(np.abs(hp[:, j, i]) > 2)[0][:20]]}
              for j, i in order]
    worst_frames = sorted(per_frame, key=lambda p: -p[1])[:10]
    rep = {"frames": [num(files[0]), num(files[-1]), len(files)], "size": list(size),
           "mean_x1000": round(float(heat.mean()) * 1000, 3), "p99_x1000": round(float(np.quantile(heat, 0.99)) * 1000, 2),
           "worst_cells": cells[:16], "worst_frames": [[n, round(v, 2)] for n, v in worst_frames],
           "median_frame_x1000": round(float(np.median(pf)), 3),
           "flip_rate_mean": round(float(altr.mean()), 4), "flip_worst_cells": acells[:12],
           "area_blink_median_rms": round(float(np.median(brms)), 3), "area_blink_worst_cells": blinks}
    json.dump(rep, open(out + ".json", "w"), indent=1)
    print(f"{tag}: {len(files)} frames, mean {rep['mean_x1000']} p99 {rep['p99_x1000']} (x1000 luma); worst cells:",
          [(c["x"], c["y"], c["mean"], c["p99"]) for c in cells[:6]], "worst frames:", worst_frames[:4])
    print(f"   flip rate (flicker proper) mean {altr.mean():.4f}; worst cells:",
          [(c["x"], c["y"], c["mean"]) for c in acells[:6]])
    print(f"   area blink (cell brightness 2nd diff, grey levels): median cell rms {np.median(brms):.3f}; worst:",
          [(b["x"], b["y"], b["rms"], b["max"]) for b in blinks[:4]])
    print("wrote", out + "-heat.png", out + "-alt.png", out + "-time.png", out + ".json")


if __name__ == "__main__":
    main()
