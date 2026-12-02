#!/bin/sh
# tools/proofpass.sh <segment.blend> <shape> <tag> [step] [first] [last]
# Render station 0 from a built scene at phone size (half of 1920x1080 / 1080x1920) through the queue, in tickets of
# at most 120 frames (each under ~4 minutes).  Frames go to renders/<tag>/<shape>/seg0_ffff.png; existing ones are kept.
cd /path/to/loop-run-5/team
blend="$1"; sh="$2"; tag="$3"; step="${4:-1}"; a="${5:-0}"; b="${6:-239}"
chunk=$((120 * step))
f=$a
while [ $f -le $b ]; do
  e=$((f + chunk - 1)); [ $e -gt $b ] && e=$b
  tools/q.sh "r2 proof $tag $sh f$f-$e step $step, half size" render "blender -b -P build.py -- --load $blend --seg 0 --shape $sh --res 50 --frames $f $e $step --tag $tag --resume 2>&1 | grep -E 's/frame|Error'" 2>&1 | grep -E "s/frame|Error|released"
  f=$((e + 1))
done
echo "$tag $sh: $(ls renders/$tag/$sh/seg0_*.png 2>/dev/null | wc -l | tr -d ' ') frames"
