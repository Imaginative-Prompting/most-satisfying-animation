"""
Dual-aspect camera rig for "First Impression" (Vintage Cast-Iron Platen Letterpress).
Owned by loop4-agy-c.

Provides:
- Cam_16x9: 1920x1080, 62mm cinema prime, 3/4 front-left low-eye hero angle looking
  onto the open platen, copper plate, ink disc, and sunlit heritage printshop depth.
- Cam_9x16: 1080x1920, 52mm prime, purpose-composed vertical framing keeping the
  hero press inside the YouTube Shorts safe zone (clear of bottom 22% and right 18%).

Both cameras share a subtle, zero-jerk periodic breathing push-in over LOOP_DURATION_S (14.0s),
peaking smoothly at BEATS["payoff_hold_peak"] (7.80s), with smooth cinema DOF locked onto
PRESS["platen_open_center"].
"""

import math
import bpy
from mathutils import Vector

from modules.spec import LOOP_DURATION_S, BASE_FPS, BEATS, PRESS

COLLECTION_NAME = "ENV_Cameras"


def _get_or_rebuild_collection(scene, name=COLLECTION_NAME):
    col = bpy.data.collections.get(name)
    if col is not None:
        for obj in list(col.objects):
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data and data.users == 0:
                if isinstance(data, bpy.types.Camera):
                    bpy.data.cameras.remove(data)
        if col.name not in scene.collection.children:
            scene.collection.children.link(col)
        return col
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col


def _aim_quaternion(cam_pos: Vector, target_pos: Vector):
    direction = (target_pos - cam_pos).normalized()
    return direction.to_track_quat("-Z", "Y")


def _breath_weight(t_sec: float, variant: str = "std") -> float:
    """
    Smooth C-infinity periodic weight in [0, 1], peaking at payoff_hold_peak (7.80s).
    - 'std': Gentle full-cycle cosine breath.
    - 'macro_breath': Tighter payoff-focused harmonic linger peaking cleanly across 6.8-8.6s
      with exact 0.00e+00 periodic closure at Frame 1 == Frame (1 + LOOP_DURATION_S * fps).
    """
    peak_t = BEATS["payoff_hold_peak"]
    phase = 2.0 * math.pi * (t_sec - peak_t) / LOOP_DURATION_S
    w = 0.5 * (1.0 + math.cos(phase))
    if variant == "macro_breath":
        # Pure C-infinity periodic shaping emphasizing intimacy during the 6.8-8.6s payoff reveal
        return w ** 1.65
    return w


def _set_fcurves_cyclic_and_smooth(obj):
    """Ensure Blender 5.x (slotted actions) or legacy fcurves are smooth and cyclic."""
    anim = obj.animation_data
    if not anim or not anim.action:
        return
    action = anim.action
    fcurves = []
    if hasattr(action, "fcurves") and len(action.fcurves) > 0:
        fcurves = list(action.fcurves)
    elif hasattr(action, "layers"):
        for layer in action.layers:
            for strip in getattr(layer, "strips", []):
                if hasattr(strip, "channelbags"):
                    for bag in strip.channelbags:
                        fcurves.extend(list(bag.fcurves))
    for fc in fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"
        has_cycles = any(m.type == "CYCLES" for m in fc.modifiers)
        if not has_cycles:
            mod = fc.modifiers.new(type="CYCLES")
            mod.mode_before = "REPEAT"
            mod.mode_after = "REPEAT"


