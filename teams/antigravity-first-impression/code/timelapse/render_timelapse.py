#!/usr/bin/env python3
"""
Multi-look Blender 5.2 + ffmpeg Timelapse Pipeline for `timelapse-16x9.mp4`.

Produces a 45-90s 1920x1080 30fps silent breakdown film showing the scene built from
`0001-empty.blend` through blockout, modeling, materials, lighting experiments,
camera composition, animation/fixes, and final Cycles reveal — well under the 15-min GPU limit.

Two clean execution stages (respecting the shared GPU queue!):
  1. Generate / edit manifest (CPU, instant):
       python3 timelapse/render_timelapse.py --generate-manifest [--preset test10s|final]
  2. Render Blender segments (MUST run via scripts/gpu_render.py --bucket timelapse):
       python3 scripts/gpu_render.py --bucket timelapse --label "tl-render" -- \
         blender -b --python timelapse/render_timelapse.py -- \
         --render --manifest timelapse/manifest.json --work-dir timelapse/frames
  3. Compose wipes, crossfades, external final frames & encode MP4 (CPU, instant):
       python3 timelapse/render_timelapse.py --compose \
         --manifest timelapse/manifest.json --work-dir timelapse/frames \
         --out timelapse-16x9.mp4

Manifest segment schema (`timelapse/manifest.json`):
  {
    "fps": 30,
    "width": 1920,
    "height": 1080,
    "orbit": {
      "target": [0.0, 0.0, 0.35],
      "radius": 2.4,
      "elevation_deg": 24.0,
      "lens_mm": 42.0
    },
    "segments": [
      {
        "id": "s01",
        "step": "0001-empty.blend",
        "mode": "orbit",             # orbit | scene_cam | wipe | anim_clip | external_clip
        "look": "wireframe",         # wireframe | clay_wire | clay | eevee_mat | eevee_lit | cycles_still
        "look_b": "eevee_mat",       # only used when mode == "wipe"
        "step_b": null,              # optional second .blend for wipe (e.g. light A vs light B!)
        "duration_s": 1.5,
        "render_frames": 15,         # <= duration_s*fps; smoothly held/stepped or 1:1 if equal
        "orbit_deg": [25.0, 32.0],   # azimuth sweep for orbit mode
        "scene_frame": 1,            # scene frame for static looks, or [start, end] for anim_clip
        "camera_name": "Camera_16x9",# preferred camera for scene_cam / frustum visualization
        "show_grid": true,           # inject clean studio floor grid
        "show_cam_prop": true,       # inject visible 3D cinema camera + frustum at scene camera
        "crossfade_s": 0.2,          # fade in from previous segment
        "wipe_angle_deg": 18.0,      # diagonal wipe angle for mode == "wipe"
        "external_dir": "",          # for mode == "external_clip" (PNG sequence or MP4)
        "external_file": "",         # single image or MP4 for external_clip / wipe target
        "note": "Empty Blender scene initialized"
      }
    ]
  }
"""
import argparse
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEPS_DIR = os.path.join(ROOT, "timelapse", "steps")
STEPS_MD = os.path.join(ROOT, "timelapse", "steps.md")
DEFAULT_MANIFEST = os.path.join(ROOT, "timelapse", "manifest.json")
DEFAULT_WORK_DIR = os.path.join(ROOT, "timelapse", "frames")
DEFAULT_OUT = os.path.join(ROOT, "timelapse-16x9.mp4")


# ---------------------------------------------------------------------------
# Manifest generation (CPU)
# ---------------------------------------------------------------------------

def parse_steps_table():
    rows = []
    md_desc = {}
    if os.path.exists(STEPS_MD):
        with open(STEPS_MD) as f:
            for line in f:
                m = re.match(r"^\|\s*(\d+)\s*\|\s*`([^`]+)`\s*\|\s*([^|]+)\|\s*([^|]+)\|", line.strip())
                if m:
                    md_desc[m.group(2).strip()] = (m.group(3).strip(), m.group(4).strip())

    for path in sorted(glob.glob(os.path.join(STEPS_DIR, "*.blend"))):
        fname = os.path.basename(path)
        ts, desc = md_desc.get(fname, ("", fname))
        rows.append({"file": fname, "time": ts, "note": desc})
    return rows


def infer_look(fname, idx, total):
    low = fname.lower()
    if "empty" in low or idx == 0:
        return "wireframe", "orbit", True
    # Check late-stage keywords FIRST (e.g. hero-animated, lighting-look-a, look-a-v2, cameras-composed)
    if any(k in low for k in ("anim", "motion", "rig", "phys", "loop", "polish", "final")):
        return "eevee_lit", "scene_cam", False
    if any(k in low for k in ("light", "look-", "hdri", "mood")):
        return "eevee_lit", "scene_cam", False
    if any(k in low for k in ("cam", "comp")):
        return "eevee_mat", "orbit", False
    if any(k in low for k in ("mat", "shader", "tex", "uv", "lookdev")):
        return "eevee_mat", "orbit", False
    if any(k in low for k in ("block", "layout", "proxy", "rough-geo", "grid", "workbench")):
        return "clay_wire", "orbit", True
    if any(k in low for k in ("model", "hero", "frame", "gear", "wheel", "loom", "press", "env", "prop", "room", "table", "cabinet", "dust", "plate", "roller", "platen", "gripper")):
        return "clay", "orbit", False
    frac = idx / max(1, total - 1)
    if frac < 0.25:
        return "clay_wire", "orbit", True
    if frac < 0.55:
        return "clay", "orbit", False
    if frac < 0.75:
        return "eevee_mat", "orbit", False
    return "eevee_lit", "scene_cam", False


