#!/usr/bin/env python3
"""
Surgical Cycles Cropped Border Patch (removing cropped Env_FG_Spatula* edge sliver) +
Lossless G1 Subtle Cinema Lift Color Finishing with TPDF Dithering.
Owned by loop4-agy-c.

OPTIMIZED FOR SPEED & BUDGET:
- `use_crop_to_border = True`: OIDN denoises ONLY the tiny border crop (~40x-85x fewer pixels
  than full 1080p!) and writes tiny ~20-40KB cropped PNGs!
- Exact IEEE-754 binary-fraction outer border coordinates (`k/128` and `k/8`) so Blender's
  cropped PNG aligns to the exact integer pixel with ZERO off-by-1 rounding drift!
- `--render-border-both`: Renders BOTH 16:9 and 9:16 inside ONE single Blender session
  (paying the ~54s Metal cold load only ONCE!) with `use_persistent_data = True`, `samples = 80`,
  `adaptive_threshold = 0.018`, OIDN `HIGH`, and live 5-frame benchmark ETA via `render_post`!
- NEVER overwrites original `renders/final-16x9/`, `renders/final-9x16/`, or `loop-*.mp4`.

Usage:
  1) Single-session full cropped border render for BOTH shapes (~3.5-5.5 min GPU total via gpu.py):
     blender -b scene/final_master.blend --python modules/patch_spatula_and_grade.py -- --render-border-both

  2) Pure-CPU parallel composite + G1 Cinema Lift + TPDF dither (~15s CPU, zero GPU):
     python3 modules/patch_spatula_and_grade.py --composite-and-grade --shapes both
"""

import argparse
import concurrent.futures
import math
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# EXACT 420-FRAME AUDITED SPATULA + CAST-SHADOW REGIONS (PIL coords: top-left origin)
# Every outer border UV coordinate is an EXACT IEEE-754 binary fraction (`k/128` or `k/8`)
# so Blender's `use_crop_to_border = True` produces guaranteed exact pixel sizes & origins
# with >= 43px OIDN padding around every feathered edge:
#   - 16x9 outer: x=[270..660] (18/128..44/128), y_pil=[945..1080] (min_y=0, max_y=1/8)
#                 -> 390 x 135 px (2.54% of frame, +55L/+50R/+76T OIDN pad!)
#   - 9x16 outer: x=[0..135]   (0..1/8),         y_pil=[1305..1485] (29/128..41/128)
#                 -> 135 x 180 px (1.17% of frame, +43R/+43T/+47B OIDN pad!)
# Note: 420-frame visibility audit proved spatula cast shadow extends +23.7px into 9x16
# even at peak push-in (f0235), so rendering all 420 cropped frames of both shapes ensures
# zero shadow pop at ~0.3-0.4s/frame!
# ---------------------------------------------------------------------------
PATCH_SPECS = {
    "16x9": {
        "cam_name": "Cam_16x9",
        "res": (1920, 1080),
        # Inner feathered composite box (PIL x0, y0, x1, y1) — flush against bottom edge y=1080
        "inner_pil": (325, 1021, 610, 1080),
        # Outer Cycles cropped border box (exact IEEE-754 binary fractions of 1920 & 1080!)
        "outer_pil": (270, 945, 660, 1080),
        "feather_px": 14,
        "flush_edges": ("bottom",),
        "test_frame": 235,
    },
    "9x16": {
        "cam_name": "Cam_9x16",
        "res": (1080, 1920),
        # Inner feathered composite box (PIL x0, y0, x1, y1) — flush against left edge x=0
        # Spatula + shadow max X = 79.7px -> ix1=92 gives 12px margin + 43px right OIDN pad!
        "inner_pil": (0, 1348, 92, 1438),
        # Outer Cycles cropped border box (exact IEEE-754 binary fractions of 1080 & 1920!)
        "outer_pil": (0, 1305, 135, 1485),
        "feather_px": 14,
        "flush_edges": ("left",),
        "test_frame": 1,
    },
}

SPATULA_PREFIX = "Env_FG_Spatula"


# ---------------------------------------------------------------------------
# PURE-NUMPY / PIL COLOR FINISHING & FEATHERED COMPOSITE (CPU ONLY)
# ---------------------------------------------------------------------------

