# blender -b -P tools/calib.py -- --seg <k> [--set g_x=.. sc_D=.. zpk=..]      (CAL="zpk=0.6;zpk=0.65" tries several)
# No render, no scene: station k's sculpture alone with its loss (build.crumble), and the volume its mesh has lost at
# the end of the collapse, in units of the next cast.  For calibrating cache/crumble_<k>_geom.json on the mesh.
import bpy, bmesh, sys, os, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
src = open(os.path.join(ROOT, "build.py")).read()
src = src[:src.rindex("\nmain()")]
G = {"__name__": "build_calib", "__file__": os.path.join(ROOT, "build.py")}
exec(compile(src, os.path.join(ROOT, "build.py"), "exec"), G)
G["_overrides"]()
import sculpt
k = G["A"].seg
cast = float(json.load(open(os.path.join(ROOT, "cache", f"crumble_{k}.json")))["packed_volume_target"])
sp = sculpt.make_sculpture(k)
sc = bpy.context.scene
if sp.name not in sc.collection.all_objects:
    try:
        sc.collection.objects.link(sp)
    except RuntimeError:
        pass


def vol(f):
    sc.frame_set(f)
    me = sp.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    v = bm.calc_volume()
    bm.free()
    return v


for cal in os.environ.get("CAL", "").split(";"):
    for kv in [c for c in cal.split(",") if "=" in c]:
        a, b = kv.split("=")
        G["LOOK"][a] = float(b)
    for md in list(sp.modifiers):
        if md.name == "crumble":
            sp.modifiers.remove(md)
    G["crumble"](sp, k)
    v0 = vol(40)
    row = " ".join(f"f{f}:{(v0 - vol(f)) / cast:.2f}" for f in (64, 76, 88, 100))
    print(f"CALIB st{k} [{cal}] whole {v0:.6f} cast {cast:.7f} | {row} | final loss {(v0 - vol(130)) / cast:.3f} casts ({v0 - vol(130):.7f})")
