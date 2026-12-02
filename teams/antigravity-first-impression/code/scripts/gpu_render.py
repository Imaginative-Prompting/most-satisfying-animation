#!/usr/bin/env python3
"""
Wrapper around the shared Mac Studio GPU queue (`gpu.py`) for team `os2-r4-agy`.
Tracks exact queued render time against the brief's strict budget:
  - loop budget:      80 minutes (4800 s) total, including test frames
  - timelapse budget: 15 minutes (900 s) total

Usage:
  python3 scripts/gpu_render.py --bucket loop --kind stills --label "look-v1-16x9" -- blender -b ...
  python3 scripts/gpu_render.py --bucket timelapse --label "tl-test-10s" -- blender -b ...
  python3 scripts/gpu_render.py --summary
"""
import argparse
import json
import os
import subprocess
import sys
import time

GPU_PY = "gpu.py"
WHO = "os2-r4-agy"
BUDGET_LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "renders", "gpu_budget.jsonl")
LIMITS = {"loop": 80 * 60.0, "timelapse": 15 * 60.0}


def read_totals():
    totals = {"loop": 0.0, "timelapse": 0.0}
    jobs = []
    if os.path.exists(BUDGET_LOG):
        with open(BUDGET_LOG) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                b = rec.get("bucket", "loop")
                totals[b] = totals.get(b, 0.0) + float(rec.get("duration_s", 0.0))
                jobs.append(rec)
    return totals, jobs


def print_summary():
    totals, jobs = read_totals()
    print(f"=== GPU Render Budget Summary ({WHO}) ===")
    for b, lim in LIMITS.items():
        used = totals.get(b, 0.0)
        rem = max(0.0, lim - used)
        print(f"  {b:10s}: {used/60:5.2f} / {lim/60:4.0f} min used  ({rem/60:5.2f} min remaining)")
    print(f"  Total logged jobs: {len(jobs)}")
    for j in jobs[-10:]:
        print(f"    [{j['ts']}] {j['bucket']:9s} {j['kind']:6s} {j['duration_s']:6.1f}s rc={j['rc']}  {j['label']}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bucket", choices=["loop", "timelapse"], default="loop")
    p.add_argument("--kind", choices=["render", "stills"], default="render")
    p.add_argument("--label", default="job")
    p.add_argument("--summary", action="store_true")
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    args = p.parse_args()

    if args.summary:
        print_summary()
        return 0

    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        print("Error: no command provided after --", file=sys.stderr)
        return 2

    totals, _ = read_totals()
    used = totals.get(args.bucket, 0.0)
    lim = LIMITS[args.bucket]
    if used >= lim:
        print(f"BLOCKED: {args.bucket} budget exhausted ({used/60:.2f}/{lim/60:.0f} min)!", file=sys.stderr)
        return 3

    os.makedirs(os.path.dirname(BUDGET_LOG), exist_ok=True)
    # Time only actual active GPU execution (excluding queue wait) via a tiny python -c wrapper
    time_file = os.path.join(os.path.dirname(BUDGET_LOG), f".last_exec_{os.getpid()}.txt")
    inner_py = (
        "import subprocess, sys, time; t0=time.time(); "
        "rc=subprocess.run(sys.argv[2:]).returncode; "
        "open(sys.argv[1],'w').write(f'{time.time()-t0:.3f}'); sys.exit(rc)"
    )
    gpu_cmd = ["python3", GPU_PY, "run", "--who", WHO, "--label", f"{args.bucket}:{args.label}"]
    if args.kind == "stills":
        gpu_cmd += ["--kind", "stills"]
    gpu_cmd += ["--", "python3", "-c", inner_py, time_file] + cmd

    print(f"[gpu_render] Bucket={args.bucket} ({used/60:.1f}/{lim/60:.0f} min used) Label={args.label}", flush=True)
    t0 = time.time()
    proc = subprocess.run(gpu_cmd)
    wall_dt = time.time() - t0
    exec_dt = wall_dt
    if os.path.exists(time_file):
        try:
            exec_dt = float(open(time_file).read().strip())
        except Exception:
            pass
        os.unlink(time_file)

    rec = {
        "ts": time.strftime("%H:%M:%S", time.localtime()),
        "bucket": args.bucket,
        "kind": args.kind,
        "label": args.label,
        "duration_s": round(exec_dt, 2),
        "wall_s": round(wall_dt, 2),
        "rc": proc.returncode,
        "cmd": " ".join(cmd[:8]),
    }
    with open(BUDGET_LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")

    new_used = used + exec_dt
    print(f"[gpu_render] Finished GPU={exec_dt:.1f}s wall={wall_dt:.1f}s (rc={proc.returncode}). {args.bucket}: {new_used/60:.2f}/{lim/60:.0f} min used.", flush=True)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
