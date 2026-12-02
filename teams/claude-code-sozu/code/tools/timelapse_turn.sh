#!/bin/zsh
# One queued timelapse turn: plan at the moment the turn starts (so it picks up every step saved by then), then
# render whatever isn't cached yet. Queue it early; it does the right thing whenever it runs.
#   python3 tools/q.py --label "timelapse turn" --bucket timelapse -- tools/timelapse_turn.sh
cd "$(dirname "$0")/.."
echo "[$(date +%H:%M:%S)] timelapse turn: $(grep -c '^[0-9]' timelapse/steps.md) steps saved"
python3 tools/timelapse_compose.py plan || exit 1
/opt/homebrew/bin/blender -b --factory-startup --python tools/timelapse_render.py 2>&1 | grep -E "TL done|TL all|FAIL|Error"
echo "[$(date +%H:%M:%S)] timelapse turn done; stills for steps up to $(ls timelapse/frames/stills | sed -E 's/^([0-9]{4}).*/\1/' | sort -u | tail -1)"