def generate_manifest(preset="final", out_path=DEFAULT_MANIFEST, target_s=None):
    rows = parse_steps_table()
    if not rows:
        raise RuntimeError(f"No .blend files found in {STEPS_DIR}")

    fps = 30
    # Room-safe front-left -> front-right workshop overview arc (strictly inside window_wall_x=-1.55, back_wall_y=+1.25!)
    orbit_cfg = {
        "target": [0.0, -0.02, 0.28],
        "radius": 1.55,
        "elevation_deg": 25.0,
        "lens_mm": 40.0,
    }

    if preset == "test10s":
        # Curate a punchy ~10.5s showcase proving EVERY timelapse look (wireframe -> clay_wire -> clay ->
        # clay->eevee_mat diagonal wipe -> animated press motion -> eevee_lit -> final Cycles wipe!)
        by_sub = lambda kw: next((r for r in rows if kw in r["file"].lower()), None)
        pick_candidates = [
            ("wireframe", "orbit",     True,  1.10, 12, "0001-empty"),
            ("clay_wire", "orbit",     False, 1.15, 12, "job-case"),
            ("clay",      "orbit",     False, 1.15, 12, "flywheel"),
            ("clay",      "orbit",     False, 1.15, 12, "ink-rollers"),
            ("wipe_mat",  "wipe",      False, 1.45,  1, "cameras-composed"),
            ("eevee_lit", "anim_clip", False, 1.85, 22, "hero-animated"),
            ("wipe_cyc",  "wipe",      False, 1.55,  1, "look-a-v2"),
            ("ext_final", "external_clip", False, 1.30, 0, "look-a-v2"),
        ]
        # Fallback if a specific slug isn't present yet
        look_a_still = os.path.join("progress", "look-a-v2-16x9.png")
        has_cycles_still = os.path.exists(os.path.join(ROOT, look_a_still))

        segments = []
        az = -42.0
        az_inc = 13.0
        seg_num = 0
        for kind, mode, show_grid, dur, r_frames, kw in pick_candidates:
            row = by_sub(kw)
            if row is None:
                continue
            if kind == "ext_final" and not has_cycles_still:
                continue
            seg_num += 1
            sid = f"s{seg_num:02d}"
            if kind == "wipe_mat":
                segments.append({
                    "id": sid,
                    "step": row["file"],
                    "mode": "wipe",
                    "wipe_camera": "orbit",
                    "look": "clay",
                    "look_b": "eevee_mat",
                    "step_b": None,
                    "duration_s": dur,
                    "render_frames": 1,
                    "orbit_deg": [round(az, 1), round(az, 1)],
                    "scene_frame": 1,
                    "camera_name": "Cam_16x9",
                    "show_grid": False,
                    "show_cam_prop": True,
                    "crossfade_s": 0.15,
                    "wipe_angle_deg": 18.0,
                    "note": row["note"],
                })
            elif kind == "wipe_cyc":
                seg = {
                    "id": sid,
                    "step": row["file"],
                    "mode": "wipe" if has_cycles_still else "scene_cam",
                    "wipe_camera": "scene_cam",
                    "look": "eevee_lit",
                    "look_b": "cycles_still",
                    "external_file": look_a_still if has_cycles_still else "",
                    "duration_s": dur,
                    "render_frames": 1,
                    "scene_frame": 235,
                    "camera_name": "Cam_16x9",
                    "show_grid": False,
                    "show_cam_prop": False,
                    "crossfade_s": 0.15,
                    "wipe_angle_deg": 18.0,
                    "note": "Wipe from EEVEE preview into finished Look A v2 Cycles Metal render.",
                }
                segments.append(seg)
            elif kind == "ext_final":
                segments.append({
                    "id": sid,
                    "step": look_a_still,
                    "mode": "external_clip",
                    "look": "cycles_final",
                    "external_file": look_a_still,
                    "duration_s": dur,
                    "render_frames": 0,
                    "crossfade_s": 0.0,
                    "note": "Finished Look A v2 Cycles beauty hold.",
                })
            elif mode == "anim_clip":
                segments.append({
                    "id": sid,
                    "step": row["file"],
                    "mode": "anim_clip",
                    "look": "eevee_lit",
                    "duration_s": dur,
                    "render_frames": r_frames,
                    "scene_frame": [145, 245],  # Platen slams into impression & peels open into sunbeam!
                    "camera_name": "Cam_16x9",
                    "show_grid": False,
                    "show_cam_prop": False,
                    "crossfade_s": 0.15,
                    "note": row["note"],
                })
            else:
                segments.append({
                    "id": sid,
                    "step": row["file"],
                    "mode": mode,
                    "look": kind,
                    "duration_s": dur,
                    "render_frames": r_frames,
                    "orbit_deg": [round(az, 1), round(az + az_inc, 1)],
                    "scene_frame": 1,
                    "camera_name": "Cam_16x9",
                    "show_grid": show_grid,
                    "show_cam_prop": (mode == "orbit"),
                    "crossfade_s": 0.15 if seg_num > 1 else 0.0,
                    "note": row["note"],
                })
                az += az_inc
    else:
        target_total_s = target_s or 64.0
        chosen = rows
        n = len(chosen)
        per_step = max(0.7, min(2.4, target_total_s / max(1, n)))
        segments = []
        az = -44.0
        az_step = 62.0 / max(1, n)  # smooth room-safe sweep from -44 deg to +18 deg!
        prev_look = None
        for i, row in enumerate(chosen):
            look, mode, show_grid = infer_look(row["file"], i, n)
            dur = round(per_step, 2)
            seg_id = f"s{i+1:02d}"
            if prev_look in ("clay", "clay_wire") and look == "eevee_mat" and i > 0:
                # Wider camera-reveal shot on cameras-composed so the 3D scene camera frustum stands clearly in workshop!
                is_cam_step = "cam" in row["file"].lower()
                seg = {
                    "id": seg_id,
                    "step": row["file"],
                    "mode": "wipe",
                    "wipe_camera": "orbit",
                    "look": prev_look,
                    "look_b": "eevee_mat",
                    "step_b": None,
                    "duration_s": round(max(1.5, dur), 2),
                    "render_frames": 1,
                    "orbit_deg": [-35.0, -35.0] if is_cam_step else [round(az, 1), round(az, 1)],
                    "orbit_radius": 1.76 if is_cam_step else orbit_cfg["radius"],
                    "scene_frame": 1,
                    "camera_name": "Cam_16x9",
                    "show_grid": False,
                    "show_cam_prop": True,
                    "crossfade_s": 0.15,
                    "wipe_angle_deg": 18.0,
                    "note": row["note"],
                }
            else:
                if mode == "orbit":
                    r_frames = max(6, int(round(dur * (15 if look in ("wireframe", "clay", "clay_wire") else 10))))
                else:
                    r_frames = 1
                seg = {
                    "id": seg_id,
                    "step": row["file"],
                    "mode": mode,
                    "look": look,
                    "duration_s": dur,
                    "render_frames": r_frames,
                    "orbit_deg": [round(az, 1), round(az + az_step, 1)],
                    "scene_frame": 1,
                    "camera_name": "Cam_16x9",
                    "show_grid": show_grid,
                    "show_cam_prop": (mode == "orbit"),
                    "crossfade_s": 0.15 if i > 0 else 0.0,
                    "note": row["note"],
                }
                if mode == "orbit":
                    az += az_step
            segments.append(seg)
            prev_look = look

    manifest = {
        "fps": fps,
        "width": 1920,
        "height": 1080,
        "orbit": orbit_cfg,
        "eevee_samples": 16 if preset == "test10s" else 24,
        "segments": segments,
    }
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(manifest, f, indent=2)

    est_total = sum(s["duration_s"] for s in segments)
    est_gpu_frames = sum(
        ((1 if s.get("external_file") else 2) * s["render_frames"] if s["mode"] == "wipe" else s["render_frames"])
        for s in segments
        if s["mode"] != "external_clip"
    )
    print(f"[timelapse] Wrote {out_path}: {len(segments)} segments, ~{est_total:.1f}s runtime, {est_gpu_frames} GPU frames.")
    return manifest


