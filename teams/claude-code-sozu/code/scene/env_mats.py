"""Materials for the set (EEVEE, Blender 5.2). Imported by env_build.py.

Palette (sRGB): moss #3E5A2B / shadow moss #2A3D22 / sunlit moss tips #6F8C33; wet stone #3A4148;
aged bamboo #C8A65A (the hero's) and its weathered fence cousin #5E5136; maple accent #D5451E.
"""
import bpy
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

MOSS_SHADOW = "#2A3D22"
MOSS_MID = "#3E5A2B"
MOSS_LIGHT = "#6F8C33"
STONE = "#3A4148"
MAPLE_RED = "#D5451E"


def srgb(hexstr, a=1.0):
    """'#RRGGBB' (sRGB) -> linear RGBA tuple for shader inputs."""
    h = hexstr.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, a)


def si(node, name):
    for s in node.inputs:
        if s.name == name and s.enabled:
            return s
    return node.inputs[name]


def so(node, name):
    for s in node.outputs:
        if s.name == name and s.enabled:
            return s
    return node.outputs[name]


def N(nt, type_, inputs=None, **props):
    n = nt.nodes.new(type_)
    for k, v in props.items():
        setattr(n, k, v)
    for k, v in (inputs or {}).items():
        si(n, k).default_value = v
    return n


def L(nt, a, b):
    nt.links.new(a, b)


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = N(nt, "ShaderNodeOutputMaterial")
    return m, nt, out


def image(path, non_color=False):
    img = bpy.data.images.load(path, check_existing=True)
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def tex(nt, folder, name, kind, res="1k", vector=None, projection="FLAT"):
    """Poly Haven texture map node: kind in diff|rough|nor_gl|disp|ao."""
    p = os.path.join(ASSETS, "textures", folder, f"{name}_{kind}_{res}.jpg")
    n = N(nt, "ShaderNodeTexImage", projection=projection)
    if projection == "BOX":
        n.projection_blend = 0.35
    n.image = image(p, non_color=(kind != "diff"))
    if vector is not None:
        L(nt, vector, n.inputs["Vector"])
    return n


def ramp(nt, stops, fac=None, interp="LINEAR"):
    r = N(nt, "ShaderNodeValToRGB")
    r.color_ramp.interpolation = interp
    els = r.color_ramp.elements
    while len(els) < len(stops):
        els.new(0.5)
    for e, (pos, col) in zip(els, stops):
        e.position = pos
        e.color = col
    if fac is not None:
        L(nt, fac, r.inputs["Fac"])
    return r


def mix_col(nt, a, b, fac, blend="MIX"):
    """a, b, fac: socket or value. Returns the Result socket."""
    m = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type=blend)
    for name, v in (("Factor", fac), ("A", a), ("B", b)):
        s = si(m, name)
        if hasattr(v, "is_linked"):
            L(nt, v, s)
        else:
            s.default_value = v
    return so(m, "Result")


def math(nt, op, a, b=None, c=None, clamp=False):
    m = N(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if hasattr(v, "is_linked"):
            L(nt, v, m.inputs[i])
        else:
            m.inputs[i].default_value = v
    return m.outputs[0]


def smooth_range(nt, value, lo, hi, to0=0.0, to1=1.0):
    n = N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP",
          inputs={"From Min": lo, "From Max": hi, "To Min": to0, "To Max": to1})
    L(nt, value, si(n, "Value"))
    return so(n, "Result")


