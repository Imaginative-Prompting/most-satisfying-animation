#!/bin/sh
# tools/final2.sh <tag> <seg> <first> <last>   -- (re)render frames first..last of one segment in both shapes from
# scratch/<tag>/seg<k>.blend, overwriting. 16:9 as one ticket, 9:16 split in two so no ticket runs much past 3-5 min.
tag="$1"; k="$2"; a="$3"; b="$4"
cd "$(dirname "$0")/.."
mid=$(( (a + b) / 2 ))
q() { ( tools/q.sh "$1" render "blender -b -P build.py -- --load scratch/$tag/seg$k.blend --seg $k --shape $2 --frames $3 $4 --tag final 2>&1 | grep -E '\[build\] frames|Error|Traceback'; true" > "scratch/$tag/q_seg${k}_$2_$3.log" 2>&1 & ); sleep 0.5; }
q "final seg$k 16x9 f$a-$b" 16x9 $a $b
if [ $(( b - a )) -gt 120 ]; then
  q "final seg$k 9x16 f$a-$mid" 9x16 $a $mid
  q "final seg$k 9x16 f$(( mid + 1 ))-$b" 9x16 $(( mid + 1 )) $b
else
  q "final seg$k 9x16 f$a-$b" 9x16 $a $b
fi