# ---------------------------------------------------------------------------
# Blender 5.2 Renderer (runs inside `blender -b --python ...`)
# ---------------------------------------------------------------------------

def _ensure_collection(name):
    import bpy
    if name in bpy.data.collections:
        col = bpy.data.collections[name]
    else:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _create_studio_grid(col, size=5.0, cells=20):
    import bpy, bmesh
    mesh = bpy.data.meshes.new("_TL_GridMesh")
    bm = bmesh.new()
    half = size * 0.5
    step = size / cells
    # Thin raised grid bars so they render cleanly in Workbench + EEVEE without needing viewport overlays
    w_minor = 0.0022
    w_major = 0.0045
    for i in range(cells + 1):
        pos = -half + i * step
        w = w_major if (i % 5 == 0) else w_minor
        # Line along X
        v1 = bm.verts.new((-half, pos - w, 0.0005))
        v2 = bm.verts.new((half, pos - w, 0.0005))
        v3 = bm.verts.new((half, pos + w, 0.0005))
        v4 = bm.verts.new((-half, pos + w, 0.0005))
        bm.faces.new((v1, v2, v3, v4))
        # Line along Y
        u1 = bm.verts.new((pos - w, -half, 0.0005))
        u2 = bm.verts.new((pos + w, -half, 0.0005))
        u3 = bm.verts.new((pos + w, half, 0.0005))
        u4 = bm.verts.new((pos - w, half, 0.0005))
        bm.faces.new((u1, u2, u3, u4))
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("_TL_StudioGrid", mesh)
    col.objects.link(obj)
    mat = bpy.data.materials.new("_TL_GridMat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.34, 0.39, 0.48, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.8
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (0.28, 0.34, 0.44, 1.0)
            bsdf.inputs["Emission Strength"].default_value = 0.4
    mat.diffuse_color = (0.35, 0.41, 0.50, 1.0)
    obj.data.materials.append(mat)
    obj.color = (0.35, 0.41, 0.50, 1.0)
    return obj


def _create_camera_frustum_prop(col, target_cam):
    """Build a crisp sleek 3D camera body + wire frustum cone at target_cam's transform."""
    import bpy, bmesh
    from mathutils import Vector

    if target_cam is None:
        return []

    created = []
    # 1. Camera body + lens barrel (in camera local space: camera looks down -Z, up +Y)
    body_mesh = bpy.data.meshes.new("_TL_CamBodyMesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 0.14
        v.co.y *= 0.10
        v.co.z = v.co.z * 0.18 + 0.09  # behind sensor plane
    # Lens cone protruding along -Z
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=20,
        radius1=0.042, radius2=0.056, depth=0.09
    )
    for v in ret["verts"]:
        v.co.z -= 0.045
    bm.to_mesh(body_mesh)
    bm.free()

    body_obj = bpy.data.objects.new("_TL_CamBodyProp", body_mesh)
    body_obj.matrix_world = target_cam.matrix_world.copy()
    col.objects.link(body_obj)

    mat_body = bpy.data.materials.new("_TL_CamBodyMat")
    mat_body.use_nodes = True
    bsdf = mat_body.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.09, 0.10, 0.12, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.7
        bsdf.inputs["Roughness"].default_value = 0.35
    mat_body.diffuse_color = (0.12, 0.13, 0.16, 1.0)
    body_obj.data.materials.append(mat_body)
    body_obj.color = (0.12, 0.13, 0.16, 1.0)
    created.append(body_obj)

    # 2. Frustum wireframe struts (4 rays + near/far frame rectangles)
    fr_mesh = bpy.data.meshes.new("_TL_CamFrustumMesh")
    bm = bmesh.new()
    cam_data = target_cam.data
    lens = max(12.0, getattr(cam_data, "lens", 50.0))
    sw = max(10.0, getattr(cam_data, "sensor_width", 36.0))
    half_x = (sw * 0.5) / lens
    half_y = half_x * (9.0 / 16.0)
    d_near = 0.12
    d_far = 1.35

    corners_n = [
        Vector((-half_x * d_near, -half_y * d_near, -d_near)),
        Vector(( half_x * d_near, -half_y * d_near, -d_near)),
        Vector(( half_x * d_near,  half_y * d_near, -d_near)),
        Vector((-half_x * d_near,  half_y * d_near, -d_near)),
    ]
    corners_f = [
        Vector((-half_x * d_far, -half_y * d_far, -d_far)),
        Vector(( half_x * d_far, -half_y * d_far, -d_far)),
        Vector(( half_x * d_far,  half_y * d_far, -d_far)),
        Vector((-half_x * d_far,  half_y * d_far, -d_far)),
    ]

    def add_strut(p0, p1, radius=0.0040):
        vec = p1 - p0
        length = vec.length
        if length < 1e-6:
            return
        mid = (p0 + p1) * 0.5
        q = Vector((0, 0, 1)).rotation_difference(vec.normalized())
        mat = q.to_matrix().to_4x4()
        mat.translation = mid
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=6,
            radius1=radius, radius2=radius, depth=length, matrix=mat
        )

    for k in range(4):
        add_strut(corners_n[k], corners_f[k], 0.0038)
        add_strut(corners_f[k], corners_f[(k + 1) % 4], 0.0044)
        add_strut(corners_n[k], corners_n[(k + 1) % 4], 0.0030)

    bm.to_mesh(fr_mesh)
    bm.free()

    fr_obj = bpy.data.objects.new("_TL_CamFrustumProp", fr_mesh)
    fr_obj.matrix_world = target_cam.matrix_world.copy()
    col.objects.link(fr_obj)

    mat_fr = bpy.data.materials.new("_TL_CamFrustumMat")
    mat_fr.use_nodes = True
    bsdf_f = mat_fr.node_tree.nodes.get("Principled BSDF")
    if bsdf_f:
        bsdf_f.inputs["Base Color"].default_value = (0.95, 0.62, 0.20, 1.0)
        if "Emission Color" in bsdf_f.inputs:
            bsdf_f.inputs["Emission Color"].default_value = (0.98, 0.64, 0.22, 1.0)
            bsdf_f.inputs["Emission Strength"].default_value = 1.6
    mat_fr.diffuse_color = (0.95, 0.62, 0.20, 1.0)
    fr_obj.data.materials.append(mat_fr)
    fr_obj.color = (0.95, 0.62, 0.20, 1.0)
    created.append(fr_obj)
    return created


