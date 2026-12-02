"""Keys the tube from hero_motion.theta (one key per frame, linear: the curve is the model's, not Blender's) and the
cameras' single slow breath. Everything is periodic in 900 frames by construction."""
import bpy, math
from mathutils import Vector
import hero_params as P
import hero_motion as M
import hero_mats as MT


def animate(sc, hero, cams):
    sc.render.fps = P.FPS
    sc.frame_start = 0
    sc.frame_end = P.N_FRAMES - 1
    tube = bpy.data.objects["Tube"]
    tube.rotation_mode = "XYZ"
    for f in range(0, P.N_FRAMES + 1):
        th = math.radians(M.theta(f / P.FPS))
        tube.rotation_euler = (0.0, -th, 0.0)
        tube.keyframe_insert("rotation_euler", index=1, frame=f)
    MT.linearize(tube.animation_data, extrap=False)

    # cameras: one breath in toward the tok and back out, a whole cosine, so nothing changes speed at the loop point
    for name, loc, tgt, amount in (("CAM_16x9", P.CAM16_LOC, P.CAM16_TGT, P.CAM16_PUSH),
                                   ("CAM_9x16", P.CAM916_LOC, P.CAM916_TGT, P.CAM916_PUSH)):
        cam = bpy.data.objects[name]
        loc, tgt = Vector(loc), Vector(tgt)
        d = tgt - loc
        peak = P.TIMES["tok"] + 0.2
        for f in range(0, P.N_FRAMES + 1, 2):
            t = f / P.FPS
            s = 0.5 - 0.5 * math.cos(2 * math.pi * (t - (peak - P.T_LOOP / 2)) / P.T_LOOP)
            cam.location = loc + d * (amount * s)
            cam.keyframe_insert("location", frame=f)
        MT.linearize(cam.animation_data, extrap=False)
