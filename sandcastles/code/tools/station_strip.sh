#!/bin/sh
# tools/station_strip.sh <tag> <seg> : the same frame-by-frame strip as the proof, for any station, from the
# full-size even frames of a pass (renders/<tag>/16x9/seg<k>_*.png) -> scratch/<tag>/strip_<k>.png + 960-px sheets
cd "$(dirname "$0")/.."
tag="$1"; k="$2"
python3 tools/strip.py renders/$tag/16x9 $k scratch/r2/centres.json 16x9 24 206 2 scratch/$tag/strip_$k.png 960 540 7 || exit 1
python3 - "$tag" "$k" <<'PY'
import sys
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
tag, k = sys.argv[1], sys.argv[2]
d = f"renders/{tag}/16x9/"
def sheet(frames, cols, out):
    rows = (len(frames) + cols - 1) // cols
    s = Image.new("RGB", (cols * 960, rows * 540))
    for i, f in enumerate(frames):
        s.paste(Image.open(d + f"seg{k}_{f:04d}.png").resize((960, 540), Image.LANCZOS), ((i % cols) * 960, (i // cols) * 540))
    s.save(out)
sheet((44, 48, 52, 54, 58, 64), 3, f"scratch/{tag}/lift_{k}_960.png")
sheet((148, 154, 158, 162, 166, 172, 178, 184, 190, 194, 200, 204), 4, f"scratch/{tag}/pushfill_{k}_960.png")
PY
echo "scratch/$tag/strip_$k.png lift_${k}_960.png pushfill_${k}_960.png"
