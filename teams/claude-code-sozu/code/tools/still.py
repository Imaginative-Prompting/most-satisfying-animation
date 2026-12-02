"""Render stills of the assembled shot.

  blender -b --factory-startup --python tools/still.py -- --shape 16x9 --frames 600,0 --scale 50 --quality draft \
        --out progress/name_####.png [--cam "x,y,z;tx,ty,tz;lens"] [--no-env] [--env scene/env_B.blend] [--no-dof] [--samples N]

Always run through tools/q.py (the shared GPU queue).
"""
import bpy, os, sys, time
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble, render_settings  # noqa: E402


def arg(name, default=None):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return argv[argv.index(name) + 1] if name in argv else default


def flag(name):
    return name in sys.argv


shape = arg("--shape", "16x9")
frames = [int(x) for x in arg("--frames", "600").split(",")]
scale = int(arg("--scale", "50"))
quality = arg("--quality", "draft")
out = arg("--out", os.path.join(ROOT, "progress", "still_####.png"))

if flag("--no-env"):
    assemble.PARTS = assemble.PARTS[:1]
if arg("--env"):   # another version of the set, e.g. scene/env_B.blend
    assemble.PARTS[1] = (os.path.abspath(arg("--env")), assemble.PARTS[1][1])
scene, got = assemble.build(shape)
render_settings.apply(scene, shape, quality)
scene.render.resolution_percentage = scale
if arg("--samples"):
    scene.eevee.taa_render_samples = int(arg("--samples"))
cam = scene.camera
if arg("--cam"):
    loc, tgt, lens = arg("--cam").split(";")
    loc = Vector([float(v) for v in loc.split(",")])
    tgt = Vector([float(v) for v in tgt.split(",")])
    cam.animation_data_clear()
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = float(lens)
    cam.data.dof.focus_distance = (tgt - loc).length
if flag("--no-dof") and cam:
    cam.data.dof.use_dof = False
if flag("--no-env") and scene.world is None:
    w = bpy.data.worlds.new("TMP")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.25, 0.3, 0.35, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    scene.world = w
    sun = bpy.data.lights.new("TMPSUN", "SUN")
    sun.energy = 4.0
    so = bpy.data.objects.new("TMPSUN", sun)
    scene.collection.objects.link(so)
    so.rotation_euler = (1.1, 0.0, 2.4)
for f in frames:
    scene.frame_set(f)
    path = os.path.abspath(out.replace("####", f"{f:04d}"))
    scene.render.filepath = path
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"STILL {path} frame {f} {time.time()-t0:.2f}s")
