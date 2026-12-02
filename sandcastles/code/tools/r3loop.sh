#!/bin/sh
# tools/r3loop.sh build <k> <tag> <sandtag>            build + freeze station k with the engulf drawing (no render)
# tools/r3loop.sh render <k> <shape> <tag> [res] [step] [first] [last]
#                                                    render station k of the LOOP from its frozen scene, through the
#                                                    queue, tickets of at most 120 frames (existing frames kept)
# Revision 3, the engulf line, for all five stations in both shapes: the grains of cache/sandg_<k>_<tag>.* drawn until
# each one's engulf frame, the body cache/sandf_<k>_<tag>.* drawn as packed grains of the solve's own size, the drawn
# bristles bent where they meet the sculpture.  <sandtag> is the DELIVERED cache of that station (L for 0 and 1,
# L3 for 2, 3, 4): only the wall's track is drawn from it.  Frames: renders/r3loop_<tag>/<shape>/seg<k>_ffff.png.
cd /path/to/loop-run-5/team
export LOOP_THETA_DEG=-25
case "$1" in
build)
  k="$2"; tag="$3"; st="$4"
  s=scratch/r9/loop_st${k}_$tag.blend; fz=scratch/r9/frozen_loop_st${k}_$tag.blend
  blender -b -P build.py -- --seg $k --sandtag $st --grains $tag --bodytag $tag ${CARRYTAG:+--carrytag $CARRYTAG} --save $s > scratch/r9/build_loop_st${k}_$tag.log 2>&1
  grep -E '^\[build\] (crumble:|grains|grain bed|sand surface|spray|body drawn|bend)|Error|Traceback|failed' scratch/r9/build_loop_st${k}_$tag.log | cut -c1-200
  [ -f "$s" ] || exit 1
  cp $s $fz; echo "frozen $fz $(shasum -a 256 $fz | cut -c1-16)"
  python3 tools/engulf_check.py $tag 239 $k | python3 -c "import json,sys; d=json.load(sys.stdin); d.pop('volume (body loose vs engulfed solid)'); print('engulf check st$k:', json.dumps(d))"
  BEND_K=$k blender -b $fz -P scratch/r9/bendcheck.py -- 124 132 140 146 152 158 2>&1 | grep bendcheck | cut -c1-260
  ;;
render)
  k="$2"; sh="$3"; tag="$4"; res="${5:-100}"; step="${6:-1}"; a="${7:-0}"; b="${8:-239}"
  fz=scratch/r9/frozen_loop_st${k}_$tag.blend
  [ -f "$fz" ] || { echo "no frozen scene $fz"; exit 1; }
  chunk=$((120 * step)); f=$a
  while [ $f -le $b ]; do
    e=$((f + chunk - 1)); [ $e -gt $b ] && e=$b
    tools/q.sh "r3 loop $tag st$k $sh f$f-$e step $step res $res" render "LOOP_THETA_DEG=-25 blender -b -P build.py -- --load $fz --seg $k --shape $sh --res $res --frames $f $e $step --tag r3loop_$tag --resume 2>&1 | grep -E 's/frame|Error'" 2>&1 | grep -E "released|Error|refused" | cut -c1-160
    f=$((e + 1))
  done
  echo "r3loop_$tag st$k $sh: $(ls renders/r3loop_$tag/$sh/seg${k}_*.png 2>/dev/null | wc -l | tr -d ' ') frames"
  ;;
*) echo "usage: tools/r3loop.sh build <k> <tag> <sandtag> | render <k> <shape> <tag> [res] [step] [first] [last]"; exit 1;;
esac
