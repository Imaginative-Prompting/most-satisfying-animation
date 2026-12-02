#!/usr/bin/env python3
"""Picture seam check on an encoded loop: is the step from the last frame back to the first no bigger than any
ordinary step between neighbouring frames?

  python3 tools/seamcheck.py loop-16x9.mp4

Decodes the file, measures the mean absolute difference between consecutive frames all the way round (including
last -> first), and prints where the wrap ranks. Also checks duration, frame count, size, fps, bitrate.
"""
import json, subprocess, sys
import numpy as np

path = sys.argv[1]
info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames,duration,bit_rate:format=duration,bit_rate",
        "-of", "json", path]))
st = info["streams"][0]
w, h, n = st["width"], st["height"], int(st["nb_read_frames"])
print(f"{path}: {w}x{h} {st['r_frame_rate']} fps, {n} frames, video {float(st['duration']):.4f} s, "
      f"container {float(info['format']['duration']):.4f} s, {int(info['format']['bit_rate'])/1e6:.1f} Mbit/s")
sw, sh = 320, int(320 * h / w) // 2 * 2
raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={sw}:{sh}", "-pix_fmt", "gray",
                               "-f", "rawvideo", "-"])
fr = np.frombuffer(raw, np.uint8).reshape(-1, sh, sw).astype(np.float32)
d = np.abs(np.roll(fr, -1, axis=0) - fr).mean(axis=(1, 2))     # d[i] = |frame i+1 - frame i|, last = wrap
wrap = d[-1]
rank = int((d[:-1] > wrap).sum())
print(f"frame-to-frame mean abs diff: median {np.median(d[:-1]):.4f}, min {d[:-1].min():.4f}, max {d[:-1].max():.4f}")
print(f"WRAP (last -> first): {wrap:.4f}  — {rank} of {len(d)-1} ordinary steps are bigger "
      f"({'OK: the wrap is an ordinary step' if wrap <= np.percentile(d[:-1], 90) else 'CHECK: the wrap is among the biggest steps'})")
near = d[[-3, -2, -1, 0, 1]]
print("steps around the seam (n-3, n-2, WRAP, 0, 1):", " ".join(f"{x:.4f}" for x in near))
