#!/bin/sh
# tools/r3notes.sh keep|shift|16x9  revision 3 notes, the whole delivery in ONE command, STAGED (nothing in the root):
#   keep   the 9:16 framed as delivered
#   16x9   the 16:9 ALONE (the director, 15:52: the 9:16 gets its own set; the 16:9 keeps the present one)
#   shift  the 9:16 with the lens shift that keeps the next court out of frame as long as the 16:9 does (build.py
#          --set shift916=1, off by default)
# Steps (each stops the run if it fails):
#   1. build the five stations on the c2 look (scratch/r10/look_c2.txt) as scratch/r10/frozen_st<k>_c2.blend, and for
#      `shift` also scratch/r10/frozen_st<k>_c2s.blend (CPU, no render); the carry records get the suffix _c2 / _c2s
#   2. the hand-off check of every station (tools/handoff_grains.py) on the scenes the 9:16 uses
#   3. render: 16:9 from the c2 scenes into renders/r3notes_c2/16x9, 9:16 from c2 (keep) or c2s (shift) into
#      renders/r3notes_<c2|c2s>/9x16; tickets of 80 frames (about 2.5 min), ONE at a time through the queue; frames
#      already there are kept (--resume: the proof's castle frames f44-210 are the same scene)
#   4. the mix: audio/field_mix.py --fall v2, master pinned at the delivered gain -> scratch/r10/final/loop.wav
#      (must be 188abb17..., the sound the director passed)
#   5. link into renders/r3notes_final_<variant>/<shape>, tools/finalcheck.sh, tools/encode.py, tools/check_seam.py
#      -> scratch/r10/final/<variant>/loop-16x9.mp4, loop-9x16.mp4 (+ logs, sha256.txt)
# tools/r3notes.sh <variant> prep   only steps 1, 2 and 4 (builds, hand-off checks, the mix): no queue, no render.
# The encode needs AudioToolbox: run outside the command sandbox.  Log: scratch/r10/final/<variant>/run.log
cd /path/to/loop-run-5/team || exit 1
export LOOP_THETA_DEG=-25
variant="$1"
case "$variant" in keep) s9=c2 ;; shift) s9=c2s ;; 16x9) s9=c2 ;; *) echo "usage: tools/r3notes.sh keep|shift|16x9 [prep]"; exit 1 ;; esac
SHAPES="16x9 9x16"; [ $variant = 16x9 ] && SHAPES=16x9
export SHAPES
out=scratch/r10/final/$variant
mkdir -p $out
log=$out/run.log
say() { echo "$(date +%H:%M:%S) $*" | tee -a $log; }
fail() { say "STOP: $*"; exit 1; }
LK="$(cat scratch/r10/look_c2.txt)"
tag_of() { [ "$1" = 2 ] && echo h10 || echo h9; }
st_of() { case "$1" in 0|1) echo L ;; *) echo L3 ;; esac; }

# 1. builds
for sc in c2 $( [ $variant = shift ] && echo c2s ); do
  extra="carry_suffix=_$sc"; [ $sc = c2s ] && extra="$extra shift916=1"
  for k in 0 1 2 3 4; do
    p=$(( (k + 4) % 5 ))
    blender -b -P build.py -- --seg $k --sandtag $(st_of $k) --grains $(tag_of $k) --bodytag $(tag_of $k) \
      --carrytag $(tag_of $p) --set $LK $extra --save scratch/r10/frozen_st${k}_$sc.blend > $out/build_st${k}_$sc.log 2>&1
    grep -qE "Traceback|Error:" $out/build_st${k}_$sc.log && fail "build st$k $sc (see $out/build_st${k}_$sc.log)"
    [ -f scratch/r10/frozen_st${k}_$sc.blend ] || fail "no scene st$k $sc"
    say "built st$k $sc: $(grep -E '^\[build\] (carry|9:16 shift)' $out/build_st${k}_$sc.log | cut -c9-170 | tr '\n' ' ')"
  done
done

