#!/usr/bin/env python3
"""A reserved turn in the render queue. Queue waits reached an hour late in the run, so a few turns were queued ahead
for a possible patch pass. When its turn comes, slot N runs the command in renders/slots/slotN.json ({"cmd": [...]})
if that file exists, and exits at once (using no GPU time) if it does not."""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(ROOT, "renders", "slots", f"slot{sys.argv[1]}.json")
if not os.path.exists(p):
    print("SLOT", sys.argv[1], "unused")
    sys.exit(0)
job = json.load(open(p))
print("SLOT", sys.argv[1], "running", job.get("note", ""), job["cmd"])
os.rename(p, p + ".taken")
sys.exit(subprocess.call(job["cmd"], cwd=ROOT))
