#!/usr/bin/env python3
"""
Master Blender scene assembly & rendering script for "First Impression".
Owned by loop4-agy-lead.

Runs inside Blender (`blender -b --factory-startup --python scene/assemble.py -- ...`):
  --mode capture_build   Assembles scene stage-by-stage, saving genuine numbered timelapse steps
  --mode build           Builds full scene -> saves scene/main.blend
  --mode still           Renders a single frame (16x9, 9x16, or both) for Look-Dev / QA
  --mode anim            Renders frame range [start..end] for rough loop or chunked finals

Examples:
  blender -b --factory-startup --python scene/assemble.py -- --mode still --look A --time 7.80 --shape both --samples 96 --out-prefix progress/look-a
  blender -b --factory-startup --python scene/assemble.py -- --mode anim --look A --shape 16x9 --fps 30 --res-scale 0.5 --samples 24 --start 1 --end 420 --out-dir renders/rough-16x9
"""
import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
SCRIPTS_DIR = os.path.join(ROOT, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["capture_build", "build", "still", "anim"], default="build")
    p.add_argument("--look", default="A", help="Lighting look preset (A, B, or A_mist)")
    p.add_argument("--cam-variant", default="std", help="Camera variant (std or macro_breath)")
    p.add_argument("--shape", choices=["16x9", "9x16", "both"], default="both")
    p.add_argument("--time", type=float, default=7.80, help="Timestamp (seconds) for still render")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--res-scale", type=float, default=1.0)
    p.add_argument("--samples", type=int, default=96)
    p.add_argument("--engine", choices=["CYCLES", "BLENDER_EEVEE"], default="CYCLES")
    p.add_argument("--motion-blur", action="store_true")
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--end", type=int, default=420)
    p.add_argument("--out-prefix", default="progress/frame")
    p.add_argument("--out-dir", default="renders/frames")
    p.add_argument("--save-blend", default=os.path.join(ROOT, "scene", "main.blend"))
    p.add_argument("--snapshot-slug", default="", help="Optional timelapse snapshot slug after build")
    p.add_argument("--snapshot-note", default="", help="Optional timelapse snapshot description")
    p.add_argument("--animate", action="store_true", help="Run full keyframe animation builder")
    return p.parse_args(argv)


def clear_scene():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)


def configure_render(scene, engine="CYCLES", samples=96, width=1920, height=1080, fps=30, motion_blur=False):
    import bpy
    scene.render.engine = engine
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.fps = int(fps)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.use_motion_blur = bool(motion_blur)
    if motion_blur:
        scene.render.motion_blur_shutter = 0.45

    # Color management: keep lighting.py's per-look AgX look if already configured
    if scene.view_settings.view_transform != "AgX":
        scene.view_settings.view_transform = "AgX"
        try:
            scene.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            pass
        scene.view_settings.exposure = 0.0

    if engine == "CYCLES":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == "METAL")
        scene.cycles.device = "GPU"
        scene.cycles.samples = int(samples)
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.015 if samples >= 96 else 0.03
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        scene.cycles.denoising_prefilter = "ACCURATE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = True
        if hasattr(scene.cycles, "use_light_tree"):
            scene.cycles.use_light_tree = True
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 6
        scene.cycles.transparent_max_bounces = 6
        scene.cycles.volume_bounces = 0
        scene.cycles.sample_clamp_indirect = 10.0
    elif engine == "BLENDER_EEVEE":
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = max(16, int(samples))


def find_camera(shape):
    import bpy
    try:
        from modules import cameras
        if hasattr(cameras, "activate_camera"):
            cam = cameras.activate_camera(shape, scene=bpy.context.scene)
            if cam is not None:
                return cam
    except Exception:
        pass
    target_names = ["Cam_16x9", "Camera_16x9"] if shape == "16x9" else ["Cam_9x16", "Camera_9x16"]
    for name in target_names:
        if name in bpy.data.objects:
            return bpy.data.objects[name]
    for obj in bpy.data.objects:
        if obj.type == "CAMERA":
            return obj
    raise RuntimeError(f"No camera found for shape {shape}")


