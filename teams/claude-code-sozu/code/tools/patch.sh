#!/bin/zsh
# Point a reserved queue slot at a re-render of a frame range (a patch pass over an already rendered version).
#   tools/patch.sh <slot 1-4> <freeze tag> <shape> <start> <end> [step] [outtag]
# The frames are rendered from scene/*_<freeze tag>.* into renders/<outtag>_<shape>/ and overwrite what is there.
cd "$(dirname "$0")/.."
slot=$1; tag=$2; sh=$3; a=$4; b=$5; step=${6:-1}; outtag=${7:-v2}
python3 - <<PY
import json
json.dump({"note": "patch $tag $sh $a-$b/$step -> $outtag", "cmd": ["blender", "-b", "--factory-startup", "--python", "tools/render_final.py", "--",
  "--shape", "$sh", "--start", "$a", "--end", "$b", "--step", "$step", "--quality", "final", "--samples", "32",
  "--freeze", "$tag", "--out", "renders/${outtag}_$sh", "--allow-mix", "--overwrite", "--max-seconds", "540"]},
  open("renders/slots/slot$slot.json", "w"), indent=1)
print(open("renders/slots/slot$slot.json").read())
PY
