#!/usr/bin/env python3
# python3 tools/engulf_check.py <tag> [last frame, default 209] [station k, default 0]
# Revision 3, the engulf line, independent of the solve's code.  Reads the grains cache/sandg_0_<tag>.* and the body
# cache/sandf_0_<tag>.npz and says:
#  * grains: born, engulfed (tdie < 1e9), never engulfed and still on the floor at the last frame (left behind);
#  * the RULE "every grain goes under in view": at its engulf frame f, the body's surface at the grain's place (its
#    last drawn position, frame f-1) stands at least the grain's top above the floor (h >= z - zf + r); the count
#    that fail, and of those the ones the body does not cover at all (h < r: the grain blinks off on bare floor);
#  * engulfs before the first bristle-sand contact (there should be none);
#  * the body's volume against the engulfed grains' loose volume, frame by frame (packing as Opus states it).
import sys, os, struct, json
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("LOOP_THETA_DEG", "-25")
import common as C
tag = sys.argv[1]
last = int(sys.argv[2]) if len(sys.argv) > 2 else 209
K_ = int(sys.argv[3]) if len(sys.argv) > 3 else 0
g = np.load(os.path.join(ROOT, "cache", f"sandg_{K_}_{tag}.npz"), allow_pickle=True)
b = np.load(os.path.join(ROOT, "cache", f"sandf_{K_}_{tag}.npz"), allow_pickle=True)
pc2 = os.path.join(ROOT, "cache", f"sandg_{K_}_{tag}.pc2")
with open(pc2, "rb") as fh:
    _, _, n, start, rate, nf = struct.unpack("<12siiffi", fh.read(32))
P = np.memmap(pc2, dtype="<f4", mode="r", offset=32, shape=(nf, n, 3))
start = int(round(start))
r = np.broadcast_to(np.asarray(g["r"], np.float64), (n,))
tb = np.asarray(g["tbeg"], np.float64)
td = np.asarray(g["tdie"], np.float64)
zf = C.Z_FLOOR
h = np.asarray(b["h"], np.float64)
x0, y0, dx = float(b["x0"]), float(b["y0"]), float(b["dx"])
fr = np.asarray(b["frames"]).astype(int)
phi, ox, oy = float(b["grid_phi"]), float(b["grid_ox"]), float(b["grid_oy"])
cp, sp = np.cos(-phi), np.sin(-phi)


def body_h(f, xy):
    """the body's height at station points xy on frame f (bilinear; 0 outside the grid)"""
    px = cp * xy[:, 0] - sp * xy[:, 1] + ox
    py = sp * xy[:, 0] + cp * xy[:, 1] + oy
    fi, fj = (px - x0) / dx, (py - y0) / dx
    H = h[list(fr).index(f)]
    i0, j0 = np.floor(fi).astype(int), np.floor(fj).astype(int)
    wi, wj = fi - i0, fj - j0
    out = np.zeros(len(xy))
    ok = (i0 >= 0) & (j0 >= 0) & (i0 < H.shape[1] - 1) & (j0 < H.shape[0] - 1)
    i, j = i0[ok], j0[ok]
    out[ok] = (H[j, i] * (1 - wi[ok]) * (1 - wj[ok]) + H[j, i + 1] * wi[ok] * (1 - wj[ok])
               + H[j + 1, i] * (1 - wi[ok]) * wj[ok] + H[j + 1, i + 1] * wi[ok] * wj[ok])
    return out
born = tb < 1e8
eng = born & (td < 1e8)
out = {"grains": int(n), "born": int(born.sum()), "engulfed": int(eng.sum()), "first_engulf": float(td[eng].min()) if eng.any() else None,
       "last_engulf": float(td[eng].max()) if eng.any() else None}
L = np.array(P[last - start], np.float64)
left = born & ~eng
onfloor = L[:, 2] < zf + 0.05
out["never_engulfed"] = int(left.sum())
out["never_engulfed_on_the_floor_at_last"] = int((left & onfloor).sum())
# the rule, per engulf frame
fails, bare, worst = 0, 0, 0.0
ex = []
for f in np.unique(td[eng]).astype(int):
    idx = np.where(td == f)[0]
    Q = np.array(P[f - 1 - start], np.float64)[idx]
    hb = body_h(f, Q[:, :2])
    top = Q[:, 2] - zf + r[idx]
    bad = hb < top
    fails += int(bad.sum())
    b_ = hb < r[idx]
    bare += int(b_.sum())
    if bad.any():
        worst = max(worst, float((top - hb)[bad].max()))
        if len(ex) < 6:
            ex.append((int(f), int(bad.sum()), int(b_.sum())))
out["rule_fail_h_below_grain_top"] = fails
out["of_them_on_bare_floor_h_below_r"] = bare
out["worst_shortfall"] = worst
out["first_fail_frames(f, n, bare)"] = ex
# brush contact
if "brush" in b.files:
    seg = [str(s_) for s_ in b["seg"]]
    first_sweep = next((int(f) for f, s_ in zip(fr, seg) if s_.startswith("sweep")), None)
    out["first_sweep_frame"] = first_sweep
    if first_sweep is not None:
        out["engulfed_before_first_sweep_frame"] = int((eng & (td < first_sweep)).sum())
# volumes
bulk = float(g["bulk"]) if "bulk" in g.files else 1.15
cast = float(g["v_cast"]) if "v_cast" in g.files else None
vol_g = 4.18879 * r ** 3
rows = []
for f in range(118, last + 1, 6):
    j = list(fr).index(f)
    vb = float(h[j].sum()) * dx * dx
    ve = float(vol_g[eng & (td <= f)].sum())
    rows.append(f"f{f}: body {vb:.6f} / engulfed grains' solid {ve:.6f}")
out["volume (body loose vs engulfed solid)"] = rows
print(json.dumps(out, indent=1))
