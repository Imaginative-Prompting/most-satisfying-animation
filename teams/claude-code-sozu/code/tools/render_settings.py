"""Render settings for the loop (EEVEE, Blender 5.2). apply(scene, shape, quality) is called by tools/assemble.py.

Colour: AgX. The grade lives in scene/look.json (owned by f, optional):
  {"look": "AgX - Medium High Contrast", "exposure": 0.0, "gamma": 1.0,
   "volumetrics": {"tile_size": "4", "samples": 64}}
"""
import bpy, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

QUALITY = {
    # taa samples, motion blur steps, raytrace resolution scale, shadow rays
    "draft": dict(taa=8, mb_steps=1, rt_scale="4", shadow_rays=1, shadow_steps=4),
    "look": dict(taa=32, mb_steps=1, rt_scale="2", shadow_rays=2, shadow_steps=6),
    # measured: cost is linear in samples (16: 0.53 s, 32: 0.82 s, 64: 1.68 s per 16:9 frame); full-res ray tracing is free
    "final": dict(taa=32, mb_steps=1, rt_scale="1", shadow_rays=2, shadow_steps=6),
}


def apply(scene, shape="16x9", quality="final"):
    q = QUALITY[quality]
    r = scene.render
    r.engine = "BLENDER_EEVEE"
    r.film_transparent = False
    r.use_motion_blur = True
    r.motion_blur_shutter = 0.5
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "8"
    r.image_settings.compression = 15
    r.use_file_extension = True
    r.filter_size = 1.5
    e = scene.eevee
    e.taa_render_samples = q["taa"]
    e.motion_blur_steps = q["mb_steps"]
    e.motion_blur_max = 48
    e.use_raytracing = True
    e.ray_tracing_method = "SCREEN"
    e.ray_tracing_options.resolution_scale = q["rt_scale"]
    e.ray_tracing_options.use_denoise = True
    e.ray_tracing_options.trace_max_roughness = 0.5
    e.ray_tracing_options.screen_trace_quality = 0.5
    e.use_shadows = True
    e.shadow_ray_count = q["shadow_rays"]
    e.shadow_step_count = q["shadow_steps"]
    e.use_fast_gi = True
    e.fast_gi_method = "GLOBAL_ILLUMINATION"
    e.use_bokeh_jittered = True
    e.bokeh_max_size = 100
    e.bokeh_overblur = 30.0      # f measured: the out-of-focus maple bough stops crawling (flicker 4.5 -> 2.75), no cost
    e.use_volumetric_shadows = True
    e.volumetric_tile_size = "4"
    e.volumetric_samples = 64
    e.use_overscan = True
    e.overscan_size = 5.0
    v = scene.view_settings
    v.view_transform = "AgX"
    try:
        v.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    scene.display_settings.display_device = "sRGB"
    lp = os.environ.get("LOOK_JSON") or os.path.join(ROOT, "scene", "look.json")
    if os.path.exists(lp):
        try:
            L = json.load(open(lp))
            if "look" in L:
                v.look = L["look"]
            v.exposure = float(L.get("exposure", v.exposure))
            v.gamma = float(L.get("gamma", v.gamma))
            vol = L.get("volumetrics", {})
            if "tile_size" in vol:
                e.volumetric_tile_size = str(vol["tile_size"])
            if "samples" in vol:
                e.volumetric_samples = int(vol["samples"])
        except Exception as ex:
            print("look.json ignored:", ex)
