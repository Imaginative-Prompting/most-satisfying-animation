"""The hand brush: beech block, handle with a copper band, a real field of dark horsehair bristles.  OWNER: loop5-opus.

Brush local frame (level units): origin at the centre of the bristle tips when the bristles are straight;
+X along the head (the handle sticks out at +X), +Y across the head, +Z up (tips -> block).

make_brush(name, parent) -> dict(root=Empty, block, handle, band, bristles)
    root is the object to animate; everything else is parented to it.
"""
import math
import os
import sys

try:
    import bmesh
    import bpy
except ImportError:          # the sim imports the bristle layout from plain python
    bmesh = bpy = None
import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import common as C

# dimensions (level units)
HEAD_L = 0.30          # block length (X)   (revision 2: a small bench brush beside a 0.14 mold)
HEAD_W = 0.069         # block width (Y)
HEAD_H = 0.035         # block height (Z)
BR_L = 0.090           # free bristle length
BR_ROWS = 4
BR_COLS = 21
BR_PER_TUFT = 34
BR_RAD = 0.00080       # bristle radius
TUFT_R = 0.0042        # tuft radius at the root
HANDLE_L = 0.27


def srgb(hexstr, a=1.0):
    h = hexstr.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    c = [(x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (c[0], c[1], c[2], a)


def _new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return m, nt, bsdf


def _set(bsdf, **kw):
    for k, v in kw.items():
        name = k.replace("_", " ")
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = v


def wood_material():
    m = bpy.data.materials.get("Brush_beech")
    if m:
        return m
    m, nt, bsdf = _new_mat("Brush_beech")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.0, 9.0, 9.0)   # grain runs along X
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "RINGS"
    wave.inputs["Scale"].default_value = 3.0
    wave.inputs["Distortion"].default_value = 6.0
    wave.inputs["Detail"].default_value = 3.0
    nt.links.new(mp.outputs[0], wave.inputs["Vector"])
    noi = nt.nodes.new("ShaderNodeTexNoise")
    noi.inputs["Scale"].default_value = 60.0
    nt.links.new(tc.outputs["Object"], noi.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = srgb("#B98A5A")
    ramp.color_ramp.elements[1].color = srgb("#D7AE7E")
    mix = nt.nodes.new("ShaderNodeMath")
    mix.operation = "MULTIPLY_ADD"
    nt.links.new(wave.outputs["Fac"], mix.inputs[0])
    mix.inputs[1].default_value = 0.8
    nt.links.new(noi.outputs["Fac"], mix.inputs[2])
    nt.links.new(mix.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    _set(bsdf, Roughness=0.42, Coat_Weight=0.25, Coat_Roughness=0.25)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def copper_material():
    m = bpy.data.materials.get("Brush_copper")
    if m:
        return m
    m, nt, bsdf = _new_mat("Brush_copper")
    _set(bsdf, Base_Color=srgb("#B87333"), Metallic=1.0, Roughness=0.28)
    return m


def bristle_material():
    m = bpy.data.materials.get("Brush_horsehair")
    if m:
        return m
    m, nt, bsdf = _new_mat("Brush_horsehair")
    # per-bristle variation (a few lighter, warmer hairs among the dark ones), and every bristle a little
    # browner toward its worn tip
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "hair_tint"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, srgb("#221B16")
    el[1].position, el[1].color = 0.80, srgb("#3A2D23")
    e2 = el.new(1.0)
    e2.color = srgb("#7A5C40")
    nt.links.new(attr.outputs["Fac"], ramp.inputs[0])
    along = nt.nodes.new("ShaderNodeAttribute")
    along.attribute_name = "along"
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.55
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 0.45
    nt.links.new(along.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = srgb("#8A6A4A")
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    _set(bsdf, Roughness=0.38, Specular_IOR_Level=0.55, Sheen_Weight=0.5, Sheen_Roughness=0.35,
         Coat_Weight=0.0)
    return m


def _rounded_box(name, sx, sy, sz, bevel, segs=4):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=bevel, segments=segs, profile=0.5,
                    affect="EDGES")
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def _lathe_x(name, prof, segs=40):
    """profile [(x, r), ...] revolved round the X axis"""
    bm = bmesh.new()
    rings = []
    for x, r in prof:
        ring = []
        for i in range(segs):
            a = 2 * math.pi * i / segs
            ring.append(bm.verts.new((x, r * math.cos(a), r * math.sin(a))))
        rings.append(ring)
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def bristle_layout(seed=0):
    """root and straight-tip positions of every bristle, brush-local.  Returns roots (n,3), tips (n,3), tuft (n,)"""
    rng = np.random.default_rng(77 + seed)
    roots, tips, tuft = [], [], []
    zr = BR_L
    xs = np.linspace(-HEAD_L / 2 + 0.016, HEAD_L / 2 - 0.016, BR_COLS)
    ys = np.linspace(-HEAD_W / 2 + 0.013, HEAD_W / 2 - 0.013, BR_ROWS)
    t = 0
    for iy, y0 in enumerate(ys):
        for ix, x0 in enumerate(xs):
            xo = x0 + (0.5 * (xs[1] - xs[0]) if iy % 2 else 0.0)
            if abs(xo) > HEAD_L / 2 - 0.012:
                continue
            a = rng.uniform(0, 2 * math.pi, BR_PER_TUFT)
            rr = TUFT_R * np.sqrt(rng.random(BR_PER_TUFT))
            rx, ry = xo + rr * np.cos(a), y0 + rr * np.sin(a)
            # each tuft splays into a cone; outer rows lean outward a touch, so the tip field is closed
            spl = 0.055 + 0.03 * rng.random(BR_PER_TUFT)
            lean_y = (y0 / (HEAD_W / 2)) * 0.06
            lean_x = (xo / (HEAD_L / 2)) * 0.05
            dx = (rx - xo) / max(TUFT_R, 1e-9) * spl * BR_L + lean_x * BR_L + rng.normal(0, 0.002, BR_PER_TUFT)
            dy = (ry - y0) / max(TUFT_R, 1e-9) * spl * BR_L + lean_y * BR_L + rng.normal(0, 0.002, BR_PER_TUFT)
            ln = BR_L * (1.0 + rng.normal(0, 0.03, BR_PER_TUFT))
            for i in range(BR_PER_TUFT):
                roots.append((rx[i], ry[i], zr))
                v = np.array([dx[i], dy[i], -ln[i]])
                v *= ln[i] / np.linalg.norm(v)
                tips.append((rx[i] + v[0], ry[i] + v[1], zr + v[2]))
                tuft.append(t)
            t += 1
    return np.array(roots), np.array(tips), np.array(tuft)


NSEG = 6   # points per bristle = NSEG + 1


def _bristle_mesh(name, seed=0, layout=None):
    if layout is None:
        roots, tips, tuft = bristle_layout(seed)
    else:
        roots, tips = layout
    n = len(roots)
    t = np.linspace(0, 1, NSEG + 1)
    P = roots[:, None, :] + (tips - roots)[:, None, :] * t[None, :, None]
    me = bpy.data.meshes.new(name)
    verts = P.reshape(-1, 3)
    edges = []
    for b in range(n):
        o = b * (NSEG + 1)
        edges.extend((o + i, o + i + 1) for i in range(NSEG))
    me.from_pydata(verts.tolist(), edges, [])
    rng = np.random.default_rng(5 + seed)
    tint = np.repeat(np.where(rng.random(n) < 0.12, rng.uniform(0.86, 1.0, n), rng.uniform(0.0, 0.85, n)), NSEG + 1)
    a = me.attributes.new("hair_tint", "FLOAT", "POINT")
    a.data.foreach_set("value", tint.astype(np.float32))
    # 0 at the root, 1 at the tip (taper)
    a = me.attributes.new("along", "FLOAT", "POINT")
    a.data.foreach_set("value", np.tile(t, n).astype(np.float32))
    me.update()
    return me, n


def _bristle_gn(name, mat):
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    L = ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    m2c = N.new("GeometryNodeMeshToCurve")
    L.new(gi.outputs[0], m2c.inputs["Mesh"])
    # taper: radius = BR_RAD * (1 - 0.45 * along)
    na = N.new("GeometryNodeInputNamedAttribute")
    na.data_type = "FLOAT"
    na.inputs["Name"].default_value = "along"
    mth = N.new("ShaderNodeMath")
    mth.operation = "MULTIPLY_ADD"
    L.new(na.outputs["Attribute"], mth.inputs[0])
    mth.inputs[1].default_value = -0.50 * BR_RAD
    mth.inputs[2].default_value = BR_RAD
    scr = N.new("GeometryNodeSetCurveRadius")
    L.new(m2c.outputs[0], scr.inputs["Curve"])
    L.new(mth.outputs[0], scr.inputs["Radius"])
    prof = N.new("GeometryNodeCurvePrimitiveCircle")
    prof.inputs["Resolution"].default_value = 5
    prof.inputs["Radius"].default_value = 1.0
    c2m = N.new("GeometryNodeCurveToMesh")
    L.new(scr.outputs[0], c2m.inputs["Curve"])
    L.new(prof.outputs["Curve"], c2m.inputs["Profile Curve"])
    if "Scale" in c2m.inputs:
        rad = N.new("GeometryNodeInputRadius")
        L.new(rad.outputs[0], c2m.inputs["Scale"])
    sm = N.new("GeometryNodeSetMaterial")
    sm.inputs["Material"].default_value = mat
    L.new(c2m.outputs[0], sm.inputs["Geometry"])
    ss = N.new("GeometryNodeSetShadeSmooth")
    L.new(sm.outputs[0], ss.inputs["Geometry"])
    L.new(ss.outputs[0], go.inputs[0])
    return ng


def make_brush(name, parent=None, seed=0, layout=None):
    sc = bpy.context.scene
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.1
    sc.collection.objects.link(root)
    if parent is not None:
        root.parent = parent

    def add(obname, me, loc=(0, 0, 0), mat=None):
        ob = bpy.data.objects.new(obname, me)
        sc.collection.objects.link(ob)
        ob.parent = root
        ob.location = loc
        if mat is not None:
            me.materials.append(mat)
        return ob

    zb = BR_L + HEAD_H / 2
    block = add(name + "_block", _rounded_box(name + "_block", HEAD_L, HEAD_W, HEAD_H, 0.011), (0, 0, zb),
                wood_material())
    # handle: rises out of the +X end of the block at a shallow angle, copper band at the joint
    prof = [(0.0, 0.0175), (0.02, 0.0185), (0.10, 0.0170), (0.22, 0.0158), (0.30, 0.0168), (0.335, 0.0172),
            (0.352, 0.0150), (HANDLE_L, 0.0080)]
    hdl = add(name + "_handle", _lathe_x(name + "_handle", prof), (HEAD_L / 2 - 0.035, 0, zb + 0.006),
              wood_material())
    hdl.rotation_euler = (0, math.radians(-11), 0)
    band = add(name + "_band", _lathe_x(name + "_band", [(0.0, 0.0198), (0.004, 0.0204), (0.026, 0.0204),
                                                         (0.030, 0.0196)]), (0, 0, 0), copper_material())
    band.parent = hdl
    band.location = (0.030, 0, 0)
    me, nb = _bristle_mesh(name + "_bristles", seed, layout)
    br = add(name + "_bristles", me, (0, 0, 0))
    mod = br.modifiers.new("bristles", "NODES")
    mod.node_group = _bristle_gn("OPUS_bristles", bristle_material())
    print(f"[brush] {name}: {nb} bristles")
    return dict(root=root, block=block, handle=hdl, band=band, bristles=br)


def pose(root, x, y, yaw, tilt=0.0, z=None):
    """place the brush root: (x, y) tip centre on the floor, yaw (rad) of the head axis, tilt (rad) leaning the
    block back about the head axis."""
    root.location = (x, y, C.Z_FLOOR if z is None else z)
    root.rotation_mode = "XYZ"
    root.rotation_euler = (tilt, 0.0, yaw)