def _create_orbit_camera(col, lens_mm=42.0):
    import bpy
    cam_data = bpy.data.cameras.new("_TL_OrbitCamData")
    cam_data.lens = lens_mm
    cam_data.clip_start = 0.02
    cam_data.clip_end = 500.0
    cam_obj = bpy.data.objects.new("_TL_OrbitCam", cam_data)
    col.objects.link(cam_obj)
    return cam_obj


def _position_orbit_camera(cam_obj, target, radius, elev_deg, azim_deg):
    from mathutils import Vector
    t = Vector(target)
    el = math.radians(elev_deg)
    az = math.radians(azim_deg)
    horiz = radius * math.cos(el)
    pos = Vector((
        t.x + horiz * math.sin(az),
        t.y - horiz * math.cos(az),
        t.z + radius * math.sin(el),
    ))
    cam_obj.location = pos
    direction = (t - pos).normalized()
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()


def _find_scene_camera(preferred_name):
    import bpy
    candidates = [preferred_name, "Cam_16x9", "Camera_16x9", "Cam_9x16", "Camera_9x16"]
    for cname in candidates:
        if cname and cname in bpy.data.objects:
            obj = bpy.data.objects[cname]
            if obj.type == 'CAMERA':
                return obj
    if bpy.context.scene.camera and not bpy.context.scene.camera.name.startswith("_TL_"):
        return bpy.context.scene.camera
    for obj in bpy.data.objects:
        if obj.type == 'CAMERA' and not obj.name.startswith("_TL_"):
            return obj
    return None


def _apply_wireframe_modifiers(replace_solid=False, thickness=0.0026):
    import bpy
    added = []
    # Material for wire edges
    wire_mat = bpy.data.materials.get("_TL_WireMat")
    if wire_mat is None:
        wire_mat = bpy.data.materials.new("_TL_WireMat")
        wire_mat.use_nodes = True
        bsdf = wire_mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            c = (0.48, 0.72, 0.96, 1.0) if replace_solid else (0.14, 0.16, 0.20, 1.0)
            bsdf.inputs["Base Color"].default_value = c
            if replace_solid and "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (0.45, 0.72, 0.98, 1.0)
                bsdf.inputs["Emission Strength"].default_value = 1.4
        wire_mat.diffuse_color = (0.48, 0.72, 0.96, 1.0) if replace_solid else (0.16, 0.18, 0.22, 1.0)

    for obj in bpy.data.objects:
        if obj.type != 'MESH' or obj.hide_render or obj.name.startswith("_TL_"):
            continue
        if len(obj.data.polygons) == 0 or len(obj.data.vertices) > 120000:
            continue
        mod = obj.modifiers.new(name="_TL_WireMod", type='WIREFRAME')
        mod.thickness = thickness
        mod.use_even_offset = True
        mod.use_relative_offset = False
        mod.use_replace = replace_solid
        if not replace_solid:
            idx = len(obj.data.materials)
            obj.data.materials.append(wire_mat)
            mod.material_offset = idx
        else:
            obj.data.materials.clear()
            obj.data.materials.append(wire_mat)
        added.append((obj, mod))
    return added