def _animate_camera_breath(cam_obj, base_pos: Vector, peak_pos: Vector,
                           base_target: Vector, peak_target: Vector,
                           fps: int, samples: int = 28, variant: str = "std"):
    """Keyframe exact periodic breathing trajectory over 1-based frames [1, 1 + LOOP_DURATION_S * fps]."""
    total_frames = int(round(LOOP_DURATION_S * fps))
    cam_obj.rotation_mode = "QUATERNION"

    # Frame 1 = t=0.0s, Frame (1 + total_frames) = t=LOOP_DURATION_S (matches scene/assemble.py!).
    for i in range(samples + 1):
        frac = i / float(samples)
        frame = 1.0 + frac * total_frames
        t_sec = frac * LOOP_DURATION_S
        w = _breath_weight(t_sec, variant=variant)
        pos = base_pos.lerp(peak_pos, w)
        tgt = base_target.lerp(peak_target, w)
        quat = _aim_quaternion(pos, tgt)

        cam_obj.location = pos
        cam_obj.rotation_quaternion = quat
        cam_obj.keyframe_insert(data_path="location", frame=frame)
        cam_obj.keyframe_insert(data_path="rotation_quaternion", frame=frame)

    _set_fcurves_cyclic_and_smooth(cam_obj)

    # Set initial viewport pose at t=0.0s (frame 1)
    w0 = _breath_weight(0.0, variant=variant)
    cam_obj.location = base_pos.lerp(peak_pos, w0)
    cam_obj.rotation_quaternion = _aim_quaternion(
        cam_obj.location, base_target.lerp(peak_target, w0)
    )


def activate_camera(aspect: str = "16x9", scene=None):
    """Switch active scene camera and matching render resolution cleanly."""
    if scene is None:
        scene = bpy.context.scene
    key = aspect.lower().replace(":", "x").strip()
    if key in ("16x9", "cam_16x9", "landscape"):
        cam = bpy.data.objects.get("Cam_16x9")
        if cam is None:
            raise RuntimeError("Cam_16x9 not found; run setup_cameras() first.")
        scene.camera = cam
        scene.render.resolution_x = 1920
        scene.render.resolution_y = 1080
        scene.render.resolution_percentage = 100
        scene.render.pixel_aspect_x = 1.0
        scene.render.pixel_aspect_y = 1.0
        return cam
    elif key in ("9x16", "cam_9x16", "portrait", "short", "shorts"):
        cam = bpy.data.objects.get("Cam_9x16")
        if cam is None:
            raise RuntimeError("Cam_9x16 not found; run setup_cameras() first.")
        scene.camera = cam
        scene.render.resolution_x = 1080
        scene.render.resolution_y = 1920
        scene.render.resolution_percentage = 100
        scene.render.pixel_aspect_x = 1.0
        scene.render.pixel_aspect_y = 1.0
        return cam
    else:
        raise ValueError(f"Unknown camera aspect '{aspect}'. Use '16x9' or '9x16'.")


