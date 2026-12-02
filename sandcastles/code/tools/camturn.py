"""tools/camturn.py : how much the camera TURNS, relative to the scene it films.
  blender -b <segment.blend> -P tools/camturn.py -- <label> [out.json]
For every frame of the segment: the lens's orientation and position in the frame of ROOT (the scene; ROOT is what
grows and, in the first revision, turned).  Prints, per shape: turn in degrees a second (mean / p95 / max), split
into heading (about the vertical) and pitch; the total heading change over the segment; the number of reversals of
the heading's direction; and the roll of the horizon (degrees, max)."""
import bpy, sys, json, math
import numpy as np
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
label = argv[0]
sc = bpy.context.scene
root = bpy.data.objects["ROOT"]
out = {}
for shape in ("16x9", "9x16"):
    cam = bpy.data.objects.get("CAM" + shape)
    if cam is None:
        continue
    hd, pt, rl, fw = [], [], [], []
    for f in range(0, min(241, sc.frame_end + 2)):
        sc.frame_set(f)
        M = (root.matrix_world.inverted() @ cam.matrix_world).to_3x3()
        d = (M @ Vector((0, 0, -1))).normalized()          # where the lens looks, in the scene's frame
        up = (M @ Vector((0, 1, 0))).normalized()
        right = (M @ Vector((1, 0, 0))).normalized()
        hd.append(math.atan2(d.y, d.x))
        pt.append(math.asin(max(-1, min(1, d.z))))
        rl.append(math.degrees(math.asin(max(-1, min(1, right.z)))))
        fw.append(np.array(d))
    hd = np.degrees(np.unwrap(hd))
    pt = np.degrees(np.array(pt))
    fw = np.array(fw)
    ang = np.degrees(np.arctan2(np.linalg.norm(np.cross(fw[1:], fw[:-1]), axis=1), (fw[1:] * fw[:-1]).sum(1))) * 30.0   # deg / s
    dh, dp = np.diff(hd) * 30.0, np.diff(pt) * 30.0
    sg = np.sign(dh[np.abs(dh) > 0.5])
    rev = int((sg[1:] != sg[:-1]).sum())
    sgp = np.sign(dp[np.abs(dp) > 0.5])
    revp = int((sgp[1:] != sgp[:-1]).sum())
    out[shape] = dict(turn_mean=float(ang.mean()), turn_p95=float(np.percentile(ang, 95)), turn_max=float(ang.max()),
                      heading_total=float(hd[-1] - hd[0]), heading_rate_max=float(np.abs(dh).max()),
                      pitch_min=float(pt.min()), pitch_max=float(pt.max()), pitch_rate_max=float(np.abs(dp).max()),
                      heading_reversals=rev, pitch_reversals=revp, roll_max=float(np.abs(rl).max()))
    o = out[shape]
    print(f"[camturn] {label} {shape}: turn {o['turn_mean']:.1f} / {o['turn_p95']:.1f} / {o['turn_max']:.1f} deg/s "
          f"(mean/p95/max); heading {o['heading_total']:+.1f} deg over the station, fastest {o['heading_rate_max']:.1f} deg/s, "
          f"{rev} reversals; pitch {o['pitch_min']:.1f}..{o['pitch_max']:.1f} deg, fastest {o['pitch_rate_max']:.1f} deg/s, "
          f"{revp} reversals; roll max {o['roll_max']:.2f} deg")
if len(argv) > 1:
    json.dump({label: out}, open(argv[1], "w"), indent=1)
