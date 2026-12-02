#!/bin/sh
# tools/rough.sh <tag> <res%> <frame step> [segs...]  -- build segments outside the queue, then one queue ticket per segment
tag="$1"; res="$2"; step="$3"; shift 3
segs="${*:-0 1 2 3 4}"
cd "$(dirname "$0")/.."
mkdir -p scratch/$tag renders/$tag
for k in $segs; do
  blender -b -P build.py -- --seg $k --save scratch/$tag/seg$k.blend 2>&1 | grep -E "\[build\]|\[sand\]|Error|Traceback|rror:" 
done
for k in $segs; do
  ( tools/q.sh "$tag seg$k both shapes res$res step$step" render "
    blender -b -P build.py -- --load scratch/$tag/seg$k.blend --seg $k --res $res --frames 0 209 $step --tag $tag 2>&1 | grep -E '\[build\] frames|Error|Traceback';
    blender -b -P build.py -- --load scratch/$tag/seg$k.blend --seg $k --res $res --shape 9x16 --frames 0 209 $step --tag $tag 2>&1 | grep -E '\[build\] frames|Error|Traceback'; true" > scratch/$tag/q_seg$k.log 2>&1 ) &
done
wait
tail -n 4 scratch/$tag/q_seg*.log
