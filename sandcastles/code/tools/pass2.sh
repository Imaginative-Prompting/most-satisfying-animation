#!/bin/sh
# tools/pass2.sh <tag> <seg> <shape> <first> <last>  -- queue frames first..last of one built segment at full res,
# overwriting, in tickets of at most 120 frames (about 2.5-3 minutes each).
tag="$1"; k="$2"; sh="$3"; a="$4"; b="$5"
cd "$(dirname "$0")/.."
f=$a
while [ $f -le $b ]; do
  e=$(( f + 119 )); [ $e -gt $b ] && e=$b
  ( tools/q.sh "$tag seg$k $sh f$f-$e" render "blender -b -P build.py -- --load scratch/$tag/seg$k.blend --seg $k --shape $sh --frames $f $e --tag $tag 2>&1 | grep -E '\[build\] frames|Error|Traceback'; true" > scratch/$tag/q_seg${k}_${sh}_$f.log 2>&1 ) &
  sleep 0.5
  f=$(( e + 1 ))
done
