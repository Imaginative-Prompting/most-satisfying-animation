# blender -b <segment.blend> -P tools/framing.py -- <shape 16x9|9x16> [k]
# No render.  Where the things that matter sit in the frame of station k's built scene, by projection: the
# sculpture's height (foot to top on its axis) in % of the frame's height, and the positions (x from the left, y from
# the TOP, both 0..1) of the feature that is lost, of the pile and of the next mold's mouth, on nine frames; and the
# flipping mold's bounding box against the frame's edges (negative = its box crosses an edge; the box is loose).
# The feature, the pile and the times come from cache/crumble_<k>.json; on a turned nesting set LOOP_THETA_DEG as
# the scene was built.
import bpy, math, sys, os, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import common as C
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view as w2c
args = sys.argv[sys.argv.index("--") + 1:]
shape = args[0]
k = int(args[1]) if len(args) > 1 else 0
spec = json.load(open(os.path.join(ROOT, "cache", f"crumble_{k}.json")))
sc = bpy.context.scene
sc.camera = bpy.data.objects["CAM" + shape]
w, h = (1920, 1080) if shape == "16x9" else (1080, 1920)
sc.render.resolution_x, sc.render.resolution_y = w, h
L0 = next(o for o in bpy.data.objects if o.name.startswith("L0_"))
mo = bpy.data.objects["mold_L1"]
ft = spec["tooth"]
a = math.radians(0.5 * (ft["az_deg"][0] + ft["az_deg"][1]))
rm = 0.5 * (ft["r"][0] + ft["r"][1])
ztop = float(ft["z_top"])
feat = Vector((C.SCULPT_POS[0] + rm * math.cos(a), C.SCULPT_POS[1] + rm * math.sin(a), C.Z_FLOOR + ztop))
top = Vector((C.SCULPT_POS[0], C.SCULPT_POS[1], C.Z_FLOOR + ztop))
base = Vector((C.SCULPT_POS[0], C.SCULPT_POS[1], C.Z_FLOOR))
lx, ly = spec["landing"]["xy_station"][:2]
pile = Vector((lx, ly, C.Z_FLOOR))
cup = Vector((C.NEXT_MOLD_POS[0], C.NEXT_MOLD_POS[1], C.Z_FLOOR))
out = []
for f in (41, 56, 76, 96, 110, 130, 150, 168, 190):
    sc.frame_set(f)
    P = lambda v: w2c(sc, sc.camera, L0.matrix_world @ v)
    t, tp, b, pl, cp = P(feat), P(top), P(base), P(pile), P(cup)
    out.append(f"f{f}: sculpture {abs(tp.y - b.y) * 100:.0f}% feature({t.x:.2f},{1 - t.y:.2f}) "
               f"pile({pl.x:.2f},{1 - pl.y:.2f}) mouth({cp.x:.2f},{1 - cp.y:.2f})")
worst = 9.0
for f in range(205, 240):
    sc.frame_set(f)
    ev = mo.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pts = [w2c(sc, sc.camera, ev.matrix_world @ Vector(c)) for c in ev.bound_box]
    worst = min(worst, min(min(1 - p.y for p in pts), min(p.x for p in pts), min(1 - p.x for p in pts),
                           min(p.y for p in pts)))
print(f"[framing] st{k} {shape}: " + " | ".join(out) + f" || flip box margin {worst * 100:.1f}%")