def _setup_look(look, eevee_samples=24):
    import bpy
    scene = bpy.context.scene
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.film_transparent = False
    scene.use_nodes = False  # bypass heavy scene compositors during timelapse working looks

    if look in ("wireframe", "clay_wire", "clay"):
        scene.render.engine = 'BLENDER_WORKBENCH'
        sh = scene.display.shading
        sh.type = 'SOLID'
        sh.background_type = 'VIEWPORT'
        sh.use_dof = False

        if look == "wireframe":
            sh.light = 'FLAT'
            sh.color_type = 'MATERIAL'
            sh.background_color = (0.075, 0.088, 0.115)
            sh.show_shadows = False
            sh.show_cavity = False
            sh.show_object_outline = False
            _apply_wireframe_modifiers(replace_solid=True, thickness=0.0028)
        elif look == "clay_wire":
            sh.light = 'STUDIO'
            sh.studio_light = 'basic.sl'
            sh.color_type = 'MATERIAL'
            sh.background_color = (0.105, 0.115, 0.138)
            sh.show_shadows = True
            sh.shadow_intensity = 0.42
            sh.show_cavity = True
            sh.cavity_type = 'BOTH'
            sh.cavity_ridge_factor = 0.85
            sh.cavity_valley_factor = 0.95
            sh.show_object_outline = True
            sh.object_outline_color = (0.04, 0.05, 0.07)
            # Assign uniform warm putty clay to non-_TL_ meshes before adding thin wire overlay
            clay_mat = bpy.data.materials.new("_TL_PuttyClay")
            clay_mat.diffuse_color = (0.76, 0.73, 0.69, 1.0)
            for obj in bpy.data.objects:
                if obj.type == 'MESH' and not obj.name.startswith("_TL_"):
                    obj.data.materials.clear()
                    obj.data.materials.append(clay_mat)
            _apply_wireframe_modifiers(replace_solid=False, thickness=0.0016)
        else:  # clay
            sh.light = 'STUDIO'
            sh.studio_light = 'basic.sl'
            sh.color_type = 'OBJECT'
            sh.background_color = (0.11, 0.12, 0.145)
            sh.show_shadows = True
            sh.shadow_intensity = 0.48
            sh.show_cavity = True
            sh.cavity_type = 'BOTH'
            sh.cavity_ridge_factor = 1.0
            sh.cavity_valley_factor = 1.15
            sh.show_specular_highlight = True
            sh.show_object_outline = True
            sh.object_outline_color = (0.05, 0.06, 0.08)
            # Subtle warm-clay value differentiation per object so parts read cleanly!
            for idx, obj in enumerate(bpy.data.objects):
                if obj.type == 'MESH' and not obj.name.startswith("_TL_"):
                    v = 0.68 + ((idx * 37) % 19) * 0.009
                    obj.color = (v * 1.02, v * 0.98, v * 0.93, 1.0)

        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
        scene.view_settings.exposure = 0.0

    elif look in ("eevee_mat", "eevee_lit"):
        scene.render.engine = 'BLENDER_EEVEE'
        scene.eevee.taa_render_samples = eevee_samples
        scene.eevee.use_shadows = True
        scene.eevee.use_raytracing = True

        if look == "eevee_mat":
            # Neutral bright studio dome + 3-point soft area lights so materials read cleanly even before lighting!
            world = bpy.data.worlds.new("_TL_StudioWorld")
            world.use_nodes = True
            bg = world.node_tree.nodes.get("Background")
            if bg:
                bg.inputs["Color"].default_value = (0.28, 0.30, 0.34, 1.0)
                bg.inputs["Strength"].default_value = 1.1
            scene.world = world
            col = _ensure_collection("_TL_Temp")
            for name, loc, energy, size, col_rgb in [
                ("_TL_Key",  (-0.95, -1.05, 1.65), 110.0, 1.2, (1.0, 0.96, 0.90)),
                ("_TL_Fill", ( 1.05, -1.00, 1.45),  65.0, 1.4, (0.86, 0.92, 1.0)),
                ("_TL_Rim",  ( 0.05,  0.75, 1.80),  85.0, 1.1, (1.0, 0.95, 0.88)),
            ]:
                ld = bpy.data.lights.new(name, type='AREA')
                ld.energy = energy
                ld.size = size
                ld.color = col_rgb
                lo = bpy.data.objects.new(name, ld)
                lo.location = loc
                from mathutils import Vector
                lo.rotation_euler = (Vector((0, 0, 0.35)) - Vector(loc)).normalized().to_track_quat('-Z', 'Y').to_euler()
                col.objects.link(lo)
            # Hide existing un-tuned scene lights during pure material preview
            for obj in bpy.data.objects:
                if obj.type == 'LIGHT' and not obj.name.startswith("_TL_"):
                    obj.hide_render = True

        try:
            scene.view_settings.view_transform = 'AgX'
        except Exception:
            pass

    elif look == "cycles_still":
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'GPU'
        scene.cycles.samples = 48
        scene.cycles.use_denoising = True
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.refresh_devices()
        for d in prefs.devices:
            d.use = (d.type == 'METAL')


