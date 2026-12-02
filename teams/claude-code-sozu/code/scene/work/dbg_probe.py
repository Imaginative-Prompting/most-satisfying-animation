import bpy, os, sys, time
ROOT = "/path/to/loop-run-4/claude"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble, render_settings
for shape in ("16x9", "9x16"):
    scene, got = assemble.build(shape)
    render_settings.apply(scene, shape, "final")
    scene.render.resolution_percentage = 100
    def go(tag, frame):
        scene.frame_set(frame)
        scene.render.filepath = os.path.join(ROOT, "scene/work", f"dbp_{shape}_{tag}_{frame:04d}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print("DBP", shape, tag, frame, f"{time.time()-t0:.2f}s")
    go("ssr", 420); go("ssr", 560)
    pr = bpy.data.lightprobes.new("PondMirror", "PLANE")
    pro = bpy.data.objects.new("PondMirror", pr)
    scene.collection.objects.link(pro)
    pro.location = (1.5, -1.7, 0.0)
    pro.scale = (2.3, 2.7, 1)
    pr.influence_distance = 0.05
    go("planar", 420); go("planar", 560)
