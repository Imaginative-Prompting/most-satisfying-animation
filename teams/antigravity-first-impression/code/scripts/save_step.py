"""
Helper module callable inside Blender (`import save_step`) to save standalone
numbered timelapse `.blend` snapshots in `timelapse/steps/` and append to `timelapse/steps.md`.

Usage inside Blender Python:
    import sys; sys.path.append('/path/to/loop-run-4/gemini/scripts')
    import save_step
    save_step.snapshot("ground-blocked", "Blocked in oak workshop table and sunlit window frame.")
"""
import glob
import os
import re
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEPS_DIR = os.path.join(ROOT, "timelapse", "steps")
STEPS_MD = os.path.join(ROOT, "timelapse", "steps.md")


def next_step_number():
    os.makedirs(STEPS_DIR, exist_ok=True)
    existing = glob.glob(os.path.join(STEPS_DIR, "*.blend"))
    max_n = 0
    for path in existing:
        m = re.match(r"^(\d{4})-", os.path.basename(path))
        if m:
            max_n = max(max_n, int(m.group(1)))
    return max_n + 1


def snapshot(slug, description, pack_resources=False):
    import bpy

    slug_clean = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-") or "step"
    num = next_step_number()
    fname = f"{num:04d}-{slug_clean}.blend"
    fpath = os.path.join(STEPS_DIR, fname)

    if pack_resources:
        try:
            bpy.ops.file.pack_all()
        except Exception as e:
            print(f"[save_step] Warning: pack_all failed ({e}), saving with absolute paths")
            try:
                bpy.ops.file.make_paths_absolute()
            except Exception:
                pass
    else:
        # Absolute paths guarantee the saved step opens cleanly from timelapse/steps/
        # without duplicating 50MB of 4K HDRI/texture data 50 times!
        try:
            bpy.ops.file.make_paths_absolute()
        except Exception:
            pass

    bpy.ops.wm.save_as_mainfile(filepath=fpath, copy=True)

    ts = time.strftime("%H:%M", time.localtime())
    desc_clean = description.replace("|", "/").replace("\n", " ").strip()
    if not os.path.exists(STEPS_MD):
        with open(STEPS_MD, "w") as f:
            f.write("# Timelapse Steps Log\n\n| Step | File | Time (EST) | What Changed |\n|---|---|---|---|\n")
    with open(STEPS_MD, "a") as f:
        f.write(f"| {num:04d} | `{fname}` | {ts} | {desc_clean} |\n")

    print(f"[save_step] Saved {fname} ({ts}): {desc_clean}")
    return fpath
