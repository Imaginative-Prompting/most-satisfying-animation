#!/bin/zsh
# Encode a rendered version into the deliverables, in place, and check them.
#   tools/deliver.sh <tag> <fps: 30|60> [crf 16:9] [crf 9:16]      e.g. tools/deliver.sh v1 30
# Uses audio/out/loop_<tag>.wav when it exists (copied to loop.wav), one keyframe per loop, x264 -tune grain.
cd "$(dirname "$0")/.."
tag=$1; fps=${2:-60}; crf=${3:-10}; crf916=${4:-8}
step=$((60 / fps))
# the sound that belongs to this version of the picture (the last drop's frame differs between versions)
[[ -f audio/out/loop_$tag.wav ]] && cp -f audio/out/loop_$tag.wav loop.wav
for sh in 16x9 9x16; do
  c=$crf; [[ $sh == 9x16 ]] && c=$crf916
  python3 tools/encode.py --frames renders/${tag}_$sh --fps $fps --step $step --audio loop.wav --crf $c --tune grain --out loop-$sh.tmp.mp4 || exit 1
  mv -f loop-$sh.tmp.mp4 loop-$sh.mp4
  python3 tools/seamcheck.py loop-$sh.mp4
done
python3 audio/tools/check_mp4.py loop-16x9.mp4 loop-9x16.mp4 2>&1 | tail -30
echo "$tag @ ${fps} fps crf $crf  $(date +%H:%M:%S)" >> renders/logs/delivered.log
ls -la loop-16x9.mp4 loop-9x16.mp4 loop.wav
