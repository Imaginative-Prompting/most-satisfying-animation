"""Where does the frame time go? Renders one full-size frame several times with parts of the set hidden.

    python3 tools/q.py --label "f probe" --bucket loop --stills -- \
        blender -b scene/preview_f.blend --python scene/env_probe.py -- [--shape 16x9] [--frame 600]

Prints seconds per frame for each case (the first render is a warm-up: it pays for shader compilation).
"""
import bpy
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = {"shape": "16x9", "frame": "600", "cases": "all,nohaze,nomaple,nofar,noplants,norocks,bare"}
    for i, x in enumerate(argv):
        if x.startswith("--") and x[2:] in o:
            o[x[2:]] = argv[i + 1]
    cfg = json.load(open(os.path.join(ROOT, "scene", "config.json")))
    scene = bpy.context.scene
    s = cfg["shapes"][o["shape"]]
    scene.render.resolution_x, scene.render.resolution_y = s["res"]
    scene.render.resolution_percentage = 100
    scene.camera = bpy.data.objects[s["camera"]]
    scene.frame_set(int(o["frame"]))
    out = os.path.join(bpy.app.tempdir, "probe.png")
    scene.render.filepath = out

    def hide(names, objs=()):
        for c in bpy.data.collections:
            if c.name.startswith("ENV_"):
                c.hide_render = c.name in names
        for ob in bpy.data.objects:
            if ob.name == "HAZE":
                ob.hide_render = "HAZE" in objs

    cases = {
        "all": ((), ()),
        "nohaze": ((), ("HAZE",)),
        "nomaple": (("ENV_maple",), ()),
        "nofar": (("ENV_far",), ("HAZE",)),
        "noplants": (("ENV_plants",), ()),
        "norocks": (("ENV_rocks",), ()),
        "bare": (("ENV_maple", "ENV_far", "ENV_plants", "ENV_rocks", "ENV_fence"), ("HAZE",)),
    }
    hide((), ())
    t0 = time.time()
    bpy.ops.render.render(write_still=False)
    print(f"PROBE warmup: {time.time() - t0:.2f}s (taa {scene.eevee.taa_render_samples})")
    for name in o["cases"].split(","):
        hide(*cases[name])
        t0 = time.time()
        bpy.ops.render.render(write_still=False)
        print(f"PROBE {o['shape']} {name:9s}: {time.time() - t0:.2f}s")


if __name__ == "__main__":
    main()
