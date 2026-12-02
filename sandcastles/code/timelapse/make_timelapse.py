#!/usr/bin/env python3
"""Timelapse generator for "Sandcastles All the Way Down" (OWNER: loop5-neon).

Reads chronologically numbered Blender snapshots in timelapse/steps/NNNN-*.blend
and their captions from timelapse/steps.md, renders cached working-look & EEVEE
stills (via Blender in background mode), and assembles timelapse-16x9.mp4
(1920x1080, 30 fps, silent, 60-80 s within 45-90 s spec; or ~10 s in --test mode).

Designed to scale cleanly to 45-100+ steps and end directly on the real 1080p
finished film frames (from renders/final/16x9/ or native 1920x1080 loop-16x9.mp4,
with graceful fallback to a Blender CAM16x9 finale burst if not yet rendered).

Two-phase pipeline so ffmpeg/Pillow NEVER hold the GPU queue:
  Phase 1 (run inside gpu.py queue):
    python3 timelapse/make_timelapse.py --render [--anim-burst 48]
  Phase 2 (local CPU, 0 GPU time):
    python3 timelapse/make_timelapse.py --assemble [--anim-burst 48] [--out timelapse-16x9.mp4]

Internal Blender worker invocation (called automatically by --render):
    blender --factory-startup -b -P timelapse/make_timelapse.py -- --blender-worker <manifest.json>
"""

import argparse
import glob
import json
import math
import os
import re
import subprocess
import sys
import time

# Detect whether we are running inside Blender or standard Python
IN_BLENDER = False
try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
STEPS_DIR = os.path.join(SCRIPT_DIR, "steps")
STEPS_MD = os.path.join(SCRIPT_DIR, "steps.md")
CACHE_DIR = os.path.join(SCRIPT_DIR, "cache")

if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import common  # pure Python


# ==============================================================================
# Step Discovery, Classification & Final Film Detection
# ==============================================================================

def _clock_to_seconds(clock_str, same_day_24h=False):
    """Parse HH:MM:SS into chronological seconds.

    Day 1 (Nov 27, 18:00..01:00): treat hours < 12 as post-midnight (+24h).
    Day 2+ (Nov 28, 04:00..23:59): same_day_24h=True keeps strict 24h order across noon!
    """
    if not clock_str:
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", clock_str.strip())
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2))
    ss = int(m.group(3) or 0)
    if (not same_day_24h) and hh < 12:
        hh += 24
    return hh * 3600 + mm * 60 + ss


def _clean_caption_and_attempt(raw_desc):
    """Strip internal filing provenance '[saved at ...]' and detect thrown-away ATTEMPT steps."""
    # Remove trailing internal filing metadata in square brackets
    desc = re.sub(r"\s*\[saved at [^\]]+\]\s*$", "", raw_desc, flags=re.IGNORECASE).strip()
    is_attempt = bool(re.match(r"^ATTEMPT\b", desc))
    attempt_badge = None
    if is_attempt:
        m = re.match(r"^ATTEMPT(?:\s+([^:]+))?\s*:\s*(.*)$", desc)
        if m:
            sub = (m.group(1) or "thrown away").strip().upper()
            attempt_badge = f"ATTEMPT  ·  {sub}"
            desc = m.group(2).strip() or desc
        else:
            attempt_badge = "ATTEMPT  ·  THROWN AWAY"
    return desc, is_attempt, attempt_badge


def parse_steps():
    """Return steps sorted by TRUE clock time in steps.md (ties -> step number), with ATTEMPT flags."""
    captions = {}
    if os.path.exists(STEPS_MD):
        with open(STEPS_MD, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                m = re.match(r"^(\d{4})\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(.+)$", line)
                if m:
                    num = int(m.group(1))
                    captions[num] = (m.group(2).strip(), m.group(3).strip(), m.group(4).strip())

    steps = []
    for path in sorted(glob.glob(os.path.join(STEPS_DIR, "*.blend"))):
        base = os.path.basename(path)
        m = re.match(r"^(\d{4})-(.+)\.blend$", base)
        if not m:
            continue
        num = int(m.group(1))
        slug = m.group(2).replace("-", " ")
        clock, who, raw_desc = captions.get(num, ("", "team", slug))
        clean_desc, is_attempt, attempt_badge = _clean_caption_and_attempt(raw_desc)
        # Three documentary acts:
        #   rev_round = 0 : Round 1 (steps 0001..0042, Nov 27)
        #   rev_round = 1 : Revision 1 (steps 0043..0056, Nov 28 04:09..08:50)
        #   rev_round = 2 : Revision 2 (steps 0057+, Nov 28 09:00+, calm lens & fine continuous sand)
        rev_round = 2 if num >= 57 else (1 if num >= 43 else 0)
        clock_sec = _clock_to_seconds(clock, same_day_24h=(rev_round >= 1))
        mtime = os.path.getmtime(path)
        steps.append({
            "num": num,
            "stem": os.path.splitext(base)[0],
            "path": path,
            "clock": clock,
            "clock_sec": clock_sec,
            "who": who,
            "raw_desc": raw_desc,
            "desc": clean_desc,
            "is_attempt": is_attempt,
            "attempt_badge": attempt_badge,
            "rev_round": rev_round,
            "is_revision": bool(rev_round >= 1),
            "mtime": mtime,
        })

    # Order strictly by act (0=Round 1, 1=Revision 1, 2=Revision 2) then TRUE clock time within act
    # (ties broken by step number); missing clock falls back to mtime.
    fallback_base = 36 * 3600
    steps.sort(key=lambda s: (
        s["rev_round"],
        s["clock_sec"] if s["clock_sec"] is not None else fallback_base + int(s["mtime"]),
        s["num"],
        s["stem"],
    ))
    return steps


def _is_ignored_obj(o):
    """Ignore hidden-from-render objects, parked TMPL_ templates, timelapse helpers, and >=8x ancestor scales."""
    if o.hide_render or o.name.startswith("TMPL_") or o.name.startswith("_TL_"):
        return True
    try:
        sx, sy, sz = o.matrix_world.to_scale()
        if max(abs(sx), abs(sy), abs(sz)) >= 7.5:
            return True
    except Exception:
        pass
    return False


def _is_full_assembled_step(step):
    """Detect full assembled animated scene steps (fable's nested courts + cameras) eligible for live motion bursts."""
    if step.get("is_attempt"):
        return False
    d = step["desc"].lower()
    who = step["who"].lower()
    num = step["num"]
    csec = step.get("clock_sec") or 0
    if who != "fable":
        return False
    if num <= 14 or "empty" in d or "stand-in" in d or "look frame" in d or "static scatter" in d or "block-in" in d:
        return False
    if step.get("rev_round", 0) == 0 and csec and csec < (19 * 3600 + 20 * 60):
        return False
    return True


def classify_step_plan(step, idx=0, total=1):
    """Chronology- and content-based render pass classification for a clear wire -> solid -> shaded -> set+PiP arc.

    Never depends on total step count so incremental caching stays 100% consistent as steps grow from 39 -> 60+.
    """
    desc_l = step["desc"].lower()
    who_l = step["who"].lower()
    num = step["num"]
    csec = step.get("clock_sec") or 0

    if num == 1 or "empty" in desc_l:
        return {"kind": "empty", "passes": ["wire"]}

    is_blockin = any(k in desc_l for k in ("block-in", "stand-in", "placeholder", "rough block")) or (
        "blocked" in desc_l and "look frame" not in desc_l
    )
    is_set_milestone = (who_l == "fable" and num not in (1, 3)) or any(
        k in desc_l for k in (
            "rough loop", "rough-loop", "full loop", "choreography", "olive in each",
            "brass inlay", "look frame", "station ", "assembled scene", "first full segment",
        )
    )

    # Full assembled set milestones take precedence over incidental words like "blocked brush":
    if is_set_milestone and not (num <= 3 or "stand-in" in desc_l):
        if num in (14, 16):
            return {"kind": "set_transition", "passes": ["solid", "eevee", "lens"]}
        return {"kind": "set_polish", "passes": ["eevee", "lens"]}

    # Early geometry / topology stage: crisp Wireframe -> Solid Clay wipe
    if is_blockin or num <= 6:
        passes = ["wire", "solid"]
        if any(k in desc_l for k in ("material", "sculpted", "assembled")):
            passes.append("eevee")
        return {"kind": "early", "passes": passes}

    # Standalone asset / prop / simulation steps (Neon sculptures/olive/dressing, Opus sand sims)
    if (step.get("rev_round", 0) == 0 and csec and csec <= 19 * 3600 + 40 * 60) or num <= 18 or any(
        k in desc_l for k in ("olive", "sculpture", "mold", "assembled for review", "dressing", "courtyard")
    ):
        return {"kind": "mid_asset", "passes": ["solid", "eevee"]}

    # Late standalone sim/shader iterations: show directly in EEVEE (fast + clean)
    return {"kind": "late_asset", "passes": ["eevee"]}


def _probe_video(mp4_path):
    """Return (width, height, nb_frames) for an mp4 via ffprobe, or None."""
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,nb_frames",
            "-of", "json", mp4_path,
        ], stderr=subprocess.DEVNULL)
        streams = json.loads(out).get("streams", [])
        if not streams:
            return None
        s = streams[0]
        return int(s["width"]), int(s["height"]), int(s.get("nb_frames", 0) or 0)
    except Exception:
        return None


def _list_seg_frames_in_dir(folder):
    """Return sorted list of seg{k}_{ffff}.(png|jpg|jpeg) paths in folder, or []."""
    if not folder or not os.path.isdir(folder):
        return []
    found = []
    for name in os.listdir(folder):
        m = re.match(r"^seg(\d+)_(\d{4})\.(png|jpg|jpeg)$", name, re.IGNORECASE)
        if m:
            found.append((int(m.group(1)), int(m.group(2)), os.path.join(folder, name)))
    found.sort(key=lambda t: (t[0], t[1]))
    return [p for _, _, p in found]


def _is_round2_film_dir(frames):
    """Return True if frame dir looks like Round 2 (240f/seg, e.g. seg0_0239 exists, or Nov 28 mtime)."""
    if not frames:
        return False
    # Round 2 has 240 frames per segment (0000..0239), whereas v1 stopped at 0209!
    has_240 = any(re.search(r"seg\d+_02(1\d|2\d|3\d)\.", os.path.basename(p)) for p in frames)
    if has_240:
        return True
    # Also accept if newest frame was written after Round 2 started (2026-11-28 04:09 EST)
    try:
        newest = max(os.path.getmtime(frames[0]), os.path.getmtime(frames[-1]))
        if newest >= time.mktime(time.strptime("2026-11-28 04:05:00", "%Y-%m-%d %H:%M:%S")):
            return True
    except Exception:
        pass
    return False


