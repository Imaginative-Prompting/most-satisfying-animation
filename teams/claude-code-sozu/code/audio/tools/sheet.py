#!/usr/bin/env python3
"""Frames for a stranger check: pull the beats out of a loop mp4 at full size and as thumbnails.

  python3 audio/tools/sheet.py progress/rough-loop-16x9.mp4 --tag rough16

Writes progress/g-<tag>-full-<t>.jpg for each beat, progress/g-<tag>-thumbs.jpg (every beat at phone-thumbnail size),
and progress/g-<tag>-seam.jpg (last frame | first frame | their difference x4).
"""
import argparse, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BEATS = [(0.0, "start"), (5.0, "filling"), (7.6, "creep"), (8.1, "first spill"), (8.5, "surge"), (9.3, "main dump"),
         (9.85, "swing home"), (10.0, "TOK f600"), (10.27, "knock"), (10.78, "last drop"), (12.5, "settling"),
         (14.983, "last frame")]


def grab(path, t, fps):
    n = int(round(t * fps))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"select=eq(n\\,{n})", "-vsync", "0",
                          "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    from io import BytesIO
    return Image.open(BytesIO(raw)).convert("RGB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mp4"); ap.add_argument("--tag", required=True)
    ap.add_argument("--fps", type=float, default=None)
    a = ap.parse_args()
    if a.fps is None:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=r_frame_rate",
                            "-of", "csv=p=0", a.mp4], capture_output=True, text=True).stdout.strip()
        n, d = r.split("/"); a.fps = float(n) / float(d)
    out = os.path.join(ROOT, "progress")
    ims = []
    for t, lab in BEATS:
        im = grab(a.mp4, min(t, 15.0 - 1 / a.fps), a.fps)
        im.save(os.path.join(out, f"g-{a.tag}-full-{t:06.3f}.jpg"), quality=92)
        ims.append((im, f"{t:.2f}s {lab}"))
    W0, H0 = ims[0][0].size
    tw = 320 if W0 > H0 else 180
    th = int(tw * H0 / W0)
    cols = 6 if W0 > H0 else 6
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + 8) + 8, rows * (th + 30) + 8), (18, 18, 20))
    d = ImageDraw.Draw(sheet)
    try:
        f = ImageFont.truetype("/System/Library/Fonts/SFNS.ttf", 15)
    except OSError:
        f = ImageFont.load_default()
    for k, (im, lab) in enumerate(ims):
        x = 8 + (k % cols) * (tw + 8); y = 8 + (k // cols) * (th + 30)
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x, y + th + 5), lab, font=f, fill=(230, 230, 230))
    sheet.save(os.path.join(out, f"g-{a.tag}-thumbs.jpg"), quality=92)
    last = grab(a.mp4, 15.0 - 1 / a.fps, a.fps); first = grab(a.mp4, 0.0, a.fps)
    diff = np.clip(np.abs(np.asarray(last, np.int16) - np.asarray(first, np.int16)) * 4, 0, 255).astype(np.uint8)
    s = 0.5
    w, h = int(W0 * s), int(H0 * s)
    seam = Image.new("RGB", (3 * w + 16, h), (0, 0, 0))
    for k, im in enumerate((last, first, Image.fromarray(diff))):
        seam.paste(im.resize((w, h), Image.LANCZOS), (k * (w + 8), 0))
    seam.save(os.path.join(out, f"g-{a.tag}-seam.jpg"), quality=92)
    print("mean |last-first| (0..255):", float(np.abs(np.asarray(last, np.int16) - np.asarray(first, np.int16)).mean()))
    print("wrote", f"progress/g-{a.tag}-thumbs.jpg", f"progress/g-{a.tag}-seam.jpg", f"+ {len(ims)} full frames")


if __name__ == "__main__":
    main()