def moss_layers(nt, pos):
    """Shared moss look: a carpet of cushions, here thumb-sized and there fine as velvet, with damp darker patches at
    arm's length. The cushions show through light on their relief, not through painted specks, so the shade stays
    quiet. Returns (colour socket, bump-height socket)."""
    big = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 1.5, "Detail": 4.0, "Roughness": 0.62})
    L(nt, pos, big.inputs["Vector"])
    col0 = ramp(nt, [(0.32, srgb(MOSS_SHADOW)), (0.50, srgb(MOSS_MID)), (0.70, srgb(MOSS_LIGHT))], big.outputs["Fac"])
    hue_n = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 3.4, "Detail": 2.0, "Roughness": 0.5})
    hue_o = N(nt, "ShaderNodeVectorMath", operation="ADD", inputs={1: (11.0, -4.0, 2.5)})
    L(nt, pos, hue_o.inputs[0])
    L(nt, hue_o.outputs["Vector"], hue_n.inputs["Vector"])
    col = N(nt, "ShaderNodeHueSaturation")       # some patches lean blue-green, some yellow-green
    L(nt, smooth_range(nt, hue_n.outputs["Fac"], 0.3, 0.7, 0.515, 0.482), col.inputs["Hue"])
    L(nt, col0.outputs["Color"], col.inputs["Color"])
    warp = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 9.0, "Detail": 2.0})
    L(nt, pos, warp.inputs["Vector"])
    wp = N(nt, "ShaderNodeVectorMath", operation="SCALE", inputs={"Scale": 0.035})
    L(nt, warp.outputs["Color"], wp.inputs[0])
    wadd = N(nt, "ShaderNodeVectorMath", operation="ADD")
    L(nt, pos, wadd.inputs[0])
    L(nt, wp.outputs["Vector"], wadd.inputs[1])
    pillows = []
    for sc in (30.0, 72.0):          # two sizes of cushion, each kind growing in its own patches
        cells = N(nt, "ShaderNodeTexVoronoi", feature="SMOOTH_F1", inputs={"Scale": sc, "Smoothness": 0.7, "Randomness": 1.0})
        L(nt, wadd.outputs["Vector"], cells.inputs["Vector"])
        pillows.append(smooth_range(nt, cells.outputs["Distance"], 0.0, 0.62, 1.0, 0.0))
    kind = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 2.3, "Detail": 2.0, "Roughness": 0.5})
    L(nt, pos, kind.inputs["Vector"])
    pm = N(nt, "ShaderNodeMix", data_type="FLOAT")
    L(nt, smooth_range(nt, kind.outputs["Fac"], 0.42, 0.58), si(pm, "Factor"))
    L(nt, pillows[0], si(pm, "A"))
    L(nt, pillows[1], si(pm, "B"))
    relief = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 1.1, "Detail": 2.0, "Roughness": 0.5})
    mpo = N(nt, "ShaderNodeVectorMath", operation="ADD", inputs={1: (7.3, 2.1, 4.4)})
    L(nt, pos, mpo.inputs[0])
    L(nt, mpo.outputs["Vector"], relief.inputs["Vector"])
    pillow = math(nt, "MULTIPLY", so(pm, "Result"), smooth_range(nt, relief.outputs["Fac"], 0.35, 0.70, 0.30, 1.0))
    fine = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 240.0, "Detail": 2.0, "Roughness": 0.55})
    L(nt, pos, fine.inputs["Vector"])
    grain = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 115.0, "Detail": 3.0, "Roughness": 0.6})   # the nap, close up
    L(nt, pos, grain.inputs["Vector"])
    damp_n = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 0.75, "Detail": 3.0, "Roughness": 0.6})
    mpo2 = N(nt, "ShaderNodeVectorMath", operation="ADD", inputs={1: (-3.1, 5.7, 1.2)})
    L(nt, pos, mpo2.inputs[0])
    L(nt, mpo2.outputs["Vector"], damp_n.inputs["Vector"])
    damp = smooth_range(nt, damp_n.outputs["Fac"], 0.52, 0.72)
    shade = math(nt, "MULTIPLY", math(nt, "MULTIPLY_ADD", pillow, 0.12, 0.90), math(nt, "MULTIPLY_ADD", fine.outputs["Fac"], 0.32, 0.84))
    shade = math(nt, "MULTIPLY", shade, math(nt, "MULTIPLY_ADD", damp, -0.30, 1.0))
    shade = math(nt, "MULTIPLY", shade, math(nt, "MULTIPLY_ADD", grain.outputs["Fac"], 0.34, 0.83))
    v = N(nt, "ShaderNodeHueSaturation")
    L(nt, math(nt, "MULTIPLY_ADD", damp, -0.18, 1.0), v.inputs["Saturation"])
    L(nt, col.outputs["Color"], v.inputs["Color"])
    L(nt, shade, v.inputs["Value"])
    dry_n = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 1.9, "Detail": 3.0, "Roughness": 0.65})
    dry_o = N(nt, "ShaderNodeVectorMath", operation="ADD", inputs={1: (4.0, 9.0, -6.0)})
    L(nt, pos, dry_o.inputs[0])
    L(nt, dry_o.outputs["Vector"], dry_n.inputs["Vector"])
    dry = smooth_range(nt, dry_n.outputs["Fac"], 0.66, 0.76, 0.0, 0.55)          # a few dry, brown-gold patches
    vcol = mix_col(nt, v.outputs["Color"], srgb("#6B5A2A"), dry)
    calm = N(nt, "ShaderNodeHueSaturation", inputs={"Saturation": 0.87})        # the moss must not out-colour the act
    L(nt, vcol, calm.inputs["Color"])
    crown = mix_col(nt, calm.outputs["Color"], srgb("#8AA53E"), math(nt, "MULTIPLY", math(nt, "POWER", pillow, 2.0), 0.05))
    height = math(nt, "ADD", math(nt, "MULTIPLY", pillow, 0.7), math(nt, "MULTIPLY", fine.outputs["Fac"], 0.12))
    height = math(nt, "ADD", height, math(nt, "MULTIPLY", grain.outputs["Fac"], 0.18))
    return crown, height


