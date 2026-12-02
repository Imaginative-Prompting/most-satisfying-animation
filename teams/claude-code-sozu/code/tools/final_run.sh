#!/bin/zsh
# Final frames through the queue in jobs of < 10 min, resumable.
#   tools/final_run.sh <tag> <samples> [passes: "even odd"] [shapes: "16x9 9x16"]
# <tag> names a frozen version: scene/hero_<tag>.blend + scene/env_<tag>.blend + scene/look_<tag>.json -> renders/<tag>_<shape>/
# Even frames of both shapes first (a complete 30 fps loop), then the odd frames (60 fps).
cd "$(dirname "$0")/.."
tag=${1:-final}; samples=${2:-32}; passes=${3:-"even odd"}; shapes=${4:-"16x9 9x16"}
for pass in ${=passes}; do
  start=0; [[ $pass == odd ]] && start=1
  for sh in ${=shapes}; do
    out=renders/${tag}_$sh
    while true; do
      have=$(python3 -c "import os,sys; print(sum(os.path.exists('$out/f_%04d.png'%f) for f in range($start,900,2)))")
      [[ $have -ge 450 ]] && break
      echo "[$(date +%H:%M:%S)] $sh $pass: $have/450 done, queueing a job"
      python3 tools/q.py --label "FINAL $tag $sh $pass ($have/450)" --bucket loop --est 8 -- blender -b --factory-startup --python tools/render_final.py -- --shape $sh --start $start --end 899 --step 2 --quality final --samples $samples --freeze $tag --out $out --max-seconds 520 2>&1 | grep -E "FINAL|Error|Traceback|REFUSED|loop  "
      rc=${pipestatus[1]}
      [[ $rc -eq 3 ]] && { echo "budget refused"; exit 3; }
      [[ $rc -eq 4 || $rc -eq 5 ]] && { echo "[$(date +%H:%M:%S)] frozen files missing or changed (rc $rc): stopping this pass"; exit $rc; }
      have2=$(python3 -c "import os,sys; print(sum(os.path.exists('$out/f_%04d.png'%f) for f in range($start,900,2)))")
      [[ $have2 -eq $have ]] && { echo "no progress, waiting 60 s"; sleep 60; }
    done
    echo "[$(date +%H:%M:%S)] $sh $pass complete"
  done
done
python3 tools/q.py --status
