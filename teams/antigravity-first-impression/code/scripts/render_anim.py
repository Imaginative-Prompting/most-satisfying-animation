#!/usr/bin/env python3
"""
Reusable Cycles Metal / EEVEE animation chunk renderer from an already-built `.blend`.
Enables `use_persistent_data = True` for maximum M5 Ultra Cycles throughput across sequences.

Usage inside Blender:
  blender -b scene/main.blend --python scripts/render_anim.py -- \
    --shape 16x9 --start 1 --end 420 --res-scale 0.5 --samples 24 --out-dir renders/rough-16x9
"""
import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--shape", choices=["16x9", "9x16"], required=True)
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--end", type=int, default=420)
    p.add_argument("--res-scale", type=float, default=1.0)
    p.add_argument("--samples", type=int, default=128)
    p.add_argument("--adaptive-threshold", type=float, default=None)
    p.add_argument("--engine", default="CYCLES")
    p.add_argument("--motion-blur", action="store_true")
    p.add_argument("--shutter", type=float, default=0.45)
    p.add_argument("--out-dir", required=True)
    return p.parse_args(argv)


def main():
    import bpy
    from modules import cameras

    args = parse_args()
    scene = bpy.context.scene
    cameras.activate_camera(args.shape, scene=scene)

    w, h = (1920, 1080) if args.shape == "16x9" else (1080, 1920)
    scene.render.engine = args.engine
    scene.render.resolution_x = int(round(w * args.res_scale))
    scene.render.resolution_y = int(round(h * args.res_scale))
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.use_motion_blur = bool(args.motion_blur)
    if args.motion_blur:
        scene.render.motion_blur_shutter = float(args.shutter)

    if args.engine == "CYCLES":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == "METAL")
        scene.cycles.device = "GPU"
        scene.cycles.samples = int(args.samples)
        scene.cycles.use_adaptive_sampling = True
        if args.adaptive_threshold is not None:
            scene.cycles.adaptive_threshold = float(args.adaptive_threshold)
        else:
            scene.cycles.adaptive_threshold = 0.015 if args.samples >= 96 else 0.04
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        scene.cycles.denoising_prefilter = "ACCURATE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = True
        scene.render.use_persistent_data = True

    out_dir = os.path.join(ROOT, args.out_dir) if not os.path.isabs(args.out_dir) else args.out_dir
    os.makedirs(out_dir, exist_ok=True)
    scene.render.filepath = os.path.join(out_dir, "frame_")
    scene.frame_start = int(args.start)
    scene.frame_end = int(args.end)

    n = args.end - args.start + 1
    print(f"[render_anim] {args.shape} {scene.render.resolution_x}x{scene.render.resolution_y} frames {args.start}..{args.end} ({n}) @ {args.samples} spp mb={args.motion_blur}", flush=True)
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    dt = time.time() - t0
    print(f"[render_anim] DONE {n} frames in {dt:.1f}s ({dt/max(1, n):.2f}s/frame)", flush=True)


if __name__ == "__main__":
    main()