def mat_ground():
    """Moss banks; below the waterline it turns to dark wet earth and then river pebbles."""
    m, nt, out = new_mat("MOSS_GROUND")
    b = N(nt, "ShaderNodeBsdfPrincipled")
    geo = N(nt, "ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    xyz = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, pos, xyz.inputs[0])
    z = xyz.outputs["Z"]
    wob = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 9.0, "Detail": 2.0})
    L(nt, pos, wob.inputs["Vector"])
    zw = math(nt, "ADD", z, math(nt, "MULTIPLY_ADD", wob.outputs["Fac"], 0.07, -0.035))   # a ragged edge, not a line
    bed = smooth_range(nt, zw, -0.035, 0.004, 1.0, 0.0)    # 1 = pebbles
    wet = smooth_range(nt, zw, 0.000, 0.075, 1.0, 0.0)     # 1 = soaked moss at the waterline

    moss_col, moss_h = moss_layers(nt, pos)
    moss_wet = mix_col(nt, moss_col, srgb("#1A2912"), math(nt, "MULTIPLY", wet, 0.5))   # wet moss is deeper, not black
    bump = N(nt, "ShaderNodeBump", inputs={"Strength": 0.6, "Distance": 0.010})
    L(nt, moss_h, bump.inputs["Height"])

    mp = N(nt, "ShaderNodeMapping", inputs={"Scale": (1.35, 1.35, 1.35)})
    L(nt, pos, mp.inputs["Vector"])
    pd = tex(nt, "river_small_rocks", "river_small_rocks", "diff", vector=mp.outputs["Vector"])
    pr = tex(nt, "river_small_rocks", "river_small_rocks", "rough", vector=mp.outputs["Vector"])
    pn = tex(nt, "river_small_rocks", "river_small_rocks", "nor_gl", vector=mp.outputs["Vector"])
    nm = N(nt, "ShaderNodeNormalMap", inputs={"Strength": 1.2})
    L(nt, pn.outputs["Color"], nm.inputs["Color"])
    peb = N(nt, "ShaderNodeHueSaturation", inputs={"Saturation": 0.55})
    L(nt, pd.outputs["Color"], peb.inputs["Color"])
    L(nt, smooth_range(nt, z, -0.11, 0.0, 0.42, 0.85), peb.inputs["Value"])    # pale in the shallows, dark in the deep
    peb_c = mix_col(nt, peb.outputs["Color"], srgb("#5A6B78"), 0.25, "MULTIPLY")

    L(nt, mix_col(nt, moss_wet, peb_c, bed), b.inputs["Base Color"])
    rough = math(nt, "MULTIPLY_ADD", wet, -0.45, 0.92)
    rmix = N(nt, "ShaderNodeMix", data_type="FLOAT")
    L(nt, bed, si(rmix, "Factor"))
    L(nt, rough, si(rmix, "A"))
    L(nt, math(nt, "MULTIPLY", pr.outputs["Color"], 0.45), si(rmix, "B"))
    L(nt, so(rmix, "Result"), b.inputs["Roughness"])
    nmix = N(nt, "ShaderNodeMix", data_type="VECTOR")
    L(nt, bed, si(nmix, "Factor"))
    L(nt, bump.outputs["Normal"], si(nmix, "A"))
    L(nt, nm.outputs["Normal"], si(nmix, "B"))
    L(nt, so(nmix, "Result"), b.inputs["Normal"])
    # velvet: the nap of the moss catches the low sun from behind
    L(nt, math(nt, "MULTIPLY_ADD", bed, -0.35, 0.35), b.inputs["Sheen Weight"])
    b.inputs["Sheen Roughness"].default_value = 0.45
    b.inputs["Sheen Tint"].default_value = srgb("#B9D36A")
    b.inputs["Specular IOR Level"].default_value = 0.3
    L(nt, b.outputs["BSDF"], out.inputs["Surface"])
    return m


