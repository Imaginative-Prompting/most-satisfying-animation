#!/usr/bin/env python3
"""
Smart 4-Act Final Timelapse Manifest Builder for "First Impression" (`timelapse-16x9.mp4`).

Owned by loop4-agy-d. Scans all verified `.blend` snapshots in `timelapse/steps/` and
`timelapse/steps.md` (designed to scale cleanly from 24 to 60+ chronological snapshots)
and generates `timelapse/manifest_final.json` targeting **68–72 seconds** @ 1920x1080 30fps
while fitting comfortably within **~3–6 minutes of GPU time** (well inside the 15-min limit!).

4-Act Documentary Structure:
  - Act 1 (~20s, Workbench wireframe -> clay_wire -> clay):
      Empty blueprint grid -> workbench -> room/window -> job-case cabinet -> workshop &
      foreground props -> hero cast-iron press assembled piece-by-piece on a smooth
      room-safe workshop overview orbit.
  - Act 2 (~16s, Wide Camera-Prop Reveal -> Diagonal Wipe into EEVEE -> Look A vs B -> v1->v2 leap):
      Wide overview showing our glowing amber 3D scene camera prop standing in the workshop,
      wiping clay -> EEVEE materials, then through-the-lens Look A v1 vs rejected Look B v1,
      and the dramatic Look v1 -> Look v2 realism jump.
  - Act 3 (~20s, EEVEE Animation, Honest Debugging Story & Micro-Craft Polish):
      Rough loop animation pass -> Stranger Check #1 clipping fix & sculpted rear platen X-ribs
      (climax frame f=173!) -> praying-mantis IK elbow fix wipe -> sunbeam mist experiment ->
      foundry & printshop polish passes -> smooth animated climax clip on the final polish step!
  - Act 4 (~13–14s, Grand Finale Breakdown Wipe into ACTUAL Rendered Cycles Beauty Footage):
      Diagonal VFX wipe from EEVEE directly into `renders/final-16x9/` (0s extra GPU!),
      holding/playing finished Cycles footage smoothly to ~70s (leaving first & last 1s clean for VO).

Usage:
  python3 timelapse/build_final_manifest.py
  python3 timelapse/build_final_manifest.py --out timelapse/manifest_final.json --target-s 70.0
  python3 timelapse/build_final_manifest.py --final-frames renders/final-16x9
"""
import argparse
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEPS_DIR = os.path.join(ROOT, "timelapse", "steps")
STEPS_MD = os.path.join(ROOT, "timelapse", "steps.md")
DEFAULT_OUT = os.path.join(ROOT, "timelapse", "manifest_final.json")
DEFAULT_CUE = os.path.join(ROOT, "timelapse", "cue_sheet_preview.md")


def load_steps():
    md_map = {}
    if os.path.exists(STEPS_MD):
        with open(STEPS_MD) as f:
            for line in f:
                m = re.match(r"^\|\s*(\d+)\s*\|\s*`([^`]+)`\s*\|\s*([^|]+)\|\s*([^|]+)\|", line.strip())
                if m:
                    md_map[m.group(2).strip()] = (int(m.group(1)), m.group(3).strip(), m.group(4).strip())

    rows = []
    for path in sorted(glob.glob(os.path.join(STEPS_DIR, "*.blend"))):
        fname = os.path.basename(path)
        m = re.match(r"^(\d{4})-", fname)
        num = int(m.group(1)) if m else 9999
        _, ts, note = md_map.get(fname, (num, "", fname))
        rows.append({"num": num, "file": fname, "time": ts, "note": note})
    return rows


def find_step(rows, *keywords):
    for kw in keywords:
        for r in rows:
            if kw in r["file"].lower():
                return r
    return None


def find_last_step(rows, *keywords):
    for kw in keywords:
        matches = [r for r in rows if kw in r["file"].lower()]
        if matches:
            return matches[-1]
    return None


