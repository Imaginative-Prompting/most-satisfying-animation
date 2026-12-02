#!/usr/bin/env python3
"""Run a render through the machine's shared GPU queue and log the time it held the GPU.

  python3 tools/q.py --label "look frame 16x9" --bucket loop --stills -- blender -b ...

--bucket loop      counts against the 80-minute loop allowance (test frames included)
--bucket timelapse counts against the 15-minute timelapse allowance
Run with the command sandbox OFF (the queue needs ps, Blender needs the GPU).
`python3 tools/q.py --status` prints the totals so far.
"""
import argparse, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GPU = "gpu.py"
WHO = "os2-r4-claude"
LEDGER = os.path.join(ROOT, "RENDER_BUDGET.md")
LIMITS = {"loop": 80 * 60, "timelapse": 15 * 60}


def totals():
    t = {"loop": 0.0, "timelapse": 0.0}
    if os.path.exists(LEDGER):
        for line in open(LEDGER):
            p = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(p) >= 4 and p[1] in t:
                try:
                    t[p[1]] += float(p[2])
                except ValueError:
                    pass
    return t


def status():
    t = totals()
    for k, v in t.items():
        print(f"{k:9s} used {v/60:6.2f} min of {LIMITS[k]/60:.0f}  (left {(LIMITS[k]-v)/60:6.2f} min)")


def main():
    if "--status" in sys.argv:
        status()
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--bucket", required=True, choices=list(LIMITS))
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--est", type=int, default=None, help="estimated minutes")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    if not cmd:
        ap.error("no command")
    t = totals()
    left = LIMITS[a.bucket] - t[a.bucket]
    if left <= 0:
        print(f"REFUSED: bucket {a.bucket} is spent ({t[a.bucket]/60:.1f} min).", file=sys.stderr)
        return 3
    q = ["python3", GPU, "run", "--who", WHO, "--label", a.label]
    if a.stills:
        q += ["--kind", "stills"]
    if a.est:
        q += ["--est", str(a.est)]
    q += ["--", "python3", os.path.join(ROOT, "tools", "_timed.py"), LEDGER, a.bucket, a.label, "--"] + cmd
    rc = subprocess.call(q, cwd=ROOT)
    status()
    return rc


if __name__ == "__main__":
    sys.exit(main())
