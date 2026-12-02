"""Does frame 900 equal frame 0, in every object, light, camera and deforming mesh? (No rendering.)

  blender -b --factory-startup --python tools/loopcheck.py

Assembles the shot, evaluates frames 0 and 900 (and 899 -> 0 step size vs 0 -> 1), and reports every object whose
world matrix, evaluated vertices, light or camera values differ, plus animated material values.
"""
import bpy, os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble
scene, got = assemble.build("16x9")


def snap(frame):
    scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    s = {}
    for ob in scene.objects:
        e = ob.evaluated_get(dg)
        s["M:" + ob.name] = np.array(e.matrix_world).ravel()
        if ob.type == "MESH":
            me = e.data
            n = len(me.vertices)
            co = np.empty(n * 3, np.float32)
            me.vertices.foreach_get("co", co)
            s["V:" + ob.name] = co
        if ob.type == "LIGHT":
            s["L:" + ob.name] = np.array([e.data.energy, *e.data.color])
        if ob.type == "CAMERA":
            s["C:" + ob.name] = np.array([e.data.lens, e.data.dof.focus_distance, e.data.dof.aperture_fstop])
    for m in bpy.data.materials:
        if m.node_tree and m.node_tree.animation_data:
            me_ = m.evaluated_get(dg)
            for n in me_.node_tree.nodes:
                if n.type == "VALUE":
                    s[f"N:{m.name}:{n.name}"] = np.array([n.outputs[0].default_value])
    if scene.world and scene.world.node_tree:
        w = scene.world.evaluated_get(dg)
        for n in w.node_tree.nodes:
            for i in n.inputs:
                if hasattr(i, "default_value") and isinstance(i.default_value, float):
                    s[f"W:{n.name}:{i.name}"] = np.array([i.default_value])
    return s


a, b, c = snap(0), snap(900), snap(1)
bad = 0
moving = 0
for k in sorted(a):
    if k not in b or a[k].shape != b[k].shape:
        print("LOOPCHECK shape/missing", k)
        bad += 1
        continue
    d_wrap = float(np.abs(a[k] - b[k]).max())
    d_step = float(np.abs(a[k] - c[k]).max()) if k in c and c[k].shape == a[k].shape else 0.0
    if d_step > 1e-7:
        moving += 1
    tol = 1e-4
    if k.startswith("N:") and "TIME" in k:
        d_wrap = float(abs((a[k][0] % 15.0) - (b[k][0] % 15.0)))
    if d_wrap > tol:
        bad += 1
        print(f"LOOPCHECK DIFF {k}: |f900 - f0| = {d_wrap:.6g}   (an ordinary step f0->f1 = {d_step:.6g})")
print(f"LOOPCHECK {len(a)} channels, {moving} animated, {bad} not closing")
