"""Render test stills of the assembled scene (set + hero) through the hero cameras. Queue it, never run it bare:

    blender -b --factory-startup --python tools/assemble.py -- --out scene/preview_f.blend        # not a render
    python3 tools/q.py --label "f still <tag>" --bucket loop --stills -- \
        blender -b scene/preview_f.blend --python scene/env_still.py -- --tag <tag> [--shapes 16x9,9x16] \
        [--frame 600] [--pct 50] [--taa 16] [--outdir progress]

Writes <outdir>/f-<tag>-<shape>.png and prints the seconds each frame took.
"""
import bpy
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = {"tag": "test", "shapes": "16x9,9x16", "frame": "600", "pct": "50", "taa": "16", "outdir": "progress",
         "range": "", "overblur": ""}   # --range 200-215 renders consecutive frames to <outdir>/f-<tag>-<shape>/NNNN.png (flicker runs)
    for i, x in enumerate(argv):
        if x.startswith("--") and x[2:] in o:
            o[x[2:]] = argv[i + 1]
    cfg = json.load(open(os.path.join(ROOT, "scene", "config.json")))
    scene = bpy.context.scene
    scene.eevee.taa_render_samples = int(o["taa"])
    scene.render.resolution_percentage = int(o["pct"])
    if o["overblur"]:
        scene.eevee.bokeh_overblur = float(o["overblur"])   # test only: the render settings are the lead's
    frames = [int(x) for x in o["frame"].split(",")]
    for shape in o["shapes"].split(","):
        s = cfg["shapes"][shape]
        scene.render.resolution_x, scene.render.resolution_y = s["res"]
        cam = bpy.data.objects.get(s["camera"])
        if cam is None:
            print("STILL: no camera", s["camera"])
            continue
        scene.camera = cam
        if o["range"]:
            a, b = (int(x) for x in o["range"].split("-"))
            t0 = time.time()
            for fr in range(a, b + 1):
                scene.frame_set(fr)
                scene.render.filepath = os.path.join(ROOT, "renders", "f-stab", f"f-{o['tag']}-{shape}", f"{fr:04d}.png")
                bpy.ops.render.render(write_still=True)
            print(f"RANGE {shape} {a}-{b} {o['pct']}% taa {o['taa']}: {(time.time() - t0) / (b - a + 1):.2f}s/frame")
            continue
        for fr in frames:      # --frame 0,300,600 writes f-<tag>-<shape>-<frame>.png for each
            scene.frame_set(fr)
            suffix = f"-{fr:04d}" if len(frames) > 1 else ""
            out = os.path.join(ROOT, o["outdir"], f"f-{o['tag']}-{shape}{suffix}.png")
            scene.render.filepath = out
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"STILL {shape} frame {fr} {o['pct']}% taa {o['taa']}: {time.time() - t0:.2f}s -> {out}")


if __name__ == "__main__":
    main()
