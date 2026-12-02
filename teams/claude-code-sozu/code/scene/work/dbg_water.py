import bpy, os, sys
ROOT = "/path/to/loop-run-4/claude"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble, render_settings
scene, got = assemble.build("9x16")
render_settings.apply(scene, "9x16", "draft")
scene.render.resolution_percentage = 30
scene.frame_set(560)
def go(tag):
    scene.render.filepath = os.path.join(ROOT, "scene/work", f"dbg_{tag}.png")
    bpy.ops.render.render(write_still=True)
    print("DBG", tag)
m = bpy.data.materials["PondWater"]
b = [n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"][0]
pr = bpy.data.objects["PondMirror"]
print("PROBE", pr.data.type, [p.identifier for p in pr.data.bl_rna.properties])
go("A_asis")
b.inputs["Transmission Weight"].default_value = 0.0
b.inputs["Metallic"].default_value = 1.0
b.inputs["Base Color"].default_value = (1, 1, 1, 1)
go("B_mirror_probe")
pr.hide_render = True
bpy.data.objects.remove(pr)
go("C_mirror_noprobe")
scene.eevee.ray_tracing_method = "PROBE"
go("D_mirror_noprobe_proberays")
