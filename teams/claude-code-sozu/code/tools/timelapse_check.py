"""Run inside Blender on a saved step: blender -b <step.blend> --factory-startup --python tools/timelapse_check.py

Makes every external path relative, reports missing images/sounds/caches/libraries, re-saves, and prints
CHECK lines (objects, meshes, materials, lights, cameras, missing files). Exit 1 if the file can't be saved.
"""
import os
import sys

import bpy

missing = []
try:
    bpy.ops.file.make_paths_relative()
except Exception as e:  # noqa: BLE001
    print(f"CHECK make_paths_relative failed: {e}")

for coll, kind in ((bpy.data.images, "image"), (bpy.data.sounds, "sound"), (bpy.data.libraries, "library"),
                   (bpy.data.cache_files, "cache"), (bpy.data.movieclips, "clip"), (bpy.data.fonts, "font")):
    for d in coll:
        fp = getattr(d, "filepath", "")
        if not fp or (kind == "image" and d.packed_file) or getattr(d, "packed_file", None):
            continue
        if kind == "image" and d.source in {"GENERATED", "VIEWER"}:
            continue
        if kind == "font" and fp == "<builtin>":
            continue
        ab = bpy.path.abspath(fp)
        if d.library:  # path inside a linked library
            continue
        if "<UDIM>" in ab or "#" in ab:
            continue
        if not os.path.exists(ab):
            missing.append(f"{kind}:{d.name}:{fp}")

s = bpy.context.scene
print(f"CHECK scene={s.name} engine={s.render.engine} frames={s.frame_start}-{s.frame_end} fps={s.render.fps}"
      f" camera={s.camera.name if s.camera else None}")
print(f"CHECK objects={len(bpy.data.objects)} meshes={len(bpy.data.meshes)} materials={len(bpy.data.materials)}"
      f" lights={len(bpy.data.lights)} cameras={len(bpy.data.cameras)} images={len(bpy.data.images)}"
      f" collections={[c.name for c in s.collection.children]}")
for m in missing:
    print(f"CHECK MISSING {m}")
bpy.context.preferences.filepaths.save_version = 0  # no .blend1 backups in timelapse/steps
try:
    bpy.ops.wm.save_mainfile(compress=True)
except Exception as e:  # noqa: BLE001
    print(f"CHECK save failed: {e}")
    sys.exit(1)
print("CHECK ok")
