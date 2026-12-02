#!/usr/bin/env python3
"""Brightness / saturation numbers for stills: python3 tools/imgstat.py a.png b.png ...
Prints mean luma, 5/50/95/99.5 percentiles, share of near-black and near-clipped pixels, mean saturation, and writes a
thumbnail (<name>.thumb.png, 320 px on the long side) to judge whether it reads small."""
import subprocess, sys, json
import numpy as np
for path in sys.argv[1:]:
    pr = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                             "stream=width,height", "-of", "json", path]))["streams"][0]
    w, h = pr["width"], pr["height"]
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    a = np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32) / 255
    y = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    sat = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0)
    p = np.percentile(y, [5, 50, 95, 99.5])
    print(f"{path}: {w}x{h} luma mean {y.mean():.3f} | p5 {p[0]:.3f} p50 {p[1]:.3f} p95 {p[2]:.3f} p99.5 {p[3]:.3f} | "
          f"<0.03: {(y < 0.03).mean()*100:.1f}%  >0.97: {(y > 0.97).mean()*100:.2f}% | sat mean {sat.mean():.3f}")
    s = 320 / max(w, h)
    subprocess.call(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", f"scale={int(w*s)//2*2}:{int(h*s)//2*2}:flags=area",
                     path.rsplit(".", 1)[0] + ".thumb.png"])
