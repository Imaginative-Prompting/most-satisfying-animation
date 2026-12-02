# blender -b <segment.blend> -P tools/lossvol.py -- <k>
# No render.  For station k's built scene: the volume the level-0 sculpture's evaluated mesh has LOST on each frame of
# its collapse, beside the volume the simulation's stream has SHED by that frame (cache/crumble_<k>.json, per_frame),
# both in % of the next cast (packed_volume_target).  The two must end equal (the amounts agree) and stay close on
# the way (the shape must not run ahead of the sand that has left it, nor behind).
# Prints one line:  LOSSVOL k: f..: lost/shed ... | worst gap .. points | final ratio ..
import bpy, bmesh, json, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
k = int(_a[0]) if _a else 0
gtag = _a[1] if len(_a) > 1 else None        # revision 3: compare with the GRAINS' births (cache/sandg_<k>_<gtag>.npz)
spec = json.load(open(os.path.join(ROOT, "cache", f"crumble_{k}.json")))
cast = float(spec.get("packed_volume_target", 0.0003834))
shed = {int(r[0]): float(r[1]) for r in spec["per_frame"]["rows"]}
if gtag:
    import numpy as np
    _tb = np.sort(np.asarray(np.load(os.path.join(ROOT, "cache", f"sandg_{k}_{gtag}.npz"), allow_pickle=True)["tbeg"], float))
    _tb = _tb[_tb < 1e8]
    shed = {f: float(np.searchsorted(_tb, f, side="right")) / len(_tb) for f in range(-3, 244)}
t0, t1 = spec["times"]["crack"][0], spec["times"]["crumble"][1]
f0, f1 = int(t0 * 30) - 3, int(t1 * 30) + 24          # before the crack .. well after the last of it
sc = bpy.context.scene
ob = bpy.data.objects["sculpt_L0"]


def vol(f):
    sc.frame_set(f)
    me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    v = bm.calc_volume()
    bm.free()
    return v


v0 = vol(f0)
out, worst = [], 0.0
for f in range(f0 + 8, f1 - 16, 4):
    lost = (v0 - vol(f)) / cast * 100
    sh = shed.get(f, 0.0 if f < f0 + 8 else 1.0) * 100
    worst = max(worst, abs(lost - sh))
    out.append(f"f{f}: {lost:.0f}/{sh:.0f}")
print(f"LOSSVOL {k}: lost%/shed% of the cast ({cast:.7f}): " + " ".join(out)
      + f" | worst gap {worst:.1f} points | final ratio {(v0 - vol(f1)) / cast:.3f}")
