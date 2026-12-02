#!/bin/sh
# tools/lastpass.sh <tag> <surf 0|1> <first> <last>  -- build all five segments on the current sims and queue frames
# first..last of every segment: all 16:9 tickets first, then 9:16 in halves. Frames go to renders/final (overwriting).
tag="$1"; surf="$2"; a="$3"; b="$4"
cd "$(dirname "$0")/.."
mkdir -p scratch/$tag
: > scratch/$tag/tags.txt
for k in 0 1 2 3 4; do
  blender -b -P build.py -- --seg $k --surf $surf --save scratch/$tag/seg$k.blend 2>&1 | grep -E "\[sand\]|Error|Traceback|rror:"
  echo "seg$k sim $(cat cache/sand_${k}_latest.txt) surf=$surf built $(date +%H:%M:%S)" >> scratch/$tag/tags.txt
done
cat scratch/$tag/tags.txt
mid=$(( (a + b) / 2 ))
q() { ( tools/q.sh "$1" render "blender -b -P build.py -- --load scratch/$tag/seg$2.blend --seg $2 --shape $3 --frames $4 $5 --tag final 2>&1 | grep -E '\[build\] frames|Error|Traceback'; true" > "scratch/$tag/q_seg$2_$3_$4.log" 2>&1 & ); sleep 0.6; }
for k in 0 1 2 3 4; do q "final seg$k 16x9 f$a-$b" $k 16x9 $a $b; done
for k in 0 1 2 3 4; do q "final seg$k 9x16 f$a-$mid" $k 9x16 $a $mid; q "final seg$k 9x16 f$(( mid + 1 ))-$b" $k 9x16 $(( mid + 1 )) $b; done
