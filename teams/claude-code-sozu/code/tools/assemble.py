"""Assemble the shot into one self-contained .blend.

  blender -b --factory-startup --python tools/assemble.py -- --out scene/master.blend [--shape 16x9|9x16] [--no-save]

Appends collections HERO + CAMS from scene/hero.blend and ENV + LIGHTS + world WORLD from scene/env.blend into an
empty file, applies scene/config.json and tools/render_settings.py. Missing files/collections are skipped, so it works
from the first minute. Textures stay external (paths made relative to the saved file).
Can also be imported: `import assemble; assemble.build(shape="16x9")`.
"""
import bpy, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENE = os.path.join(ROOT, "scene")
PARTS = [
    (os.path.join(SCENE, "hero.blend"), ["HERO", "CAMS"]),
    (os.path.join(SCENE, "env.blend"), ["ENV", "LIGHTS"]),
]


def cfg():
    return json.load(open(os.path.join(SCENE, "config.json")))


def empty():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if not bpy.data.scenes:
        bpy.data.scenes.new("Scene")
    return bpy.data.scenes[0]


def append_parts(scene):
    got = []
    for path, names in PARTS:
        if not os.path.exists(path):
            continue
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            want = [n for n in names if n in src.collections]
            dst.collections = want
            if "WORLD" in src.worlds:
                dst.worlds = ["WORLD"]
        for c in dst.collections:
            if c is not None and c.name not in scene.collection.children:
                scene.collection.children.link(c)
                got.append(c.name)
        for w in getattr(dst, "worlds", []) or []:
            if w is not None:
                scene.world = w
    return got


def apply_config(scene, shape="16x9"):
    c = cfg()
    scene.render.fps = c["fps"]
    scene.frame_start = c["frame_start"]
    scene.frame_end = c["frame_end"]
    s = c["shapes"][shape]
    scene.render.resolution_x, scene.render.resolution_y = s["res"]
    scene.render.resolution_percentage = 100
    cam = bpy.data.objects.get(s["camera"])
    if cam:
        scene.camera = cam
    try:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import render_settings
        render_settings.apply(scene, shape)
    except ModuleNotFoundError:
        pass


def build(shape="16x9"):
    scene = empty()
    scene.name = "Scene"
    got = append_parts(scene)
    apply_config(scene, shape)
    return scene, got


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out, shape = None, "16x9"
    for i, a in enumerate(argv):
        if a == "--out":
            out = argv[i + 1]
        if a == "--shape":
            shape = argv[i + 1]
    scene, got = build(shape)
    print("ASSEMBLED:", got, "camera:", scene.camera.name if scene.camera else None)
    if out:
        out = os.path.abspath(out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
        try:
            bpy.ops.file.make_paths_relative()
            bpy.ops.wm.save_mainfile()
        except Exception as e:  # no external files yet
            print("paths:", e)
        print("SAVED:", out)


if __name__ == "__main__":
    main()