def _render_pass(step_file, look, seg, orbit_cfg, width, height, eevee_samples, out_prefix):
    import bpy
    step_path = step_file if os.path.isabs(step_file) else os.path.join(STEPS_DIR, step_file)
    bpy.ops.wm.open_mainfile(filepath=step_path)
    scene = bpy.context.scene
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100

    tl_col = _ensure_collection("_TL_Temp")
    scene_cam = _find_scene_camera(seg.get("camera_name", "Camera_16x9"))

    if seg.get("show_grid", False):
        _create_studio_grid(tl_col)

    mode = seg["mode"]
    use_orbit = (mode == "orbit") or (mode == "wipe" and seg.get("wipe_camera", "orbit") == "orbit")
    if mode in ("scene_cam", "anim_clip") or (mode == "wipe" and seg.get("wipe_camera") == "scene_cam"):
        use_orbit = False

    if use_orbit and seg.get("show_cam_prop", True) and scene_cam is not None:
        _create_camera_frustum_prop(tl_col, scene_cam)

    _setup_look(look, eevee_samples=eevee_samples)

    if use_orbit or scene_cam is None:
        cam = _create_orbit_camera(tl_col, lens_mm=float(seg.get("orbit_lens_mm", orbit_cfg.get("lens_mm", 42.0))))
        scene.camera = cam
    else:
        scene.camera = scene_cam

    # Determine frames to render
    n_frames = max(1, int(seg.get("render_frames", 1)))
    target = seg.get("orbit_target", orbit_cfg.get("target", [0.0, 0.0, 0.35]))
    radius = seg.get("orbit_radius", orbit_cfg.get("radius", 2.4))
    elev = seg.get("orbit_elevation_deg", orbit_cfg.get("elevation_deg", 24.0))
    az0, az1 = seg.get("orbit_deg", [30.0, 35.0])

    sframe = seg.get("scene_frame", 1)
    if isinstance(sframe, list) and len(sframe) == 2:
        sf0, sf1 = int(sframe[0]), int(sframe[1])
    else:
        sf0 = sf1 = int(sframe)

    rendered = []
    for k in range(n_frames):
        t = 0.0 if n_frames == 1 else (k / (n_frames - 1))
        cur_sf = int(round(sf0 + (sf1 - sf0) * t))
        scene.frame_set(cur_sf)
        if use_orbit or scene_cam is None:
            az = az0 + (az1 - az0) * t
            _position_orbit_camera(scene.camera, target, radius, elev, az)
        out_png = f"{out_prefix}_{k:04d}.png"
        scene.render.filepath = out_png
        bpy.ops.render.render(write_still=True)
        rendered.append(out_png)
    return rendered


def run_blender_render(manifest_path, work_dir, only_seg=None):
    with open(manifest_path) as f:
        manifest = json.load(f)

    os.makedirs(work_dir, exist_ok=True)
    w = manifest.get("width", 1920)
    h = manifest.get("height", 1080)
    orbit_cfg = manifest.get("orbit", {})
    eevee_samples = manifest.get("eevee_samples", 24)

    only_set = None
    if only_seg:
        only_set = {x.strip() for x in only_seg.split(",") if x.strip()}

    for seg in manifest["segments"]:
        sid = seg["id"]
        if only_set is not None and sid not in only_set:
            continue
        mode = seg["mode"]
        if mode == "external_clip":
            print(f"[timelapse] Skipping Blender render for external_clip {sid}")
            continue

        seg_dir = os.path.join(work_dir, sid)
        if os.path.exists(seg_dir):
            shutil.rmtree(seg_dir)
        os.makedirs(seg_dir, exist_ok=True)
        print(f"[timelapse] Rendering {sid}: step={seg['step']} mode={mode} look={seg['look']} frames={seg.get('render_frames',1)}", flush=True)

        if mode == "wipe":
            _render_pass(seg["step"], seg["look"], seg, orbit_cfg, w, h, eevee_samples, os.path.join(seg_dir, "a"))
            if seg.get("external_file") or seg.get("external_dir"):
                # Wipe into an existing external Cycles still/frame -> 0 extra GPU for side B!
                src_desc = seg.get("external_file") or f"{seg.get('external_dir')}[{seg.get('external_index', 0)}]"
                print(f"[timelapse] Wipe side B uses external source: {src_desc}")
            else:
                step_b = seg.get("step_b") or seg["step"]
                look_b = seg.get("look_b") or "eevee_lit"
                _render_pass(step_b, look_b, seg, orbit_cfg, w, h, eevee_samples, os.path.join(seg_dir, "b"))
        else:
            _render_pass(seg["step"], seg["look"], seg, orbit_cfg, w, h, eevee_samples, os.path.join(seg_dir, "f"))


# ---------------------------------------------------------------------------
# CPU Compositor & FFmpeg Encoder (wipes, crossfades, exact VO cue table)
# ---------------------------------------------------------------------------

def _load_rgb(path, w, h):
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if im.size != (w, h):
        im = im.resize((w, h), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32)


