#!/bin/sh
# tools/twostill.sh <k> [sandtag]
# The director's two-still test of station k on the loop's layout (LOOP_THETA_DEG, default -25): builds the station
# with the lens frozen at its mold-clear position (f52), renders f52 (whole, floor bare) and f216 (the last frame:
# floor bare again, the part missing) in both shapes at phone size in ONE queue ticket, and puts each pair side by
# side: scratch/r8/ts_<k>_16x9.png and scratch/r8/ts_<k>_9x16.png.
cd /path/to/loop-run-5/team
k="$1"; tag="${2:-L}"
sand="--sandtag $tag"; [ "$tag" = nosand ] && sand="--nosand"     # nosand: the shape alone (both frames have a bare floor)
: "${LOOP_THETA_DEG:=-25}"; export LOOP_THETA_DEG
b=scratch/r8/st${k}_still.blend
blender -b -P build.py -- --seg $k $sand --set freezecam=52 --save $b > scratch/r8/build_${k}_still.log 2>&1
[ -f "$b" ] || { echo "no still scene for st$k"; tail -5 scratch/r8/build_${k}_still.log; exit 1; }
cmd=""
for sh in 16x9 9x16; do for f in 52 216; do
  cmd="$cmd LOOP_THETA_DEG=$LOOP_THETA_DEG blender -b -P build.py -- --load $b --seg $k --shape $sh --res 50 --still $f --out scratch/r8/ts_${k}_${sh}_$f.png --set freezecam=52 2>&1 | grep -E 'Error' ;"
done; done
tools/q.sh "r2 loop two-still st$k both shapes" stills "$cmd" 2>&1 | grep -E "released|Error|refused" | cut -c1-160
for sh in 16x9 9x16; do
  ffmpeg -v error -y -i scratch/r8/ts_${k}_${sh}_52.png -i scratch/r8/ts_${k}_${sh}_216.png -filter_complex hstack scratch/r8/ts_${k}_${sh}.png
done
ls scratch/r8/ts_${k}_*x*.png | tr '\n' ' '
