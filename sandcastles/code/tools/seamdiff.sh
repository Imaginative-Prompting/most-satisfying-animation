#!/bin/sh
# tools/seamdiff.sh <frames dir> <last frame idx e.g. 0208 or 0209> <prev idx e.g. 0206 or 0208> <next idx e.g. 0002 or 0001>
# For each of the five seams: PSNR(last of seg k -> first of seg k+1) beside PSNR of the neighbouring frame pairs.
d="$1"; last="$2"; prev="$3"; nxt="$4"
p() { ffmpeg -hide_banner -i "$1" -i "$2" -lavfi psnr -f null - 2>&1 | grep -o 'average:[0-9.a-z]*' | cut -d: -f2; }
for k in 0 1 2 3 4; do
  n=$(( (k + 1) % 5 ))
  echo "seam $k->$n: before $(p $d/seg${k}_$prev.png $d/seg${k}_$last.png) dB | ACROSS $(p $d/seg${k}_$last.png $d/seg${n}_0000.png) dB | after $(p $d/seg${n}_0000.png $d/seg${n}_$nxt.png) dB"
done
