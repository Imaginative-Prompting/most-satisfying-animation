"""Does the set close its loop? No render: evaluates the set at frame 0 and at frame 900 (one loop later) and compares
every object's and every instance's transform, plus the lights. Frame 450 is evaluated too, to prove the check can see
motion at all.

    blender -b scene/env.blend --python scene/env_loopcheck.py
"""
import bpy

LOOP = 900


def snapshot(frame):
    scene = bpy.context.scene
    scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    out = {}
    count = {}
    for inst in dg.object_instances:
        ob = inst.object
        base = inst.parent.name + ">" + ob.name if inst.is_instance else ob.name
        k = count.get(base, 0)
        count[base] = k + 1
        out[f"{base}#{k}"] = [x for row in inst.matrix_world for x in row]
    for ob in bpy.data.objects:
        if ob.type == "LIGHT":
            e = ob.evaluated_get(dg)
            out["light:" + ob.name] = [x for row in e.matrix_world for x in row] + [e.data.energy, *e.data.color]
    return out


def diff(a, b):
    worst, where = 0.0, None
    if a.keys() != b.keys():
        return float("inf"), "different instance sets"
    for k in a:
        d = max(abs(x - y) for x, y in zip(a[k], b[k]))
        if d > worst:
            worst, where = d, k
    return worst, where


s0, s450, s900 = snapshot(0), snapshot(LOOP // 2), snapshot(LOOP)
d_loop, w_loop = diff(s0, s900)
d_mid, w_mid = diff(s0, s450)
moving = sum(1 for k in s0 if max(abs(x - y) for x, y in zip(s0[k], s450[k])) > 1e-6)
print(f"LOOPCHECK {len(s0)} transforms; frame 0 vs {LOOP}: max difference {d_loop:.2e} ({w_loop})")
print(f"LOOPCHECK frame 0 vs {LOOP // 2}: max difference {d_mid:.2e} ({w_mid}); {moving} transforms move during the loop")
print("LOOPCHECK", "CLOSED" if d_loop < 1e-5 else "NOT CLOSED")
