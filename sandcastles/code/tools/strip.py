#!/usr/bin/env python3
"""tools/strip.py <frames dir> <seg> <centres.json> <shape> <first> <last> <step> <out.png> [tile_w tile_h cols]
The proof strip: every <step>-th frame from <first> to <last>, each cropped round the action (centres.json from
`build.py --centres`) to a tile_w x tile_h tile, frame number burnt in, tiled. Up to frame F_WIDE (the lift and the
fall) the crop is ZOOM0 times the tile and scaled down to it (the label says the scale); from F_NATIVE on (the push,
the pour, the fill) tiles are native pixels, unscaled."""
import json, os, subprocess, sys, tempfile
d, seg, cj, shape, a, b, step, out = sys.argv[1:9]
tw, th, cols = (int(x) for x in (sys.argv[9:12] if len(sys.argv) > 11 else (960, 540, 7)))
a, b, step = int(a), int(b), int(step)
cen = json.load(open(cj))[shape]
W, H = (1920, 1080) if shape == "16x9" else (1080, 1920)
tmp = os.path.join(os.path.dirname(os.path.abspath(out)), f"_strip_{os.getpid()}")
os.makedirs(tmp, exist_ok=True)
try:
    from PIL import Image, ImageDraw, ImageFont
except Exception:
    Image = None
ZOOM0 = float(os.environ.get("STRIP_ZOOM0", 1.75))      # crop size / tile size while the pieces fall
F_WIDE, F_NATIVE = int(os.environ.get("STRIP_F_WIDE", 84)), int(os.environ.get("STRIP_F_NATIVE", 140))
frames = list(range(a, b + 1, step))
rows = (len(frames) + cols - 1) // cols
pad = 4
if Image is None:
    sys.exit("PIL is needed (pip install pillow)")
sheet = Image.new("RGB", (cols * tw + (cols - 1) * pad, rows * th + (rows - 1) * pad), (0, 0, 0))
try:
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 30)
except Exception:
    font = ImageFont.load_default()
for i, f in enumerate(frames):
    src = os.path.join(d, f"seg{seg}_{f:04d}.png")
    if not os.path.exists(src):
        sys.exit(f"missing {src}")
    cx, cy = cen[f][:2]
    # while the pieces fall the action is the whole foot of the sculpture: a wider crop, scaled down to the tile;
    # from the push on, native pixels (no scaling) round the heap and the cup
    z = ZOOM0 if f <= F_WIDE else (1.0 if f >= F_NATIVE else ZOOM0 + (1.0 - ZOOM0) * (f - F_WIDE) / (F_NATIVE - F_WIDE))
    cw, ch = min(int(tw * z), W), min(int(th * z), H)
    x = int(min(max(cx * W - cw / 2, 0), W - cw))
    y = int(min(max(cy * H - ch / 2, 0), H - ch))
    im = Image.open(src).convert("RGB").crop((x, y, x + cw, y + ch))
    if (cw, ch) != (tw, th):
        im = im.resize((tw, th), Image.LANCZOS)
    dr = ImageDraw.Draw(im)
    label = f"f{f}  {f / 30:.2f} s" + ("" if z == 1.0 else f"  x{tw / cw:.2f}")
    dr.rectangle((0, 0, 14 + dr.textlength(label, font=font) + 10, 46), fill=(0, 0, 0))
    dr.text((12, 8), label, fill=(255, 255, 255), font=font)
    sheet.paste(im, ((i % cols) * (tw + pad), (i // cols) * (th + pad)))
sheet.save(out, optimize=False, compress_level=6)
os.rmdir(tmp)
print(f"{out}: {len(frames)} tiles, {cols}x{rows}, each {tw}x{th}, {sheet.size[0]}x{sheet.size[1]}")
