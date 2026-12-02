"""Revision 3, the hand-off of resting grains (the director, 29 Nov 11:12): every grain resting at the end of station p
(on its sculpture, or a floor grain never taken) that is inside either shape's frame at f239 must be drawn at f0 of the
next station, where that sculpture is the giant at level -1 (build.py carry_resting draws them there).

  blender -b scratch/r9/frozen_loop_st<p>_<tag>.blend -P tools/handoff_grains.py -- <p> <tag>

Counts, per shape, the resting grains inside the frame at f239 and f240 (= f0 of the next station) of station p, with
the drawn positions (the domes' scar-and-apron move included, from build.py's own code) and the same projection as
carry_resting, and compares them with the grains carry_resting drew at f0 of the next station
(scratch/r9/carry_<p>to<k>_<tag>.json): count and identity."""
import ast, json, math, os, struct, sys
import bpy
import numpy as np
ROOT = "/path/to/loop-run-5/team"
sys.path.insert(0, ROOT)
os.environ.setdefault("LOOP_THETA_DEG", "-25")
import common as C
p, tag = int(sys.argv[sys.argv.index("--") + 1]), sys.argv[sys.argv.index("--") + 2]
k = (p + 1) % C.N_STATIONS
src = open(os.path.join(ROOT, "build.py")).read()
ns = dict(np=np, math=math, PI=math.pi, C=C, ROOT=ROOT, LOOK={}, os=os)
for node in ast.parse(src).body:
    if isinstance(node, ast.FunctionDef) and node.name in ("_scoop_numbers", "apron_final"):
        exec(compile(ast.Module([node], []), "build.py", "exec"), ns)
base = os.path.join(ROOT, "cache", f"sandg_{p}_{tag}")
meta = np.load(base + ".npz", allow_pickle=True)
with open(base + ".pc2", "rb") as fh:
    _, _, n, start, _, nf = struct.unpack("<12siiffi", fh.read(32))
P = np.memmap(base + ".pc2", dtype="<f4", mode="r", offset=32, shape=(nf, n, 3))
tb, td = np.asarray(meta["tbeg"], np.float64), np.asarray(meta["tdie"], np.float64)
end = min(C.SEG_FRAMES - 1, int(round(start)) + nf - 1)
idx = np.flatnonzero((tb < 1e8) & (td > end))
pos = np.array(P[end - int(round(start))], np.float64)[idx]
pos = pos + ns["apron_final"](p, pos)
sc = bpy.context.scene
L0 = next(o for o in bpy.data.objects if o.name.startswith("L0_"))
shapes = [("16x9", 1920, 1080), ("9x16", 1080, 1920)]
res = {}
for f in (C.SEG_FRAMES - 1, C.SEG_FRAMES):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    Mw = np.array(L0.matrix_world)
    Wh = np.c_[pos @ Mw[:3, :3].T + Mw[:3, 3], np.ones(len(pos))]
    for s_, w_, h_ in shapes:
        cam = bpy.data.objects["CAM" + s_]
        Pm = np.array(cam.calc_matrix_camera(dg, x=w_, y=h_)) @ np.array(cam.matrix_world.inverted())
        q = Wh @ Pm.T
        ok = q[:, 3] > 1e-6
        nx_, ny_ = q[:, 0] / np.where(ok, q[:, 3], 1), q[:, 1] / np.where(ok, q[:, 3], 1)
        res[(s_, f)] = set(int(i) for i in idx[ok & (np.abs(nx_) <= 1.0) & (np.abs(ny_) <= 1.0)])
jtag = sys.argv[sys.argv.index("--") + 3] if len(sys.argv) > sys.argv.index("--") + 3 else tag   # the next station's build tag
cj = os.path.join(ROOT, "scratch", "r9", f"carry_{p}to{k}_{jtag}.json")
car = json.load(open(cj)) if os.path.exists(cj) else None
carried = set(car["grains"]) if car else set()
rows = []
for s_, _, _ in shapes:
    a, b = res[(s_, C.SEG_FRAMES - 1)], res[(s_, C.SEG_FRAMES)]
    f0 = car["in_frame_at_f0"][s_] if car else None
    fm = car.get("in_frame_at_fm1", {}).get(s_) if car else None
    rows.append(f"{s_}: f239 {len(a)} / at f-1 of st{k} {fm}; f240 {len(b)} / at f0 of st{k} {f0}; "
                f"all of f239 carried {a <= carried}")
union = set().union(*res.values())
print(f"[handoff] st{p} -> st{k} {tag}: resting {len(idx)}; " + "; ".join(rows) +
      f"; carried {len(carried)} (in either frame at f239/f240: {len(union)}, missing from the carry {len(union - carried)})")
