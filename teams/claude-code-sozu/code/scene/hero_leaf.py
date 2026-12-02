"""One red maple leaf afloat on the pond. It is the accent colour on the dark water, and it shows the rings are real:
it rides them. Its height and tilt each frame come from the same travelling-wave function the pond shader uses."""
import bpy, bmesh, math
import numpy as np
from mathutils import Vector, Matrix, Euler
import hero_params as P
import hero_mats as MT

LEAF_POS = (0.55, -0.50)     # in open water, left of where the pour lands
LEAF_R = 0.043               # centre to the tip of the middle lobe
LEAF_YAW = math.radians(205)
# lobes of a Japanese maple (Acer palmatum): angle from the middle lobe, length, half-width in radians
LOBES = [(0, 1.00, 0.26), (44, 0.90, 0.24), (-44, 0.92, 0.24), (86, 0.70, 0.22), (-87, 0.68, 0.22),
         (128, 0.40, 0.20), (-130, 0.38, 0.20)]


def outline(phi):
    """Radius of the leaf edge at angle phi (0 = middle lobe)."""
    r = 0.13
    for a, L, w in LOBES:
        d = (phi - math.radians(a) + math.pi) % (2 * math.pi) - math.pi
        x = abs(d) / w
        if x < 1.0:
            r = max(r, 0.13 + (L - 0.13) * (1 - x**1.55) ** 1.35)
    # the saw-toothed margin
    r *= 1.0 + 0.035 * (((phi * 46 / (2 * math.pi)) % 1.0) - 0.5) * (1.0 if r > 0.2 else 0.0)
    return r


def ring_height(imps, x, y, t):
    """The pond shader's ring function, in Python (see hero_mats.water)."""
    T = P.T_LOOP
    h = 0.0
    for im in imps:
        dt = (t - im["t0"] + T) % T
        r = math.hypot(x - im["x"], y - im["y"])
        a = r - im.get("c", MT.RING_C) * dt
        w = im.get("w0", 0.05) + im.get("w1", 0.045) * dt
        env = math.exp(-((a / w) ** 2))
        life = min(dt * 12.0, 1.0) * math.exp(-dt / im.get("tau", MT.RING_TAU))
        h += math.sin(a * im.get("k", MT.RING_K)) * env * life * im["amp"] / (1.0 + 3.0 * r)
    return h