def _srgb_to_lin(x):
    import numpy as np
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _lin_to_srgb(x):
    import numpy as np
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * (x ** (1.0 / 2.4)) - 0.055)


def build_feather_alpha(shape: str):
    """Build smooth cosine-feathered float32 alpha mask over the inner_pil box."""
    import numpy as np

    spec = PATCH_SPECS[shape]
    x0, y0, x1, y1 = spec["inner_pil"]
    f = float(spec["feather_px"])
    flush = set(spec["flush_edges"])
    h, w = y1 - y0, x1 - x0

    xs = np.arange(w, dtype=np.float32) + 0.5
    ys = np.arange(h, dtype=np.float32) + 0.5

    ax = np.ones(w, dtype=np.float32)
    if "left" not in flush:
        t = np.clip(xs / f, 0.0, 1.0)
        ax *= 0.5 * (1.0 - np.cos(math.pi * t))
    if "right" not in flush:
        t = np.clip((w - xs) / f, 0.0, 1.0)
        ax *= 0.5 * (1.0 - np.cos(math.pi * t))

    ay = np.ones(h, dtype=np.float32)
    if "top" not in flush:
        t = np.clip(ys / f, 0.0, 1.0)
        ay *= 0.5 * (1.0 - np.cos(math.pi * t))
    if "bottom" not in flush:
        t = np.clip((h - ys) / f, 0.0, 1.0)
        ay *= 0.5 * (1.0 - np.cos(math.pi * t))

    return (ay[:, None] * ax[None, :]).astype(np.float32)


def _extract_inner_patch_slice(patch_u8, shape: str):
    """
    Extract exact `(iy1-iy0, ix1-ix0, 3)` slice from `patch_u8`, seamlessly supporting BOTH:
      - Cropped border PNGs (`use_crop_to_border=True`, exact size `(oy1-oy0, ox1-ox0)`)
      - Full-resolution PNGs (`use_crop_to_border=False`, size `(rh, rw)`)
    """
    spec = PATCH_SPECS[shape]
    rw, rh = spec["res"]
    ix0, iy0, ix1, iy1 = spec["inner_pil"]
    ox0, oy0, ox1, oy1 = spec["outer_pil"]
    ph, pw = patch_u8.shape[:2]

    if (pw, ph) == (rw, rh):
        return patch_u8[iy0:iy1, ix0:ix1]

    exp_w, exp_h = ox1 - ox0, oy1 - oy0
    if (pw, ph) == (exp_w, exp_h):
        return patch_u8[iy0 - oy0 : iy1 - oy0, ix0 - ox0 : ix1 - ox0]

    # Guard against any unexpected ±1px crop rounding: fail loudly rather than misaligning!
    raise ValueError(
        f"[{shape}] Patch PNG size {(pw, ph)} does not match expected crop {(exp_w, exp_h)} "
        f"or full frame {(rw, rh)}!"
    )


def composite_patch_float32(orig_u8, patch_u8, shape: str):
    """
    Seamlessly composite the inner feathered region of `patch_u8` onto `orig_u8`
    in linear light (preventing sRGB gamma darkening across the 14px feather!).
    Returns float32 sRGB array in [0, 1].
    """
    import numpy as np

    spec = PATCH_SPECS[shape]
    x0, y0, x1, y1 = spec["inner_pil"]
    alpha = build_feather_alpha(shape)[:, :, None]

    out_srgb = orig_u8.astype(np.float32) / 255.0
    o_lin = _srgb_to_lin(out_srgb[y0:y1, x0:x1])
    p_inner = _extract_inner_patch_slice(patch_u8, shape)
    p_lin = _srgb_to_lin(p_inner.astype(np.float32) / 255.0)
    blended_lin = o_lin * (1.0 - alpha) + p_lin * alpha
    out_srgb[y0:y1, x0:x1] = _lin_to_srgb(blended_lin)
    return out_srgb


