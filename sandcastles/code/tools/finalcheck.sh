#!/bin/sh
# tools/finalcheck.sh <tag>  -- the frame-level checks on a complete pass (renders/<tag>/<shape>/seg<k>_<ffff>.png):
# counts, frames that are black or blank, pops inside each station, and the step across each of the five hand-offs
# beside the steps before and after it.
cd "$(dirname "$0")/.."
tag="$1"
for sh in ${SHAPES:-16x9 9x16}; do
  d=renders/$tag/$sh
  echo "== $sh: $(ls $d/seg*_*.png | wc -l | tr -d ' ') frames (want 1200); per station: $(for k in 0 1 2 3 4; do ls $d/seg${k}_*.png | wc -l | tr -d ' '; done | tr '\n' ' ')"
  python3 - "$d" <<'PY'
import sys, os, glob
from PIL import Image, ImageStat
d = sys.argv[1]; bad = []; small = []
fs = sorted(glob.glob(d + "/seg*_*.png"))
sizes = [os.path.getsize(f) for f in fs]
med = sorted(sizes)[len(sizes) // 2]
for f, s in zip(fs, sizes):
    if s < 0.45 * med:
        small.append((os.path.basename(f), s))
for f in fs[::7]:
    m = ImageStat.Stat(Image.open(f).convert("L").resize((96, 54))).mean[0]
    if m < 25 or m > 245:
        bad.append((os.path.basename(f), round(m, 1)))
print(f"   median file {med // 1024} KiB; suspiciously small files: {small[:8]}; black/blank (every 7th checked): {bad[:8]}")
PY
  for k in 0 1 2 3 4; do printf "   seg$k "; tools/pops.sh $d $k; done
  tools/seamdiff.sh $d 0239 0238 0001 | sed 's/^/   /'
done
