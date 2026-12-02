import bpy, os, sys, time
ROOT = "/path/to/loop-run-4/claude"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble, render_settings
scene, got = assemble.build("16x9")
render_settings.apply(scene, "16x9", "final")
scene.frame_set(556)
scene.render.use_border = True
scene.render.use_crop_to_border = True
scene.render.border_min_x, scene.render.border_max_x = 0.36, 0.86
scene.render.border_min_y, scene.render.border_max_y = 0.0, 0.67
def go(tag):
    scene.render.filepath = os.path.join(ROOT, "scene/work", f"dbs_{tag}.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print("DBS", tag, f"{time.time()-t0:.2f}s")
for n in (12, 16, 24, 32):
    scene.eevee.taa_render_samples = n
    go(f"dither_{n}")
# variant: alpha-blended stream (no dither stipple, no refraction)
m = bpy.data.materials["FallingWater"]
nt = m.node_tree
out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
mix = out.inputs[0].links[0].from_node
glass = mix.inputs[1].links[0].from_node
edge_sock = mix.inputs[0].links[0].from_socket
tr = nt.nodes.new("ShaderNodeBsdfTransparent")
gl = nt.nodes.new("ShaderNodeBsdfGlossy"); gl.inputs["Roughness"].default_value = 0.03
m2 = nt.nodes.new("ShaderNodeMixShader")
lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35
nt.links.new(lw.outputs["Fresnel"], m2.inputs[0])
nt.links.new(tr.outputs[0], m2.inputs[1]); nt.links.new(gl.outputs[0], m2.inputs[2])
nt.links.new(m2.outputs[0], mix.inputs[1])
m.surface_render_method = "BLENDED"
for n in (12, 24):
    scene.eevee.taa_render_samples = n
    go(f"blend_{n}")
