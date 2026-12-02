#!/usr/bin/env python3
"""
Fast reusable Cycles/EEVEE still or frame-list renderer from an already-built `.blend`.
Runs inside Blender:
  blender -b scene/main.blend --python scripts/render_stills.py -- \
    --frames 235 --shapes 16x9,9x16 --samples 128 --out-prefix progress/look-a-v1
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
    p.add_argument("--frames", default="235", help="Comma-separated frame numbers")
    p.add_argument("--shapes", default="16x9,9x16", help="Comma-separated: 16x9,9x16")
    p.add_argument("--samples", type=int, default=128)
    p.add_argument("--res-scale", type=float, default=1.0)
    p.add_argument("--engine", default="CYCLES")
    p.add_argument("--motion-blur", action="store_true")
    p.add_argument("--shutter", type=float, default=None)
    p.add_argument("--out-prefix", default="progress/still")
    return p.parse_args(argv)


def main():
    import bpy
    from modules import cameras

    args = parse_args()
    scene = bpy.context.scene
    scene.render.engine = args.engine
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.use_motion_blur = bool(args.motion_blur)
    if args.motion_blur and args.shutter is not None:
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
        scene.cycles.adaptive_threshold = 0.015 if args.samples >= 96 else 0.03
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        scene.cycles.denoising_prefilter = "ACCURATE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = True

    frames = [int(x.strip()) for x in args.frames.split(",") if x.strip()]
    shapes = [s.strip() for s in args.shapes.split(",") if s.strip()]

    for sh in shapes:
        cameras.activate_camera(sh, scene=scene)
        w, h = (1920, 1080) if sh == "16x9" else (1080, 1920)
        scene.render.resolution_x = int(round(w * args.res_scale))
        scene.render.resolution_y = int(round(h * args.res_scale))
        scene.render.resolution_percentage = 100
        for fr in frames:
            scene.frame_set(fr)
            suffix = f"-f{fr:04d}" if len(frames) > 1 else ""
            out_path = os.path.join(ROOT, f"{args.out_prefix}{suffix}-{sh}.png")
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            scene.render.filepath = out_path
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"[render_stills] {out_path} ({scene.render.resolution_x}x{scene.render.resolution_y}, {args.samples} spp) -> {time.time()-t0:.2f}s", flush=True)


if __name__ == "__main__":
    main()
