import bpy, os, sys, time
ROOT = "/path/to/loop-run-4/claude"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble, render_settings
scene, got = assemble.build("16x9")
render_settings.apply(scene, "16x9", "final")
def go(tag, frame):
    scene.frame_set(frame)
    scene.render.filepath = os.path.join(ROOT, "scene/work", f"cost_{tag}_{frame:04d}.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print("COST", tag, frame, f"{time.time()-t0:.2f}s")
go("warm", 300)
for n in (16, 32, 64, 128):
    scene.eevee.taa_render_samples = n
    go(f"s{n}", 301); go(f"s{n}", 302)
scene.eevee.taa_render_samples = 32
scene.eevee.motion_blur_steps = 3
go("s32_mb3", 303); go("s32_mb3", 560)
scene.eevee.motion_blur_steps = 1
scene.eevee.ray_tracing_options.resolution_scale = "1"
go("s32_rt1", 304); go("s32_rt1", 560)
# a short run of consecutive frames at the chosen settings, for the flicker tool
scene.eevee.ray_tracing_options.resolution_scale = "2"
scene.eevee.taa_render_samples = 32
os.makedirs(os.path.join(ROOT, "renders/stab_16x9"), exist_ok=True)
t0 = time.time()
for f in range(200, 216):
    scene.frame_set(f)
    scene.render.filepath = os.path.join(ROOT, "renders/stab_16x9", f"f_{f:04d}")
    bpy.ops.render.render(write_still=True)
print("COST stab 16 frames", f"{time.time()-t0:.2f}s")
