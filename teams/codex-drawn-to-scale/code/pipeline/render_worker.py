"""Render a batch inside the machine's GPU queue. Called by render.py."""
import argparse
import json
import os
from itertools import groupby
from pathlib import Path
import sys
import time

import bpy


def arithmetic_runs(values):
    """Keep animation renders together when their frame spacing is constant."""
    start = previous = values[0]
    step = None
    for value in values[1:]:
        difference = value - previous
        if step is None:
            step = difference
        elif difference != step:
            yield start, previous, step
            start, step = value, None
        previous = value
    yield start, previous, step or 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    job = json.loads(Path(args.job).read_text())
    if os.getenv("GPU_WHO") != "os2-r4-codex":
        raise RuntimeError("Use pipeline/render.py to submit this worker to the shared queue.")
    # This film uses packed images. Give any ordinary external input in a
    # future revision the same relative base it had in the artist's file.
    original_dir = Path(job["blend"]).parent
    for library in list(bpy.data.libraries):
        if library.filepath.startswith("//") and not library.packed_file and not library.parent:
            library.filepath = str((original_dir / library.filepath[2:]).resolve())
            library.reload()
    for group in (bpy.data.images, bpy.data.fonts, bpy.data.sounds, bpy.data.movieclips, bpy.data.volumes, bpy.data.cache_files):
        for block in group:
            path = getattr(block, "filepath", "")
            if path.startswith("//") and not getattr(block, "packed_file", None):
                block.filepath = str((original_dir / path[2:]).resolve())
    scene = bpy.context.scene
    camera = scene.objects.get(job["camera"])
    if camera is None or camera.type != "CAMERA":
        raise ValueError(f"Camera {job['camera']!r} missing; available cameras are {[o.name for o in scene.objects if o.type == 'CAMERA']}")
    scene.camera = camera
    render = scene.render
    if job.get("shutter") is not None:
        render.use_motion_blur = job["shutter"]>0
        if render.use_motion_blur:
            render.motion_blur_shutter = job["shutter"]
            render.motion_blur_position = "CENTER"
    engine = job["engine"]
    if engine != "scene":
        render.engine = {"eevee": "BLENDER_EEVEE", "cycles": "CYCLES", "workbench": "BLENDER_WORKBENCH"}[engine]
    samples = job["samples"]
    if render.engine == "CYCLES":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.refresh_devices()
        for device in prefs.devices:
            device.use = device.type == "METAL"
        if not any(device.type == "METAL" and device.use for device in prefs.devices):
            raise RuntimeError("Metal device is unavailable")
        scene.cycles.device = "GPU"
        denoise_device=job.get("denoise_device","scene")
        if denoise_device!="scene":
            if denoise_device=="gpu":
                from cycles.ui import has_oidn_gpu_devices
                if not has_oidn_gpu_devices(bpy.context):
                    raise RuntimeError("Blender does not expose an OIDN-capable GPU for this render")
            scene.cycles.denoising_use_gpu=denoise_device=="gpu"
        if samples:
            scene.cycles.samples = samples
    elif render.engine == "BLENDER_EEVEE" and samples:
        scene.eevee.taa_render_samples = samples

    width, height = job["size"]
    render.resolution_x = width
    render.resolution_y = height
    render.resolution_percentage = job["scale"]
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.use_persistent_data = True
    render.use_file_extension = True
    render.use_overwrite = True
    render.use_placeholder = False
    render.use_border = bool(job.get("region"))
    render.use_crop_to_border = render.use_border
    if render.use_border:
        left, top, right, bottom = job["region"]
        w = width * job["scale"] // 100
        h = height * job["scale"] // 100
        # Blender stores normalized boundaries as float32, then truncates
        # them to integer pixels. Stay just inside the desired integer.
        coord = lambda px, dim: min(1.0, (px + 0.01) / dim)
        render.border_min_x, render.border_max_x = coord(left,w), coord(right,w)
        render.border_min_y, render.border_max_y = coord(h-bottom,h), coord(h-top,h)
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA" if render.film_transparent else "RGB"
    render.image_settings.color_depth = "8"
    render.image_settings.compression = 12
    output = Path(job["output"])
    cadence = job.get("cadence",1)
    # Output 1 corresponds to source 1. A 2x animation render therefore
    # starts on Blender frame 2, whose remapped scene time is exactly 1.
    offset = cadence-1
    if cadence != 1:
        render.frame_map_old = 1
        render.frame_map_new = cadence
    start_frame = lambda delivered: 1+(delivered-1)/cadence
    cut_list=job.get("cuts",[])
    for _,name in cut_list:
        if name not in scene.objects or scene.objects[name].type!="CAMERA":
            raise ValueError(f"Unknown cut camera {name!r}")

    def camera_for(delivered):
        chosen = job["camera"]
        for at,name in cut_list:
            if at > start_frame(delivered):
                break
            chosen = name
        return chosen

    # Temporary names are distinct from any verified frames, including at
    # chunk boundaries and when resuming an interrupted half-frame job.
    work = Path(args.job).parent / (Path(args.job).stem + "-incoming")
    work.mkdir(exist_ok=True)
    render.filepath = str(work / "raw-####")
    previous = time.monotonic()

    def image_written(rendered_scene, *_):
        nonlocal previous
        actual = rendered_scene.frame_current
        current = actual-offset
        raw = work / f"raw-{actual:04}.png"
        if not raw.is_file():
            raise FileNotFoundError(f"Blender did not write its announced image {raw}")
        os.replace(raw,output / f"frame-{current:04}.png")
        now = time.monotonic()
        row = {"frame":current, "source_frame":start_frame(current), "evaluated_scene_frame":rendered_scene.frame_current_final, "camera":rendered_scene.camera.name,
               "seconds":round(now-previous,3),"timestamp":time.time(),"job":Path(args.job).stem}
        with (output / "frame-times.jsonl").open("a") as log:
            log.write(json.dumps(row)+"\n")
        print("FRAME_TIME",current,row["seconds"],flush=True)
        previous=now

    bpy.app.handlers.render_write.append(image_written)
    try:
        for camera_name,frames in groupby(job["frames"],key=camera_for):
            scene.camera=scene.objects[camera_name]
            for first,last,step in arithmetic_runs(list(frames)):
                scene.frame_start,scene.frame_end,scene.frame_step=first+offset,last+offset,step
                bpy.ops.render.render(animation=True)
    finally:
        bpy.app.handlers.render_write.remove(image_written)
        if not any(work.iterdir()):
            work.rmdir()


if __name__ == "__main__":
    main()