def apply_g1_cinema_lift(srgb_f32, frame_seed: int = 0, use_tpdf_dither: bool = True):
    """
    Apply approved `G1: Subtle Cinema Lift` in linear float32 + deterministic TPDF dither
    before 8-bit uint8 quantization (eliminates 8-bit shadow gradient banding cleanly!).
    """
    import numpy as np

    lin = _srgb_to_lin(srgb_f32)

    # 1. Smooth shadow/midtone lift (~1.22x in deep walnut/copper/brick, tapering to 1.02x in highlights)
    luma = 0.2126 * lin[:, :, 0] + 0.7152 * lin[:, :, 1] + 0.0722 * lin[:, :, 2]
    lift_w = 1.0 / (1.0 + (luma / 0.22) ** 1.6)
    gain = 1.02 + 0.22 * lift_w
    lin_lifted = lin * gain[:, :, None]

    # 2. Delicate Kodak warm-gold midtone kiss (+2.2% R, +0.6% G, -1.8% B strictly in midtones)
    mid_w = np.clip((luma - 0.01) / 0.18, 0.0, 1.0) * np.clip((0.75 - luma) / 0.45, 0.0, 1.0)
    tint = np.stack([
        1.0 + 0.022 * mid_w,
        1.0 + 0.006 * mid_w,
        1.0 - 0.018 * mid_w,
    ], axis=2)
    lin_lifted = lin_lifted * tint

    # 3. Subtle linear saturation richness (+5%)
    l2 = (0.2126 * lin_lifted[:, :, 0] + 0.7152 * lin_lifted[:, :, 1] + 0.0722 * lin_lifted[:, :, 2])[:, :, None]
    lin_lifted = np.maximum(0.0, l2 + 1.05 * (lin_lifted - l2))

    out_srgb = _lin_to_srgb(lin_lifted) * 255.0

    # 4. Fixed-spatial-seed Triangular Probability Density Function (TPDF) dither (+/- 0.75 LSB).
    #    Using a CONSTANT spatial seed across all 420 frames eliminates 8-bit shadow banding while
    #    producing ZERO per-frame temporal noise — preventing x264 from smoothing P/B frames
    #    differently from I-frame 1 at the seamless loop crossover!
    if use_tpdf_dither:
        rng = np.random.default_rng(2026)
        u1 = rng.random(out_srgb.shape, dtype=np.float32)
        u2 = rng.random(out_srgb.shape, dtype=np.float32)
        out_srgb = out_srgb + (u1 - u2) * 0.75

    return np.clip(np.round(out_srgb), 0, 255).astype(np.uint8)


def save_seam_verification_sheet(rows_data, out_path: Path):
    """
    Save 1:1 zoomed patch-seam verification sheet comparing:
    [Original | Patched (RAW) | Patched + G1 Lift | 10x Amplified Outer-Seam Diff]
    """
    from PIL import Image, ImageDraw
    import numpy as np

    row_imgs = []
    for label, shape, orig_u8, patch_raw_u8, patch_g1_u8 in rows_data:
        spec = PATCH_SPECS[shape]
        ix0, iy0, ix1, iy1 = spec["inner_pil"]
        rw, rh = spec["res"]

        cx0 = max(0, ix0 - 44)
        cy0 = max(0, iy0 - 44)
        cx1 = min(rw, ix1 + 44)
        cy1 = min(rh, iy1 + 44)

        orig_c = orig_u8[cy0:cy1, cx0:cx1]
        raw_c = patch_raw_u8[cy0:cy1, cx0:cx1]
        g1_c = patch_g1_u8[cy0:cy1, cx0:cx1]

        diff = np.abs(raw_c.astype(np.float32) - orig_c.astype(np.float32)) * 10.0
        diff_u8 = np.clip(diff, 0, 255).astype(np.uint8)

        target_w = 420
        ch, cw = orig_c.shape[:2]
        scale = max(1.0, target_w / float(cw))
        tw, th = int(round(cw * scale)), int(round(ch * scale))

        panels = []
        for tag, arr in (
            (f"{label} | Original", orig_c),
            (f"{label} | Patched RAW", raw_c),
            (f"{label} | Patched + G1", g1_c),
            (f"{label} | 10x Diff (inner seam box)", diff_u8),
        ):
            im = Image.fromarray(arr).resize((tw, th), Image.Resampling.LANCZOS)
            d = ImageDraw.Draw(im)
            if "10x Diff" in tag:
                bx0 = int(round((ix0 - cx0) * scale))
                by0 = int(round((iy0 - cy0) * scale))
                bx1 = int(round((ix1 - cx0) * scale)) - 1
                by1 = int(round((iy1 - cy0) * scale)) - 1
                d.rectangle([bx0, by0, bx1, by1], outline=(0, 220, 100), width=1)
            d.rectangle([4, 4, min(tw - 4, 270), 22], fill=(0, 0, 0))
            d.text((8, 7), tag, fill=(255, 240, 200))
            panels.append(im)

        gap = 6
        row_im = Image.new("RGB", (tw * 4 + gap * 3, th), (24, 24, 24))
        for i, p in enumerate(panels):
            row_im.paste(p, (i * (tw + gap), 0))
        row_imgs.append(row_im)

    if not row_imgs:
        return
    max_w = max(r.size[0] for r in row_imgs)
    total_h = sum(r.size[1] for r in row_imgs) + 8 * (len(row_imgs) - 1)
    canvas = Image.new("RGB", (max_w, total_h), (18, 18, 18))
    y = 0
    for r in row_imgs:
        canvas.paste(r, (0, y))
        y += r.size[1] + 8
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, optimize=True)
    print(f"[patch_spatula] Saved seam verification sheet: {out_path} ({canvas.size[0]}x{canvas.size[1]})")


