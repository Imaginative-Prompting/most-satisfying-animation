"""
Thread/process-safe standalone timelapse snapshot helper for Blender 5.2.

Saves compressed, independently-renderable numbered `.blend` files into
`timelapse/steps/` (starting at 0002 since 0001-empty.blend exists) and appends
matching entries to `timelapse/steps.md` using an atomic lockfile (`fcntl.flock`).

Standalone guarantee:
  - Packs any in-memory / GENERATED images so procedural or PIL-created textures
    never disappear when reopening an older step.
  - Converts external immutable `assets/` file paths to absolute paths so steps
    stay small (~1-8 MB with compress=True) instead of duplicating 4K HDRIs 60x,
    while opening cleanly from `timelapse/steps/`.

Usage inside Blender Python:
    import sys; sys.path.append('/path/to/loop-run-4/gemini/scripts')
    from timelapse_capture import save_timelapse_step
    save_timelapse_step("hero-flywheel-blocked", "Added spoked iron flywheel and crank.", stage="modeling")
"""
import fcntl
import glob
import os
import re
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STEPS_DIR = os.path.join(ROOT, "timelapse", "steps")
DEFAULT_STEPS_MD = os.path.join(ROOT, "timelapse", "steps.md")
DEFAULT_LOCK_FILE = os.path.join(ROOT, "timelapse", ".step.lock")


def _next_step_number(steps_dir):
    os.makedirs(steps_dir, exist_ok=True)
    max_n = 0
    for path in glob.glob(os.path.join(steps_dir, "*.blend")):
        m = re.match(r"^(\d{4})-", os.path.basename(path))
        if m:
            max_n = max(max_n, int(m.group(1)))
    return max_n + 1


def save_timelapse_step(
    slug,
    note,
    stage="",
    pack_all=False,
    steps_dir=DEFAULT_STEPS_DIR,
    steps_md=DEFAULT_STEPS_MD,
    lock_file=DEFAULT_LOCK_FILE,
):
    """Save a standalone compressed `.blend` snapshot and log it to `timelapse/steps.md`."""
    import bpy

    os.makedirs(os.path.dirname(os.path.abspath(lock_file)), exist_ok=True)
    os.makedirs(steps_dir, exist_ok=True)

    slug_clean = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-") or "step"
    stage_clean = re.sub(r"[^a-z0-9_-]+", "", stage.lower()) if stage else ""

    with open(lock_file, "w") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            num = _next_step_number(steps_dir)
            fname = f"{num:04d}-{slug_clean}.blend"
            fpath = os.path.join(steps_dir, fname)

            # 1. Always pack any in-memory / GENERATED images so they survive standalone reload
            for img in bpy.data.images:
                if img.name in ("Render Result", "Viewer Node"):
                    continue
                if img.packed_file is None and img.source == "GENERATED":
                    try:
                        img.pack()
                    except Exception as e:
                        print(f"[timelapse_capture] Warning: could not pack generated image {img.name}: {e}")

            # 2. External assets: pack all if explicitly requested, else keep clean absolute paths
            if pack_all:
                try:
                    bpy.ops.file.pack_all()
                except Exception as e:
                    print(f"[timelapse_capture] Warning: pack_all failed ({e}), falling back to absolute paths")
                    if bpy.data.filepath:
                        try:
                            bpy.ops.file.make_paths_absolute()
                        except Exception:
                            pass
            else:
                if bpy.data.filepath:
                    try:
                        bpy.ops.file.make_paths_absolute()
                    except Exception:
                        pass
                # Also resolve any relative external image/cache paths even when current scene is unsaved
                for img in bpy.data.images:
                    if img.packed_file is None and img.source in ("FILE", "SEQUENCE", "MOVIE") and img.filepath:
                        abs_p = os.path.abspath(bpy.path.abspath(img.filepath))
                        if os.path.exists(abs_p):
                            img.filepath = abs_p

            # 3. Save compressed standalone copy without mutating current file path
            bpy.ops.wm.save_as_mainfile(
                filepath=fpath,
                copy=True,
                compress=True,
                relative_remap=False,
            )

            # 4. Append clean row to timelapse/steps.md
            ts = time.strftime("%H:%M", time.localtime())
            desc_clean = note.replace("|", "/").replace("\n", " ").strip()
            if stage_clean:
                desc_clean = f"[{stage_clean}] {desc_clean}"

            if not os.path.exists(steps_md):
                with open(steps_md, "w") as f:
                    f.write(
                        "# Timelapse Steps Log\n\n"
                        "Every meaningful milestone in Blender is saved as a standalone `.blend` snapshot in `timelapse/steps/`.\n\n"
                        "| Step | File | Time (EST) | What Changed |\n"
                        "|---|---|---|---|\n"
                    )
            with open(steps_md, "a") as f:
                f.write(f"| {num:04d} | `{fname}` | {ts} | {desc_clean} |\n")

            print(f"[timelapse_capture] Saved {fname} ({ts}): {desc_clean}")
            return fpath
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


# Drop-in alias matching save_step.snapshot()
def snapshot(slug, description, stage="", pack_resources=False):
    return save_timelapse_step(slug=slug, note=description, stage=stage, pack_all=pack_resources)
