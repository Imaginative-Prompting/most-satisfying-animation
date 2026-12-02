#!/bin/sh
# tools/q.sh "<label>" [stills|render] <shell command...>   -- run a render job through the machine's GPU queue as os2-r5
label="$1"; kind="$2"; shift 2
start=$(date +%s)
python3 gpu.py run --who os2-r5 --label "$label" --kind "$kind" -- sh -c "$*" 2>&1 | grep -v "queued #"