def discover_finished_film_source(explicit_path=None, target_w=1920, target_h=1080,
                                  allow_rough=False, require_round2=False, require_rev2=False):
    """Locate the finished 16:9 film frames (native 1080p PNG dir or native 1080p loop-16x9.mp4).

    Returns dict: {"kind": "dir", "frames": [...], "label": ...}
               or {"kind": "mp4", "path": ..., "nb_frames": ..., "label": ...}
               or None if no qualifying finished film source exists yet.
    """
    from PIL import Image

    r2_cutoff = time.mktime(time.strptime("2026-11-28 04:05:00", "%Y-%m-%d %H:%M:%S"))
    rev2_cutoff = time.mktime(time.strptime("2026-11-28 09:05:00", "%Y-%m-%d %H:%M:%S"))
    candidates = []
    if explicit_path:
        candidates.append(os.path.abspath(explicit_path))
    else:
        candidates.extend([
            os.path.join(ROOT_DIR, "renders", "final_r3", "16x9"),
            os.path.join(ROOT_DIR, "renders", "r2_final", "16x9"),
            os.path.join(ROOT_DIR, "renders", "r9", "16x9"),
            os.path.join(ROOT_DIR, "renders", "r8", "16x9"),
            os.path.join(ROOT_DIR, "renders", "final_r2", "16x9"),
            os.path.join(ROOT_DIR, "renders", "final2", "16x9"),
            os.path.join(ROOT_DIR, "renders", "rev_final", "16x9"),
            os.path.join(ROOT_DIR, "renders", "final", "16x9"),
            os.path.join(ROOT_DIR, "renders", "final_16x9"),
            os.path.join(ROOT_DIR, "loop-16x9.mp4"),
        ])

    for cand in candidates:
        if os.path.isdir(cand):
            frames = _list_seg_frames_in_dir(cand)
            if len(frames) >= 60:
                if require_rev2 and not explicit_path:
                    try:
                        newest = max(os.path.getmtime(frames[0]), os.path.getmtime(frames[-1]))
                        if newest < rev2_cutoff:
                            continue
                    except Exception:
                        continue
                elif require_round2 and not explicit_path and not _is_round2_film_dir(frames):
                    continue
                try:
                    with Image.open(frames[0]) as im:
                        fw, fh = im.size
                except Exception:
                    continue
                if allow_rough or (fw >= target_w and fh >= target_h):
                    return {"kind": "dir", "frames": frames, "size": (fw, fh), "label": os.path.relpath(cand, ROOT_DIR)}
        elif os.path.isfile(cand) and cand.lower().endswith(".mp4"):
            if require_rev2 and not explicit_path and os.path.getmtime(cand) < rev2_cutoff:
                continue
            if require_round2 and not explicit_path and os.path.getmtime(cand) < r2_cutoff:
                continue
            info = _probe_video(cand)
            if info is None:
                continue
            vw, vh, nb = info
            if nb >= 60 and (allow_rough or (vw >= target_w and vh >= target_h)):
                return {"kind": "mp4", "path": cand, "size": (vw, vh), "nb_frames": nb, "label": os.path.relpath(cand, ROOT_DIR)}
    return None


