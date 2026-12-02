#!/usr/bin/env python3
"""Save one timelapse step: an assembled, self-contained copy of the scene as it is right now.

    python3 tools/step.py <slug> "<what changed>" [--who e|f|g] [--blend path.blend]

- Takes a lock (mkdir timelapse/.lock) so two sessions never grab the same number.
- Picks the next number after everything already in timelapse/steps/ and timelapse/steps.md.
- Default: runs `blender -b --factory-startup --python tools/assemble.py -- --out timelapse/steps/NNNN-slug.blend`
  (assemble.py appends HERO+CAMS from scene/hero.blend and ENV+LIGHTS+world from scene/env.blend).
  With --blend <file>, saves a copy of that .blend instead (opened and re-saved by Blender so paths are remapped).
- Then tools/timelapse_check.py opens the saved step by itself, makes external paths relative, reports
  anything missing, and re-saves.
- Appends "NNNN | HH:MM:SS | who | what" to timelapse/steps.md.

Run it outside the command sandbox (Blender). Exit code != 0 means no step was recorded.
"""
import argparse
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEPS = ROOT / "timelapse" / "steps"
STEPS_MD = ROOT / "timelapse" / "steps.md"
LOCK = ROOT / "timelapse" / ".lock"
ASSEMBLE = ROOT / "tools" / "assemble.py"
CHECK = ROOT / "tools" / "timelapse_check.py"
BLENDER = os.environ.get("BLENDER", "/opt/homebrew/bin/blender")
STALE_S = 240  # a lock older than this is from a dead process


def take_lock(who: str, timeout_s: float = 300) -> None:
    t0 = time.time()
    while True:
        try:
            LOCK.mkdir(parents=False)
            (LOCK / "owner").write_text(f"{who} pid={os.getpid()} at={datetime.now():%H:%M:%S}\n")
            return
        except FileExistsError:
            try:
                age = time.time() - LOCK.stat().st_mtime
            except FileNotFoundError:
                continue
            if age > STALE_S:
                print(f"step.py: breaking stale lock ({age:.0f}s old)", file=sys.stderr)
                release_lock()
                continue
            if time.time() - t0 > timeout_s:
                sys.exit("step.py: timed out waiting for timelapse/.lock")
            time.sleep(0.5)


def release_lock() -> None:
    try:
        for p in LOCK.iterdir():
            p.unlink()
        LOCK.rmdir()
    except FileNotFoundError:
        pass


def next_number() -> int:
    nums = [0]
    for p in STEPS.glob("*.blend"):
        m = re.match(r"(\d{4})-", p.name)
        if m:
            nums.append(int(m.group(1)))
    if STEPS_MD.exists():
        for line in STEPS_MD.read_text().splitlines():
            m = re.match(r"\s*(\d{4})\s*\|", line)
            if m:
                nums.append(int(m.group(1)))
    return max(nums) + 1


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:48] or "step"


def run(cmd: list[str], timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("what")
    ap.add_argument("--who", default=os.environ.get("STEP_WHO", "?"))
    ap.add_argument("--blend", help="save a copy of this .blend instead of assembling hero+env")
    ap.add_argument("--no-check", action="store_true")
    a = ap.parse_args()

    STEPS.mkdir(parents=True, exist_ok=True)
    take_lock(a.who)
    try:
        n = next_number()
        out = STEPS / f"{n:04d}-{slugify(a.slug)}.blend"
        when = datetime.now()
        if a.blend:
            src = Path(a.blend).resolve()
            if not src.exists():
                sys.exit(f"step.py: no such file {src}")
            expr = (
                "import bpy;"
                f"bpy.ops.wm.save_as_mainfile(filepath={str(out)!r}, relative_remap=True, copy=True)"
            )
            cmd = [BLENDER, "-b", str(src), "--factory-startup", "--python-exit-code", "1", "--python-expr", expr]
        else:
            if not ASSEMBLE.exists():
                sys.exit("step.py: tools/assemble.py is missing (lead's file)")
            cmd = [BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(ASSEMBLE), "--", "--out", str(out)]
        r = run(cmd)
        if r.returncode != 0 or not out.exists() or out.stat().st_size == 0:
            sys.stderr.write(r.stdout[-3000:] + "\n" + r.stderr[-3000:] + "\n")
            sys.exit(f"step.py: Blender failed (exit {r.returncode}); no step recorded")
        bak = out.with_name(out.name + "1")  # Blender's .blend1 backup from assemble's second save
        if bak.exists():
            bak.unlink()
        note = ""
        if not a.no_check and CHECK.exists():
            c = run([BLENDER, "-b", str(out), "--factory-startup", "--python-exit-code", "1", "--python", str(CHECK)], timeout=180)
            summary = [l for l in c.stdout.splitlines() if l.startswith("CHECK")]
            for l in summary:
                print(l)
            if c.returncode != 0:
                sys.stderr.write(c.stdout[-2000:] + c.stderr[-2000:])
                note = " [check failed]"
            elif any("MISSING" in l for l in summary):
                note = " [missing files]"
        line = f"{n:04d} | {when:%H:%M:%S} | {a.who} | {a.what}{note}\n"
        if not STEPS_MD.exists():
            STEPS_MD.write_text("# Timelapse steps\n\nNNNN | clock | who | what changed\n\n")
        with STEPS_MD.open("a") as f:
            f.write(line)
        print(f"step {n:04d} saved: {out.relative_to(ROOT)}")
    finally:
        release_lock()


if __name__ == "__main__":
    main()
