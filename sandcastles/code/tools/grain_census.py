#!/usr/bin/env python3
# python3 tools/grain_census.py <k> <tag> [end_frame]
# Revision 3, check 1 (census in the cache), independent of the solve's own code.  Reads cache/sandg_<k>_<tag>.pc2
# and .npz and says: grains; born (first drawn frame per grain); positions finite on every frame; grains under the
# floor after birth; the largest move in one frame; grains at rest at the frame the brush starts and whether they
# equal the grains born; grains that ever stop being drawn; and, at the end frame, grains BEHIND the bristles (the
# blade's face is taken from the brush's own travel over its last moving frames).
import sys, os, struct, json
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("LOOP_THETA_DEG", "-25")
import common as C
k, tag = int(sys.argv[1]), sys.argv[2]
base = os.path.join(ROOT, "cache", f"sandg_{k}_{tag}")
d = np.load(base + ".npz", allow_pickle=True)
with open(base + ".pc2", "rb") as fh:
    _, _, n, start, rate, nf = struct.unpack("<12siiffi", fh.read(32))
P = np.memmap(base + ".pc2", dtype="<f4", mode="r", offset=32, shape=(nf, n, 3))
start = int(round(start))
end = int(sys.argv[3]) if len(sys.argv) > 3 else start + nf - 1
r = np.broadcast_to(np.asarray(d["r"], np.float32), (n,)) if "r" in d.files else np.full(n, 0.001, np.float32)
zf = C.Z_FLOOR
if "tbeg" in d.files:
    tb = np.asarray(d["tbeg"], np.float64)
else:
    tb = np.full(n, 1e9)
    prev = np.array(P[0])
    for j in range(1, nf):
        cur = np.array(P[j]); mv = np.abs(cur - prev).max(1) > 1e-6
        tb[mv & (tb > 1e8)] = start + j - 1; prev = cur
td = np.asarray(d["tdie"], np.float64) if "tdie" in d.files else np.full(n, 1e9)
born = tb < 1e8
out = {"grains": int(n), "born": int(born.sum()), "first_birth": float(tb[born].min()), "last_birth": float(tb[born].max()),
       "stop_being_drawn": int((td < 1e8).sum())}
bad_nan = under = 0
maxstep, maxstep_f, nfast = 0.0, None, 0
worst_under = 0.0
prev = None
moving_last = None
for j in range(nf):
    f = start + j
    if f > end:
        break
    a = np.array(P[j], np.float64)
    live = born & (tb <= f) & (td > f)
    bad_nan += int((~np.isfinite(a[live])).any(1).sum())
    onfloor_region = live                      # (the pocket lies below the floor: grains past the lip are not "under")
    q = np.array([C.station_to_sand((float(x), float(y), zf))[:2] for x, y in a[live, :2][:0]])  # (kept simple below)
    dz = a[live, 2] - (zf + r[live])
    # under the floor only counts over the station's floor, not past the pocket's edge: test in the pocket's frame
    ca, sa = np.cos(-C.THETA), np.sin(-C.THETA)
    yq = sa * a[live, 0] + ca * a[live, 1]
    xq = ca * a[live, 0] - sa * a[live, 1]
    over_floor = (yq > C.POCKET_BACK + 0.006) | (np.abs(xq) > C.POCKET_HALF_W + 0.006)
    u = over_floor & (dz < -0.25 * r[live])
    under += int(u.sum())
    if u.any():
        worst_under = min(worst_under, float(dz[u].min()))
    if prev is not None:
        both = live & (tb <= f - 1)
        st = np.linalg.norm(a[both] - prev[both], axis=1)
        if st.size:
            if st.max() > maxstep:
                maxstep, maxstep_f = float(st.max()), f
            nfast += int((st > 0.16).sum())
    prev = a
out.update(nonfinite=bad_nan, under_floor_grain_frames=under, deepest_under=worst_under, largest_move_in_one_frame=maxstep,
           at_frame=maxstep_f, moves_over_0p16=nfast)
br = np.array(d["brush"], float) if "brush" in d.files else None
fr = np.asarray(d["frames"]).astype(int)
if br is not None:
    # the frame the brush first touches down near the sand: taken as its first frame at floor height after the fall
    low = np.where((br[:, 2] < zf + 0.03) & (fr > 100))[0]
    f_arc = int(fr[low[0]]) if low.size else None
    out["brush_down_at"] = f_arc
    if f_arc is not None:
        j = f_arc - start
        a, b = np.array(P[j], np.float64), np.array(P[j - 1], np.float64)
        live = born & (tb <= f_arc - 1)
        sp = np.linalg.norm(a[live] - b[live], axis=1)
        out["at_brush_down"] = {"born_by_then": int(live.sum()), "at_rest_under_1e-4_a_frame": int((sp < 1e-4).sum()),
                                "still_moving": int((sp >= 1e-4).sum()), "fastest": float(sp.max())}
        xy = a[live, :2]
        c = np.median(xy, 0)
        dd = np.linalg.norm(xy - c, axis=1)
        out["rest_scatter"] = {"median_xy": [float(c[0]), float(c[1])], "r50": float(np.percentile(dd, 50)),
                               "r90": float(np.percentile(dd, 90)), "r99": float(np.percentile(dd, 99)), "farthest": float(dd.max()),
                               "top": float((a[live, 2] + r[live]).max() - zf)}
    # behind the bristles at the end
    je = end - start
    mv = np.linalg.norm(np.diff(br[:, :2], axis=0), axis=1)
    jm = [i for i in range(len(fr) - 1) if fr[i] <= end and mv[i] > 1e-5]
    if jm:
        i1 = jm[-1] + 1
        i0 = max(i1 - 6, 0)
        dirn = br[i1, :2] - br[i0, :2]
        dirn /= max(np.linalg.norm(dirn), 1e-9)
        a = np.array(P[je], np.float64)
        live = born & (td > end)
        s = (a[live, :2] - br[min(i1, len(br) - 1), :2]) @ dirn
        onfl = a[live, 2] < zf + 0.2
        out["end"] = {"frame": end, "brush_travel_dir": [float(dirn[0]), float(dirn[1])], "grains_drawn": int(live.sum()),
                      "behind_the_blade_centre_by_more_than_0p03": int((onfl & (s < -0.03)).sum()),
                      "farthest_behind": float(s[onfl].min()) if onfl.any() else None,
                      "ahead_span": [float(np.percentile(s, 1)), float(s.max())]}
print(json.dumps(out, indent=1))
