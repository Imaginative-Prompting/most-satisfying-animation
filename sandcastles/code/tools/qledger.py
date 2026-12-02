#!/usr/bin/env python3
"""tools/qledger.py [HH:MM from, default 04:09]: this team's queue use since then (today), loop vs timelapse."""
import re, subprocess, sys
G = "gpu.py"
t0 = sys.argv[1] if len(sys.argv) > 1 else "04:09"
out = subprocess.run(["python3", G, "log", "5000"], capture_output=True, text=True).stdout
tot = tl = n = 0
rows = []
for l in out.splitlines():
    m = re.match(r"(\d\d:\d\d:\d\d) end who=os2-r5 label=(.*) kind=(\w+) rc=(-?\d+) took_s=(\d+)", l)
    if not m or m.group(1)[:5] < t0:
        continue
    s = int(m.group(5)); n += 1; tot += s
    if "timelapse" in m.group(2).lower():
        tl += s
    rows.append((m.group(1), s, m.group(2)))
if "-v" in sys.argv:
    for r in rows:
        print(f"{r[0]}  {r[1]:5d} s  {r[2]}")
print(f"os2-r5 since {t0}: {n} tickets, loop {(tot - tl) / 60:.1f} min of 150, timelapse {tl / 60:.1f} min of 15")
