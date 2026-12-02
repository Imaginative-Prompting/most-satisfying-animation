# blender -b <scene.blend> -P tools/grain_follow.py -- <k> <tag> <rest_frame> <n> <first> <last> [cropx cropy cropw]
# No render.  Revision 3, check 3: picks n grains at the OUTER EDGE of the scatter as it lies at rest_frame (the
# farthest from the heap's middle, spread round it), and writes where each is in the 16:9 picture on every frame
# first..last (x from the left, y from the top, 0..1), where it is inside the close crop's window (same formula as
# build.py's crop), the root's scale, and the brush's distance to it; plus the same for the heap's middle.
# -> scratch/r9/follow_<tag>.json
import bpy, sys, os, json, struct, math
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import common as C
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view as w2c
a = sys.argv[sys.argv.index("--") + 1:]
k, tag, rest, n, f0, f1 = int(a[0]), a[1], int(a[2]), int(a[3]), int(a[4]), int(a[5])
crop = [float(v) for v in a[6:9]] if len(a) >= 9 else None
base = os.path.join(ROOT, "cache", f"sandg_{k}_{tag}")
d = np.load(base + ".npz", allow_pickle=True)
with open(base + ".pc2", "rb") as fh:
    _, _, N, start, rate, nf = struct.unpack("<12siiffi", fh.read(32))
P = np.memmap(base + ".pc2", dtype="<f4", mode="r", offset=32, shape=(nf, N, 3))
start = int(round(start))
R = np.array(P[rest - start], np.float64)
zf = C.Z_FLOOR
fl = np.where((R[:, 2] < zf + 0.01) & (np.linalg.norm(R[:, :2] - np.array(C.SCULPT_POS[:2]), axis=1) > 0.3))[0]
c = np.median(R[fl, :2], 0)
dd = np.linalg.norm(R[fl, :2] - c, axis=1)
ang = np.arctan2(R[fl, 1] - c[1], R[fl, 0] - c[0])
pick = []
for i in fl[np.argsort(-dd)]:                        # the farthest grains from the heap's middle, at least 0.04 apart
    if all(np.linalg.norm(R[i, :2] - R[j, :2]) >= 0.04 for j in pick):
        pick.append(int(i))
    if len(pick) >= n:
        break
sc = bpy.context.scene
sc.camera = bpy.data.objects["CAM16x9"]
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
L0 = next(o for o in bpy.data.objects if o.name.startswith("L0_"))
root = bpy.data.objects.get("ROOT") or next(o for o in bpy.data.objects if o.name.upper().startswith("ROOT"))
br = np.array(d["brush"], float) if "brush" in d.files else None
fr = np.asarray(d["frames"]).astype(int)
out = {"grains": pick, "rest_frame": rest, "heap_middle": [float(c[0]), float(c[1])],
       "rest_dist": [float(np.linalg.norm(R[i, :2] - c)) for i in pick], "frames": [], "crop": crop}
for f in range(f0, f1 + 1):
    sc.frame_set(f)
    row = {"f": f, "S": float(root.matrix_world.to_scale()[0]), "g": []}
    if crop:
        pp = w2c(sc, sc.camera, L0.matrix_world @ Vector((crop[0], crop[1], zf)))
        cw = crop[2]
        Wc, Hc = round(1920 / cw), round(1080 / cw)          # the crop is rendered at 1/cw times the film's size
        x0 = round(min(max(pp.x - 0.5 * cw, 0.0), 1.0 - cw) * Wc) / Wc
        y0 = round(min(max(pp.y - 0.5 * cw, 0.0), 1.0 - cw) * Hc) / Hc
        row["win"] = [x0, 1.0 - (y0 + cw), cw]              # left, top (from the top), size, in frame fractions
    A_ = np.array(P[f - start], np.float64)
    b = br[list(fr).index(f)] if br is not None and f in fr else None
    for i in pick:
        p = w2c(sc, sc.camera, L0.matrix_world @ Vector(A_[i]))
        row["g"].append([round(p.x, 5), round(1 - p.y, 5), round(float(A_[i, 2] - zf), 5),
                         round(float(np.linalg.norm(A_[i, :2] - b[:2])), 4) if b is not None else None])
    pm = w2c(sc, sc.camera, L0.matrix_world @ Vector((c[0], c[1], zf)))
    row["mid"] = [round(pm.x, 5), round(1 - pm.y, 5)]
    # how many pixels of the 1920x1080 picture a 0.1 x 0.1 square of FLOOR at the heap's middle covers on this frame
    # (the measure the picture's sand area is divided by: the lens pushes in and the heap moves across the frame)
    q = [w2c(sc, sc.camera, L0.matrix_world @ Vector((c[0] + dx_, c[1] + dy_, zf))) for dx_, dy_ in ((-.05, -.05), (.05, -.05), (.05, .05), (-.05, .05))]
    xs_, ys_ = [v.x * 1920 for v in q], [v.y * 1080 for v in q]
    row["ref_px"] = abs(sum(xs_[i] * ys_[(i + 1) % 4] - xs_[(i + 1) % 4] * ys_[i] for i in range(4))) / 2
    out["frames"].append(row)
os.makedirs(os.path.join(ROOT, "scratch", "r9"), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, "scratch", "r9", f"follow_{tag}.json"), "w"))
print(f"[follow] {len(pick)} grains at the scatter's outer edge at f{rest}: {pick}; farthest {max(out['rest_dist']):.3f} from the heap's middle")