# 2. hand-off checks on the scenes the 9:16 is rendered from (the 16:9 is the same picture in both)
for p in 0 1 2 3 4; do
  k=$(( (p + 1) % 5 ))
  r=$(blender -b scratch/r10/frozen_st${p}_$s9.blend -P tools/handoff_grains.py -- $p $(tag_of $p) $(tag_of $k)_$s9 2>&1 | grep -iE "handoff|f239|Error" | tr '\n' ' ')
  say "hand-off st$p->st$k ($s9): $r"
done

mix() {
  ARGS="$(cat scratch/r10/sound/args.txt)"
  python3 audio/field_mix.py $ARGS --fall v2 --pin-master scratch/r10/sound/master_pin.json --output $out/loop.wav \
    --report $out/mix-report.json --stems $out/stems >> $log 2>&1 || fail "mix"
  h=$(shasum -a 256 $out/loop.wav | cut -c1-64)
  [ "$h" = 188abb179343af3ac2dccd29ea2efc604425b291bee360a3d96ff36b7925bd19 ] || fail "mix is $h, not the passed 188abb17..."
  say "mix $h (the passed sound)"
}
if [ "$2" = prep ]; then mix; say "PREP DONE ($variant): scenes built, hand-offs checked, mix made; nothing rendered"; exit 0; fi

# 3. renders, one ticket at a time
render() {   # render <scene> <shape> <outdir>
  for a in 0 80 160; do
    b=$((a + 79))
    while [ -f $out/hold ]; do sleep 5; done          # the lead slips a stills ticket in between (one in the queue)
    tools/q.sh "r3notes $variant $1 $2 st$k f$a-$b" render "LOOP_THETA_DEG=-25 blender -b -P build.py -- --load scratch/r10/frozen_st${k}_$1.blend --seg $k --shape $2 --res 100 --frames $a $b --out $3 --resume 2>&1 | grep -E 's/frame|Error'" 2>&1 | grep -E "released|Error|refused" | cut -c1-140 >> $log
  done
  n=$(ls $3/seg${k}_*.png 2>/dev/null | wc -l | tr -d ' ')
  [ "$n" = 240 ] || fail "st$k $2 from $1: $n frames, want 240"
  say "rendered st$k $2 from $1: 240 frames"
}
for k in 0 1 2 3 4; do
  mkdir -p renders/r3notes_c2/16x9 renders/r3notes_$s9/9x16
  render c2 16x9 renders/r3notes_c2/16x9
  [ $variant = 16x9 ] || render $s9 9x16 renders/r3notes_$s9/9x16
done

# 4. the mix (the passed sound)
mix

# 5. assemble, check, encode
fin=renders/r3notes_final_$variant
for sh in $SHAPES; do
  src=renders/r3notes_c2/16x9; [ $sh = 9x16 ] && src=renders/r3notes_$s9/9x16
  mkdir -p $fin/$sh
  for k in 0 1 2 3 4; do for f in $(seq 0 239); do ff=$(printf %04d $f)
    ln -sf ../../$(basename $(dirname $src))/$sh/seg${k}_$ff.png $fin/$sh/seg${k}_$ff.png
  done; done
  say "$sh linked: $(find -L $fin/$sh -type f | wc -l | tr -d ' ') frames"
done
sh tools/finalcheck.sh $(basename $fin) > $out/finalcheck.log 2>&1
say "finalcheck: $(grep -E '^== ' $out/finalcheck.log | tr '\n' ' ')"
for sh in $SHAPES; do
  python3 tools/encode.py $fin/$sh $out/loop-$sh.mp4 --audio $out/loop.wav > $out/encode-$sh.log 2>&1 || fail "encode $sh"
  python3 tools/check_seam.py $out/loop-$sh.mp4 --audio $out/loop.wav > $out/seam-$sh.log 2>&1 || fail "check_seam $sh"
done
shasum -a 256 $(for sh in $SHAPES; do echo $out/loop-$sh.mp4; done) $out/loop.wav | tee $out/sha256.txt >> $log
say "DONE $variant: $(cut -c1-16 $out/sha256.txt | tr '\n' ' ') (staged; the root is untouched)"