# ---------------------------------------------------------------------------
# BLENDER CYCLES CROPPED BORDER-REGION RENDERER (RUNS INSIDE BLENDER)
# ---------------------------------------------------------------------------

def _configure_blender_border(scene, shape: str, samples: int = 80):
    import bpy

    spec = PATCH_SPECS[shape]
    rw, rh = spec["res"]
    ox0, oy0, ox1, oy1 = spec["outer_pil"]

    # Hide ONLY the cropped spatula objects from render (zero other scene changes!)
    hidden = []
    for obj in bpy.data.objects:
        if obj.name.startswith(SPATULA_PREFIX):
            obj.hide_render = True
            hidden.append(obj.name)
    if not hidden:
        raise RuntimeError(f"No objects matching '{SPATULA_PREFIX}*' found in scene!")

    cam = bpy.data.objects.get(spec["cam_name"])
    if cam is None:
        raise RuntimeError(f"Camera '{spec['cam_name']}' not found in scene!")
    scene.camera = cam

    # Exact final_master.blend parity + cropped OIDN speedup!
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = rw
    scene.render.resolution_y = rh
    scene.render.resolution_percentage = 100
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.36
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15

    # Persistent BVH/textures across frames & shapes inside one Blender session!
    scene.render.use_persistent_data = True

    # CROPPED border region: OIDN denoises ONLY the tiny crop (~40x-85x fewer pixels!)
    # Exact IEEE-754 binary fractions guarantee exact (ox1-ox0) x (oy1-oy0) PNG output!
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = ox0 / float(rw)
    scene.render.border_max_x = ox1 / float(rw)
    scene.render.border_min_y = (rh - oy1) / float(rh)
    scene.render.border_max_y = (rh - oy0) / float(rh)

    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "METAL")
    scene.cycles.device = "GPU"
    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.018
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_prefilter"):
        scene.cycles.denoising_prefilter = "ACCURATE"
    if hasattr(scene.cycles, "denoising_quality"):
        scene.cycles.denoising_quality = "HIGH"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = True

    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    return hidden


def run_test_one(samples: int = 80):
    """Render 2-frame cropped border stills check (16:9 f0235 + 9:16 f0001) & build seam verify sheet."""
    import bpy

    scene = bpy.context.scene
    test_dir = ROOT / "renders" / "patch-spatula-test"
    test_dir.mkdir(parents=True, exist_ok=True)

    t_all = time.time()
    for shape in ("16x9", "9x16"):
        spec = PATCH_SPECS[shape]
        fr = spec["test_frame"]
        hidden = _configure_blender_border(scene, shape, samples=samples)
        out_p = test_dir / f"{shape}_frame_{fr:04d}.png"
        scene.frame_set(fr)
        scene.render.filepath = str(out_p)
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        print(f"[test-one] Rendered CROPPED {shape} f{fr:04d} ({samples} spp, {len(hidden)} hidden) in {dt:.2f}s -> {out_p}")

    subprocess.run(["python3", str(Path(__file__).resolve()), "--verify-test-one"], check=True)
    print(f"[test-one] Total elapsed: {time.time() - t_all:.2f}s")


