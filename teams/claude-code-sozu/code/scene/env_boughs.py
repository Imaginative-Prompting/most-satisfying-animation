"""How many of the maple leaves in the tall frame's top-left quarter does the sun reach, and what stops it?"""
import bpy, sys, os, collections
from mathutils import Vector
sys.path.insert(0, os.path.join(os.getcwd(), "scene"))
import env_build as E
s = E.sun_dir(E.LOOKS["A"])
scene = bpy.context.scene
bpy.data.objects["HAZE"].hide_viewport = True
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
cam = [c for c in E.cameras() if c["name"] == "9x16"][0]
ga = bpy.data.objects["SUN_GOBO_A"]
n_polys_a = len(ga.data.polygons)
pts = []
for inst in dg.object_instances:
    if inst.is_instance and inst.parent and inst.parent.name.startswith("MAPLE_") and inst.object.name.startswith("MAPLE_LEAF"):
        p = inst.matrix_world.translation.copy()
        n = E.ndc(cam, p)
        if n and abs(n[0]) < 1.0 and 0.45 < n[1] < 1.0 and n[2] > cam["dact"] + 0.35:
            pts.append(p)
stop = collections.Counter()
lit = 0
for p in pts:
    hit, loc, nrm, idx, ob, mat = scene.ray_cast(dg, p + s * 0.03, s)
    if not hit:
        lit += 1
    elif ob.name == "SUN_GOBO_A" and idx >= n_polys_a - 4 and "v1" not in bpy.data.filepath:
        stop["the shade put behind the thread (SHADE clumps)"] += 1
    elif ob.name.startswith("SUN_GOBO"):
        stop["the leaf canopy"] += 1
    else:
        stop[ob.name.split(".")[0]] += 1
print("BOUGHS", os.path.basename(bpy.data.filepath), f"leaves in the tall frame's top quarter: {len(pts)}; in sun: {lit} ({100*lit/max(1,len(pts)):.0f}%); stopped by:", dict(stop.most_common(5)))
