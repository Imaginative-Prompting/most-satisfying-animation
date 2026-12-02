#!/bin/sh
# tools/pass.sh <tag> <res%> <frame step> [segs...]   (revision, 240 frames per segment)
# Builds the listed segments (default all five) outside the queue into scratch/<tag>/seg<k>.blend, then queues one
# ticket per segment and shape: frames go to renders/<tag>/<shape>/seg<k>_<ffff>.png. Re-running skips frames
# that exist (--resume). NOBUILD=1 keeps the built .blend files (so a later pass fills in frames of the SAME build). Tickets stay under ~6 minutes at full res when a segment is split with pass2.sh instead.
tag="$1"; res="$2"; step="$3"; shift 3
segs="${*:-0 1 2 3 4}"
cd "$(dirname "$0")/.."
mkdir -p scratch/$tag renders/$tag
[ -n "$NOBUILD" ] || : > scratch/$tag/tags.txt
for k in $segs; do
  [ -n "$NOBUILD" ] && [ -f scratch/$tag/seg$k.blend ] && { echo "seg$k kept (NOBUILD)" >> scratch/$tag/tags.txt; continue; }
  blender -b -P build.py -- --seg $k --save scratch/$tag/seg$k.blend 2>&1 | grep -E "\[sand\]|Error|Traceback|rror:"
  echo "seg$k sim $(cat cache/sand_${k}_latest.txt 2>/dev/null) built $(date +%H:%M:%S)" >> scratch/$tag/tags.txt
done
cat scratch/$tag/tags.txt
for sh in 16x9 9x16; do for k in $segs; do
  ( tools/q.sh "$tag seg$k $sh res$res step$step" render "blender -b -P build.py -- --load scratch/$tag/seg$k.blend --seg $k --shape $sh --res $res --frames 0 239 $step --resume --tag $tag 2>&1 | grep -E '\[build\] frames|Error|Traceback'; true" > scratch/$tag/q_seg${k}_$sh.log 2>&1 ) &
  sleep 0.5
done; done
wait
grep -h -o "frames .*" scratch/$tag/q_seg*.log