def run_verify_test_one():
    """Pure-CPU helper (system python3 + PIL): composite the 2 test-one cropped patches & write 1:1 seam sheet."""
    from PIL import Image
    import numpy as np

    test_dir = ROOT / "renders" / "patch-spatula-test"
    rows = []
    for shape in ("16x9", "9x16"):
        spec = PATCH_SPECS[shape]
        fr = spec["test_frame"]
        patch_p = test_dir / f"{shape}_frame_{fr:04d}.png"
        orig_p = ROOT / "renders" / f"final-{shape}" / f"frame_{fr:04d}.png"
        if not patch_p.exists():
            raise FileNotFoundError(f"Missing test-one border render: {patch_p}")
        if not orig_p.exists():
            raise FileNotFoundError(f"Missing original render: {orig_p}")

        orig_u8 = np.asarray(Image.open(orig_p).convert("RGB"))
        patch_u8 = np.asarray(Image.open(patch_p).convert("RGB"))
        print(f"[verify-test-one] {shape} patch PNG size: {patch_u8.shape[1]}x{patch_u8.shape[0]}")

        comp_f32 = composite_patch_float32(orig_u8, patch_u8, shape)
        comp_raw_u8 = np.clip(np.round(comp_f32 * 255.0), 0, 255).astype(np.uint8)
        comp_g1_u8 = apply_g1_cinema_lift(comp_f32, frame_seed=fr, use_tpdf_dither=True)

        x0, y0, x1, y1 = spec["inner_pil"]
        diff_box = np.abs(comp_raw_u8[y0:y1, x0:x1].astype(np.float32) - orig_u8[y0:y1, x0:x1].astype(np.float32))
        flush = set(spec["flush_edges"])
        edge_vals = []
        if "top" not in flush:
            edge_vals.append(diff_box[:2, :, :].mean())
        if "bottom" not in flush:
            edge_vals.append(diff_box[-2:, :, :].mean())
        if "left" not in flush:
            edge_vals.append(diff_box[:, :2, :].mean())
        if "right" not in flush:
            edge_vals.append(diff_box[:, -2:, :].mean())
        print(f"[verify-test-one] {shape} f{fr:04d} outer-feather seam mean delta = {max(edge_vals):.3f} / 255")

        rows.append((f"{shape} f{fr:04d}", shape, orig_u8, comp_raw_u8, comp_g1_u8))

    save_seam_verification_sheet(rows, ROOT / "progress" / "spatula-patch-test-one.png")


def _parse_frame_range(spec_str: str):
    if ".." in spec_str:
        a, b = spec_str.split("..", 1)
        return int(a), int(b)
    if "-" in spec_str:
        a, b = spec_str.split("-", 1)
        return int(a), int(b)
    v = int(spec_str)
    return v, v


