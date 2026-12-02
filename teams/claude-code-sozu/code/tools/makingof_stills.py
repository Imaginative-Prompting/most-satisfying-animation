"""Making-of (1 Dec): full-size stills through the 16:9 lens from saved timelapse steps.
blender -b --factory-startup --python tools/makingof_stills.py -- <frame> <out dir> <step .blend> [<step .blend> ...]"""
import bpy, os, sys, time
a = sys.argv[sys.argv.index("--") + 1:]
frame, out, steps = int(a[0]), a[1], a[2:]
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for f in steps:
    bpy.ops.wm.open_mainfile(filepath=os.path.join(here, "timelapse", "steps", f), load_ui=False)
    sc = bpy.context.scene
    sc.frame_set(frame)
    cam = bpy.data.objects.get("CAM_16x9") or sc.camera
    sc.camera = cam
    r = sc.render
    r.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 32
    r.use_motion_blur = False
    r.film_transparent = False
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.filepath = os.path.join(here, out, f[:4] + "-lens-100.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"MAKINGOF still {f} frame {frame} -> {r.filepath} in {time.time() - t:.1f}s", flush=True)
