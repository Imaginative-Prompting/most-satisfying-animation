#!/usr/bin/env python3
"""
Audit standalone timelapse `.blend` snapshots in `timelapse/steps/`.
Runs purely headless in Blender (NO GPU rendering!) to confirm every saved step:
  1. Opens cleanly in Blender 5.2.
  2. Has zero missing external image/asset files and zero unpacked GENERATED images.
  3. Matches entries in `timelapse/steps.md`.

Usage:
  python3 scripts/timelapse_verify.py              # verify all steps
  python3 scripts/timelapse_verify.py --latest 5   # verify last 5 steps
  python3 scripts/timelapse_verify.py --step 0004  # verify step 0004
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEPS_DIR = os.path.join(ROOT, "timelapse", "steps")
STEPS_MD = os.path.join(ROOT, "timelapse", "steps.md")

BLENDER_INSPECT_SCRIPT = r"""
import bpy, json, os, sys

argv = sys.argv[sys.argv.index("--") + 1:]
blend_files = argv
results = []

for path in blend_files:
    rec = {"file": os.path.basename(path), "ok": True, "errors": []}
    try:
        bpy.ops.wm.open_mainfile(filepath=path)
        objs = list(bpy.data.objects)
        meshes = [o for o in objs if o.type == 'MESH']
        verts = sum(len(o.data.vertices) for o in meshes if o.data)
        cams = [o.name for o in objs if o.type == 'CAMERA']
        lights = [o.name for o in objs if o.type == 'LIGHT']
        mats = len(bpy.data.materials)

        missing = []
        unpacked_gen = []
        for img in bpy.data.images:
            if img.name in ("Render Result", "Viewer Node"):
                continue
            if img.packed_file is not None:
                continue
            if img.source == 'GENERATED':
                unpacked_gen.append(img.name)
            elif img.filepath:
                abs_p = bpy.path.abspath(img.filepath)
                if not os.path.exists(abs_p):
                    missing.append(f"{img.name} -> {abs_p}")

        if missing:
            rec["ok"] = False
            rec["errors"].append(f"missing images: {missing}")
        if unpacked_gen:
            rec["ok"] = False
            rec["errors"].append(f"unpacked generated images: {unpacked_gen}")

        rec.update({
            "objects": len(objs),
            "meshes": len(meshes),
            "verts": verts,
            "cameras": cams,
            "lights": len(lights),
            "materials": mats,
            "frame_range": [bpy.context.scene.frame_start, bpy.context.scene.frame_end],
            "engine": bpy.context.scene.render.engine,
        })
    except Exception as e:
        rec["ok"] = False
        rec["errors"].append(str(e))
    results.append(rec)

print("VERIFY_JSON_START")
print(json.dumps(results))
print("VERIFY_JSON_END")
"""


def parse_steps_md():
    logged = set()
    if os.path.exists(STEPS_MD):
        with open(STEPS_MD) as f:
            for line in f:
                m = re.search(r"`(\d{4}-[^`]+\.blend)`", line)
                if m:
                    logged.add(m.group(1))
    return logged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--latest", type=int, default=0, help="Verify only the latest N steps")
    ap.add_argument("--step", type=str, default="", help="Verify steps matching prefix (e.g. 0004)")
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(STEPS_DIR, "*.blend")))
    if args.step:
        files = [f for f in files if os.path.basename(f).startswith(args.step)]
    elif args.latest > 0:
        files = files[-args.latest:]

    if not files:
        print("No matching .blend steps found in", STEPS_DIR)
        return 1

    cmd = ["blender", "-b", "--python-expr", BLENDER_INSPECT_SCRIPT, "--"] + files
    proc = subprocess.run(cmd, capture_output=True, text=True)
    out = proc.stdout
    m = re.search(r"VERIFY_JSON_START\s*(.*?)\s*VERIFY_JSON_END", out, re.S)
    if not m:
        print("Blender inspect failed:\n", proc.stdout[-1000:], proc.stderr[-1000:], file=sys.stderr)
        return 2

    results = json.loads(m.group(1))
    logged = parse_steps_md()

    all_ok = True
    print(f"{'File':<36} {'Objs':>5} {'Verts':>8} {'Mats':>5} {'Lts':>4} {'Cams':>4} {'MD':>3}  Status")
    print("-" * 86)
    for r in results:
        in_md = "Y" if r["file"] in logged else "N"
        status = "OK" if r["ok"] else "FAIL: " + "; ".join(r["errors"])
        if not r["ok"]:
            all_ok = False
        print(
            f"{r['file']:<36} {r.get('objects',0):>5} {r.get('verts',0):>8} "
            f"{r.get('materials',0):>5} {r.get('lights',0):>4} {len(r.get('cameras',[])):>4} "
            f"{in_md:>3}  {status}"
        )

    print(f"\nVerified {len(results)} step(s). Total in steps/: {len(glob.glob(os.path.join(STEPS_DIR, '*.blend')))}.")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
