#!/bin/sh
# tools/final.sh <tag> [segs...]  -- build the listed segments (default all five) outside the queue, then queue one
# ticket per segment and shape (about 4 minutes each at full resolution). Re-running skips frames that exist.
tag="$1"; shift
segs="${*:-0 1 2 3 4}"
cd "$(dirname "$0")/.."
mkdir -p scratch/$tag renders/$tag
for k in $segs; do
  blender -b -P build.py -- --seg $k --save scratch/$tag/seg$k.blend 2>&1 | grep -E "\[build\]|\[sand\]|Error|Traceback|rror:"
done
for k in $segs; do echo "seg$k sim $(cat cache/sand_${k}_latest.txt) built $(date +%H:%M:%S)" >> scratch/$tag/tags.txt; done
for k in $segs; do for sh in 16x9 9x16; do
  ( tools/q.sh "$tag seg$k $sh (210 f)" render "blender -b -P build.py -- --load scratch/$tag/seg$k.blend --seg $k --shape $sh --frames 0 209 --resume --tag $tag 2>&1 | grep -E '\[build\] frames|Error|Traceback'; true" > scratch/$tag/q_seg${k}_$sh.log 2>&1 ) &
done; done
wait
tail -n 3 scratch/$tag/q_seg*.log