def leaf_material():
    nt = MT.NT("MapleLeaf")
    tc = nt.new("ShaderNodeTexCoord")
    att = nt.new("ShaderNodeAttribute", attribute_name="vein")
    att2 = nt.new("ShaderNodeAttribute", attribute_name="edge")
    n = nt.noise(tc.outputs["Object"], 55.0, 4.0, 0.6)
    n2 = nt.noise(tc.outputs["Object"], 240.0, 2.0, 0.6)
    col = nt.ramp(att2.outputs[2], [(0.0, MT.srgb("#D8611A")), (0.5, MT.srgb("#C93A16")), (1.0, MT.srgb("#96190F"))])
    col = nt.mix(nt.m("MULTIPLY", n, 0.35), col, MT.srgb("#8E1F17"))
    col = nt.mix(nt.m("MULTIPLY", nt.ramp(n2, [(0.66, (0, 0, 0, 1)), (0.72, (1, 1, 1, 1))]), 0.5), col, MT.srgb("#5A1810"))
    col = nt.mix(nt.m("MULTIPLY", att.outputs[2], 0.75), col, MT.srgb("#E9A24A"))
    b = nt.new("ShaderNodeBsdfPrincipled")
    nt.link(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.55
    b.inputs["Subsurface Weight"].default_value = 0.0
    b.inputs["Coat Weight"].default_value = 0.08          # a little wet, but it must stay red, not mirror the sky
    b.inputs["Coat Roughness"].default_value = 0.3
    b.inputs["Specular IOR Level"].default_value = 0.25
    bump = nt.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.5
    bump.inputs["Distance"].default_value = 0.0004
    nt.link(nt.m("ADD", att.outputs[2], nt.m("MULTIPLY", n2, 0.3)), bump.inputs["Height"])
    nt.link(bump.outputs[0], b.inputs["Normal"])
    nt.out(b.outputs[0])
    nt.mat.use_backface_culling = False
    return nt.mat


def build(coll, imps):
    bm = bmesh.new()
    lv = bm.verts.layers.float.new("vein")
    le = bm.verts.layers.float.new("edge")
    NA, NR = 460, 12
    center = bm.verts.new((0, 0, 0.0006))
    center[lv] = 1.0
    center[le] = 0.0
    rings = []
    for j in range(1, NR + 1):
        u = j / NR
        ring = []
        for i in range(NA):
            phi = 2 * math.pi * i / NA
            ro = outline(phi) * LEAF_R
            r = ro * u
            # a floating leaf is never flat: the lobes cup upward a little, each tip differently
            cup = 0.0040 * (r / LEAF_R) ** 2 * (0.6 + 0.4 * math.sin(3 * phi + 0.7)) + 0.0008 * math.sin(11 * phi) * u
            v = bm.verts.new((r * math.cos(phi), r * math.sin(phi), 0.0006 + cup))
            vein = 0.0
            for a, L, w in LOBES:
                d = (phi - math.radians(a) + math.pi) % (2 * math.pi) - math.pi
                width = 0.0009 * (1.15 - min(1.0, r / (L * LEAF_R)))        # the midrib tapers to the tip
                vein = max(vein, math.exp(-((d * max(r, 1e-4)) / max(width, 1e-5)) ** 2))
            v[lv] = vein
            v[le] = u ** 1.5 * (0.55 + 0.45 * math.sin(5 * phi + 1.0) ** 2)
            ring.append(v)
        rings.append(ring)
    for i in range(NA):
        k = (i + 1) % NA
        bm.faces.new((center, rings[0][i], rings[0][k]))
        for j in range(NR - 1):
            bm.faces.new((rings[j][i], rings[j + 1][i], rings[j + 1][k], rings[j][k]))
    # the stalk, lifting off the water
    sp = []
    for s in range(9):
        u = s / 8
        p = Vector((-LEAF_R * (0.10 + 0.55 * u), 0.004 * u * u, 0.0008 + 0.012 * u ** 1.6))
        ring = [bm.verts.new(p + Vector((0, math.cos(a), math.sin(a))) * (0.00075 - 0.0002 * u)) for a in
                (0, 2.094, 4.189)]
        for v in ring:
            v[lv] = 0.6
            v[le] = 0.7
        sp.append(ring)
    for s in range(8):
        for q in range(3):
            bm.faces.new((sp[s][q], sp[s][(q + 1) % 3], sp[s + 1][(q + 1) % 3], sp[s + 1][q]))
    bm.normal_update()
    me = bpy.data.meshes.new("FloatingLeaf")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(leaf_material())
    ob = bpy.data.objects.new("FloatingLeaf", me)
    coll.objects.link(ob)
    ob.rotation_mode = "XYZ"
    # ride the rings: height, tilt from the surface slope, a slow turn and a few millimetres of drift, all periodic
    x0, y0 = LEAF_POS
    T = P.T_LOOP
    e = 0.012
    for f in range(0, P.N_FRAMES + 1):
        t = f / P.FPS
        h = ring_height(imps, x0, y0, t)
        hx = (ring_height(imps, x0 + e, y0, t) - ring_height(imps, x0 - e, y0, t)) / (2 * e)
        hy = (ring_height(imps, x0, y0 + e, t) - ring_height(imps, x0, y0 - e, t)) / (2 * e)
        ph = 2 * math.pi * t / T
        yaw = LEAF_YAW + math.radians(7.0) * math.sin(ph + 0.6)
        ob.location = (x0 + 0.006 * math.sin(ph + 2.1), y0 + 0.004 * math.sin(ph + 0.3), 0.0009 + h * 0.85)
        # a small leaf follows the slope of a wave much longer than itself
        ob.rotation_euler = Euler((math.atan(hy) * 0.8, -math.atan(hx) * 0.8, yaw), "XYZ")
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_euler", frame=f)
    MT.linearize(ob.animation_data, extrap=False)
    return ob