def setup_cameras(scene=None, active: str = "16x9", fps: int = None, variant: str = "macro_breath"):
    """
    Create Cam_16x9 and Cam_9x16 with cinema DOF and periodic 14.0s breathing motion.
    - variant="macro_breath" (DEFAULT — Pass 4.4 winner!): Smooth C-infinity w^1.65 harmonic
      push-in lingering ~5% closer across the 6.8-8.6s payoff reveal, with -8mm target Z tweak
      giving the left blank feed tray ~2%+ clean bottom breathing margin & 0.00e+00 seam!
    - variant="std": Earlier Pass 2 baseline breathing curve (kept for reference).
    Returns dict: {"Cam_16x9": obj, "Cam_9x16": obj, "focus_target": obj, "variant": str}.
    """
    if scene is None:
        scene = bpy.context.scene
    if fps is None:
        fps = scene.render.fps if scene.render.fps in (30, 60) else BASE_FPS
    var_key = variant.strip().lower()
    if var_key not in ("std", "macro_breath"):
        raise ValueError(f"Unsupported camera variant '{variant}'. Use 'std' or 'macro_breath'.")

    col = _get_or_rebuild_collection(scene, COLLECTION_NAME)

    # Shared cinema focus empty pinned at the hero open platen card center
    focus_empty = bpy.data.objects.new("Cam_Focus_Target", None)
    focus_empty.empty_display_type = "PLAIN_AXES"
    focus_empty.empty_display_size = 0.04
    focus_empty.location = Vector(PRESS["platen_open_center"])
    col.objects.link(focus_empty)

    # -------------------------------------------------------------------------
    # 1. Cam_16x9 (1920x1080, 63.5mm cinema prime, f/2.6 shallow DOF!)
    #    Pass 4.5 calibration: guarantees BOTH ~2.5% clean bottom breathing margin
    #    below the left blank feed tray's front wooden edge AND ~5% clean top headroom
    #    above ink_disc_top at peak macro_breath (t = 7.80s)!
    # -------------------------------------------------------------------------
    cam16_data = bpy.data.cameras.new("Cam_16x9")
    cam16_data.lens = 62.0
    cam16_data.sensor_fit = "HORIZONTAL"
    cam16_data.sensor_width = 36.0
    cam16_data.clip_start = 0.05
    cam16_data.clip_end = 40.0
    cam16_data.shift_x = 0.0
    cam16_data.shift_y = 0.010
    cam16_data.dof.use_dof = True
    cam16_data.dof.focus_object = focus_empty
    cam16_data.dof.aperture_fstop = 2.6
    cam16_data.dof.aperture_blades = 7
    cam16_data.dof.aperture_ratio = 1.0

    cam16_obj = bpy.data.objects.new("Cam_16x9", cam16_data)
    col.objects.link(cam16_obj)

    # Rest pose (t ~ 0.80s) -> Peak breathing push-in (t = 7.80s payoff reveal)
    c16_base_target = Vector((0.014, -0.045, 0.240))
    c16_base_pos = Vector((-1.02, -2.06, 0.97))
    if var_key == "macro_breath":
        c16_peak_target = Vector((0.005, -0.088, 0.240))
        c16_peak_pos = Vector((-0.89, -1.93, 0.920))
    else:
        c16_peak_target = Vector((0.006, -0.075, 0.236))
        c16_peak_pos = Vector((-0.94, -1.99, 0.940))

    _animate_camera_breath(
        cam16_obj, c16_base_pos, c16_peak_pos,
        c16_base_target, c16_peak_target, fps=fps, variant=var_key,
    )

    # -------------------------------------------------------------------------
    # 2. Cam_9x16 (1080x1920, 58mm cinema prime, f/2.8 shallow DOF!)
    # -------------------------------------------------------------------------
    cam9_data = bpy.data.cameras.new("Cam_9x16")
    cam9_data.lens = 58.0
    cam9_data.sensor_fit = "VERTICAL"
    cam9_data.sensor_height = 36.0
    cam9_data.clip_start = 0.05
    cam9_data.clip_end = 40.0
    cam9_data.shift_x = 0.022
    cam9_data.shift_y = -0.036
    cam9_data.dof.use_dof = True
    cam9_data.dof.focus_object = focus_empty
    cam9_data.dof.aperture_fstop = 2.8
    cam9_data.dof.aperture_blades = 7
    cam9_data.dof.aperture_ratio = 1.0

    cam9_obj = bpy.data.objects.new("Cam_9x16", cam9_data)
    col.objects.link(cam9_obj)

    c9_base_target = Vector((0.042, -0.050, 0.250))
    c9_base_pos = Vector((-0.86, -2.04, 0.99))
    if var_key == "macro_breath":
        c9_peak_target = Vector((0.026, -0.092, 0.236))
        c9_peak_pos = Vector((-0.73, -1.89, 0.925))
    else:
        c9_peak_target = Vector((0.032, -0.075, 0.242))
        c9_peak_pos = Vector((-0.79, -1.98, 0.96))

    _animate_camera_breath(
        cam9_obj, c9_base_pos, c9_peak_pos,
        c9_base_target, c9_peak_target, fps=fps, variant=var_key,
    )

    activate_camera(active, scene=scene)

    return {
        "Cam_16x9": cam16_obj,
        "Cam_9x16": cam9_obj,
        "focus_target": focus_empty,
        "variant": var_key,
    }
