import bpy, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree
bpy.ops.wm.open_mainfile(filepath="/path/to/loop-run-4/claude/scene/hero.blend")
sc = bpy.context.scene
dg = bpy.context.evaluated_depsgraph_get()
stone = bpy.data.objects["StrikeStone"]; tube = bpy.data.objects["Tube"]
bvh = BVHTree.FromObject(stone, dg)
def gap(frame):
    sc.frame_set(frame); dg.update()
    mw = tube.matrix_world
    best = (9, None); pen = 0
    for v in tube.data.vertices:
        if v.co.x > -0.12: continue
        p = mw @ v.co
        hit = bvh.ray_cast(p + Vector((0,0,0.2)), Vector((0,0,-1)))
        if hit[0] is None: continue
        g = p.z - hit[0].z
        if g < best[0]: best = (g, tuple(round(c,4) for c in p))
    return best
for f in (0, 470, 560, 596, 598, 599, 600, 601, 604, 608, 612, 616, 617, 620):
    g, p = gap(f)
    print(f"CONTACT frame {f}: min gap tail-to-stone {g*1000:7.2f} mm at {p}  theta={math.degrees(-tube.matrix_world.to_euler().y):.2f}")
# posts vs tube clearance
for name in ("Post_N", "Post_F"):
    ob = bpy.data.objects[name]
    ys = [(ob.matrix_world @ v.co).y for v in ob.data.vertices if 0.3 < (ob.matrix_world @ v.co).z < 0.55]
    print("POST", name, "y range near axle", round(min(ys),4), round(max(ys),4))
ty = [abs((tube.matrix_world @ v.co).y) for v in tube.data.vertices]
print("TUBE max |y|", round(max(ty),4))
