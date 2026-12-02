#!/bin/sh
# tools/deliver.sh <frames tag> [frame-step]  -- encode both shapes with loop.wav into the folder root and run the seam checks
tag="$1"; step="${2:-1}"
cd "$(dirname "$0")/.."
for sh in 16x9 9x16; do
  n=$(ls renders/$tag/$sh/seg*_*.png | wc -l | tr -d ' ')
  echo "$sh: $n frames"
  if [ "$step" = "1" ]; then
    python3 tools/encode.py renders/$tag/$sh loop-$sh.mp4 --audio loop.wav || exit 1
  else
    python3 tools/encode.py renders/$tag/$sh loop-$sh.mp4 --audio loop.wav --frame-step $step || exit 1
  fi
  python3 tools/check_seam.py loop-$sh.mp4 --audio loop.wav
done
ls -la loop-16x9.mp4 loop-9x16.mp4 loop.wav