def run_render_border(shape: str, frames_str: str, out_dir_str: str, samples: int = 80):
    """Render cropped border-only Cycles frames with live 5-frame benchmark ETA via render_post handler."""
    import bpy

    f_start, f_end = _parse_frame_range(frames_str)
    out_dir = Path(out_dir_str)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    hidden = _configure_blender_border(scene, shape, samples=samples)
    scene.frame_start = f_start
    scene.frame_end = f_end
    scene.render.filepath = str(out_dir / "frame_")

    spec = PATCH_SPECS[shape]
    ox0, oy0, ox1, oy1 = spec["outer_pil"]
    n_frames = f_end - f_start + 1
    print(
        f"[render-border] Starting {shape} frames {f_start}..{f_end} ({n_frames} frames, "
        f"crop={ox1-ox0}x{oy1-oy0}px, {samples} spp, hidden={len(hidden)}) -> {out_dir}",
        flush=True,
    )

    state = {"count": 0, "t_start": time.time(), "t_after_f1": None}

    def _on_render_post(_scene, _depsgraph=None):
        state["count"] += 1
        now = time.time()
        c = state["count"]
        if c == 1:
            state["t_after_f1"] = now
            print(f"[render-border:{shape}] Frame 1 done in {now - state['t_start']:.2f}s (includes load/warmup)", flush=True)
        elif c == 5 and state["t_after_f1"] is not None:
            dt_4 = now - state["t_after_f1"]
            rate = dt_4 / 4.0
            eta = rate * (n_frames - 5)
            print(
                f"[BENCHMARK 5 frames | {shape}] warm rate = {rate:.3f}s/frame | "
                f"projected remaining ({n_frames-5} fr) = {eta:.1f}s ({eta/60.0:.2f} min)",
                flush=True,
            )
        elif c % 60 == 0 and state["t_after_f1"] is not None:
            rate = (now - state["t_after_f1"]) / float(c - 1)
            eta = rate * (n_frames - c)
            print(f"[render-border:{shape}] {c}/{n_frames} frames | warm={rate:.3f}s/fr | ETA={eta:.1f}s", flush=True)

    bpy.app.handlers.render_post.append(_on_render_post)
    try:
        t0 = time.time()
        bpy.ops.render.render(animation=True)
        dt = time.time() - t0
    finally:
        if _on_render_post in bpy.app.handlers.render_post:
            bpy.app.handlers.render_post.remove(_on_render_post)

    warm_dt = (time.time() - state["t_after_f1"]) if state["t_after_f1"] else dt
    warm_rate = warm_dt / max(1, n_frames - 1)
    print(
        f"[render-border] Completed {n_frames} cropped frames of {shape} in {dt:.1f}s "
        f"(warm={warm_rate:.3f}s/fr, total={dt/60.0:.2f} min)",
        flush=True,
    )


def run_render_border_both(frames_str: str = "1..420", samples: int = 80):
    """
    Render BOTH 16:9 and 9:16 cropped spatula border patches inside ONE single Blender session
    (paying the ~54s cold Metal load ONLY ONCE!).
    """
    t0 = time.time()
    for shape in ("16x9", "9x16"):
        out_dir = f"renders/patch-spatula-{shape}"
        run_render_border(shape, frames_str, out_dir, samples=samples)
    total = time.time() - t0
    print(f"[render-border-both] ALL DONE (16:9 + 9:16) in {total:.1f}s ({total/60.0:.2f} min)!", flush=True)


# ---------------------------------------------------------------------------
# PARALLEL CPU COMPOSITE + G1 CINEMA LIFT + TPDF DITHER
# ---------------------------------------------------------------------------

def _process_one_frame(task):
    shape, fr, orig_path, patch_path, out_path, apply_grade = task
    from PIL import Image
    import numpy as np

    orig_u8 = np.asarray(Image.open(orig_path).convert("RGB"))
    if patch_path is not None and Path(patch_path).exists():
        patch_u8 = np.asarray(Image.open(patch_path).convert("RGB"))
        srgb_f32 = composite_patch_float32(orig_u8, patch_u8, shape)
    else:
        srgb_f32 = orig_u8.astype(np.float32) / 255.0

    if apply_grade:
        final_u8 = apply_g1_cinema_lift(srgb_f32, frame_seed=fr, use_tpdf_dither=True)
    else:
        final_u8 = np.clip(np.round(srgb_f32 * 255.0), 0, 255).astype(np.uint8)

    Image.fromarray(final_u8).save(out_path, compress_level=3)
    return fr