def _stream_mp4_frames(mp4_path, width, height, max_frames):
    """Yield up to max_frames RGB numpy arrays decoded cleanly from mp4_path."""
    import numpy as np
    cmd = [
        "ffmpeg", "-hide_banner", "-v", "error",
        "-i", mp4_path,
        "-vf", f"scale={width}:{height}:flags=lanczos",
        "-frames:v", str(max_frames),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    frame_bytes = width * height * 3
    try:
        for _ in range(max_frames):
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            yield np.frombuffer(buf, dtype=np.uint8).reshape((height, width, 3)).copy()
    finally:
        proc.stdout.close()
        proc.wait()


# ==============================================================================
# Blender Worker (runs inside `blender --factory-startup -b`)
# ==============================================================================

def _blender_srgb(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
    return (*lin, 1.0)


def _blender_worker(manifest_path):
    import bpy
    import bmesh
    from mathutils import Vector, Matrix

    with open(manifest_path, "r") as fh:
        jobs = json.load(fh)

    def make_flat_material(name, hex_col, emit_strength=0.0, rough=0.6):
        mat = bpy.data.materials.new(name)
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        if emit_strength > 0.0:
            em = nt.nodes.new("ShaderNodeEmission")
            em.inputs["Color"].default_value = _blender_srgb(hex_col)
            em.inputs["Strength"].default_value = emit_strength
            nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        else:
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            bsdf.inputs["Base Color"].default_value = _blender_srgb(hex_col)
            bsdf.inputs["Roughness"].default_value = rough
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return mat

    def add_grid_floor(col_name, z_level=0.0, half_ext=4.0, step=0.5):
        """Add a crisp Blender-viewport-style floor grid + X/Y origin axes."""
        bm = bmesh.new()
        n = int(round(half_ext / step))
        w = 0.0045
        for i in range(-n, n + 1):
            pos = i * step
            v1 = bm.verts.new((-half_ext, pos - w, z_level))
            v2 = bm.verts.new(( half_ext, pos - w, z_level))
            v3 = bm.verts.new(( half_ext, pos + w, z_level))
            v4 = bm.verts.new((-half_ext, pos + w, z_level))
            bm.faces.new((v1, v2, v3, v4))
            u1 = bm.verts.new((pos - w, -half_ext, z_level))
            u2 = bm.verts.new((pos + w, -half_ext, z_level))
            u3 = bm.verts.new((pos + w,  half_ext, z_level))
            u4 = bm.verts.new((pos - w,  half_ext, z_level))
            bm.faces.new((u1, u2, u3, u4))
        mesh = bpy.data.meshes.new("_TL_Grid")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new("_TL_Grid", mesh)
        obj.data.materials.append(make_flat_material("_TL_GridMat", "#4E5866", emit_strength=0.75))
        bpy.context.scene.collection.objects.link(obj)
        created = [obj]

        # Dark slate studio ground slightly below grid
        bm_g = bmesh.new()
        s = half_ext * 4.5
        bm_g.faces.new((
            bm_g.verts.new((-s, -s, z_level - 0.004)),
            bm_g.verts.new(( s, -s, z_level - 0.004)),
            bm_g.verts.new(( s,  s, z_level - 0.004)),
            bm_g.verts.new((-s,  s, z_level - 0.004)),
        ))
        mg = bpy.data.meshes.new("_TL_Ground")
        bm_g.to_mesh(mg)
        bm_g.free()
        og = bpy.data.objects.new("_TL_Ground", mg)
        og.data.materials.append(make_flat_material("_TL_GroundMat", "#242933", rough=0.82))
        bpy.context.scene.collection.objects.link(og)
        created.append(og)

        # Colored X (coral-red) and Y (teal-green) origin axes
        for axis, col_hex in (("X", "#D95B5B"), ("Y", "#4EBD7A")):
            bm_a = bmesh.new()
            aw = 0.009
            if axis == "X":
                pts = [(-half_ext, -aw, z_level + 0.002), (half_ext, -aw, z_level + 0.002),
                       (half_ext,  aw, z_level + 0.002), (-half_ext, aw, z_level + 0.002)]
            else:
                pts = [(-aw, -half_ext, z_level + 0.002), (aw, -half_ext, z_level + 0.002),
                       (aw,  half_ext, z_level + 0.002), (-aw, half_ext, z_level + 0.002)]
            bm_a.faces.new([bm_a.verts.new(p) for p in pts])
            ma = bpy.data.meshes.new(f"_TL_Axis_{axis}")
            bm_a.to_mesh(ma)
            bm_a.free()
            oa = bpy.data.objects.new(f"_TL_Axis_{axis}", ma)
            oa.data.materials.append(make_flat_material(f"_TL_AxisMat_{axis}", col_hex, emit_strength=1.4))
            bpy.context.scene.collection.objects.link(oa)
            created.append(oa)

        return created

    def add_backdrop_catchplane(scene, z_level=-22.0):
        """Huge soft studio slate floor far below court_L-1 so Nishita below-horizon black never peeks through."""
        bm = bmesh.new()
        s = 260.0
        bm.faces.new((
            bm.verts.new((-s, -s, z_level)),
            bm.verts.new(( s, -s, z_level)),
            bm.verts.new(( s,  s, z_level)),
            bm.verts.new((-s,  s, z_level)),
        ))
        m = bpy.data.meshes.new("_TL_Backdrop")
        bm.to_mesh(m)
        bm.free()
        o = bpy.data.objects.new("_TL_Backdrop", m)
        o.visible_shadow = False
        o.data.materials.append(make_flat_material("_TL_BackdropMat", "#2C3440", rough=0.92))
        scene.collection.objects.link(o)
        return o

    def add_camera_prop(cam_obj, label_tag, frustum_hex="#F4B860", depth=1.55, aspect_res=None, rig_scale=1.0):
        """Create a visible 3D studio cinema camera body + true-aspect viewing frustum parented live to cam_obj."""
        created = []
        s = float(rig_scale)
        bm_b = bmesh.new()
        bmesh.ops.create_cube(bm_b, size=1.0, matrix=Matrix.Diagonal((0.36 * s, 0.28 * s, 0.44 * s, 1.0)) @ Matrix.Translation((0, 0, 0.24)))
        bmesh.ops.create_cube(bm_b, size=1.0, matrix=Matrix.Diagonal((0.10 * s, 0.06 * s, 0.34 * s, 1.0)) @ Matrix.Translation((0, 0.22, 0.24)))
        bmesh.ops.create_cube(bm_b, size=1.0, matrix=Matrix.Diagonal((0.08 * s, 0.12 * s, 0.06 * s, 1.0)) @ Matrix.Translation((0, 0.16, 0.10)))
        bmesh.ops.create_cube(bm_b, size=1.0, matrix=Matrix.Diagonal((0.08 * s, 0.12 * s, 0.06 * s, 1.0)) @ Matrix.Translation((0, 0.16, 0.38)))
        bmesh.ops.create_cone(
            bm_b, cap_ends=True, cap_tris=False, segments=24,
            radius1=0.11 * s, radius2=0.14 * s, depth=0.22 * s,
            matrix=Matrix.Translation((0, 0, -0.09 * s)),
        )
        mb = bpy.data.meshes.new(f"_TL_CamBody_{label_tag}")
        bm_b.to_mesh(mb)
        bm_b.free()
        ob = bpy.data.objects.new(f"_TL_CamBody_{label_tag}", mb)
        ob.parent = cam_obj
        ob.matrix_parent_inverse.identity()
        ob.location = (0.0, 0.0, 0.0)
        ob.rotation_euler = (0.0, 0.0, 0.0)
        ob.visible_shadow = False
        ob.data.materials.append(make_flat_material(f"_TL_CamMat_{label_tag}", "#2D3642", rough=0.38))
        bpy.context.scene.collection.objects.link(ob)
        created.append(ob)

        # Compute exact frustum corners with true camera aspect (16:9 vs 9:16!)
        scene = bpy.context.scene
        old_rx, old_ry = scene.render.resolution_x, scene.render.resolution_y
        if aspect_res is not None:
            scene.render.resolution_x, scene.render.resolution_y = aspect_res
        try:
            frame_pts = [Vector(p) for p in cam_obj.data.view_frame(scene=scene)]
        finally:
            scene.render.resolution_x, scene.render.resolution_y = old_rx, old_ry

        corners = [p * (depth / max(abs(p.z), 1e-4)) for p in frame_pts]
        origin = Vector((0.0, 0.0, -0.18 * s))

        bm_f = bmesh.new()

        def add_strut(p0, p1, radius=0.013):
            vec = p1 - p0
            length = vec.length
            if length < 1e-5:
                return
            mid = (p0 + p1) * 0.5
            rot = vec.to_track_quat("Z", "Y").to_matrix().to_4x4()
            mat = Matrix.Translation(mid) @ rot
            bmesh.ops.create_cone(bm_f, cap_ends=True, cap_tris=False, segments=6,
                                  radius1=radius, radius2=radius, depth=length, matrix=mat)

        for c in corners:
            add_strut(origin, c, radius=0.010 * s)
        for i in range(4):
            add_strut(corners[i], corners[(i + 1) % 4], radius=0.013 * s)
        top_mid = (corners[0] + corners[3]) * 0.5
        up_dir = ((corners[0] - corners[1]).normalized()) * (0.14 * s)
        add_strut(corners[0] * 0.65 + corners[3] * 0.35, top_mid + up_dir, radius=0.012 * s)
        add_strut(corners[3] * 0.65 + corners[0] * 0.35, top_mid + up_dir, radius=0.012 * s)

        mf = bpy.data.meshes.new(f"_TL_Frustum_{label_tag}")
        bm_f.to_mesh(mf)
        bm_f.free()
        of = bpy.data.objects.new(f"_TL_Frustum_{label_tag}", mf)
        of.parent = cam_obj
        of.matrix_parent_inverse.identity()
        of.location = (0.0, 0.0, 0.0)
        of.rotation_euler = (0.0, 0.0, 0.0)
        of.visible_shadow = False
        of.data.materials.append(make_flat_material(f"_TL_FrustMat_{label_tag}", frustum_hex, emit_strength=2.2))
        bpy.context.scene.collection.objects.link(of)
        created.append(of)
        return created

    def ensure_lighting(scene):
        """Add golden-hour studio lighting ONLY if the step file has no lights yet."""
        has_light = any(o.type == "LIGHT" for o in bpy.data.objects)
        added = []
        if not has_light:
            sun_d = bpy.data.lights.new("_TL_Sun", type="SUN")
            sun_d.energy = 5.2
            sun_d.color = _blender_srgb("#FFD9A8")[:3]
            sun_d.angle = math.radians(1.8)
            sun_o = bpy.data.objects.new("_TL_Sun", sun_d)
            sun_o.rotation_euler = (math.radians(60.0), 0.0, math.radians(-82.0))
            scene.collection.objects.link(sun_o)
            added.append(sun_o)

            rim_d = bpy.data.lights.new("_TL_Fill", type="AREA")
            rim_d.energy = 260.0
            rim_d.size = 5.5
            rim_d.color = _blender_srgb("#B8D4E8")[:3]
            rim_o = bpy.data.objects.new("_TL_Fill", rim_d)
            rim_o.location = (3.8, -4.2, 3.6)
            rim_o.rotation_euler = (Vector((0, 0, 0.35)) - rim_o.location).to_track_quat("-Z", "Y").to_euler()
            scene.collection.objects.link(rim_o)
            added.append(rim_o)

        if scene.world is None:
            w = bpy.data.worlds.new("_TL_World")
            scene.world = w
            wt = w.node_tree
            wt.nodes.clear()
            wo = wt.nodes.new("ShaderNodeOutputWorld")
            wb = wt.nodes.new("ShaderNodeBackground")
            wb.inputs["Color"].default_value = _blender_srgb("#2A3646")
            wb.inputs["Strength"].default_value = 1.05
            wt.links.new(wb.outputs["Background"], wo.inputs["Surface"])
        return added

    def detect_scene_and_frame(step_num, is_revision=False):
        """Determine empty / standalone asset / full set and return a cache-stable camera pose.

        Strictly ignores hide_render=True, TMPL_* parked templates, and objects with world scale >= 7.5x.
        Uses a locked tripod pose for full assembled sets so changes across steps pop cleanly in place!
        """
        meshes = [o for o in bpy.data.objects if o.type == "MESH" and not _is_ignored_obj(o)]
        cams = [o for o in bpy.data.objects if o.type == "CAMERA" and not o.name.startswith("_TL_")]
        cam16 = bpy.data.objects.get("CAM16x9")
        cam9 = bpy.data.objects.get("CAM9x16")
        court0 = bpy.data.objects.get("court_L0")

        if not meshes:
            return "empty", Vector((2.6, -3.4, 2.2)), Vector((0.0, 0.0, 0.0)), 42.0, None, None

        if court0 is not None or (cam16 is not None and any("court" in o.name.lower() for o in meshes)):
            if is_revision:
                # Round 2 spiral court: front-right vantage (empty camera quadrant!) gives unobstructed
                # view of all three courtyard dressing groups (left/back), sculpture, waiting mold, pocket,
                # and the live spiraling CAM16x9 & CAM9x16 cinema rigs diving into the cup!
                ang = math.radians(-52.0)
                dist = 7.45
                target = Vector((-0.25, 0.38, 0.56))
                loc = Vector((target.x + dist * math.cos(ang), target.y + dist * math.sin(ang), 4.90))
                return "full", loc, target, 35.0, cam16 or (cams[0] if cams else None), cam9
            # Round 1 locked tripod studio overview
            ang = math.radians(-126.0)
            dist = 7.15
            target = Vector((0.55, 0.05, 1.00))
            loc = Vector((target.x + dist * math.cos(ang), target.y + dist * math.sin(ang), 4.95))
            return "full", loc, target, 36.0, cam16 or (cams[0] if cams else None), cam9

        # Standalone asset or partial workspace (sculpture, mold, olive tree, lineup, brush+crumbs)
        hero_meshes = []
        for o in meshes:
            max_d = max(o.dimensions)
            if max_d < 4.5 and "floor" not in o.name.lower():
                hero_meshes.append(o)
        target_meshes = hero_meshes if hero_meshes else meshes

        mins = Vector((1e9, 1e9, 1e9))
        maxs = Vector((-1e9, -1e9, -1e9))
        for o in target_meshes:
            for corner in o.bound_box:
                wc = o.matrix_world @ Vector(corner)
                mins.x = min(mins.x, wc.x); mins.y = min(mins.y, wc.y); mins.z = min(mins.z, wc.z)
                maxs.x = max(maxs.x, wc.x); maxs.y = max(maxs.y, wc.y); maxs.z = max(maxs.z, wc.z)

        center = (mins + maxs) * 0.5
        ext = maxs - mins
        radius = max(ext.length * 0.5, 0.45)

        az = math.radians(-64.0 + 7.5 * math.sin(step_num * 0.7))
        el = math.radians(27.0)
        dist = max(radius * 3.15, 2.05)
        loc = Vector((
            center.x + dist * math.cos(el) * math.cos(az),
            center.y + dist * math.cos(el) * math.sin(az),
            center.z + dist * math.sin(el) + 0.08 * radius,
        ))
        loc.z = max(loc.z, mins.z + 0.45)
        has_floor = any("floor" in o.name.lower() or o.name.lower().startswith("court_") for o in meshes)
        return ("part_with_floor" if has_floor else "part"), loc, center, 48.0, (cams[0] if cams else None), None

    def pick_interesting_frame(scene, step_num, for_lens=False, is_revision=False, rev_round=0, desc=""):
        """Pick an informative animated frame. For through-the-lens view, sample lively beats."""
        f0, f1 = scene.frame_start, scene.frame_end
        if f1 - f0 >= 150:
            if not for_lens:
                return 86 if rev_round >= 2 else 75
            if rev_round >= 2:
                dl = (desc or "").lower()
                if "towel" in dl or "rivulet" in dl or "proof 2b" in dl:
                    return min(f1, 84)
                if "turned" in dl or "camera b" in dl:
                    return min(f1, 166)
                if any(w in dl for w in ("starfish", "pyramid", "fluted", "turtle", "scute", "station ")):
                    return min(f1, 94)
                if "pour" in dl or "funnel" in dl or "inlay" in dl or "arcs" in dl:
                    return min(f1, 172)
                if "strike" in dl or "flush" in dl or "mound" in dl:
                    return min(f1, 194)
                if "apron" in dl or "slides" in dl or "continuous" in dl or "battlement" in dl or "lit-left" in dl:
                    return min(f1, 86)
                if "lift" in dl or "straight" in dl or "twist" in dl:
                    return min(f1, 38)
                beats = [86, 172, 194, 38, 152, 224]
                return min(f1, beats[step_num % len(beats)])
            if is_revision or (f1 - f0 >= 225):
                beats = [75, 118, 174, 202, 224, 34]
            else:
                beats = [75, 112, 148, 172, 24, 92]
            return min(f1, beats[step_num % len(beats)])
        return scene.frame_current

    def configure_workbench(scene, mode="solid"):
        scene.render.engine = "BLENDER_WORKBENCH"
        sh = scene.display.shading
        sh.type = "SOLID"
        sh.light = "STUDIO"
        sh.studio_light = "Default"
        sh.show_cavity = True
        sh.cavity_type = "BOTH"
        sh.cavity_ridge_factor = 1.25
        sh.cavity_valley_factor = 1.45
        sh.show_shadows = True
        sh.shadow_intensity = 0.48
        sh.show_object_outline = True
        sh.object_outline_color = (0.08, 0.10, 0.14)
        sh.background_type = "VIEWPORT"
        sh.background_color = (0.11, 0.13, 0.17)
        if mode == "wire":
            sh.color_type = "SINGLE"
            sh.single_color = (0.20, 0.24, 0.30)
            sh.show_object_outline = True
            sh.object_outline_color = (0.12, 0.82, 0.78)
        else:
            sh.color_type = "MATERIAL"
            sh.show_specular_highlight = True

    def apply_wireframe_overlay(meshes, enable=True):
        """Toggle clean dark-clay + subtle turquoise wireframe modifier on scene meshes for wire pass."""
        added_mods = []
        wire_mat = bpy.data.materials.get("_TL_WireEmit")
        if enable and wire_mat is None:
            wire_mat = make_flat_material("_TL_WireEmit", "#28D0C8", emit_strength=1.35)
        clay_mat = bpy.data.materials.get("_TL_WireClay")
        if enable and clay_mat is None:
            clay_mat = make_flat_material("_TL_WireClay", "#222933", rough=0.72)

        saved_mats = {}
        for o in meshes:
            if _is_ignored_obj(o) or o.type != "MESH" or len(o.data.polygons) == 0:
                continue
            if enable:
                if len(o.data.polygons) > 85000:
                    continue
                saved_mats[o.name] = [m for m in o.data.materials]
                o.data.materials.clear()
                o.data.materials.append(clay_mat)
                o.data.materials.append(wire_mat)
                mod = o.modifiers.new(name="_TL_WireMod", type="WIREFRAME")
                dim = max(max(o.dimensions), 0.1)
                mod.thickness = min(max(dim * 0.0022, 0.0012), 0.018)
                mod.use_replace = False
                mod.use_even_offset = False
                mod.material_offset = 1
                added_mods.append((o, mod))
        return added_mods, saved_mats

    def remove_wireframe_overlay(added_mods, saved_mats):
        for o, mod in added_mods:
            try:
                o.modifiers.remove(mod)
            except Exception:
                pass
        for name, mats in saved_mats.items():
            o = bpy.data.objects.get(name)
            if o and o.data:
                o.data.materials.clear()
                for m in mats:
                    o.data.materials.append(m)

    def collect_haze_muls():
        """Find build.py v2 shader-haze Multiply nodes (CameraData.View Distance * -fog) so outside-set
        ROOT-parented animation bursts don't wash out into 30% white fog as ROOT scales x8."""
        found = []
        for m in bpy.data.materials:
            nt = getattr(m, "node_tree", None)
            if nt is None or not m.get("hazed"):
                continue
            for nd in nt.nodes:
                if nd.type == "MATH" and nd.operation == "MULTIPLY":
                    in0 = nd.inputs[0]
                    if in0.is_linked and in0.links[0].from_node.type == "CAMERA":
                        val = float(nd.inputs[1].default_value)
                        if val < 0.0:
                            found.append((nd, val))
        return found

    def set_haze_scale(haze_muls, inv_scale):
        for nd, orig_val in haze_muls:
            nd.inputs[1].default_value = orig_val * inv_scale

    t_start = time.time()
    for job in jobs:
        if not job["todo"]:
            continue
        try:
            bpy.ops.wm.open_mainfile(filepath=job["path"])
        except Exception as exc:
            print(f"[timelapse-render] WARNING failed to open step {job['num']:04d}: {exc}", flush=True)
            continue

        try:
            scene = bpy.context.scene
            scene.render.resolution_x = job["width"]
            scene.render.resolution_y = job["height"]
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "PNG"
            scene.render.image_settings.color_mode = "RGB"
            scene.render.use_motion_blur = False

            is_rev = bool(job.get("is_revision", False))
            rev_round = int(job.get("rev_round", 1 if is_rev else 0))
            step_desc = job.get("desc", "")
            frame_num = pick_interesting_frame(scene, job["num"], for_lens=False, is_revision=is_rev,
                                               rev_round=rev_round, desc=step_desc)
            scene.frame_set(frame_num)

            mode_kind, cam_loc, cam_tgt, cam_lens, cam16, cam9 = detect_scene_and_frame(job["num"], is_revision=is_rev)

            # Outside observer camera (parented to ROOT on Round 2 spiral courts so Level 0 stays locked!)
            root_obj = bpy.data.objects.get("ROOT")
            tl_cam_d = bpy.data.cameras.new("_TL_Cam")
            tl_cam_d.lens = cam_lens
            tl_cam_d.clip_start = 0.05
            tl_cam_d.clip_end = 8000.0
            tl_cam_o = bpy.data.objects.new("_TL_Cam", tl_cam_d)
            if is_rev and mode_kind == "full" and root_obj is not None:
                tl_cam_o.parent = root_obj
            tl_cam_o.location = cam_loc
            tl_cam_o.rotation_euler = (cam_tgt - cam_loc).to_track_quat("-Z", "Y").to_euler()
            scene.collection.objects.link(tl_cam_o)

            # ROOT-parented outside camera for live 0..209 / 0..239 motion bursts
            tl_anim_cam_o = None
            if mode_kind == "full" and root_obj is not None:
                tl_ac_d = bpy.data.cameras.new("_TL_AnimCam")
                tl_ac_d.lens = cam_lens
                tl_ac_d.clip_start = 0.05
                tl_ac_d.clip_end = 8000.0
                tl_anim_cam_o = bpy.data.objects.new("_TL_AnimCam", tl_ac_d)
                tl_anim_cam_o.parent = root_obj
                tl_anim_cam_o.location = cam_loc
                tl_anim_cam_o.rotation_euler = (cam_tgt - cam_loc).to_track_quat("-Z", "Y").to_euler()
                scene.collection.objects.link(tl_anim_cam_o)

            # Add viewport grid floor for empty & standalone non-floor assets; catchplane for full set
            if mode_kind in ("empty", "part"):
                z_g = 0.0
                if mode_kind == "part":
                    ms = [o for o in bpy.data.objects if o.type == "MESH" and not _is_ignored_obj(o)]
                    if ms:
                        z_g = min((o.matrix_world @ Vector(c)).z for o in ms for c in o.bound_box) - 0.002
                add_grid_floor("_TL_Grid", z_level=z_g, half_ext=3.5 if mode_kind == "part" else 4.0, step=0.5)
            elif mode_kind == "full":
                add_backdrop_catchplane(scene, z_level=-22.0)

            # Visible 3D film camera props + true-aspect frustums (16:9 amber, 9:16 sky-blue)
            cam_props = []
            if mode_kind == "full" and cam16 is not None:
                r_sc = 0.72 if is_rev else 1.0
                cam_props.extend(add_camera_prop(cam16, "16x9", frustum_hex="#F5B95C", depth=1.50 if is_rev else 1.65,
                                                 aspect_res=(1920, 1080), rig_scale=r_sc))
                if cam9 is not None:
                    cam_props.extend(add_camera_prop(cam9, "9x16", frustum_hex="#4EA6D9", depth=1.25 if is_rev else 1.40,
                                                     aspect_res=(1080, 1920), rig_scale=r_sc))

            scene_meshes = [o for o in bpy.data.objects if o.type == "MESH" and not _is_ignored_obj(o)]
            is_animated_scene = (scene.frame_end - scene.frame_start >= 150)
            haze_muls = collect_haze_muls() if is_rev else []

            for pass_name, out_png in job["todo"]:
                os.makedirs(os.path.dirname(out_png), exist_ok=True)
                if pass_name == "wire":
                    scene.camera = tl_cam_o
                    scene.render.engine = "BLENDER_EEVEE"
                    scene.eevee.taa_render_samples = 8
                    ensure_lighting(scene)
                    if mode_kind == "empty":
                        scene.render.filepath = out_png
                        bpy.ops.render.render(write_still=True)
                    else:
                        mods, saved = apply_wireframe_overlay(scene_meshes, enable=True)
                        scene.render.filepath = out_png
                        bpy.ops.render.render(write_still=True)
                        remove_wireframe_overlay(mods, saved)

                elif pass_name == "solid":
                    scene.camera = tl_cam_o
                    configure_workbench(scene, mode="solid")
                    scene.render.filepath = out_png
                    bpy.ops.render.render(write_still=True)

                elif pass_name == "eevee":
                    scene.camera = tl_cam_o
                    scene.render.engine = "BLENDER_EEVEE"
                    scene.eevee.taa_render_samples = 16
                    scene.view_settings.view_transform = "AgX"
                    ensure_lighting(scene)
                    scene.render.filepath = out_png
                    bpy.ops.render.render(write_still=True)

                elif pass_name == "lens":
                    if cam16 is None:
                        continue
                    scene.frame_set(pick_interesting_frame(scene, job["num"], for_lens=True, is_revision=is_rev,
                                                           rev_round=rev_round, desc=step_desc))
                    for p in cam_props:
                        p.hide_render = True
                    scene.camera = cam16
                    scene.render.engine = "BLENDER_EEVEE"
                    scene.eevee.taa_render_samples = 18
                    scene.view_settings.view_transform = "AgX"
                    ensure_lighting(scene)
                    scene.render.filepath = out_png
                    bpy.ops.render.render(write_still=True)
                    for p in cam_props:
                        p.hide_render = False
                    scene.frame_set(frame_num)

                elif pass_name.startswith("anim_f"):
                    if mode_kind != "full" or not is_animated_scene:
                        continue
                    f_idx = int(pass_name.split("anim_f", 1)[1])
                    scene.frame_set(f_idx)
                    # Compensate View-Distance haze for ROOT scale so L0 stays crisp as ROOT scales x8!
                    if haze_muls and root_obj is not None:
                        r_sc = max(abs(root_obj.scale[0]), 1.0)
                        set_haze_scale(haze_muls, 1.0 / r_sc)
                    scene.camera = tl_anim_cam_o or tl_cam_o
                    scene.render.engine = "BLENDER_EEVEE"
                    scene.eevee.taa_render_samples = 14
                    scene.view_settings.view_transform = "AgX"
                    ensure_lighting(scene)
                    scene.render.filepath = out_png
                    bpy.ops.render.render(write_still=True)
                    if haze_muls:
                        set_haze_scale(haze_muls, 1.0)
                    scene.frame_set(frame_num)

                elif pass_name.startswith("finale_f"):
                    if cam16 is None or not is_animated_scene:
                        continue
                    f_idx = int(pass_name.split("finale_f", 1)[1])
                    scene.frame_set(f_idx)
                    for p in cam_props:
                        p.hide_render = True
                    scene.camera = cam16
                    scene.render.engine = "BLENDER_EEVEE"
                    scene.eevee.taa_render_samples = 24
                    scene.view_settings.view_transform = "AgX"
                    ensure_lighting(scene)
                    scene.render.filepath = out_png
                    bpy.ops.render.render(write_still=True)
                    for p in cam_props:
                        p.hide_render = False
                    scene.frame_set(frame_num)

                print(f"[timelapse-render] step {job['num']:04d} ({pass_name}) -> {os.path.basename(out_png)}", flush=True)
        except Exception as exc:
            print(f"[timelapse-render] WARNING step {job['num']:04d} error: {exc}", flush=True)

    print(f"[timelapse-render] finished batch in {time.time() - t_start:.1f}s", flush=True)


# ==============================================================================
# Phase 1: Render Orchestrator (invokes Blender once for all uncached passes)
# ==============================================================================

def _cache_key_path(step, pass_name, width, height):
    return os.path.join(CACHE_DIR, f"{step['stem']}__{pass_name}__{width}x{height}.png")


def _select_anim_indices(steps, max_bursts=4):
    """Pick chronological assembled steps across Round 1 (v1), Revision 1 (0043..0056), and Revision 2 (0057+).

    Never drops already-cached bursts; allocates up to 2 fresh Revision 2 bursts when 0057+ steps exist.
    """
    v1_cands = [i for i, st in enumerate(steps) if _is_full_assembled_step(st) and st.get("rev_round", 0) == 0]
    r1_cands = [i for i, st in enumerate(steps) if _is_full_assembled_step(st) and st.get("rev_round", 0) == 1]
    r2_cands = [i for i, st in enumerate(steps) if _is_full_assembled_step(st) and st.get("rev_round", 0) >= 2]

    def _pick(cands, k):
        if not cands or k <= 0:
            return []
        if len(cands) <= k:
            return list(cands)
        if k == 1:
            return [cands[-1]]
        if k == 2:
            return [cands[0], cands[-1]]
        return [cands[0], cands[len(cands) // 2], cands[-1]]

    if r2_cands:
        # Keep cached Round 1 (2) + cached Revision 1 (2) + up to 2 Revision 2 live-sand bursts!
        # Prefer the turned Camera B castle (or proof 2b) + the final station over bare-floor step 0057.
        r2_turned = [i for i in r2_cands if any(k in steps[i]["desc"].lower() for k in ("turned", "camera b", "proof 2b"))]
        if len(r2_cands) >= 5 and r2_turned:
            first_r2 = r2_turned[0]
            last_r2 = r2_cands[-1]
            r2_pick = [first_r2] if first_r2 == last_r2 else [first_r2, last_r2]
        else:
            r2_pick = _pick(r2_cands, 2)
        return set(_pick(v1_cands, 2) + _pick(r1_cands, 2) + r2_pick)
    if not r1_cands:
        return set(_pick(v1_cands, min(3, max_bursts)))
    # Keep 2 cached v1 bursts (0 GPU!) + up to 2 fresh Revision 1 spiral bursts!
    return set(_pick(v1_cands, 2) + _pick(r1_cands, max(1, max_bursts - 2)))


def run_render(steps, width, height, force=False, anim_burst=0, finale_burst=0, max_anim_milestones=4):
    os.makedirs(CACHE_DIR, exist_ok=True)
    jobs = []
    todo_count = 0
    total = len(steps)

    anim_indices = _select_anim_indices(steps, max_bursts=max_anim_milestones) if anim_burst > 0 else set()

    finale_idx = -1
    if finale_burst > 0 and total > 0:
        for i in range(total - 1, -1, -1):
            if _is_full_assembled_step(steps[i]):
                finale_idx = i
                break

    for idx, st in enumerate(steps):
        plan = classify_step_plan(st, idx, total)
        passes = list(plan["passes"])
        max_f = 237 if st.get("is_revision") else 207
        if idx in anim_indices and anim_burst > 0:
            f_anim = [int(round(k * max_f / max(anim_burst - 1, 1))) for k in range(anim_burst)]
            for f_num in f_anim:
                passes.append(f"anim_f{f_num:03d}")
        if idx == finale_idx and finale_burst > 0:
            f_samples = [int(round(k * max_f / max(finale_burst - 1, 1))) for k in range(finale_burst)]
            for f_num in f_samples:
                passes.append(f"finale_f{f_num:03d}")

        todo = []
        for pname in passes:
            out_png = _cache_key_path(st, pname, width, height)
            meta_p = out_png + ".json"
            cached = False
            if not force and os.path.exists(out_png) and os.path.exists(meta_p):
                try:
                    with open(meta_p) as fh:
                        meta = json.load(fh)
                    if abs(meta.get("mtime", 0) - st["mtime"]) < 0.5:
                        cached = True
                except Exception:
                    cached = False
            if not cached:
                todo.append((pname, out_png))
                todo_count += 1
        jobs.append({
            "num": st["num"],
            "step_index": idx,
            "total_steps": total,
            "is_revision": bool(st.get("is_revision", False)),
            "rev_round": int(st.get("rev_round", 0)),
            "desc": st.get("desc", ""),
            "path": st["path"],
            "width": width,
            "height": height,
            "todo": todo,
        })

    if todo_count == 0:
        print(f"[timelapse] All {total} steps already rendered and cached at {width}x{height}.")
        return

    manifest_path = os.path.join(CACHE_DIR, "render_manifest.json")
    with open(manifest_path, "w") as fh:
        json.dump(jobs, fh, indent=1)

    print(f"[timelapse] Rendering {todo_count} uncached passes across {total} steps at {width}x{height}...")
    cmd = [
        "blender", "--factory-startup", "-b", "-P", os.path.abspath(__file__),
        "--", "--blender-worker", manifest_path,
    ]
    subprocess.run(cmd, check=True)

    for j in jobs:
        st_mtime = os.path.getmtime(j["path"])
        for _pname, out_png in j["todo"]:
            if os.path.exists(out_png):
                with open(out_png + ".json", "w") as fh:
                    json.dump({"mtime": st_mtime, "num": j["num"]}, fh)


# ==============================================================================
# Phase 2: Pure-CPU Compositor & Video Assembly (Pillow + numpy + ffmpeg)
# ==============================================================================

def _load_font(size, bold=False, mono=False):
    from PIL import ImageFont
    if mono:
        candidates = ["/System/Library/Fonts/Menlo.ttc"]
    elif bold:
        candidates = [
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Avenir Next.ttc",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    else:
        candidates = [
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Avenir.ttc",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    for path in candidates:
        if os.path.exists(path):
            try:
                idx = 1 if (bold and path.endswith("HelveticaNeue.ttc")) else 0
                return ImageFont.truetype(path, size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(path, size=size)
                except Exception:
                    pass
    return ImageFont.load_default()


def _sanitize_text(text, font):
    """Replace Unicode characters missing from the font (e.g. arrows in HelveticaNeue) so zero tofu boxes appear."""
    repl = {"→": "->", "←": "<-", "↔": "<->", "⇒": "=>", "–": "-", "…": "..."}
    for k, v in repl.items():
        if k in text:
            text = text.replace(k, v)
    try:
        tofu = bytes(font.getmask("\u0378"))
        out = []
        for ch in text:
            if ord(ch) > 127 and bytes(font.getmask(ch)) == tofu:
                out.append("-")
            else:
                out.append(ch)
        return "".join(out)
    except Exception:
        return text


def _wrap_text(draw, text, font, max_w, max_lines=2):
    """Word-wrap text cleanly into at most max_lines fitting within max_w pixels."""
    text = _sanitize_text(text, font)
    if draw.textlength(text, font=font) <= max_w:
        return [text]
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_lines:
                    break
            cur = w
    if len(lines) < max_lines and cur:
        lines.append(cur)
    # Trim final line with ellipsis if text overflowed max_lines
    joined = " ".join(lines)
    if len(joined) < len(text) and lines:
        last = lines[-1]
        while len(last) > 4 and draw.textlength(last + "...", font=font) > max_w:
            last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
        lines[-1] = last.rstrip(" ,;:-") + "..."
    return lines


def _apply_hud(img_rgb, step, step_idx, total_steps, mode_label, progress,
               pip_rgb=None, hud_alpha=1.0, custom_meta=None, custom_desc=None):
    """Composite crisp editorial caption HUD, optional CAM 16:9 PiP viewfinder, and progress bar.

    Supports smooth hud_alpha fade (0..1) so the finished film finale opens to pure full-bleed art.
    """
    if hud_alpha <= 0.005:
        return img_rgb

    from PIL import Image, ImageDraw
    import numpy as np

    h, w, _ = img_rgb.shape
    base = Image.fromarray(img_rgb, mode="RGB").convert("RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    s_scale = w / 1920.0
    pad_x = int(42 * s_scale)
    pad_y = int(34 * s_scale)

    # 1. Optional Picture-in-Picture through-the-lens viewfinder (top-right)
    if pip_rgb is not None:
        pip_w = int(448 * s_scale)
        pip_h = int(252 * s_scale)
        px0 = w - pad_x - pip_w
        py0 = pad_y
        draw.rounded_rectangle(
            [px0 - int(6 * s_scale), py0 - int(6 * s_scale),
             px0 + pip_w + int(6 * s_scale), py0 + pip_h + int(28 * s_scale)],
            radius=int(10 * s_scale),
            fill=(14, 18, 24, 210),
            outline=(245, 185, 92, 190),
            width=max(1, int(2 * s_scale)),
        )
        pip_im = Image.fromarray(pip_rgb, mode="RGB").resize((pip_w, pip_h), Image.Resampling.LANCZOS).convert("RGBA")
        overlay.paste(pip_im, (px0, py0))
        f_pip = _load_font(max(11, int(15 * s_scale)), mono=True)
        dot_r = max(3, int(4 * s_scale))
        dy_c = py0 + pip_h + int(14 * s_scale)
        draw.ellipse([px0 + int(8 * s_scale) - dot_r, dy_c - dot_r,
                      px0 + int(8 * s_scale) + dot_r, dy_c + dot_r], fill=(245, 185, 92, 255))
        draw.text((px0 + int(20 * s_scale), py0 + pip_h + int(5 * s_scale)),
                  "CAM 16:9  ·  THROUGH THE LENS", font=f_pip, fill=(236, 232, 225, 235))
    else:
        f_mode = _load_font(max(11, int(16 * s_scale)), mono=True)
        tw = draw.textlength(mode_label, font=f_mode)
        bw = int(tw + 28 * s_scale)
        bh = int(34 * s_scale)
        bx0 = w - pad_x - bw
        by0 = pad_y
        draw.rounded_rectangle(
            [bx0, by0, bx0 + bw, by0 + bh],
            radius=int(7 * s_scale),
            fill=(16, 20, 27, 195),
            outline=(23, 179, 174, 170),
            width=max(1, int(1.5 * s_scale)),
        )
        draw.text((bx0 + int(14 * s_scale), by0 + int(7 * s_scale)), mode_label,
                  font=f_mode, fill=(224, 240, 238, 240))

    # 2. Clean translucent title pill (top-left)
    f_title = _load_font(max(11, int(16 * s_scale)), bold=True)
    title_str = "SANDCASTLES ALL THE WAY DOWN  ·  MAKING OF"
    ttw = draw.textlength(title_str, font=f_title)
    tbw = int(ttw + 28 * s_scale)
    tbh = int(34 * s_scale)
    draw.rounded_rectangle(
        [pad_x, pad_y, pad_x + tbw, pad_y + tbh],
        radius=int(7 * s_scale),
        fill=(14, 18, 24, 190),
        outline=(201, 164, 107, 130),
        width=max(1, int(1.5 * s_scale)),
    )
    draw.text((pad_x + int(14 * s_scale), pad_y + int(7 * s_scale)), title_str,
              font=f_title, fill=(244, 240, 232, 240))

    # 3. Bottom-left editorial caption card (clean 1- or 2-line word wrap + visible ATTEMPT tag!)
    f_meta = _load_font(max(11, int(16 * s_scale)), mono=True)
    f_desc = _load_font(max(14, int(23 * s_scale)), bold=True)

    is_attempt = bool(step.get("is_attempt")) and custom_meta is None
    rev_round = int(step.get("rev_round", 1 if step.get("is_revision") else 0)) if custom_meta is None else 0
    badge_text = None
    if is_attempt:
        badge_text = step.get("attempt_badge") or "ATTEMPT  ·  THROWN AWAY"
    elif rev_round == 1:
        badge_text = "ROUND 2  ·  REVISION"
    elif rev_round >= 2:
        badge_text = "REVISION 2  ·  FINE SAND & CALM LENS"

    meta_str = custom_meta or f"STEP {step_idx + 1:02d} / {total_steps:02d}   ·   {step['clock'] or '--:--:--'}   ·   {step['who'].upper()}"
    desc_raw = custom_desc if custom_desc is not None else step["desc"]
    max_text_w = int(min(w - 2 * pad_x - 56 * s_scale, 1220 * s_scale))
    desc_lines = _wrap_text(draw, desc_raw, f_desc, max_text_w, max_lines=2)

    meta_w = draw.textlength(meta_str, font=f_meta)
    tag_pad_w = 0
    if badge_text:
        tag_tw = draw.textlength(badge_text, font=f_meta)
        tag_pad_w = int(tag_tw + 38 * s_scale)
    desc_w = max((draw.textlength(ln, font=f_desc) for ln in desc_lines), default=0)
    card_w = int(min(w - 2 * pad_x, max(meta_w + tag_pad_w, desc_w) + 48 * s_scale))
    line_h = int(28 * s_scale)
    card_h = int((50 + len(desc_lines) * 28) * s_scale)
    cx0 = pad_x
    cy0 = h - pad_y - card_h - int(8 * s_scale)

    # Distinct accents: coral (ATTEMPT), warm gold (Revision 1), sunlit turquoise (Revision 2), brass/teal (Round 1)
    if is_attempt:
        card_outline = (224, 118, 76, 215)
        accent_bar = (228, 104, 72, 250)
    elif rev_round >= 2:
        card_outline = (92, 212, 204, 210)
        accent_bar = (42, 204, 196, 250)
    elif rev_round == 1:
        card_outline = (232, 184, 98, 200)
        accent_bar = (232, 184, 98, 245)
    else:
        card_outline = (201, 164, 107, 130)
        accent_bar = (23, 179, 174, 245)

    draw.rounded_rectangle(
        [cx0, cy0, cx0 + card_w, cy0 + card_h],
        radius=int(10 * s_scale),
        fill=(14, 18, 24, 212),
        outline=card_outline,
        width=max(1, int(2.0 * s_scale if is_attempt else 1.5 * s_scale)),
    )
    draw.rounded_rectangle(
        [cx0 + int(10 * s_scale), cy0 + int(12 * s_scale),
         cx0 + int(15 * s_scale), cy0 + card_h - int(12 * s_scale)],
        radius=int(2 * s_scale),
        fill=accent_bar,
    )
    draw.text((cx0 + int(26 * s_scale), cy0 + int(12 * s_scale)),
              meta_str, font=f_meta, fill=(201, 164, 107, 235))
    if badge_text:
        pill_x0 = int(cx0 + int(26 * s_scale) + meta_w + 14 * s_scale)
        pill_y0 = cy0 + int(9 * s_scale)
        pill_w = int(draw.textlength(badge_text, font=f_meta) + 20 * s_scale)
        pill_h = int(23 * s_scale)
        if is_attempt:
            p_fill = (196, 74, 48, 225)
            p_out = (248, 178, 144, 215)
            p_txt = (255, 246, 240, 255)
        elif rev_round >= 2:
            p_fill = (20, 128, 124, 225)
            p_out = (128, 232, 224, 220)
            p_txt = (238, 255, 253, 255)
        else:
            p_fill = (158, 114, 42, 220)
            p_out = (242, 204, 130, 215)
            p_txt = (255, 248, 234, 255)
        draw.rounded_rectangle(
            [pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + pill_h],
            radius=int(5 * s_scale),
            fill=p_fill,
            outline=p_out,
            width=max(1, int(1.0 * s_scale)),
        )
        draw.text((pill_x0 + int(10 * s_scale), pill_y0 + int(3 * s_scale)),
                  badge_text, font=f_meta, fill=p_txt)
    for li, ln in enumerate(desc_lines):
        draw.text((cx0 + int(26 * s_scale), cy0 + int(35 * s_scale) + li * line_h),
                  ln, font=f_desc, fill=(246, 243, 237, 250))

    # 4. Thin timeline progress bar along the bottom edge
    bar_h = max(3, int(5 * s_scale))
    draw.rectangle([0, h - bar_h, w, h], fill=(20, 24, 30, 180))
    fill_w = int(w * max(0.0, min(1.0, progress)))
    if fill_w > 0:
        draw.rectangle([0, h - bar_h, fill_w, h], fill=(23, 179, 174, 240))

    if hud_alpha < 0.995:
        ov_arr = np.asarray(overlay, dtype=np.uint8).copy()
        ov_arr[..., 3] = np.clip(ov_arr[..., 3].astype(np.float32) * hud_alpha, 0, 255).astype(np.uint8)
        overlay = Image.fromarray(ov_arr, mode="RGBA")

    out = Image.alpha_composite(base, overlay).convert("RGB")
    return np.asarray(out, dtype=np.uint8)


def _render_chapter_card(width, height, progress, kicker="ROUND 2  ·  REVISION",
                         title="Acting on the Owner's Notes",
                         subtitle="True grain origins  ·  Droste spiral camera  ·  Dressed stone courtyard  ·  Volume cup fill",
                         theme="gold"):
    """Clean editorial dark-slate chapter slate separating documentary acts (gold = Rev 1, teal = Rev 2)."""
    from PIL import Image, ImageDraw
    import numpy as np

    im = Image.new("RGB", (width, height), (15, 19, 26))
    draw = ImageDraw.Draw(im)
    s = width / 1920.0

    if theme == "teal":
        pill_fill, pill_out, pill_txt = (20, 128, 124), (128, 232, 224), (238, 255, 253)
        rule_col = (56, 204, 196)
        frame_col = (54, 92, 96)
    else:
        pill_fill, pill_out, pill_txt = (158, 114, 42), (242, 204, 130), (255, 248, 234)
        rule_col = (232, 184, 98)
        frame_col = (68, 76, 88)

    # Subtle architectural framing hairlines
    m_x, m_y = int(120 * s), int(110 * s)
    draw.rectangle([m_x, m_y, width - m_x, height - m_y], outline=frame_col, width=max(1, int(1.5 * s)))

    f_kick = _load_font(max(14, int(24 * s)), mono=True)
    f_title = _load_font(max(28, int(62 * s)), bold=True)
    f_sub = _load_font(max(15, int(24 * s)), bold=False)

    cy = int(height * 0.45)
    k_txt = _sanitize_text(kicker, f_kick)
    t_txt = _sanitize_text(title, f_title)
    s_txt = _sanitize_text(subtitle, f_sub)

    kw = draw.textlength(k_txt, font=f_kick)
    tw = draw.textlength(t_txt, font=f_title)
    sw = draw.textlength(s_txt, font=f_sub)

    # Pill around kicker
    pw, ph = int(kw + 36 * s), int(38 * s)
    px0 = (width - pw) // 2
    py0 = cy - int(84 * s)
    draw.rounded_rectangle([px0, py0, px0 + pw, py0 + ph], radius=int(7 * s),
                           fill=pill_fill, outline=pill_out, width=max(1, int(1.5 * s)))
    draw.text(((width - kw) / 2.0, py0 + int(6 * s)), k_txt, font=f_kick, fill=pill_txt)

    draw.text(((width - tw) / 2.0, cy - int(18 * s)), t_txt, font=f_title, fill=(246, 242, 235))

    # Thin accent rule
    rw = int(180 * s)
    ry = cy + int(70 * s)
    draw.rectangle([(width - rw) // 2, ry, (width + rw) // 2, ry + max(2, int(3 * s))], fill=rule_col)

    draw.text(((width - sw) / 2.0, cy + int(94 * s)), s_txt, font=f_sub, fill=(204, 200, 192))

    # Bottom progress bar matching HUD
    bar_h = max(3, int(5 * s))
    draw.rectangle([0, height - bar_h, width, height], fill=(20, 24, 30))
    fill_w = int(width * max(0.0, min(1.0, progress)))
    if fill_w > 0:
        draw.rectangle([0, height - bar_h, fill_w, height], fill=rule_col)

    return np.asarray(im, dtype=np.uint8)


def _diagonal_wipe(img_a, img_b, t):
    """Smooth diagonal shader-reveal wipe from img_a to img_b with a crisp glowing edge."""
    import numpy as np
    h, w, _ = img_a.shape
    t = max(0.0, min(1.0, t))
    te = t * t * (3.0 - 2.0 * t)
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    u = 0.80 * xs + 0.20 * ys
    edge = te * 1.12 - 0.06
    mask = np.clip((edge - u) / 0.018, 0.0, 1.0)[..., None]
    out = img_a.astype(np.float32) * (1.0 - mask) + img_b.astype(np.float32) * mask
    line = np.exp(-((u - edge) / 0.0045) ** 2)[..., None] * (1.0 if 0.02 < t < 0.98 else 0.0)
    out = np.clip(out + line * np.array([23.0, 195.0, 188.0], dtype=np.float32), 0.0, 255.0)
    return out.astype(np.uint8)


def _ken_burns(img, zoom=1.0, pan_x=0.0, pan_y=0.0):
    """Subtle smooth micro-zoom/drift so holds feel cinematically alive."""
    from PIL import Image
    import numpy as np
    if abs(zoom - 1.0) < 1e-4 and abs(pan_x) < 1e-4 and abs(pan_y) < 1e-4:
        return img
    h, w, _ = img.shape
    cw = w / zoom
    ch = h / zoom
    cx = w * 0.5 + pan_x * (w - cw) * 0.5
    cy = h * 0.5 + pan_y * (h - ch) * 0.5
    x0 = max(0.0, min(w - cw, cx - cw * 0.5))
    y0 = max(0.0, min(h - ch, cy - ch * 0.5))
    im = Image.fromarray(img, mode="RGB")
    cropped = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.Resampling.BILINEAR)
    return np.asarray(cropped, dtype=np.uint8)


def compute_assembly_plan(steps, width, height, target_seconds, fps=30, anim_burst=0,
                          finale_burst=0, final_film_source=None, finale_seconds=9.0):
    """Compute exact per-step frame counts & finale duration (pure Python, testable on 45-100+ steps)."""
    total_steps = len(steps)

    # 1. Cached outside-set animation bursts
    anim_map = {}
    if anim_burst > 0:
        for idx, st in enumerate(steps):
            pat = os.path.join(CACHE_DIR, f"{st['stem']}__anim_f*__{width}x{height}.png")
            found = sorted(glob.glob(pat))
            if len(found) >= 8:
                anim_map[idx] = found

    # 2. Finale frames: prefer REAL finished 1080p film frames over Blender fallback burst!
    finale_mode = None
    finale_frames_count = 0
    finale_hold_frames = 0
    finale_files = []
    finale_step = None

    if final_film_source is not None:
        finale_mode = final_film_source["kind"]  # "dir" or "mp4"
        avail = len(final_film_source["frames"]) if finale_mode == "dir" else final_film_source["nb_frames"]
        desired = int(round(finale_seconds * fps))
        finale_frames_count = min(avail, max(60, desired))
        finale_hold_frames = 20  # gentle 0.67s closing breath on the revealed second sculpture
        finale_step = steps[-1]
    elif finale_burst > 0:
        for i in range(total_steps - 1, -1, -1):
            st = steps[i]
            pat = os.path.join(CACHE_DIR, f"{st['stem']}__finale_f*__{width}x{height}.png")
            found = sorted(glob.glob(pat))
            if found:
                finale_mode = "blender_burst"
                finale_files = found
                finale_frames_count = len(found)
                finale_hold_frames = 30
                finale_step = st
                break

    has_r0 = any(st.get("rev_round", 0) == 0 for st in steps)
    has_r1 = any(st.get("rev_round", 0) == 1 for st in steps)
    has_r2 = any(st.get("rev_round", 0) >= 2 for st in steps)
    chapter_cards = []
    if has_r0 and has_r1:
        chapter_cards.append(1)
    if (has_r0 or has_r1) and has_r2:
        chapter_cards.append(2)
    per_card_frames = 42 if len(chapter_cards) >= 2 else 48
    chapter_card_frames = per_card_frames * len(chapter_cards)

    anim_total_frames = sum(len(v) for v in anim_map.values())
    finale_total_frames = finale_frames_count + finale_hold_frames
    non_anim_steps = max(1, total_steps - len(anim_map))

    # Reserve exact frames for bursts + chapter card(s) + finale, then allocate smoothly across all non-anim steps.
    # Scales cleanly from 15 steps up to 120+ steps inside 68-86 s!
    target_total = int(round(target_seconds * fps))
    avail_for_steps = max(non_anim_steps * 10, target_total - anim_total_frames - finale_total_frames - chapter_card_frames)
    base_fr = max(10, int(round(avail_for_steps / non_anim_steps)))

    step_budgets = []
    for idx in range(total_steps):
        if idx in anim_map:
            step_budgets.append(len(anim_map[idx]))
            continue
        n_fr = base_fr
        if idx == 0:
            n_fr = max(16, int(round(base_fr * 0.95)))
        elif idx == total_steps - 1 and finale_mode is None:
            n_fr = max(36, int(round(base_fr * 1.65)))
        step_budgets.append(n_fr)

    est_total_frames = sum(step_budgets) + chapter_card_frames + finale_total_frames
    xfade_len = min(5, max(2, base_fr // 5))
    return {
        "anim_map": anim_map,
        "chapter_cards": chapter_cards,
        "per_card_frames": per_card_frames,
        "chapter_card_frames": chapter_card_frames,
        "finale_mode": finale_mode,
        "finale_files": finale_files,
        "finale_frames_count": finale_frames_count,
        "finale_hold_frames": finale_hold_frames,
        "finale_step": finale_step,
        "step_budgets": step_budgets,
        "base_fr": base_fr,
        "xfade_len": xfade_len,
        "est_total_frames": est_total_frames,
        "est_seconds": est_total_frames / float(fps),
    }


def run_assemble(steps, width, height, out_mp4, target_seconds=72.0, fps=30,
                 anim_burst=0, finale_burst=0, final_film_path=None,
                 finale_seconds=9.0, allow_rough_finale=False):
    from PIL import Image
    import numpy as np

    # Keep only steps that actually have cached renders (safe when new steps arrive after GPU budget closes)
    def _has_cached_data(st):
        for p in ("eevee", "solid", "wire", "lens"):
            if os.path.exists(_cache_key_path(st, p, width, height)):
                return True
        if anim_burst > 0 and glob.glob(os.path.join(CACHE_DIR, f"{st['stem']}__anim_f*__{width}x{height}.png")):
            return True
        return False

    cached_steps = [st for st in steps if _has_cached_data(st)]
    if len(cached_steps) < len(steps):
        skipped = [f"{st['num']:04d}" for st in steps if st not in cached_steps]
        print(f"[timelapse] Skipping {len(skipped)} uncached step(s) in CPU-only assembly: {', '.join(skipped)}")
    steps = cached_steps

    total_steps = len(steps)
    if total_steps == 0:
        raise RuntimeError("No cached steps found in timelapse/cache/")

    has_rev = any(st.get("is_revision") for st in steps)
    has_rev2 = any(st.get("rev_round", 0) >= 2 for st in steps)
    final_film_source = discover_finished_film_source(
        explicit_path=final_film_path, target_w=width, target_h=height,
        allow_rough=allow_rough_finale, require_round2=has_rev, require_rev2=has_rev2,
    )
    if final_film_source is not None:
        print(f"[timelapse] Finale source: REAL FINISHED FILM ({final_film_source['kind']}: {final_film_source['label']} {final_film_source['size'][0]}x{final_film_source['size'][1]})")
    elif finale_burst > 0:
        print("[timelapse] Finale source: Blender CAM16x9 fallback burst (no native-res finished film detected yet)")
    else:
        print("[timelapse] Finale source: final step through-the-lens wipe (pass --final-frames or render renders/final/16x9 for live film finale)")

    plan_info = compute_assembly_plan(
        steps, width, height, target_seconds, fps=fps, anim_burst=anim_burst,
        finale_burst=finale_burst, final_film_source=final_film_source, finale_seconds=finale_seconds,
    )
    anim_map = plan_info["anim_map"]
    step_budgets = plan_info["step_budgets"]
    xfade_len = plan_info["xfade_len"]
    est_total_frames = plan_info["est_total_frames"]

    print(f"[timelapse] Assembly plan: {total_steps} steps, {len(anim_map)} outside-set motion bursts, "
          f"base={plan_info['base_fr']}f/step, xfade={xfade_len}f, finale={plan_info['finale_frames_count']}+{plan_info['finale_hold_frames']}f "
          f"-> est {est_total_frames}f ({plan_info['est_seconds']:.2f}s @ {fps} fps)")

    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    # Match Astra's verified 12-bit 4:4:4 sRGB -> limited-range BT.709 conversion & 1/1/1 tags!
    vf = (
        f"fps={fps},"
        "scale=out_color_matrix=bt709:in_range=full:out_range=limited,format=yuv444p12le,"
        "colorspace=ispace=bt709:itrc=srgb:iprimaries=bt709:irange=tv:all=bt709:"
        "range=tv:format=yuv420p:dither=fsb,setsar=1"
    )
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps),
        "-i", "-",
        "-an",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-profile:v", "high",
        "-crf", "15", "-maxrate", "24M", "-bufsize", "36M",
        "-g", str(2 * fps),
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-movflags", "+faststart",
        out_mp4,
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    def load_img(path):
        im = Image.open(path).convert("RGB")
        if im.size != (width, height):
            im = im.resize((width, height), Image.Resampling.LANCZOS)
        return np.asarray(im, dtype=np.uint8)

    def load_pass(st, pname):
        p = _cache_key_path(st, pname, width, height)
        if not os.path.exists(p):
            return None
        return load_img(p)

    frame_counter = 0
    prev_last_raw = None
    shown_chapters = set()
    chapter_cards = set(plan_info.get("chapter_cards", []))
    per_card_frames = plan_info.get("per_card_frames", 48)
    chapter_specs = {
        1: (
            "ROUND 2  ·  REVISION",
            "Acting on the Owner's Notes",
            "True grain origins  ·  Droste spiral camera  ·  Dressed stone courtyard  ·  Volume cup fill",
            "gold",
        ),
        2: (
            "REVISION 2",
            "Fine Sand & a Calm Lens",
            "Straight mold lift  ·  Real sculpture collapse  ·  Fine continuous sand  ·  Slow 25-deg arc",
            "teal",
        ),
    }

    try:
        for idx, st in enumerate(steps):
            # Insert clean editorial chapter slate when crossing into Revision 1 (0043) or Revision 2 (0057)
            r_act = int(st.get("rev_round", 0))
            if r_act in chapter_cards and r_act not in shown_chapters:
                shown_chapters.add(r_act)
                kicker, ctitle, csub, ctheme = chapter_specs[r_act]
                fade_n = 8
                for ci in range(per_card_frames):
                    prog = (frame_counter + 1) / max(est_total_frames, 1)
                    card_rgb = _render_chapter_card(width, height, prog, kicker=kicker, title=ctitle,
                                                    subtitle=csub, theme=ctheme)
                    if prev_last_raw is not None and ci < fade_n:
                        a = (ci + 1) / float(fade_n + 1)
                        out_rgb = (prev_last_raw.astype(np.float32) * (1.0 - a) + card_rgb.astype(np.float32) * a).astype(np.uint8)
                    else:
                        out_rgb = card_rgb
                    proc.stdin.write(out_rgb.tobytes())
                    frame_counter += 1
                    if ci == per_card_frames - 1:
                        prev_last_raw = card_rgb

            # 1. Outside-set live animation milestone (mold lift -> crumbs -> sweep -> flip + cameras diving in!)
            if idx in anim_map:
                a_files = anim_map[idx]
                lens_pip = load_pass(st, "lens")
                for ai, fp in enumerate(a_files):
                    raw = load_img(fp)
                    prog = (frame_counter + 1) / max(est_total_frames, 1)
                    if prev_last_raw is not None and ai < xfade_len:
                        alpha = (ai + 1) / (xfade_len + 1)
                        scene_rgb = (
                            prev_last_raw.astype(np.float32) * (1.0 - alpha)
                            + raw.astype(np.float32) * alpha
                        ).astype(np.uint8)
                    else:
                        scene_rgb = raw
                    frame = _apply_hud(scene_rgb, st, idx, total_steps,
                                       "OUTSIDE SET  ·  LIVE ANIMATION", prog, pip_rgb=lens_pip)
                    proc.stdin.write(frame.tobytes())
                    frame_counter += 1
                    if ai == len(a_files) - 1:
                        prev_last_raw = raw
                continue

            plan = classify_step_plan(st, idx, total_steps)
            imgs = {}
            for pname in plan["passes"]:
                arr = load_pass(st, pname)
                if arr is not None:
                    imgs[pname] = arr

            # Fallback: if step was previously cached under a different pass set, pick whatever exists!
            if not imgs:
                for fallback_p in ("eevee", "solid", "wire", "lens"):
                    arr = load_pass(st, fallback_p)
                    if arr is not None:
                        imgs[fallback_p] = arr
            if not imgs:
                continue

            n_fr = step_budgets[idx]
            has_wire = "wire" in imgs
            has_solid = "solid" in imgs
            has_eevee = "eevee" in imgs
            has_lens = "lens" in imgs
            is_set = plan["kind"] in ("set_transition", "set_polish")

            for f_i in range(n_fr):
                u = f_i / max(n_fr - 1, 1)
                prog = (frame_counter + 1) / max(est_total_frames, 1)
                # Keep full-set steps rock-steady on locked tripod so every polish change pops crisply;
                # give standalone part steps a gentle micro-zoom!
                zoom = 1.0 if is_set else (1.0 + 0.022 * u)
                pan = 0.0 if is_set else ((u - 0.5) * 0.30 * (1.0 if idx % 2 == 0 else -1.0))
                pip = None

                if st["num"] == 1 or "empty" in st["desc"].lower():
                    raw = _ken_burns(imgs[next(iter(imgs))], zoom=1.0 + 0.02 * u)
                    mode_lbl = "VIEWPORT  ·  EMPTY SCENE"
                elif has_wire and has_solid and not has_eevee:
                    if u < 0.32:
                        raw = imgs["wire"]
                        mode_lbl = "WIREFRAME  ·  TOPOLOGY"
                    elif u < 0.68:
                        raw = _diagonal_wipe(imgs["wire"], imgs["solid"], (u - 0.32) / 0.36)
                        mode_lbl = "WIREFRAME  →  SOLID CLAY"
                    else:
                        raw = imgs["solid"]
                        mode_lbl = "WORKBENCH  ·  SOLID + CAVITY"
                    raw = _ken_burns(raw, zoom=zoom, pan_x=pan)
                elif has_wire and has_solid and has_eevee and not has_lens:
                    if u < 0.25:
                        raw = imgs["wire"]
                        mode_lbl = "WIREFRAME  ·  TOPOLOGY"
                    elif u < 0.52:
                        raw = _diagonal_wipe(imgs["wire"], imgs["solid"], (u - 0.25) / 0.27)
                        mode_lbl = "WIREFRAME  →  SOLID CLAY"
                    elif u < 0.78:
                        raw = _diagonal_wipe(imgs["solid"], imgs["eevee"], (u - 0.52) / 0.26)
                        mode_lbl = "SOLID  →  EEVEE SHADED"
                    else:
                        raw = imgs["eevee"]
                        mode_lbl = "EEVEE  ·  MATERIAL PREVIEW"
                    raw = _ken_burns(raw, zoom=zoom, pan_x=pan)
                elif has_solid and has_eevee and not has_lens:
                    if u < 0.25:
                        raw = imgs["solid"]
                        mode_lbl = "WORKBENCH  ·  SOLID + CAVITY"
                    elif u < 0.60:
                        raw = _diagonal_wipe(imgs["solid"], imgs["eevee"], (u - 0.25) / 0.35)
                        mode_lbl = "SOLID  →  EEVEE SHADED"
                    else:
                        raw = imgs["eevee"]
                        mode_lbl = "EEVEE  ·  MATERIAL PREVIEW"
                    raw = _ken_burns(raw, zoom=zoom, pan_x=pan)
                elif has_eevee and has_lens:
                    if idx == total_steps - 1 and plan_info["finale_mode"] is None:
                        if u < 0.42:
                            raw = imgs["eevee"]
                            pip = imgs["lens"]
                            mode_lbl = "SET VIEW  +  CAM 16:9"
                        elif u < 0.58:
                            raw = _diagonal_wipe(imgs["eevee"], imgs["lens"], (u - 0.42) / 0.16)
                            mode_lbl = "THROUGH THE LENS"
                        else:
                            raw = _ken_burns(imgs["lens"], zoom=1.0 + 0.015 * (u - 0.58))
                            mode_lbl = "FINAL RENDER  ·  CAM 16:9"
                    else:
                        if has_solid and u < 0.30:
                            raw = _diagonal_wipe(imgs["solid"], imgs["eevee"], u / 0.30)
                            mode_lbl = "WORKBENCH  →  EEVEE SET"
                        else:
                            raw = imgs["eevee"]
                            pip = imgs["lens"]
                            mode_lbl = "SET VIEW  +  CAM 16:9"
                else:
                    key = "eevee" if has_eevee else ("solid" if has_solid else next(iter(imgs)))
                    raw = _ken_burns(imgs[key], zoom=zoom, pan_x=pan)
                    mode_lbl = "EEVEE  ·  SHADER & SIM" if key == "eevee" else "WORKBENCH"

                # Crossfade ONLY the 3D scene layer so HUD typography & PiP stay 100% crisp!
                if prev_last_raw is not None and f_i < xfade_len:
                    alpha = (f_i + 1) / (xfade_len + 1)
                    scene_rgb = (
                        prev_last_raw.astype(np.float32) * (1.0 - alpha)
                        + raw.astype(np.float32) * alpha
                    ).astype(np.uint8)
                else:
                    scene_rgb = raw

                frame = _apply_hud(scene_rgb, st, idx, total_steps, mode_lbl, prog, pip_rgb=pip)
                proc.stdin.write(frame.tobytes())
                frame_counter += 1
                if f_i == n_fr - 1:
                    prev_last_raw = raw

        # 2. Grand Finale: REAL FINISHED FILM FRAMES (1x real time, HUD fades cleanly to pure full-bleed film!)
        f_mode = plan_info["finale_mode"]
        f_count = plan_info["finale_frames_count"]
        f_hold = plan_info["finale_hold_frames"]
        f_step = plan_info["finale_step"]

        if f_mode in ("dir", "mp4") and f_count > 0:
            if f_mode == "dir":
                frame_iter = (load_img(fp) for fp in final_film_source["frames"][:f_count])
            else:
                frame_iter = _stream_mp4_frames(final_film_source["path"], width, height, f_count)

            last_film_raw = None
            wipe_len = 12
            hud_hold = 45   # 1.5 s badge introducing finished film
            hud_fade = 18   # 0.6 s smooth fade to pure unobstructed film

            for bi, raw_b in enumerate(frame_iter):
                last_film_raw = raw_b
                prog = (frame_counter + 1) / max(est_total_frames, 1)
                if prev_last_raw is not None and bi < wipe_len:
                    raw_show = _diagonal_wipe(prev_last_raw, raw_b, (bi + 1) / float(wipe_len))
                    lbl = "THROUGH THE LENS  ·  FINISHED FILM"
                else:
                    raw_show = raw_b
                    lbl = "FINISHED FILM  ·  CAM 16:9  (1x REAL TIME)"

                if bi < hud_hold:
                    h_alpha = 1.0
                elif bi < hud_hold + hud_fade:
                    h_alpha = 1.0 - (bi - hud_hold + 1) / float(hud_fade)
                else:
                    h_alpha = 0.0

                if has_rev2:
                    f_meta = "FINISHED FILM  ·  REVISION 2  ·  1920x1080  ·  30 FPS"
                    f_desc = "Sandcastles All the Way Down — final loop (calm lens, fine continuous sand, dressed courts)"
                else:
                    f_meta = "FINISHED FILM  ·  ROUND 2 REVISION  ·  1920x1080  ·  30 FPS"
                    f_desc = "Sandcastles All the Way Down — final loop (spiral camera, dressed court, marble to slate)"

                frame = _apply_hud(
                    raw_show, f_step, total_steps - 1, total_steps, lbl, prog,
                    hud_alpha=h_alpha,
                    custom_meta=f_meta,
                    custom_desc=f_desc,
                )
                proc.stdin.write(frame.tobytes())
                frame_counter += 1

            # Brief calm hold on the final revealed frame (pure unobstructed picture)
            if last_film_raw is not None and f_hold > 0:
                for _ in range(f_hold):
                    proc.stdin.write(last_film_raw.tobytes())
                    frame_counter += 1

        elif f_mode == "blender_burst" and plan_info["finale_files"] and f_step is not None:
            burst_imgs = [load_img(fp) for fp in plan_info["finale_files"]]
            for bi, raw_b in enumerate(burst_imgs):
                prog = (frame_counter + 1) / max(est_total_frames, 1)
                if prev_last_raw is not None and bi < 8:
                    raw_show = _diagonal_wipe(prev_last_raw, raw_b, (bi + 1) / 8.0)
                    lbl = "THROUGH THE LENS  ·  LIVE ANIMATION"
                else:
                    raw_show = raw_b
                    lbl = "FINAL RENDER  ·  CAM 16:9  (3x SPEED)"
                frame = _apply_hud(raw_show, f_step, total_steps - 1, total_steps, lbl, prog)
                proc.stdin.write(frame.tobytes())
                frame_counter += 1

            last_raw = burst_imgs[0]
            for hi in range(f_hold):
                u_h = hi / max(f_hold - 1, 1)
                raw_h = _ken_burns(last_raw, zoom=1.0 + 0.015 * u_h)
                frame = _apply_hud(raw_h, f_step, total_steps - 1, total_steps,
                                   "FINISHED SCENE  ·  CAM 16:9", 1.0)
                proc.stdin.write(frame.tobytes())
                frame_counter += 1
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")
    print(f"[timelapse] Encoded {out_mp4}: {frame_counter} frames ({frame_counter / fps:.2f}s @ {fps} fps, {width}x{height})")


# ==============================================================================
# CLI Entrypoint
# ==============================================================================

def main():
    if "--blender-worker" in sys.argv:
        i = sys.argv.index("--blender-worker")
        _blender_worker(sys.argv[i + 1])
        return

    ap = argparse.ArgumentParser(description="Build timelapse-16x9.mp4 from timelapse/steps/*.blend")
    ap.add_argument("--render", action="store_true", help="Render uncached step stills via Blender (run in gpu.py)")
    ap.add_argument("--assemble", action="store_true", help="Assemble cached stills + finished film into mp4 (CPU only)")
    ap.add_argument("--dry-run", action="store_true", help="Print step plan, cache status, and timing breakdown (no GPU/ffmpeg)")
    ap.add_argument("--test", action="store_true", help="10-second test build")
    ap.add_argument("--force", action="store_true", help="Re-render even if cached")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--duration", type=float, default=None, help="Target total duration in seconds (default 64-78s)")
    ap.add_argument("--anim-burst", type=int, default=0, help="Outside-view live animation frames per late milestone (e.g. 48)")
    ap.add_argument("--finale-burst", type=int, default=0, help="Fallback Blender CAM16x9 burst if no finished film exists")
    ap.add_argument("--final-frames", type=str, default=None, help="Explicit dir (renders/final/16x9) or 1080p mp4 for film finale")
    ap.add_argument("--finale-seconds", type=float, default=8.0, help="Seconds of real 1x finished film at end (default 8.0s)")
    ap.add_argument("--allow-rough-finale", action="store_true", help="Allow sub-1080p rough film as finale (testing only)")
    ap.add_argument("--out", type=str, default=None, help="Output mp4 path")
    args = ap.parse_args()

    steps = parse_steps()
    print(f"[timelapse] Found {len(steps)} steps in {STEPS_DIR}")
    if not steps:
        sys.exit("No step .blend files found.")

    if args.test:
        out_mp4 = args.out or os.path.join(ROOT_DIR, "scratch", "neon", "timelapse-test-10s.mp4")
        target_dur = args.duration if args.duration is not None else 11.0
    else:
        out_mp4 = args.out or os.path.join(ROOT_DIR, "timelapse-16x9.mp4")
        target_dur = args.duration if args.duration is not None else min(82.0, max(68.0, len(steps) * 1.15))

    if args.dry_run:
        anim_idx = _select_anim_indices(steps, max_bursts=4) if args.anim_burst > 0 else set()
        uncached = 0
        total_passes = 0
        for idx, st in enumerate(steps):
            pl = classify_step_plan(st, idx, len(steps))
            passes = list(pl["passes"])
            if idx in anim_idx:
                max_f = 237 if st.get("is_revision") else 207
                passes.extend([f"anim_f{int(round(k * max_f / max(args.anim_burst - 1, 1))):03d}" for k in range(args.anim_burst)])
            miss = sum(1 for p in passes if not os.path.exists(_cache_key_path(st, p, args.width, args.height)))
            uncached += miss
            total_passes += len(passes)
            mark = " [ANIM]" if idx in anim_idx else ""
            rr = int(st.get("rev_round", 0))
            rev_mark = " [REV2]" if rr >= 2 else (" [REV1]" if rr == 1 else "")
            print(f"  {st['num']:04d} | {st['who']:5s} | {pl['kind']:14s} | passes={','.join(pl['passes']):16s} | miss={miss:2d}{mark}{rev_mark} | {st['desc'][:62]}")
        has_rev = any(st.get("is_revision") for st in steps)
        has_rev2 = any(st.get("rev_round", 0) >= 2 for st in steps)
        src = discover_finished_film_source(args.final_frames, args.width, args.height,
                                            args.allow_rough_finale, require_round2=has_rev, require_rev2=has_rev2)
        info = compute_assembly_plan(steps, args.width, args.height, target_dur, 30,
                                     args.anim_burst, args.finale_burst, src, args.finale_seconds)
        print(f"[timelapse-dry-run] total_passes={total_passes}, uncached={uncached}, "
              f"chapters={info.get('chapter_cards', [])}, "
              f"finale_src={src['label'] if src else 'NONE (waiting for Rev-2 1080p final)'}, "
              f"est={info['est_total_frames']}f ({info['est_seconds']:.2f}s @ 30fps, base={info['base_fr']}f/step)")
        return

    if not args.render and not args.assemble:
        args.render = True
        args.assemble = True

    if args.render:
        run_render(steps, args.width, args.height, force=args.force,
                   anim_burst=args.anim_burst, finale_burst=args.finale_burst)
    if args.assemble:
        run_assemble(steps, args.width, args.height, out_mp4, target_seconds=target_dur, fps=30,
                     anim_burst=args.anim_burst, finale_burst=args.finale_burst,
                     final_film_path=args.final_frames, finale_seconds=args.finale_seconds,
                     allow_rough_finale=args.allow_rough_finale)


if __name__ == "__main__":
    main()