def regrade_rock(mat, moss=0.75, value=0.55):
    """Poly Haven rock material -> wet blue-charcoal garden stone with moss on what faces the sky."""
    nt = mat.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b is None or not b.inputs["Base Color"].links:
        return mat
    src = b.inputs["Base Color"].links[0].from_socket
    hsv = N(nt, "ShaderNodeHueSaturation", inputs={"Saturation": 0.30, "Value": value})
    L(nt, src, hsv.inputs["Color"])
    cool = mix_col(nt, hsv.outputs["Color"], srgb("#8795A8"), 0.85, "MULTIPLY")
    cool = mix_col(nt, cool, srgb(STONE), 0.35)
    geo = N(nt, "ShaderNodeNewGeometry")
    nxyz = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, geo.outputs["Normal"], nxyz.inputs[0])
    patch = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 7.0, "Detail": 4.0, "Roughness": 0.65})
    L(nt, geo.outputs["Position"], patch.inputs["Vector"])
    up = math(nt, "ADD", nxyz.outputs["Z"], math(nt, "MULTIPLY_ADD", patch.outputs["Fac"], 0.9, -0.45))
    mask = math(nt, "MULTIPLY", smooth_range(nt, up, 0.25, 0.62), moss)
    moss_col, moss_h = moss_layers(nt, geo.outputs["Position"])
    L(nt, mix_col(nt, cool, moss_col, mask), b.inputs["Base Color"])
    if b.inputs["Roughness"].links:
        r_src = b.inputs["Roughness"].links[0].from_socket
        r_wet = math(nt, "MULTIPLY", r_src, 0.62)
    else:
        r_wet = N(nt, "ShaderNodeValue").outputs[0]
        r_wet.default_value = 0.5
    rmix = N(nt, "ShaderNodeMix", data_type="FLOAT", inputs={"B": 0.9})
    L(nt, mask, si(rmix, "Factor"))
    L(nt, r_wet, si(rmix, "A"))
    L(nt, so(rmix, "Result"), b.inputs["Roughness"])
    L(nt, math(nt, "MULTIPLY", mask, 0.6), b.inputs["Sheen Weight"])
    b.inputs["Sheen Tint"].default_value = srgb("#B9D36A")
    return mat


