#!/bin/sh
# tools/closure.sh <tag> [blend tag]  -- the loop closes by construction: frame 240 of segment k IS frame 0 of segment k+1.
# Render frame 240 of every built segment (scratch/<tag>/seg<k>.blend) in both shapes through the queue and compare
# it with the delivered frame 0 of the next segment (PSNR; identical renders give > 60 dB).
cd "$(dirname "$0")/.."
tag="$1"; bt="${2:-$1}"     # bt: where the built .blend files are (scratch/<bt>/seg<k>.blend)
tools/q.sh "$tag: loop closure, frame 240 of each station, both shapes (10 stills)" stills "for k in 0 1 2 3 4; do for sh in 16x9 9x16; do blender -b -P build.py -- --load scratch/$bt/seg\$k.blend --seg \$k --shape \$sh --frames 240 240 --tag ${tag}_closure 2>&1 | grep -E 'Error|Traceback'; done; done; true" | tail -1
for sh in 16x9 9x16; do for k in 0 1 2 3 4; do n=$(( (k + 1) % 5 ))
  v=$(ffmpeg -hide_banner -i renders/${tag}_closure/$sh/seg${k}_0240.png -i renders/$tag/$sh/seg${n}_0000.png -lavfi psnr -f null - 2>&1 | grep -o 'average:[0-9.a-z]*' | cut -d: -f2)
  echo "$sh  station $k frame 240 vs station $n frame 0: $v dB"
done; done
