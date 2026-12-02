#!/usr/bin/env python3
"""tools/wrapstep.py <loop.mp4>  -- mean absolute pixel step (of 255) between consecutive DECODED frames round the
loop point (last 6 frames -> first 5) and across every keyframe in the first 400 frames, each against its
neighbours. The loop is shown running past its join, so the wrap step has to be level with the steps round it."""
import subprocess, sys, numpy as np
path = sys.argv[1]
pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                     "stream=width,height,nb_frames", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
w, h, n = int(pr[0]), int(pr[1]), int(pr[2])
types = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pict_type",
                        "-of", "csv=p=0", path], capture_output=True, text=True).stdout.split()
types = [t.strip(",") for t in types]

def grab(sel):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", f"select='{sel}'", "-vsync", "0",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    k = len(raw) // (w * h * 3)
    return np.frombuffer(raw, np.uint8).reshape(k, h, w, 3).astype(np.int16)

tail, head = grab(f"gte(n\\,{n - 6})"), grab("lt(n\\,5)")
seq = list(tail) + list(head)
steps = [float(np.abs(seq[i + 1] - seq[i]).mean()) for i in range(len(seq) - 1)]
before, wrap, after = steps[:5], steps[5], steps[6:]
print(f"{path}: {n} frames; steps before join {[round(x, 3) for x in before]} | JOIN {wrap:.3f} | after {[round(x, 3) for x in after]}")
print(f"  join / mean(before) = {wrap / np.mean(before):.2f}   (frame types: start {''.join(types[:6])} end {''.join(types[-6:])})")
ks = [i for i, t in enumerate(types) if t == "I" and 3 < i < 400][:3]
for k in ks:
    fr = grab(f"between(n\\,{k - 3}\\,{k + 2})")
    st = [float(np.abs(fr[i + 1] - fr[i]).mean()) for i in range(len(fr) - 1)]
    print(f"  keyframe at {k}: steps {[round(x, 3) for x in st]}  (the 3rd is INTO the keyframe; ratio to the others' mean "
          f"{st[2] / np.mean(st[:2] + st[3:]):.2f})")
