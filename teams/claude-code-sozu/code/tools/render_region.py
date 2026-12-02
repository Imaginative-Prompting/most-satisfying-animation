"""Render one rectangle of the frame from a frozen version (a patch for part of the picture).

  blender -b --factory-startup --python tools/render_region.py -- --shape 9x16 --freeze v2d --start 0 --end 899 --step 2 \
        --region 0.0,0.66,0.0,0.34 --out renders/v2d_region_9x16 [--max-seconds 300]

--region is x0,x1,y0,y1 as fractions of the frame, measured from the top-left. Output frames are cropped to it.
"""
import bpy, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble, render_settings


def arg(name, default=None):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return argv[argv.index(name) + 1] if name in argv else default


shape = arg("--shape", "9x16"); freeze = arg("--freeze")
start, end, step = int(arg("--start", "0")), int(arg("--end", "899")), int(arg("--step", "2"))
x0, x1, y0, y1 = [float(v) for v in arg("--region").split(",")]
out = os.path.abspath(arg("--out")); max_s = float(arg("--max-seconds", "300"))
os.makedirs(out, exist_ok=True)
hp = os.path.join(ROOT, "scene", f"hero_{freeze}.blend"); ep = os.path.join(ROOT, "scene", f"env_{freeze}.blend")
lp = os.path.join(ROOT, "scene", f"look_{freeze}.json")
if not (os.path.exists(hp) and os.path.exists(ep)):
    print("REGION refused: frozen files missing"); sys.exit(4)
assemble.PARTS = [(hp, assemble.PARTS[0][1]), (ep, assemble.PARTS[1][1])]
if os.path.exists(lp):
    os.environ["LOOK_JSON"] = lp
t_all = time.time()
scene, got = assemble.build(shape)
render_settings.apply(scene, shape, "final")
r = scene.render
r.use_border = True; r.use_crop_to_border = True
r.border_min_x, r.border_max_x = x0, x1
r.border_min_y, r.border_max_y = 1.0 - y1, 1.0 - y0
n = 0; times = []
for f in range(start, end + 1, step):
    path = os.path.join(out, f"f_{f:04d}.png")
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        continue
    if times and (time.time() - t_all) + 2.5 * max(times[-5:]) > max_s:
        print(f"REGION stopping at frame {f}: time budget for this job reached"); break
    t0 = time.time(); scene.frame_set(f); r.filepath = path[:-4]
    bpy.ops.render.render(write_still=True); times.append(time.time() - t0); n += 1
print(f"REGION {shape} {freeze}: {n} frames in {time.time()-t_all:.1f}s ({sum(times)/max(len(times),1):.2f} s/frame)")
