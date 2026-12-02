"""Low-res motion preview: renders a frame range (step N) to a folder, through tools/q.py.
  blender -b --factory-startup --python tools/preview.py -- --shape 16x9 --start 0 --end 899 --step 2 --scale 50 --quality draft --out renders/prev_a
"""
import bpy, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble, render_settings
def arg(name, default=None):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return argv[argv.index(name) + 1] if name in argv else default
shape = arg("--shape", "16x9"); quality = arg("--quality", "draft")
start, end, step = int(arg("--start", "0")), int(arg("--end", "899")), int(arg("--step", "2"))
out = os.path.abspath(arg("--out", os.path.join(ROOT, "renders", "prev")))
os.makedirs(out, exist_ok=True)
scene, got = assemble.build(shape)
render_settings.apply(scene, shape, quality)
scene.render.resolution_percentage = int(arg("--scale", "50"))
if arg("--samples"):
    scene.eevee.taa_render_samples = int(arg("--samples"))
if "--jpg" in sys.argv:
    scene.render.image_settings.file_format = "JPEG"; scene.render.image_settings.quality = 92
t0 = time.time(); n = 0
for f in range(start, end + 1, step):
    scene.frame_set(f)
    scene.render.filepath = os.path.join(out, f"f_{f:04d}")
    bpy.ops.render.render(write_still=True); n += 1
print(f"PREVIEW {n} frames in {time.time()-t0:.1f}s -> {out}  ({(time.time()-t0)/max(n,1):.2f} s/frame)")