def build_all(args, capture_stages=False):
    import bpy
    from modules import spec
    import timelapse_capture

    clear_scene()
    scene = bpy.context.scene
    scene.render.fps = int(args.fps)
    scene.frame_start = 1
    scene.frame_end = int(round(spec.LOOP_DURATION_S * args.fps))

    # 1. Environment
    try:
        from modules import env_printshop
        if capture_stages and hasattr(env_printshop, "build_environment_staged"):
            env_printshop.build_environment_staged(snapshot_fn=timelapse_capture.save_timelapse_step, scene=scene, fps=args.fps)
        else:
            env_printshop.build_environment(scene=scene, fps=args.fps)
            if capture_stages:
                timelapse_capture.save_timelapse_step("env-printshop", "Built printshop oak workbench, walls, multipane window, job-case drawers, and foreground props.", stage="environment")
    except ImportError as e:
        print(f"[assemble] env_printshop not yet available: {e}")

    # 2. Hero Letterpress
    try:
        from modules import hero_letterpress
        if capture_stages and hasattr(hero_letterpress, "build_hero_staged"):
            hero_letterpress.build_hero_staged(snapshot_fn=timelapse_capture.save_timelapse_step)
        elif capture_stages:
            hero_letterpress.build_hero_press(stage="full", on_substage=lambda slug, note: timelapse_capture.save_timelapse_step(slug, note, stage="modeling"))
        else:
            hero_letterpress.build_hero_press(stage="full")
    except ImportError as e:
        print(f"[assemble] hero_letterpress not yet available: {e}")

    # 3. Cameras
    try:
        from modules import cameras
        try:
            cameras.setup_cameras(scene=scene, fps=args.fps, variant=args.cam_variant)
        except TypeError:
            cameras.setup_cameras(scene=scene, fps=args.fps)
        if capture_stages:
            timelapse_capture.save_timelapse_step("cameras-composed", f"Added 16:9 and 9:16 cinema cameras ({args.cam_variant}) with subtle periodic breathing motion.", stage="camera")
    except ImportError as e:
        print(f"[assemble] cameras not yet available: {e}")

    # 4. Lighting
    try:
        from modules import lighting
        lighting.setup_lighting(look=args.look, scene=scene, samples=args.samples)
        if capture_stages:
            timelapse_capture.save_timelapse_step(f"lighting-look-{args.look.lower()}", f"Configured lighting Look {args.look} with Cycles Metal and AgX.", stage="lighting")
    except ImportError as e:
        print(f"[assemble] lighting not yet available: {e}")

    # 5. Animation or Static Pose
    try:
        from modules import hero_letterpress
        if args.animate and hasattr(hero_letterpress, "animate_hero_press"):
            hero_letterpress.animate_hero_press(fps=args.fps)
            if capture_stages:
                timelapse_capture.save_timelapse_step("hero-animated", f"Applied full 14.0s cyclic mechanical animation ({args.fps} fps).", stage="animation")
        elif hasattr(hero_letterpress, "pose_hero_press"):
            hero_letterpress.pose_hero_press(args.time)
    except Exception as e:
        print(f"[assemble] Hero animation/pose note: {e}")

    # Also animate environment quiet life if available
    try:
        from modules import env_printshop
        if args.animate and hasattr(env_printshop, "animate_quiet_life"):
            env_printshop.animate_quiet_life(fps=args.fps)
    except Exception as e:
        print(f"[assemble] Env quiet life note: {e}")

    if args.save_blend:
        os.makedirs(os.path.dirname(os.path.abspath(args.save_blend)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=args.save_blend, compress=True)
        print(f"[assemble] Saved {args.save_blend}")

    if args.snapshot_slug:
        timelapse_capture.save_timelapse_step(args.snapshot_slug, args.snapshot_note or args.snapshot_slug)

    return scene


def main():
    import bpy
    args = parse_args()
    scene = build_all(args, capture_stages=(args.mode == "capture_build"))

    if args.mode in ("build", "capture_build"):
        return

    shapes = ["16x9", "9x16"] if args.shape == "both" else [args.shape]

    if args.mode == "still":
        frame = max(1, int(round(args.time * args.fps)) + 1)
        scene.frame_set(frame)
        # Re-apply explicit static pose if not animated
        if not args.animate:
            try:
                from modules import hero_letterpress
                if hasattr(hero_letterpress, "pose_hero_press"):
                    hero_letterpress.pose_hero_press(args.time)
            except Exception:
                pass
        for sh in shapes:
            w, h = (1920, 1080) if sh == "16x9" else (1080, 1920)
            w = int(round(w * args.res_scale))
            h = int(round(h * args.res_scale))
            configure_render(scene, engine=args.engine, samples=args.samples, width=w, height=h, fps=args.fps, motion_blur=args.motion_blur)
            scene.camera = find_camera(sh)
            out_path = os.path.join(ROOT, f"{args.out_prefix}-{sh}.png")
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            scene.render.filepath = out_path
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            print(f"[assemble] Rendered {out_path} ({w}x{h}, {args.samples} spp) in {time.time()-t0:.2f}s")

    elif args.mode == "anim":
        if len(shapes) != 1:
            raise ValueError("anim mode requires --shape 16x9 or 9x16")
        sh = shapes[0]
        w, h = (1920, 1080) if sh == "16x9" else (1080, 1920)
        w = int(round(w * args.res_scale))
        h = int(round(h * args.res_scale))
        configure_render(scene, engine=args.engine, samples=args.samples, width=w, height=h, fps=args.fps, motion_blur=args.motion_blur)
        if args.engine == "CYCLES":
            scene.render.use_persistent_data = True
        scene.camera = find_camera(sh)
        out_dir = os.path.join(ROOT, args.out_dir)
        os.makedirs(out_dir, exist_ok=True)
        scene.render.filepath = os.path.join(out_dir, "frame_")
        scene.frame_start = args.start
        scene.frame_end = args.end
        t0 = time.time()
        bpy.ops.render.render(animation=True)
        n_frames = args.end - args.start + 1
        dt = time.time() - t0
        print(f"[assemble] Rendered {n_frames} frames ({args.start}..{args.end}) to {out_dir} in {dt:.1f}s ({dt/max(1,n_frames):.2f}s/frame)")


if __name__ == "__main__":
    main()