def _diagonal_wipe(img_a, img_b, progress, angle_deg=18.0):
    """Smooth anti-aliased diagonal VFX breakdown wipe with subtle bright hairline."""
    import numpy as np
    h, w, _ = img_a.shape
    # Smoothstep easing
    p = progress * progress * (3.0 - 2.0 * progress)
    rad = math.radians(angle_deg)
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    # Projection along wipe normal, normalized cleanly to [0, 1] for any angle (positive or negative)
    proj = xs * math.cos(rad) + ys * math.sin(rad)
    p_min = float(proj.min())
    p_max = float(proj.max())
    proj = (proj - p_min) / max(1e-6, p_max - p_min)
    edge = -0.02 + p * 1.04
    # Mask: 1 where B is revealed (proj < edge)
    dist = edge - proj
    feather = 0.0035
    mask = np.clip((dist + feather) / (2.0 * feather), 0.0, 1.0)[:, :, None]
    out = img_a * (1.0 - mask) + img_b * mask
    # Crisp subtle warm-white 2px breakdown divider line
    line = np.exp(-((dist / 0.0018) ** 2))[:, :, None]
    line_col = np.array([[[245.0, 232.0, 205.0]]], dtype=np.float32)
    out = out * (1.0 - 0.75 * line) + line_col * (0.75 * line)
    return np.clip(out, 0.0, 255.0)


