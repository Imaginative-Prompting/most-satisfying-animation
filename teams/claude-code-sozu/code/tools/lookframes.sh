#!/bin/zsh
# Look frames: the payoff (tok, frame 600) in both shapes, for set A (scene/env.blend) and set B (scene/env_B.blend).
# usage: tools/lookframes.sh <tag>   -> progress/look-<tag>-{A,B}-{16x9,9x16}.png
cd "$(dirname "$0")/.."
tag=${1:-v1}
for v in A B; do
  env=scene/env.blend; [[ $v == B ]] && env=scene/env_B.blend
  [[ -f $env ]] || continue
  for sh in 16x9 9x16; do
    python3 tools/q.py --label "look frame $tag $v $sh" --bucket loop --stills -- blender -b --factory-startup --python tools/still.py -- --shape $sh --frames 600 --scale 100 --quality look --env $env --out "$PWD/progress/look-$tag-$v-${sh}_####.png" 2>&1 | grep -E "STILL|Error|Traceback|REFUSED"
    mv -f "progress/look-$tag-$v-${sh}_0600.png" "progress/look-$tag-$v-$sh.png" 2>/dev/null
  done
done
python3 tools/q.py --status
