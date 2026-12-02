# blender -b <frozen scene> -P tools/sand_floor_mask.py -- <k> <grain tag> <frame> <shape> <out.npy>
# No render.  Where the grains LYING ON THE FLOOR (below 0.03 above it, not yet engulfed) are in the picture on one
# frame: their pixel positions (x, y from the top) at full size, for tools/sand_vs_floor.py.
import bpy, sys, struct
import numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view as w2c
a = sys.argv[sys.argv.index("--") + 1:]
k, tag, f, shape, out = int(a[0]), a[1], int(a[2]), a[3], a[4]
ROOT = "/path/to/loop-run-5/team"
sys.path.insert(0, ROOT)
import common as C
g = np.load(f"{ROOT}/cache/sandg_{k}_{tag}.npz", allow_pickle=True)
td, tb = np.asarray(g["tdie"]), np.asarray(g["tbeg"])
with open(f"{ROOT}/cache/sandg_{k}_{tag}.pc2", "rb") as fh:
    _, _, n, st, _, nf = struct.unpack("<12siiffi", fh.read(32))
P = np.memmap(f"{ROOT}/cache/sandg_{k}_{tag}.pc2", dtype="<f4", mode="r", offset=32, shape=(nf, n, 3)); st = int(st)
sc = bpy.context.scene
sc.camera = bpy.data.objects["CAM" + shape]
W, H = (1920, 1080) if shape == "16x9" else (1080, 1920)
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.frame_set(f)
L0 = next(o for o in bpy.data.objects if o.name.startswith("L0_"))
M = L0.matrix_world
A = np.array(P[f - st])
sel = np.flatnonzero((tb <= f) & (td > f) & (A[:, 2] < C.Z_FLOOR + 0.03))
pix = []
for i in sel:
    v = w2c(sc, sc.camera, M @ Vector(A[i]))
    if 0 <= v.x <= 1 and 0 <= v.y <= 1 and v.z > 0:
        pix.append((v.x * W, (1 - v.y) * H))
np.save(out, np.array(pix, np.float32))
print(f"[mask] st{k} {tag} f{f} {shape}: {len(sel)} grains lying on the floor, {len(pix)} in the picture -> {out}")