def mat_fence_bamboo():
    """Weathered bamboo of the fence: grey-brown, darker at the nodes, each cane a little different (attribute 'cane')."""
    m, nt, out = new_mat("FENCE_BAMBOO")
    b = N(nt, "ShaderNodeBsdfPrincipled", inputs={"Roughness": 0.55})
    at = N(nt, "ShaderNodeAttribute", attribute_name="cane")
    geo = N(nt, "ShaderNodeNewGeometry")
    col = ramp(nt, [(0.0, srgb("#2A2519")), (0.5, srgb("#443B28")), (1.0, srgb("#5E5136"))], at.outputs["Fac"])
    streak = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 6.0, "Detail": 5.0, "Roughness": 0.7})
    mp = N(nt, "ShaderNodeMapping", inputs={"Scale": (30.0, 30.0, 1.2)})
    L(nt, geo.outputs["Position"], mp.inputs["Vector"])
    L(nt, mp.outputs["Vector"], streak.inputs["Vector"])
    c = mix_col(nt, col.outputs["Color"], srgb("#20231C"), math(nt, "MULTIPLY", streak.outputs["Fac"], 0.75))
    c = mix_col(nt, c, srgb("#14140F"), at.outputs["Alpha"])   # alpha of 'cane' marks the node rings and ties
    # damp and green with algae toward the ground
    zz = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, geo.outputs["Position"], zz.inputs[0])
    c = mix_col(nt, c, srgb("#1C2616"), smooth_range(nt, zz.outputs["Z"], 0.25, 1.05, 0.8, 0.0))
    L(nt, c, b.inputs["Base Color"])
    L(nt, math(nt, "MULTIPLY_ADD", streak.outputs["Fac"], 0.3, 0.38), b.inputs["Roughness"])
    L(nt, b.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_bark(name, folder, scale=2.0, value=0.6, tint="#8A8F96"):
    m, nt, out = new_mat(name)
    b = N(nt, "ShaderNodeBsdfPrincipled")
    co = N(nt, "ShaderNodeTexCoord")
    mp = N(nt, "ShaderNodeMapping", inputs={"Scale": (scale, scale, scale)})
    L(nt, co.outputs["Object"], mp.inputs["Vector"])
    d = tex(nt, folder, folder, "diff", vector=mp.outputs["Vector"], projection="BOX")
    r = tex(nt, folder, folder, "rough", vector=mp.outputs["Vector"], projection="BOX")
    n = tex(nt, folder, folder, "nor_gl", vector=mp.outputs["Vector"], projection="BOX")
    hsv = N(nt, "ShaderNodeHueSaturation", inputs={"Saturation": 0.6, "Value": value})
    L(nt, d.outputs["Color"], hsv.inputs["Color"])
    L(nt, mix_col(nt, hsv.outputs["Color"], srgb(tint), 0.6, "MULTIPLY"), b.inputs["Base Color"])
    L(nt, r.outputs["Color"], b.inputs["Roughness"])
    nm = N(nt, "ShaderNodeNormalMap", inputs={"Strength": 1.0})
    L(nt, n.outputs["Color"], nm.inputs["Color"])
    L(nt, nm.outputs["Normal"], b.inputs["Normal"])
    L(nt, b.outputs["BSDF"], out.inputs["Surface"])
    return m


def back_lit(nt, color):
    """Light coming through a thin leaf from behind, as a plain diffuse lobe on the far side of the surface.
    (EEVEE's Translucent BSDF samples its shadow at random and the leaves boil from frame to frame; this does not.)"""
    geo = N(nt, "ShaderNodeNewGeometry")
    flip = N(nt, "ShaderNodeVectorMath", operation="SCALE", inputs={"Scale": -1.0})
    L(nt, geo.outputs["Normal"], flip.inputs[0])
    d = N(nt, "ShaderNodeBsdfDiffuse")
    L(nt, flip.outputs["Vector"], d.inputs["Normal"])
    if hasattr(color, "is_linked"):
        L(nt, color, d.inputs["Color"])
    else:
        d.inputs["Color"].default_value = color
    return d.outputs["BSDF"]


def _thin(m, nt, out):
    """Leaf-like: two-sided, light comes through from behind."""
    m.use_backface_culling = False
    for k, v in (("thickness_mode", "SLAB"), ("use_thickness_from_shadow", False)):
        try:
            setattr(m, k, v)
        except (AttributeError, TypeError):
            pass
    if "Thickness" in out.inputs:
        out.inputs["Thickness"].default_value = 0.002


def mat_maple_leaf(size=0.062):
    """Japanese maple in the turn: per-leaf colour from the instance attribute 'leaf' (0 = still green, 1 = red-orange),
    with the veins of its seven lobes drawn from the leaf's own coordinates, a paler heart and darker tips."""
    m, nt, out = new_mat("MAPLE_LEAF")
    at = N(nt, "ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="leaf")
    col = ramp(nt, [(0.00, srgb("#34501F")), (0.40, srgb("#6E7F22")), (0.62, srgb("#D08A1E")),
                    (0.80, srgb(MAPLE_RED)), (1.00, srgb("#A8280F"))], at.outputs["Fac"])
    co = N(nt, "ShaderNodeTexCoord")
    xyz = N(nt, "ShaderNodeSeparateXYZ")
    L(nt, co.outputs["Object"], xyz.inputs[0])
    xn = math(nt, "DIVIDE", xyz.outputs["X"], size)
    yn = math(nt, "DIVIDE", math(nt, "SUBTRACT", xyz.outputs["Y"], 0.30 * size), size)
    r = math(nt, "SQRT", math(nt, "ADD", math(nt, "MULTIPLY", xn, xn), math(nt, "MULTIPLY", yn, yn)))
    ang = math(nt, "ARCTAN2", math(nt, "MULTIPLY", xn, -1.0), yn)
    t = math(nt, "DIVIDE", ang, 0.733)                       # the lobes stand about 42 degrees apart
    arc = math(nt, "MULTIPLY", math(nt, "MULTIPLY", math(nt, "ABSOLUTE", math(nt, "SUBTRACT", t, math(nt, "ROUND", t))), 0.733), r)
    vein = smooth_range(nt, arc, 0.010, 0.040, 1.0, 0.0)
    c = mix_col(nt, col.outputs["Color"], srgb("#F2C46B"), math(nt, "MULTIPLY", vein, 0.30))
    c = mix_col(nt, c, srgb("#F0B050"), smooth_range(nt, r, 0.0, 0.30, 0.22, 0.0))            # paler at the heart
    c = mix_col(nt, c, (0.62, 0.42, 0.38, 1.0), smooth_range(nt, r, 0.35, 0.80, 0.0, 0.45), "MULTIPLY")   # deeper at the tips
    b = N(nt, "ShaderNodeBsdfPrincipled", inputs={"Roughness": 0.45})
    L(nt, c, b.inputs["Base Color"])
    b.inputs["Specular IOR Level"].default_value = 0.35
    bump = N(nt, "ShaderNodeBump", inputs={"Strength": 0.25, "Distance": 0.0008})
    L(nt, vein, bump.inputs["Height"])
    L(nt, bump.outputs["Normal"], b.inputs["Normal"])
    glow = N(nt, "ShaderNodeHueSaturation", inputs={"Saturation": 1.25, "Value": 1.35})
    L(nt, c, glow.inputs["Color"])
    mx = N(nt, "ShaderNodeMixShader", inputs={"Fac": 0.5})
    L(nt, b.outputs["BSDF"], mx.inputs[1])
    L(nt, back_lit(nt, glow.outputs["Color"]), mx.inputs[2])
    L(nt, mx.outputs["Shader"], out.inputs["Surface"])
    _thin(m, nt, out)
    return m


def make_translucent(mat, amount=0.4, sat=1.15, value=1.0, tint=None):
    """Give a Poly Haven plant material light-through-the-leaf, and pull its green toward the palette."""
    nt = mat.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if b is None or out is None or not b.inputs["Base Color"].links:
        return mat
    src = b.inputs["Base Color"].links[0].from_socket
    hsv = N(nt, "ShaderNodeHueSaturation", inputs={"Saturation": sat, "Value": value})
    L(nt, src, hsv.inputs["Color"])
    c = hsv.outputs["Color"]
    if tint:
        c = mix_col(nt, c, srgb(tint), 0.5, "MULTIPLY")
    L(nt, c, b.inputs["Base Color"])
    mx = N(nt, "ShaderNodeMixShader", inputs={"Fac": amount})
    surf = out.inputs["Surface"].links[0].from_socket
    L(nt, surf, mx.inputs[1])
    L(nt, back_lit(nt, c), mx.inputs[2])
    # keep the cut-out: translucency must not fill the transparent parts of the card. The cut is binary (in or out):
    # a soft alpha is dithered by EEVEE with noise that re-rolls every frame, and the fronds shimmer.
    if b.inputs["Alpha"].links:
        a_src = math(nt, "GREATER_THAN", b.inputs["Alpha"].links[0].from_socket, 0.5)
        L(nt, a_src, b.inputs["Alpha"])
        tp = N(nt, "ShaderNodeBsdfTransparent")
        mx2 = N(nt, "ShaderNodeMixShader")
        L(nt, a_src, mx2.inputs["Fac"])
        L(nt, tp.outputs["BSDF"], mx2.inputs[1])
        L(nt, mx.outputs["Shader"], mx2.inputs[2])
        L(nt, mx2.outputs["Shader"], out.inputs["Surface"])
    else:
        L(nt, mx.outputs["Shader"], out.inputs["Surface"])
    _thin(mat, nt, out)
    return mat


def mat_grove_bamboo():
    """Living bamboo of the grove beyond the fence: green culms with pale node rings (attribute 'cane')."""
    m, nt, out = new_mat("GROVE_BAMBOO")
    b = N(nt, "ShaderNodeBsdfPrincipled", inputs={"Roughness": 0.35})
    at = N(nt, "ShaderNodeAttribute", attribute_name="cane")
    col = ramp(nt, [(0.0, srgb("#3F5A2A")), (0.5, srgb("#5F7A32")), (1.0, srgb("#8A9440"))], at.outputs["Fac"])
    c = mix_col(nt, col.outputs["Color"], srgb("#C9CFA8"), math(nt, "MULTIPLY", at.outputs["Alpha"], 0.7))
    L(nt, c, b.inputs["Base Color"])
    L(nt, b.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_haze(density=0.03, color="#FFE9C8", anisotropy=0.55):
    m, nt, out = new_mat("HAZE")
    v = N(nt, "ShaderNodeVolumePrincipled", inputs={"Density": density, "Anisotropy": anisotropy})
    v.inputs["Color"].default_value = srgb(color)
    L(nt, v.outputs["Volume"], out.inputs["Volume"])
    return m


def mat_flat(name, hexcol, rough=0.8):
    m, nt, out = new_mat(name)
    b = N(nt, "ShaderNodeBsdfPrincipled", inputs={"Roughness": rough})
    b.inputs["Base Color"].default_value = srgb(hexcol)
    L(nt, b.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_karikomi():
    """Clipped azalea mounds: a tight small-leaf surface (layered noise, no repeating dots) that takes a rim from the
    low sun."""
    m, nt, out = new_mat("KARIKOMI")
    b = N(nt, "ShaderNodeBsdfPrincipled", inputs={"Roughness": 0.62})
    geo = N(nt, "ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    big = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 2.6, "Detail": 3.0})
    L(nt, pos, big.inputs["Vector"])
    leaf = N(nt, "ShaderNodeTexNoise", inputs={"Scale": 55.0, "Detail": 4.0, "Roughness": 0.7})
    L(nt, pos, leaf.inputs["Vector"])
    col = ramp(nt, [(0.3, srgb("#274020")), (0.7, srgb("#496B38"))], big.outputs["Fac"])
    leafc = mix_col(nt, col.outputs["Color"], srgb("#152313"), smooth_range(nt, leaf.outputs["Fac"], 0.40, 0.62, 0.7, 0.0))
    L(nt, leafc, b.inputs["Base Color"])
    bump = N(nt, "ShaderNodeBump", inputs={"Strength": 0.8, "Distance": 0.02})
    L(nt, leaf.outputs["Fac"], bump.inputs["Height"])
    L(nt, bump.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Sheen Weight"].default_value = 0.35
    b.inputs["Sheen Tint"].default_value = srgb("#B9D36A")
    L(nt, b.outputs["BSDF"], out.inputs["Surface"])
    return m
