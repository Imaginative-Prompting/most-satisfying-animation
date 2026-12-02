#!/bin/sh
# tools/looppass.sh <segment.blend> <seg 0..4> <shape> <tag> [res] [step] [first] [last]
# Render one station of the LOOP (camera B on the turned nesting) from a built scene through the queue, in tickets
# of at most 120 frames (full size: about 1.9 s a frame, so under ~4 minutes each).  Frames go to
# renders/<tag>/<shape>/seg<k>_ffff.png; existing ones are kept (--resume), so a dead ticket is simply run again.
#   res:  100 = 1920x1080 / 1080x1920 (default), 50 = phone size
#   step: 1 = every frame (default), 2 = every second frame (the phone-size look before the full-size pass)
# The nesting's turn is part of the scene AND of build.py's camera path: LOOP_THETA_DEG must be the value the scene
# was built with (default -25, camera B).  For the one-station proofs on the straight layout use tools/proofpass.sh.
cd /path/to/loop-run-5/team
blend="$1"; k="$2"; sh="$3"; tag="$4"; res="${5:-100}"; step="${6:-1}"; a="${7:-0}"; b="${8:-239}"
: "${LOOP_THETA_DEG:=-25}"; export LOOP_THETA_DEG
[ -f "$blend" ] || { echo "no scene $blend"; exit 1; }
chunk=$((120 * step))
f=$a
while [ $f -le $b ]; do
  e=$((f + chunk - 1)); [ $e -gt $b ] && e=$b
  tools/q.sh "r2 loop $tag st$k $sh f$f-$e step $step res $res" render "LOOP_THETA_DEG=$LOOP_THETA_DEG blender -b -P build.py -- --load $blend --seg $k --shape $sh --res $res --frames $f $e $step --tag $tag --resume 2>&1 | grep -E 's/frame|Error'" 2>&1 | grep -E "released|Error|refused" | cut -c1-160
  f=$((e + 1))
done
echo "$tag st$k $sh: $(ls renders/$tag/$sh/seg${k}_*.png 2>/dev/null | wc -l | tr -d ' ') frames"