def run_composite_and_grade(shapes, frames_str="1..420", skip_grade=False, workers=None):
    """
    Parallel pure-CPU composite of cropped `renders/patch-spatula-{shape}/` onto
    `renders/final-{shape}/` + lossless G1 Cinema Lift + TPDF dither -> `renders/final-{shape}-v2/`.
    Also saves 1:1 verification crops to `progress/spatula-patch-verify.png`.
    """
    from PIL import Image
    import numpy as np

    f_start, f_end = _parse_frame_range(frames_str)
    if workers is None:
        workers = min(16, max(4, (os.cpu_count() or 8) // 2))

    verify_rows = []
    t_total = time.time()

    for shape in shapes:
        orig_dir = ROOT / "renders" / f"final-{shape}"
        patch_dir = ROOT / "renders" / f"patch-spatula-{shape}"
        out_dir = ROOT / "renders" / f"final-{shape}-v2"
        out_dir.mkdir(parents=True, exist_ok=True)

        tasks = []
        missing_patches = 0
        for fr in range(f_start, f_end + 1):
            op = orig_dir / f"frame_{fr:04d}.png"
            pp = patch_dir / f"frame_{fr:04d}.png"
            dp = out_dir / f"frame_{fr:04d}.png"
            if not op.exists():
                raise FileNotFoundError(f"Missing original render: {op}")
            if not pp.exists():
                missing_patches += 1
            tasks.append((shape, fr, str(op), str(pp) if pp.exists() else None, str(dp), not skip_grade))

        if missing_patches > 0:
            raise FileNotFoundError(
                f"Missing {missing_patches} spatula border patches in {patch_dir}! Run --render-border-both first."
            )

        t0 = time.time()
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            done = sum(1 for _ in ex.map(_process_one_frame, tasks, chunksize=8))
        dt = time.time() - t0
        print(f"[composite-and-grade] {shape}: processed {done} frames -> {out_dir} in {dt:.1f}s ({workers} workers)")

        for vfr in (1, 235):
            if f_start <= vfr <= f_end:
                orig_u8 = np.asarray(Image.open(orig_dir / f"frame_{vfr:04d}.png").convert("RGB"))
                patch_u8 = np.asarray(Image.open(patch_dir / f"frame_{vfr:04d}.png").convert("RGB"))
                comp_f32 = composite_patch_float32(orig_u8, patch_u8, shape)
                comp_raw_u8 = np.clip(np.round(comp_f32 * 255.0), 0, 255).astype(np.uint8)
                v2_u8 = np.asarray(Image.open(out_dir / f"frame_{vfr:04d}.png").convert("RGB"))
                verify_rows.append((f"{shape} f{vfr:04d}", shape, orig_u8, comp_raw_u8, v2_u8))

    if verify_rows:
        save_seam_verification_sheet(verify_rows, ROOT / "progress" / "spatula-patch-verify.png")
    print(f"[composite-and-grade] All done in {time.time() - t_total:.1f}s.")


# ---------------------------------------------------------------------------
# CLI ENTRYPOINT
# ---------------------------------------------------------------------------

def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser(description="Surgical Cycles cropped spatula border patch + G1 cinema finishing.")
    p.add_argument("--test-one", action="store_true", help="Render 2-frame cropped border stills check")
    p.add_argument("--verify-test-one", action="store_true", help="Build 1:1 seam verify sheet from --test-one outputs")
    p.add_argument("--render-border", action="store_true", help="Render cropped border Cycles frames for one shape")
    p.add_argument("--render-border-both", action="store_true", help="Render BOTH 16:9 and 9:16 cropped border frames in ONE Blender session")
    p.add_argument("--composite-and-grade", action="store_true", help="CPU composite patch + G1 lift + TPDF dither")
    p.add_argument("--shape", choices=["16x9", "9x16"], default="16x9", help="Shape for --render-border")
    p.add_argument("--shapes", choices=["16x9", "9x16", "both"], default="both", help="Shapes for --composite-and-grade")
    p.add_argument("--frames", default="1..420", help="Inclusive frame range, e.g. 1..420")
    p.add_argument("--samples", type=int, default=80, help="Cycles samples for cropped bokeh border patch (default: 80)")
    p.add_argument("--out-dir", default="", help="Output directory for --render-border")
    p.add_argument("--skip-grade", action="store_true", help="Composite patch only without G1 cinema lift")
    p.add_argument("--workers", type=int, default=None, help="CPU worker count for --composite-and-grade")
    return p.parse_args(argv)


def main():
    args = parse_args()
    if args.test_one:
        run_test_one(samples=args.samples)
    elif args.verify_test_one:
        run_verify_test_one()
    elif args.render_border_both:
        run_render_border_both(frames_str=args.frames, samples=args.samples)
    elif args.render_border:
        out_dir = args.out_dir or f"renders/patch-spatula-{args.shape}"
        run_render_border(args.shape, args.frames, out_dir, samples=args.samples)
    elif args.composite_and_grade:
        shapes = ["16x9", "9x16"] if args.shapes == "both" else [args.shapes]
        run_composite_and_grade(shapes, frames_str=args.frames, skip_grade=args.skip_grade, workers=args.workers)
    else:
        print("Specify --test-one, --render-border-both, --render-border, or --composite-and-grade. Use -h for help.")


if __name__ == "__main__":
    main()
