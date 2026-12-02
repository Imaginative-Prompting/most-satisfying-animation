#!/bin/sh
# tools/proof.sh <label>   : build station 0 on the current sim tag, render the proof frames (every 2nd, f24-206,
# 16:9 full size) and the dressed-court stills in both shapes through the queue, assemble the strip and its parts.
cd "$(dirname "$0")/.."
lab="${1:-proof}"
blender -b -P build.py -- --seg 0 --save scratch/r2/s0.blend --centres scratch/r2/centres.json 2>&1 | grep -E "\[sand\]|\[build\] grains|Error|Traceback|rror:|line [0-9]+"
rm -rf renders/proof
tools/q.sh "rev: PROOF strip frames seg0 16x9 f24-206 step 2 + court stills ($lab)" render '
blender -b -P build.py -- --load scratch/r2/s0.blend --seg 0 --frames 24 206 2 --tag proof 2>&1 | grep -E "\[build\] frames|Error|Traceback"
blender -b -P build.py -- --load scratch/r2/s0.blend --seg 0 --frames 0 0 --tag proof 2>&1 | grep -E "Error|Traceback"
blender -b -P build.py -- --load scratch/r2/s0.blend --seg 0 --shape 9x16 --frames 0 60 60 --tag proof 2>&1 | grep -E "\[build\] frames|Error|Traceback"
true' | tail -3
python3 tools/strip.py renders/proof/16x9 0 scratch/r2/centres.json 16x9 24 206 2 scratch/r2/strip_$lab.png 960 540 7 && python3 - "$lab" <<'PY'
import sys
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
im = Image.open(f"scratch/r2/strip_{sys.argv[1]}.png")
W, H = im.size; th = 544
for i, (r0, r1) in enumerate(((0, 4), (4, 8), (8, 11), (11, 14))):
    c = im.crop((0, r0 * th, W, min(H, r1 * th))); c = c.resize((c.size[0] // 2, c.size[1] // 2)); c.save(f"scratch/r2/strip_part{i}.png")
PY
date
