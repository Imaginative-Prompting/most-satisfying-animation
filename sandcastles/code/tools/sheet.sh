#!/bin/sh
# tools/sheet.sh <frames dir> <seg> <out.png> [every N-th file, default 3] [cols, default 7] [tile width px, default 384]
d="$1"; k="$2"; out="$3"; n="${4:-3}"; cols="${5:-7}"; w="${6:-384}"
cnt=$(ls "$d"/seg${k}_*.png | wc -l)
rows=$(( (cnt / n + cols - 1) / cols ))
ffmpeg -y -loglevel error -pattern_type glob -i "$d/seg${k}_*.png" -vf "select='not(mod(n\,$n))',scale=$w:-1,tile=${cols}x${rows}" -frames:v 1 "$out"