def run_compose(manifest_path, work_dir, out_mp4, final_frames_dir=None):
    import numpy as np
    from PIL import Image

    with open(manifest_path) as f:
        manifest = json.load(f)

    if final_frames_dir:
        for seg in manifest["segments"]:
            if seg.get("external_dir"):
                seg["external_dir"] = final_frames_dir
                if seg.get("mode") == "external_clip":
                    seg["step"] = final_frames_dir

    fps = int(manifest.get("fps", 30))
    w = int(manifest.get("width", 1920))
    h = int(manifest.get("height", 1080))
    comp_dir = os.path.join(work_dir, "_composed")
    if os.path.exists(comp_dir):
        shutil.rmtree(comp_dir)
    os.makedirs(comp_dir, exist_ok=True)

    # First materialize each segment into a list of RGB numpy arrays (lazy-indexed by path/generator)
    seg_specs = []
    for seg in manifest["segments"]:
        sid = seg["id"]
        mode = seg["mode"]
        dur_frames = max(1, int(round(seg["duration_s"] * fps)))
        xfade_frames = int(round(seg.get("crossfade_s", 0.0) * fps))
        seg_dir = os.path.join(work_dir, sid)

        if mode == "wipe":
            a_files = sorted(glob.glob(os.path.join(seg_dir, "a_*.png")))
            if seg.get("external_dir"):
                ext_d = seg["external_dir"]
                if not os.path.isabs(ext_d):
                    ext_d = os.path.join(ROOT, ext_d)
                dir_pngs = sorted(glob.glob(os.path.join(ext_d, "*.png")))
                if not dir_pngs:
                    raise RuntimeError(f"Missing external_dir PNGs for wipe {sid} in {ext_d}")
                idx_b = int(seg.get("external_index", 0)) % len(dir_pngs)
                b_files = [dir_pngs[idx_b]]
            elif seg.get("external_file"):
                ext_p = seg["external_file"]
                if not os.path.isabs(ext_p):
                    ext_p = os.path.join(ROOT, ext_p)
                b_files = [ext_p]
            else:
                b_files = sorted(glob.glob(os.path.join(seg_dir, "b_*.png")))
            if not a_files or not b_files:
                raise RuntimeError(f"Missing rendered wipe frames for {sid} in {seg_dir}")
            seg_specs.append({
                "seg": seg, "kind": "wipe", "a_files": a_files, "b_files": b_files,
                "n_frames": dur_frames, "xfade": xfade_frames,
                "angle": float(seg.get("wipe_angle_deg", 18.0)),
            })
        elif mode == "external_clip":
            ext_dir = seg.get("external_dir", "")
            ext_file = seg.get("external_file", "")
            if ext_dir:
                p = ext_dir if os.path.isabs(ext_dir) else os.path.join(ROOT, ext_dir)
                files = sorted(glob.glob(os.path.join(p, "*.png")))
                if not files:
                    raise RuntimeError(f"external_clip {sid} found 0 PNGs in {p}")
            elif ext_file:
                p = ext_file if os.path.isabs(ext_file) else os.path.join(ROOT, ext_file)
                files = [p]
            else:
                raise RuntimeError(f"external_clip {sid} missing external_dir/external_file")
            seg_specs.append({
                "seg": seg, "kind": "frames", "files": files,
                "n_frames": dur_frames, "xfade": xfade_frames,
                "playback_mode": seg.get("playback_mode", "stretch"),
                "start_index": int(seg.get("start_index", 0)),
            })
        else:
            files = sorted(glob.glob(os.path.join(seg_dir, "f_*.png")))
            if not files:
                raise RuntimeError(f"Missing rendered frames for {sid} in {seg_dir}")
            seg_specs.append({
                "seg": seg, "kind": "frames", "files": files,
                "n_frames": dur_frames, "xfade": xfade_frames,
                "playback_mode": "stretch", "start_index": 0,
            })

    cache = {}
    def get_img(path):
        if path not in cache:
            if len(cache) > 12:
                cache.clear()
            cache[path] = _load_rgb(path, w, h)
        return cache[path]

    def sample_seg_frame(spec, local_idx):
        n = spec["n_frames"]
        t = 0.0 if n <= 1 else (local_idx / (n - 1))
        if spec["kind"] == "frames":
            files = spec["files"]
            if spec.get("playback_mode") == "realtime_loop" and len(files) > 1:
                idx = (spec.get("start_index", 0) + local_idx) % len(files)
            else:
                idx = min(len(files) - 1, int(round(t * (len(files) - 1))))
            return get_img(files[idx])
        else:
            af, bf = spec["a_files"], spec["b_files"]
            ia = min(len(af) - 1, int(round(t * (len(af) - 1))))
            ib = min(len(bf) - 1, int(round(t * (len(bf) - 1))))
            # Hold 12% on A, wipe across 76%, hold 12% on B for crisp readability
            wt = max(0.0, min(1.0, (t - 0.12) / 0.76))
            return _diagonal_wipe(get_img(af[ia]), get_img(bf[ib]), wt, spec["angle"])

    # Emit composed PNG timeline with crossfades + build exact VO cue sheet
    out_idx = 0
    cue_lines = []
    # Track exact frames written by previous segment for clean overlap blending
    prev_tail = []

    for s_i, spec in enumerate(seg_specs):
        n = spec["n_frames"]
        xf = min(spec["xfade"], len(prev_tail), n // 2) if s_i > 0 else 0
        start_frame = out_idx - xf

        if xf > 0:
            # Overwrite last `xf` frames in comp_dir with smooth blend
            for k in range(xf):
                alpha = (k + 1) / (xf + 1)
                frame_a = prev_tail[len(prev_tail) - xf + k]
                frame_b = sample_seg_frame(spec, k)
                blended = frame_a * (1.0 - alpha) + frame_b * alpha
                f_idx = start_frame + k
                Image.fromarray(blended.astype(np.uint8)).save(os.path.join(comp_dir, f"frame_{f_idx:05d}.png"))

        new_tail = []
        keep_tail = min(n, int(round(0.5 * fps)))
        for k in range(xf, n):
            img = sample_seg_frame(spec, k)
            Image.fromarray(img.astype(np.uint8)).save(os.path.join(comp_dir, f"frame_{out_idx:05d}.png"))
            out_idx += 1
            if k >= n - keep_tail:
                new_tail.append(img.copy())
        if len(new_tail) == 0:
            new_tail.append(sample_seg_frame(spec, n - 1).copy())
        prev_tail = new_tail

        end_frame = out_idx
        seg = spec["seg"]
        cue_lines.append({
            "id": seg["id"],
            "step": seg.get("step", seg.get("external_dir", seg.get("external_file", ""))),
            "look": seg.get("look", "external") + (f"->{seg['look_b']}" if seg.get("mode") == "wipe" else ""),
            "start_s": round(start_frame / fps, 2),
            "end_s": round(end_frame / fps, 2),
            "note": seg.get("note", ""),
        })

    # Encode silent 1920x1080 30fps MP4 via ffmpeg
    out_abs = out_mp4 if os.path.isabs(out_mp4) else os.path.join(ROOT, out_mp4)
    os.makedirs(os.path.dirname(os.path.abspath(out_abs)), exist_ok=True)
    ff_cmd = [
        "ffmpeg", "-y", "-framerate", str(fps),
        "-i", os.path.join(comp_dir, "frame_%05d.png"),
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "10",
        "-maxrate", "30M", "-bufsize", "60M",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        out_abs,
    ]
    subprocess.run(ff_cmd, check=True)

    cue_path = os.path.join(ROOT, "timelapse", "cue_sheet.md")
    total_s = out_idx / fps
    with open(cue_path, "w") as f:
        f.write(f"# Timelapse Cue Sheet (`{os.path.basename(out_abs)}` — {total_s:.2f}s @ {fps}fps)\n\n")
        f.write("| Seg | Start | End | Look | Step | Note |\n|---|---|---|---|---|---|\n")
        for c in cue_lines:
            f.write(f"| {c['id']} | {c['start_s']:05.2f}s | {c['end_s']:05.2f}s | {c['look']} | `{c['step']}` | {c['note']} |\n")

    print(f"\n[timelapse] Encoded {out_abs} ({out_idx} frames = {total_s:.2f}s @ {fps}fps, silent).")
    print(f"[timelapse] Wrote VO timing cue sheet: {cue_path}")


def main():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]

    ap = argparse.ArgumentParser()
    ap.add_argument("--generate-manifest", action="store_true")
    ap.add_argument("--preset", choices=["test10s", "final"], default="final")
    ap.add_argument("--test-10s", action="store_true", help="Shortcut for --generate-manifest --preset test10s")
    ap.add_argument("--final", action="store_true", help="Shortcut for --generate-manifest --preset final")
    ap.add_argument("--target-s", type=float, default=None)
    ap.add_argument("--render", action="store_true", help="Run inside Blender -b to render segments")
    ap.add_argument("--only-seg", "--only-segs", "--only", dest="only_seg", type=str, default=None,
                    help="Single segment ID or comma-separated list (e.g. s01,s02,s14,s18,s28)")
    ap.add_argument("--compose", action="store_true", help="Compose wipes/crossfades and encode MP4 (CPU)")
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST)
    ap.add_argument("--work-dir", default=DEFAULT_WORK_DIR)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--final-frames-dir", "--final-frames", dest="final_frames_dir", default=None,
                    help="Optional override for external_dir on Act 4 Cycles segments during --compose")
    args = ap.parse_args(argv)

    did_action = False
    if args.test_10s:
        generate_manifest(preset="test10s", out_path=args.manifest, target_s=args.target_s)
        did_action = True
    elif args.final:
        generate_manifest(preset="final", out_path=args.manifest, target_s=args.target_s)
        did_action = True
    elif args.generate_manifest:
        generate_manifest(preset=args.preset, out_path=args.manifest, target_s=args.target_s)
        did_action = True

    if args.render:
        run_blender_render(args.manifest, args.work_dir, only_seg=args.only_seg)
        did_action = True
    if args.compose:
        run_compose(args.manifest, args.work_dir, args.out, final_frames_dir=args.final_frames_dir)
        did_action = True
    if not did_action:
        ap.print_help()


if __name__ == "__main__":
    main()
