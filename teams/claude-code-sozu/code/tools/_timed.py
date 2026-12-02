#!/usr/bin/env python3
"""Inner half of tools/q.py: runs the command while the GPU lock is held and appends the held seconds to the ledger."""
import datetime, fcntl, os, subprocess, sys, time

ledger, bucket, label = sys.argv[1], sys.argv[2], sys.argv[3]
cmd = sys.argv[5:] if sys.argv[4] == "--" else sys.argv[4:]
t0 = time.time()
rc = subprocess.call(cmd)
dt = time.time() - t0
new = not os.path.exists(ledger)
with open(ledger, "a") as f:
    fcntl.flock(f, fcntl.LOCK_EX)
    if new:
        f.write("# Render budget ledger (seconds the GPU queue was held)\n\n"
                "Limits: loop 80 min (test frames included), timelapse 15 min. `python3 tools/q.py --status` for totals.\n\n"
                "| clock | bucket | seconds | label | exit |\n|---|---|---|---|---|\n")
    f.write(f"| {datetime.datetime.now().strftime('%H:%M:%S')} | {bucket} | {dt:.1f} | {label} | {rc} |\n")
sys.exit(rc)