def classify_act(row):
    low = row["file"].lower()
    n = row["num"]
    if n <= 13 or any(k in low for k in (
        "empty", "env-workbench", "env-room", "job-case", "workshop-props",
        "foreground-props", "dust-and-foliage", "hero-press-frame", "hero-frame",
        "hero-flywheel", "hero-copper-plate", "hero-bed-plate", "hero-ink-",
        "hero-rollers", "hero-platen", "hero-spring-trays", "hero-grippers"
    )):
        return 1
    if n <= 19 and not ("animated" in low):
        return 2
    return 3


def pick_evenly(items, max_n):
    if max_n <= 0:
        return []
    if len(items) <= max_n:
        return list(items)
    if max_n == 1:
        return [items[-1]]
    idxs = sorted({int(round(i * (len(items) - 1) / (max_n - 1))) for i in range(max_n)})
    return [items[i] for i in idxs]


def build_final_manifest(target_s=70.0, final_frames_dir="renders/final-16x9", out_path=DEFAULT_OUT):
    rows = load_steps()
    if not rows:
        raise RuntimeError(f"No .blend files found in {STEPS_DIR}")

    fps = 30
    # Room-safe workshop overview arc strictly inside printshop walls (window_wall_x=-1.55, back_wall_y=+1.25)
    orbit_cfg = {
        "target": [0.0, -0.02, 0.28],
        "radius": 1.56,
        "elevation_deg": 25.0,
        "lens_mm": 40.0,
    }

    act1_rows = [r for r in rows if classify_act(r) == 1]
    act2_rows = [r for r in rows if classify_act(r) == 2]
    act3_rows = [r for r in rows if classify_act(r) == 3]

    # Reserve exact balanced target budgets across the 4 acts (sum = target_s ~ 70s)
    # Account for crossfade overlap (~0.15s per cut -> add slight buffer so composed duration lands dead on 68-72s!)
    segments = []
    seg_idx = 0

    def add_seg(seg):
        nonlocal seg_idx
        seg_idx += 1
        seg["id"] = f"s{seg_idx:02d}"
        segments.append(seg)

    # =========================================================================
    # ACT 1 (~20s): Empty Blueprint Grid -> Environment -> Hero Press Piece-by-Piece
    # =========================================================================
    # Include all key chronological build steps (up to 14 distinct Workbench shots -> ~1.55s each!)
    a1_chosen = pick_evenly(act1_rows, 14)
    az = -44.0
    az_step = 58.0 / max(1, len(a1_chosen))

    for i, r in enumerate(a1_chosen):
        low = r["file"].lower()
        if i == 0 or "empty" in low:
            look = "wireframe"
            show_grid = True
            dur = 1.80  # calm 1s silent opening on blueprint grid before VO enters!
            rf = 30
        elif any(k in low for k in ("workbench", "room-window")):
            look = "clay_wire"
            show_grid = False
            dur = 1.55
            rf = 26
        else:
            look = "clay"
            show_grid = False
            dur = 1.48
            rf = 24
        add_seg({
            "act": 1,
            "step": r["file"],
            "mode": "orbit",
            "look": look,
            "duration_s": dur,
            "render_frames": rf,
            "orbit_deg": [round(az, 1), round(az + az_step, 1)],
            "scene_frame": 1,
            "camera_name": "Cam_16x9",
            "show_grid": show_grid,
            "show_cam_prop": False,
            "crossfade_s": 0.15 if i > 0 else 0.0,
            "note": r["note"],
        })
        az += az_step

    # =========================================================================
    # ACT 2 (~16s): Camera Reveal + Clay->EEVEE Wipe + Look A vs B + v1->v2 Leap
    # =========================================================================
    step_cam = find_step(rows, "cameras-composed") or (act2_rows[0] if act2_rows else rows[-1])
    step_look_a1 = find_step(rows, "lighting-look-a")
    step_look_b1 = find_step(rows, "lighting-look-b")
    step_look_a2 = find_step(rows, "look-a-v2")
    step_look_b2 = find_step(rows, "look-b-v2")

    # 2a. Wide front-right elevated director's reveal showing 3D Cam_16x9 body + glowing amber frustum aiming at press!
    # Smooth 4-deg 3D parallax glide (53.0 -> 57.0 deg) across 36 clay + 36 EEVEE frames!
    add_seg({
        "act": 2,
        "step": step_cam["file"],
        "mode": "wipe",
        "wipe_camera": "orbit",
        "look": "clay",
        "look_b": "eevee_mat",
        "step_b": None,
        "duration_s": 3.40,
        "render_frames": 36,
        "orbit_deg": [53.0, 57.0],
        "orbit_radius": 3.24,
        "orbit_elevation_deg": 26.8,
        "orbit_target": [-0.42, -0.78, 0.52],
        "orbit_lens_mm": 24.0,
        "scene_frame": 1,
        "camera_name": "Cam_16x9",
        "show_grid": False,
        "show_cam_prop": True,
        "crossfade_s": 0.20,
        "wipe_angle_deg": 18.0,
        "note": "Wide front-right director's reveal with smooth 4-deg 3D parallax glide showing 3D scene camera & amber viewing frustum inside the printshop, wiping from clay into EEVEE materials.",
    })

    # 2b. Look A v1 -> rejected Blue-Hour Look B v1 diagonal A/B comparison wipe (through Cam_16x9!)
    if step_look_a1 and step_look_b1:
        add_seg({
            "act": 2,
            "step": step_look_a1["file"],
            "step_b": step_look_b1["file"],
            "mode": "wipe",
            "wipe_camera": "scene_cam",
            "look": "eevee_lit",
            "look_b": "eevee_lit",
            "duration_s": 3.60,
            "render_frames": 1,
            "scene_frame": 235,
            "camera_name": "Cam_16x9",
            "show_grid": False,
            "show_cam_prop": False,
            "crossfade_s": 0.20,
            "wipe_angle_deg": 14.0,
            "note": "Lighting A/B test through camera: initial warm Look A v1 wiping to cool Blue-Hour Look B v1.",
        })
    elif step_look_a1:
        add_seg({
            "act": 2,
            "step": step_look_a1["file"],
            "mode": "scene_cam",
            "look": "eevee_lit",
            "duration_s": 2.80,
            "render_frames": 1,
            "scene_frame": 235,
            "camera_name": "Cam_16x9",
            "show_grid": False,
            "show_cam_prop": False,
            "crossfade_s": 0.20,
            "note": step_look_a1["note"],
        })

    # 2c. Dramatic Look v1 -> Look v2 realism glow-up wipe (fixing salmon bullseye disc -> deep oxblood & 3D deboss!)
    if step_look_a1 and step_look_a2:
        add_seg({
            "act": 2,
            "step": step_look_a1["file"],
            "step_b": step_look_a2["file"],
            "mode": "wipe",
            "wipe_camera": "scene_cam",
            "look": "eevee_lit",
            "look_b": "eevee_lit",
            "duration_s": 4.20,
            "render_frames": 1,
            "scene_frame": 235,
            "camera_name": "Cam_16x9",
            "show_grid": False,
            "show_cam_prop": False,
            "crossfade_s": 0.20,
            "wipe_angle_deg": 18.0,
            "note": "Realism breakthrough: Look A v1 (washed card & bright ink disc) wiping to Look A v2 (deep oxblood ink, oil-rubbed iron, 24deg platen & 3D deboss).",
        })

    # 2d. Brief Look B v2 vs Look A v2 final confirmation beat
    if step_look_b2 and step_look_a2:
        add_seg({
            "act": 2,
            "step": step_look_b2["file"],
            "step_b": step_look_a2["file"],
            "mode": "wipe",
            "wipe_camera": "scene_cam",
            "look": "eevee_lit",
            "look_b": "eevee_lit",
            "duration_s": 3.40,
            "render_frames": 1,
            "scene_frame": 235,
            "camera_name": "Cam_16x9",
            "show_grid": False,
            "show_cam_prop": False,
            "crossfade_s": 0.20,
            "wipe_angle_deg": -16.0,
            "note": "Rejected Blue-Hour Look B v2 wiping back to winning Golden-Hour Look A v2.",
        })

    # =========================================================================
    # ACT 3 (~21s): Animation, Honest Bugs Caught & Iterative Phase 4 Polish Passes
    # =========================================================================
    step_anim1 = find_step(rows, "hero-animated")
    if step_anim1:
        # Show initial Rough Loop press stroke in silky ~30fps EEVEE (platen closing & opening!)
        add_seg({
            "act": 3,
            "step": step_anim1["file"],
            "mode": "anim_clip",
            "look": "eevee_lit",
            "duration_s": 3.20,
            "render_frames": 90,
            "scene_frame": [135, 250],
            "camera_name": "Cam_16x9",
            "show_grid": False,
            "show_cam_prop": False,
            "crossfade_s": 0.20,
            "note": "First complete 14-second cyclic animation pass in EEVEE (Rough Loop milestone).",
        })

    # Pick Phase 4+ polish, bug-fix, and experiment steps in STRICT CHRONOLOGICAL ORDER!
    # Exclude 9x16 portrait lock AND latest_16x9 (which stars as the dedicated moving anim_clip + Act 4 wipe!)
    latest_16x9 = next((r for r in reversed(rows) if "9x16" not in r["file"].lower()), rows[-1])
    p4_rows = [
        r for r in act3_rows
        if r["file"] != (step_anim1["file"] if step_anim1 else "")
        and r["file"] != latest_16x9["file"]
        and "9x16" not in r["file"].lower()
    ]
    step_ik_ribs = find_step(p4_rows, "ik-ribs", "hero-ik-ribs")
    step_ik_tuck = find_step(p4_rows, "ik-tuck", "microphysics")

    # Curate 9 key chronological Phase 4+ milestone beats covering EVERY honest bugfix, experiment & polish pass!
    MAX_P4_BEATS = 9
    must_keep = set()
    priority_kws = (
        "ik-ribs",             # Stranger Check #1 feed-clip fix + 2-link IK + rear X-ribs (0021)
        "ik-tuck",             # Parked IK elbow tuck + below-Nyquist cotton stack edges (0023)
        "mist",                # Rejected A_mist volumetric sunbeam experiment (0024)
        "foundry",             # Foundry micro-craft: Hempel quoins, cheek ribs, deckle, slate ink station (0028)
        "waist-tuck",          # Compact waist-tucked IK arms + curved bolted brackets (0030)
        "macro-breath-margin", # Optical glass loupe, zero-gloss dust bokeh & macro_breath periodic camera lock (0035)
        "steel-brass-oil",     # Pass 4.5 macro craft: brushed steel, worn brass tips, oil rings (0036)
        "shutter-032",         # Motion Blur & sample calibration: 0.45 -> 0.32 -> 0.36 lock (0040)
    )
    if p4_rows:
        must_keep.add(p4_rows[0]["file"])  # 0020 Phase 4 env patina / specular fix
    for kw in priority_kws:
        if len(must_keep) >= MAX_P4_BEATS:
            break
        st = find_step(p4_rows, kw)
        if st:
            must_keep.add(st["file"])

    if len(p4_rows) <= MAX_P4_BEATS:
        p4_chosen = list(p4_rows)
    else:
        others = [r for r in p4_rows if r["file"] not in must_keep]
        fill_n = max(0, MAX_P4_BEATS - len(must_keep))
        picked_files = set(must_keep) | {r["file"] for r in pick_evenly(others, fill_n)}
        p4_chosen = [r for r in p4_rows if r["file"] in picked_files]

    for r in p4_chosen:
        low = r["file"].lower()
        if "ik-ribs" in low:
            # Peak toggle-lock impression showing sculpted cast-iron rear X-ribs & turned brass boss!
            add_seg({
                "act": 3,
                "step": r["file"],
                "mode": "scene_cam",
                "look": "eevee_lit",
                "duration_s": 2.30,
                "render_frames": 1,
                "scene_frame": 173,
                "camera_name": "Cam_16x9",
                "show_grid": False,
                "show_cam_prop": False,
                "crossfade_s": 0.18,
                "note": "Stranger Check #1 fix: zero-clip feed transfer arc, constant-length 2-link IK brass arms, and sculpted cast-iron rear platen X-ribs.",
            })
        elif ("ik-tuck" in low or "microphysics" in low) and step_ik_ribs:
            # Honest before->after diagonal wipe showing tall parked elbows tucked low & outward!
            add_seg({
                "act": 3,
                "step": step_ik_ribs["file"],
                "step_b": r["file"],
                "mode": "wipe",
                "wipe_camera": "scene_cam",
                "look": "eevee_lit",
                "look_b": "eevee_lit",
                "duration_s": 2.80,
                "render_frames": 1,
                "scene_frame": 235,
                "camera_name": "Cam_16x9",
                "show_grid": False,
                "show_cam_prop": False,
                "crossfade_s": 0.18,
                "wipe_angle_deg": 18.0,
                "note": "Fixing tall parked IK elbows: diagonal wipe tucking arms low below copper plate + layered 600gsm cotton stack edges.",
            })
        elif "mist" in low:
            add_seg({
                "act": 3,
                "step": r["file"],
                "mode": "scene_cam",
                "look": "eevee_lit",
                "duration_s": 1.90,
                "render_frames": 1,
                "scene_frame": 235,
                "camera_name": "Cam_16x9",
                "show_grid": False,
                "show_cam_prop": False,
                "crossfade_s": 0.18,
                "note": "Rejected lighting experiment (A_mist): tested volumetric window sunbeam fog, then discarded to keep cast-iron & cotton relief razor-crisp.",
            })
        elif "waist-tuck" in low and step_ik_tuck:
            # Honest silhouette polish wipe: low outward whiskers -> compact waist-tucked arms + curved cast-iron brackets!
            add_seg({
                "act": 3,
                "step": step_ik_tuck["file"],
                "step_b": r["file"],
                "mode": "wipe",
                "wipe_camera": "scene_cam",
                "look": "eevee_lit",
                "look_b": "eevee_lit",
                "duration_s": 2.60,
                "render_frames": 1,
                "scene_frame": 235,
                "camera_name": "Cam_16x9",
                "show_grid": False,
                "show_cam_prop": False,
                "crossfade_s": 0.18,
                "wipe_angle_deg": -16.0,
                "note": "Silhouette polish wipe: folding parked brass IK arms snugly downward along cast-iron cheeks with curved bolted brackets.",
            })
        elif "shutter" in low:
            # Motion-blur calibration beat on active delivery card transfer frame (f=298)!
            add_seg({
                "act": 3,
                "step": r["file"],
                "mode": "scene_cam",
                "look": "eevee_lit",
                "duration_s": 2.00,
                "render_frames": 1,
                "scene_frame": 298,
                "camera_name": "Cam_16x9",
                "show_grid": False,
                "show_cam_prop": False,
                "crossfade_s": 0.18,
                "note": "Motion-blur & sample calibration (0.45 vs 0.32 shutter -> locked 0.36 shutter, 112 spp adaptive Cycles Metal, 0.579 seam MAE).",
            })
        else:
            add_seg({
                "act": 3,
                "step": r["file"],
                "mode": "scene_cam",
                "look": "eevee_lit",
                "duration_s": 1.90,
                "render_frames": 1,
                "scene_frame": 235,
                "camera_name": "Cam_16x9",
                "show_grid": False,
                "show_cam_prop": False,
                "crossfade_s": 0.18,
                "note": r["note"],
            })

    # 3e. Final polished 16:9 EEVEE motion preview clip (true 30fps, 111 frames for 3.69s!)
    latest_16x9 = next((r for r in reversed(rows) if "9x16" not in r["file"].lower()), rows[-1])
    add_seg({
        "act": 3,
        "step": latest_16x9["file"],
        "mode": "anim_clip",
        "look": "eevee_lit",
        "duration_s": 3.80,
        "render_frames": 111,
        "scene_frame": [155, 375],  # Climax impression -> sticky peel -> deboss reveal -> clean IK card transfer!
        "camera_name": "Cam_16x9",
        "show_grid": False,
        "show_cam_prop": False,
        "crossfade_s": 0.20,
        "note": f"Final locked press animation pass ({latest_16x9['file']}): toggle-lock recoil, sticky ink peel, macro_breath camera & zero-clip IK transfer.",
    })

    # =========================================================================
    # ACT 4 (~16.3s): Grand Finale Diagonal Wipe -> Seamless 1:1 30fps Full Cycles Final Loop (0s extra GPU!)
    # =========================================================================
    # Point directly at `final_frames_dir` (e.g. renders/final-16x9) using `external_dir` + `external_index=234` (frame 235)
    # so `--render` renders side A (EEVEE f=235) cleanly anytime, and `--compose` splices actual Cycles PNGs at exact 1:1 30fps!
    add_seg({
        "act": 4,
        "step": latest_16x9["file"],
        "mode": "wipe",
        "wipe_camera": "scene_cam",
        "look": "eevee_lit",
        "look_b": "cycles_final",
        "external_dir": final_frames_dir,
        "external_index": 234,  # exact frame 235 (golden sun-and-fern payoff reveal!)
        "duration_s": 2.50,
        "render_frames": 1,
        "scene_frame": 235,
        "camera_name": "Cam_16x9",
        "show_grid": False,
        "show_cam_prop": False,
        "crossfade_s": 0.20,
        "wipe_angle_deg": 18.0,
        "lock_duration": True,
        "note": f"Grand finale diagonal wipe from EEVEE ({latest_16x9['file']}) directly into finished Cycles Metal frame 235 ({final_frames_dir}).",
    })
    add_seg({
        "act": 4,
        "step": final_frames_dir,
        "mode": "external_clip",
        "look": "cycles_final",
        "external_dir": final_frames_dir,
        "playback_mode": "realtime_loop",
        "start_index": 234,     # continues seamlessly from exact frame 235 -> crosses 420->1 seam -> lands back on f=235!
        "duration_s": 14.00,    # exact 420 frames @ 30fps = 1 full realtime seamless loop (0s extra GPU!)
        "render_frames": 0,
        "crossfade_s": 0.0,
        "lock_duration": True,
        "note": f"Finished Cycles Metal 1:1 realtime full loop ({final_frames_dir}, f=235->420->1->235, 0s extra GPU), ending on open reveal for final silent second.",
    })

    # Normalize non-locked Acts 1..3 durations gently so exact net duration lands right on target_s (~70.5s)!
    def net_duration(segs):
        return sum(s["duration_s"] for s in segs) - sum(s.get("crossfade_s", 0.0) for s in segs[1:])

    cur_net = net_duration(segments)
    locked_dur = sum(s["duration_s"] for s in segments if s.get("lock_duration"))
    total_xf = sum(s.get("crossfade_s", 0.0) for s in segments[1:])
    flex_segs = [s for s in segments if not s.get("lock_duration")]
    flex_dur = sum(s["duration_s"] for s in flex_segs)
    target_flex = (target_s + total_xf) - locked_dur
    if flex_dur > 1.0 and target_flex > 10.0 and abs(cur_net - target_s) > 0.8:
        scale = target_flex / flex_dur
        for s in flex_segs:
            s["duration_s"] = round(max(1.05, s["duration_s"] * scale), 2)

    final_net = net_duration(segments)

    manifest = {
        "fps": fps,
        "width": 1920,
        "height": 1080,
        "orbit": orbit_cfg,
        "eevee_samples": 24,
        "segments": segments,
    }
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(manifest, f, indent=2)

    # Estimate exact GPU budget & emit CPU VO cue-sheet preview
    wb_frames = 0
    ee_frames = 0
    blend_opens = 0
    for s in segments:
        if s["mode"] == "external_clip":
            continue
        rf = int(s.get("render_frames", 1))
        looks = [s["look"]]
        if s["mode"] == "wipe" and not (s.get("external_file") or s.get("external_dir")):
            looks.append(s.get("look_b", "eevee_lit"))
        for lk in looks:
            blend_opens += 1
            if lk in ("wireframe", "clay_wire", "clay"):
                wb_frames += rf
            else:
                ee_frames += rf

    est_gpu_s = wb_frames * 0.14 + ee_frames * 0.50 + blend_opens * 0.60

    # Write cue-sheet preview synced to exact second for VO.md planning!
    t_cur = 0.0
    lines = [
        f"# Timelapse Final Cue Sheet Preview (~{final_net:.2f}s @ {fps}fps, {len(segments)} segments)\n",
        f"- **Steps available:** {len(rows)} `.blend` snapshots in `timelapse/steps/` (`0001`–`{rows[-1]['num']:04d}`)\n",
        f"- **GPU estimate:** {wb_frames} Workbench + {ee_frames} EEVEE frames ({blend_opens} opens) ≈ **{est_gpu_s:.0f}s ({est_gpu_s/60:.2f} min)** out of 14.36 min remaining budget.\n",
        f"- **VO word budget (<=2.2 words/s, 1st & last 1s silent):** max **~{int((final_net - 2.0) * 2.2)} words**.\n\n",
        "| Act | Seg | Start | End | Look | GPU Fr | Step | Description |\n",
        "|---|---|---|---|---|---:|---|---|\n",
    ]
    for i, s in enumerate(segments):
        xf = s.get("crossfade_s", 0.0) if i > 0 else 0.0
        t0 = max(0.0, t_cur - xf)
        t1 = t0 + s["duration_s"]
        t_cur = t1
        lk = s["look"] + (f"->{s['look_b']}" if s["mode"] == "wipe" else "")
        has_ext = bool(s.get("external_file") or s.get("external_dir"))
        gfr = 0 if s["mode"] == "external_clip" else (
            (1 if has_ext else 2) * s["render_frames"] if s["mode"] == "wipe" else s["render_frames"]
        )
        lines.append(
            f"| Act {s.get('act','-')} | {s['id']} | {t0:05.2f}s | {t1:05.2f}s | {lk} | {gfr} | `{s['step']}` | {s['note']} |\n"
        )

    with open(DEFAULT_CUE, "w") as f:
        f.writelines(lines)

    print(f"[build_final_manifest] Wrote {out_path}")
    print(f"  Segments      : {len(segments)} across 4 acts (from {len(rows)} saved .blend steps)")
    print(f"  Net duration  : {final_net:.2f}s @ {fps}fps (VO max ~{int((final_net-2.0)*2.2)} words)")
    print(f"  GPU estimate  : {wb_frames} Workbench + {ee_frames} EEVEE frames ≈ {est_gpu_s:.0f}s ({est_gpu_s/60:.2f} min)")
    print(f"  Cue preview   : {DEFAULT_CUE}")
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-s", type=float, default=70.0)
    ap.add_argument("--final-frames", "--final-frames-dir", dest="final_frames", default="renders/final-16x9")
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()
    build_final_manifest(target_s=args.target_s, final_frames_dir=args.final_frames, out_path=args.out)


if __name__ == "__main__":
    main()
