#!/bin/zsh
# One queue ticket, both shapes: tools/stills2.sh <tag> <frames16> <frames916> [quality] [scale]
cd "$(dirname "$0")/.."
tag=$1; f16=$2; f916=$3; q=${4:-look}; sc=${5:-100}
python3 tools/q.py --label "stills $tag (both shapes)" --bucket loop --stills -- zsh -c "
blender -b --factory-startup --python tools/still.py -- --shape 16x9 --frames $f16 --scale $sc --quality $q --out '$PWD/scene/work/${tag}_16x9_####.png' 2>&1 | grep -E 'STILL|Error|Traceback';
blender -b --factory-startup --python tools/still.py -- --shape 9x16 --frames $f916 --scale $sc --quality $q --out '$PWD/scene/work/${tag}_9x16_####.png' 2>&1 | grep -E 'STILL|Error|Traceback'" 2>&1 | grep -E "STILL|Error|Traceback|REFUSED|loop  "
