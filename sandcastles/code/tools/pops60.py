#!/usr/bin/env python3
"""tools/pops60.py <renders/final60/shape>  -- checks the 2100-frame 60 fps sequence:
(1) isolated pops: a step whose PSNR is far below its neighbours';
(2) 30 Hz alternation: whether steps INTO in-between frames (even->odd) differ systematically from steps OUT of them
    (odd->even) -- they should match if the in-betweens truly sit between their neighbours;
(3) the wrap 2099 -> 0 against the steps round it."""
import os, re, subprocess, sys, statistics
d = sys.argv[1]
log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scratch", f"pops60_{os.getpid()}.log")
cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-framerate", "60", "-start_number", "0", "-i",
       os.path.join(d, "f%06d.png"), "-filter_complex",
       f"[0]scale=480:-1,split[a][b];[b]trim=start_frame=1,setpts=PTS-STARTPTS[c];[a][c]psnr=stats_file={log}",
       "-f", "null", "-"]
subprocess.run(cmd, check=True)
v = [float(re.search(r"psnr_avg:([0-9.inf]+)", l).group(1).replace("inf", "99")) for l in open(log)]
os.remove(log)
into = [v[i] for i in range(0, len(v), 2)]      # even -> odd
outof = [v[i] for i in range(1, len(v), 2)]     # odd -> even
print(f"steps {len(v)}  mean PSNR into in-betweens {statistics.mean(into):.2f} dB, out of them {statistics.mean(outof):.2f} dB")
diffs = [into[i] - outof[i] for i in range(min(len(into), len(outof)))]
print(f"per-pair (into - out): mean {statistics.mean(diffs):+.2f} dB, stdev {statistics.pstdev(diffs):.2f}, "
      f"worst {min(diffs):+.1f} / {max(diffs):+.1f}")
pops = []
for i, x in enumerate(v):
    nb = v[max(0, i - 6):i] + v[i + 1:i + 7]
    m = statistics.median(nb)
    if x < m - 5.0:
        pops.append((i, round(x, 1), round(m, 1)))
print(f"isolated pops (frame n->n+1, dB, neighbours' median): {pops[:40]}{' ...' if len(pops) > 40 else ''}  [{len(pops)} total]")
# wrap
a, b = os.path.join(d, "f002099.png"), os.path.join(d, "f000000.png")
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", a, "-i", b, "-lavfi", "scale=480:-1[x];[1]scale=480:-1[y];[x][y]psnr", "-f", "null", "-"],
                   capture_output=True, text=True)
m = re.search(r"average:([0-9.inf]+)", r.stderr)
print(f"wrap 2099->0: {m.group(1) if m else '?'} dB   (steps before it: {v[-3]:.1f}, {v[-2]:.1f}, {v[-1]:.1f}; after: {v[0]:.1f}, {v[1]:.1f})")
