"""World 3, THE TEMPLE COURT (station 2, the stepped pyramid).   OWNER: loop5-worlds-b.   (WORLDS.md, WORLDS-BUILD.md)

Ancient Egypt, respectfully: real proportions and motifs, no writing anywhere (the friezes are pattern), no people, no
animals but a statue.  On with LOOP_WORLDS=1 (or a list holding 2); worlds.REGISTRY imports this file by name.

  * THE FLOOR: polished red granite (Aswan type) in long slabs laid in courses along X, a black-granite border round
    the walls.  The stone is an image drawn by tools/worlds_b_textures.py (crystals 1-25 mm), so EEVEE filters it
    through its mip chain: at the film's distance the crystals average to a mottled red instead of shimmering.  The
    light minerals are gray, never tan: a light speck must not read as a grain of sand.
  * THE FAR WALL, in two matching wings: porticoes of papyrus-bundle columns (eight stems, a closed-bud capital, five
    painted neck bands) under an architrave carrying the lotus frieze and a cavetto cornice of upright painted leaves.
    In the 16:9 set two battered pylon towers flank the open LANDING (|x| < 0.80), where the sand from the world before
    comes down over the back wall into the waiting mold; the landing is a flat painted wall, nothing standing out from
    it.  The 9:16 side set needs no landing at the back (its pour edge is the right wall), so its colonnade runs the
    whole width.
  * THE POOL: a long still pool in front of the columns (two halves in the 16:9 set, one in the side set), a black
    granite coping, a mirror of dark water, lotus pads in clusters at its ends.
  * THE LIVING DETAIL: one blue lotus blossom turning on the still water, a quarter turn per station (240 frames).  It
    has eight-fold symmetry, so a quarter turn is two whole repeats and the loop closes exactly.
  * Neon's objects (props_temple.py, spec NEON-TEMPLE.md): two small obelisks flanking the gate, alabaster jars in size
    order, a seated cat statue, two date palms in tubs, a senet game set out, a gilded chest.
Every fine pattern (frieze, cornice leaves, column paint, granite) is an image: nothing finer than about 3 px at the
film's distance is drawn procedurally.  Colours: OCHRE RED and GOLD are this world's own; lapis (never Egyptian blue's
turquoise) and olive green are accents; nothing lighter than the lit sand (L* 75) or more saturated than C* 35.
"""
import math, os
import bpy, bmesh
import common as C

ROOT = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(ROOT, "assets", "worlds-b", "temple")
FLOOR_KEY = "temple_granite"

Z = C.Z_FLOOR
SIDE = getattr(C, "LAYOUT", "") == "side"
BACK = C.WALL_BACK                 # 2.914
HW = C.COURT_HALF_W                # 2.72
NF = C.SEG_FRAMES                  # 240

# ---------------------------------------------------------------- palette (albedo, sRGB) and the cool pre-tint
LIME = "#7C7D7F"                   # limestone plaster: a cool gray albedo that the warm sun turns neutral-warm gray
OCHRE = "#6C5F5B"                  # ochre red
DADO = "#4A403E"                   # the walls' foot: a dark granite band (an ochre dado in full sun measured over C* 35)
GOLD = "#8C7A58"                   # gold (yellow-ochre paint)
LAPIS = "#2C3E66"
BLACK_GRANITE = "#2B2928"
PAINT_TINT = (0.95, 0.98, 1.04)    # every painted image is multiplied by this: the warm sun adds the warmth back


def srgb(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return (c[0], c[1], c[2], a)


def _img(fn, colour=True):
    path = os.path.join(TEX, fn)
    im = bpy.data.images.get("TC_" + fn)
    if im is None:
        im = bpy.data.images.load(path, check_existing=False)
        im.name = "TC_" + fn
    if not colour:
        im.colorspace_settings.name = "Non-Color"
    return im


def _out(node):
    return next(s for s in node.outputs if s.enabled)


def _mix(N, K, a, b, fac, blend="MIX"):
    mx = N.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = blend
    ins = {s.identifier: s for s in mx.inputs}
    for key, v in (("Factor_Float", fac), ("A_Color", a), ("B_Color", b)):
        if isinstance(v, (int, float)):
            ins[key].default_value = v
        elif isinstance(v, tuple):
            ins[key].default_value = v
        else:
            K.new(v, ins[key])
    return _out(mx)


def _math(N, K, op, a, b=None):
    m = N.new("ShaderNodeMath")
    m.operation = op
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            m.inputs[i].default_value = v
        else:
            K.new(v, m.inputs[i])
    return m.outputs[0]


# ---------------------------------------------------------------- the floor: polished red granite
SLAB_X, SLAB_Y = 0.40, 0.24        # 1.0 x 0.6 m slabs, courses along X, each course offset half a slab
BORDER = 0.12                      # black granite border along the walls (30 cm)
GRAN_TILE = float(os.environ.get("TC_GRAN_TILE", "0.75"))   # the granite image covers 0.75 units (1.9 m): feldspar 2-4 cm
                                   # (the director, 20:2x: "larger crystals"; at the film's distance a crystal is 5-10 px)


def floor_material(remap=None):
    """polished red granite.  remap "XZ"/"YZ": the same stone on a vertical face (the next court's walls are cut from
    this floor), slabs and all."""
    name = "floor_" + FLOOR_KEY + (("_wall" + remap) if remap else "")
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tc = N.new("ShaderNodeTexCoord")
    src = tc.outputs["Object"]
    sep = N.new("ShaderNodeSeparateXYZ")
    K.new(src, sep.inputs[0])
    if remap:
        cb = N.new("ShaderNodeCombineXYZ")
        K.new(sep.outputs[0 if remap == "XZ" else 1], cb.inputs[0])
        K.new(sep.outputs[2], cb.inputs[1])
        src = cb.outputs[0]
        sep = N.new("ShaderNodeSeparateXYZ")
        K.new(src, sep.inputs[0])
    # the slabs: a brick texture in court units; its colour output carries one random value per slab
    br = N.new("ShaderNodeTexBrick")
    K.new(src, br.inputs["Vector"])
    br.offset, br.offset_frequency = 0.5, 2
    br.squash, br.squash_frequency = 1.0, 1
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = SLAB_X
    br.inputs["Row Height"].default_value = SLAB_Y
    br.inputs["Mortar Size"].default_value = 0.0
    br.inputs["Bias"].default_value = 0.0
    br.inputs["Color1"].default_value = (0, 0, 0, 1)
    br.inputs["Color2"].default_value = (1, 1, 1, 1)
    bw = N.new("ShaderNodeRGBToBW")
    K.new(br.outputs["Color"], bw.inputs[0])
    rnd = bw.outputs[0]                                   # 0..1, one value per slab
    # each slab samples the stone at its own offset (so no two neighbours share a pattern) and has its own tone
    off = N.new("ShaderNodeCombineXYZ")
    K.new(_math(N, K, "MULTIPLY", rnd, 3.71), off.inputs[0])
    K.new(_math(N, K, "MULTIPLY", rnd, 5.13), off.inputs[1])
    va = N.new("ShaderNodeVectorMath")
    va.operation = "ADD"
    K.new(src, va.inputs[0])
    K.new(off.outputs[0], va.inputs[1])
    mp = N.new("ShaderNodeMapping")
    K.new(va.outputs[0], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (1.0 / GRAN_TILE, 1.0 / GRAN_TILE, 1.0)
    tx = N.new("ShaderNodeTexImage")
    tx.image = _img("red_granite.png")
    tx.interpolation = "Linear"                           # through the mip chain (Cubic would sample the full image)
    tx.extension = "REPEAT"
    K.new(mp.outputs[0], tx.inputs["Vector"])
    tone = _math(N, K, "ADD", _math(N, K, "MULTIPLY", rnd, 0.10), 0.95)     # 0.95 .. 1.05 per slab
    col = _mix(N, K, tx.outputs["Color"], (1, 1, 1, 1), 1.0, "MULTIPLY")
    tcomb = N.new("ShaderNodeCombineColor")
    for i in range(3):
        K.new(tone, tcomb.inputs[i])
    col = _mix(N, K, col, tcomb.outputs[0], 1.0, "MULTIPLY")
    # the black granite border along the walls (court floor only; on the walls the stone is all red)
    if not remap:
        ax = _math(N, K, "SUBTRACT", HW - BORDER, _math(N, K, "ABSOLUTE", sep.outputs[0]))
        ayb = _math(N, K, "SUBTRACT", BACK - BORDER, sep.outputs[1])
        ayf = _math(N, K, "ADD", sep.outputs[1], C.COURT_FRONT - BORDER)
        dmin = _math(N, K, "MINIMUM", _math(N, K, "MINIMUM", ax, ayb), ayf)      # > 0 inside the red field
        bmask = N.new("ShaderNodeMapRange")
        K.new(dmin, bmask.inputs["Value"])
        bmask.inputs["From Min"].default_value, bmask.inputs["From Max"].default_value = 0.0, -0.004
        bmask.interpolation_type = "SMOOTHSTEP"
        bmask = bmask.outputs["Result"]                   # 1 in the border
        dark = N.new("ShaderNodeHueSaturation")
        dark.inputs["Saturation"].default_value = 0.25
        dark.inputs["Value"].default_value = 0.42
        K.new(col, dark.inputs["Color"])
        col = _mix(N, K, col, dark.outputs[0], bmask)
        # a joint where border meets field
        jb = N.new("ShaderNodeMapRange")
        K.new(_math(N, K, "ABSOLUTE", dmin), jb.inputs["Value"])
        jb.inputs["From Min"].default_value, jb.inputs["From Max"].default_value = 0.0, 0.004
        jb.interpolation_type = "SMOOTHSTEP"
        jborder = jb.outputs["Result"]                    # 0 on the line, 1 away
    else:
        jborder = None
    # the slab joints: hairlines drawn soft and faint (6 mm, at most 12 % darker): at a distance they fade instead of
    # aliasing.  The distance to the nearest joint from the slab coordinates (period SLAB_X / SLAB_Y, half offset)
    py = _math(N, K, "DIVIDE", sep.outputs[1], SLAB_Y)
    row = _math(N, K, "FLOOR", py)
    fy = _math(N, K, "SUBTRACT", py, row)
    dy = _math(N, K, "MULTIPLY", _math(N, K, "MINIMUM", fy, _math(N, K, "SUBTRACT", 1.0, fy)), SLAB_Y)
    shift = _math(N, K, "MULTIPLY", _math(N, K, "FLOORED_MODULO", row, 2.0), 0.5)
    px = _math(N, K, "ADD", _math(N, K, "DIVIDE", sep.outputs[0], SLAB_X), shift)
    fx = _math(N, K, "SUBTRACT", px, _math(N, K, "FLOOR", px))
    dx = _math(N, K, "MULTIPLY", _math(N, K, "MINIMUM", fx, _math(N, K, "SUBTRACT", 1.0, fx)), SLAB_X)
    dj = _math(N, K, "MINIMUM", dx, dy)
    jr = N.new("ShaderNodeMapRange")
    K.new(dj, jr.inputs["Value"])
    jr.inputs["From Min"].default_value, jr.inputs["From Max"].default_value = 0.0, 0.0035
    jr.interpolation_type = "SMOOTHSTEP"
    joint = jr.outputs["Result"]                          # 0 on a joint, 1 on the slab
    if jborder is not None:
        joint = _math(N, K, "MINIMUM", joint, jborder)
    jd = N.new("ShaderNodeMapRange")
    K.new(joint, jd.inputs["Value"])
    jd.inputs["To Min"].default_value, jd.inputs["To Max"].default_value = 0.88, 1.0
    jcol = N.new("ShaderNodeCombineColor")
    for i in range(3):
        K.new(jd.outputs["Result"], jcol.inputs[i])
    col = _mix(N, K, col, jcol.outputs[0], 1.0, "MULTIPLY")
    # grade: the warm sun adds about C* 20 and turns red to orange, so the stone is desaturated and cooled first
    hs = N.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = float(os.environ.get("TC_FLOOR_SAT", "0.52"))
    hs.inputs["Hue"].default_value = float(os.environ.get("TC_FLOOR_HUE", "0.46"))
    K.new(col, hs.inputs["Color"])
    gain = float(os.environ.get("TC_FLOOR_GAIN", "0.70"))
    tint = [float(v) for v in os.environ.get("TC_FLOOR_TINT", "0.98,0.95,1.10").split(",")]
    col = _mix(N, K, hs.outputs[0], (gain * tint[0], gain * tint[1], gain * tint[2], 1.0), 1.0, "MULTIPLY")
    K.new(col, bs.inputs["Base Color"])
    # POLISHED (the director, 20:2x: "a soft polished sheen with the walls faintly in it"): a matte stone base under a
    # thin clear coat that is sharp (roughness 0.05) and faint (weight 0.28, IOR 1.5: a few percent at the lenses'
    # angles; at 0.45 the sunlit pyramid's reflection measured C* over 35).  A sharp reflection is traced coherently, so it needs no denoising and holds still from frame to frame;
    # the base stays past the trace limit (0.5), so no rough, blurred glow of the sunlit pyramid spreads on the floor
    # (that glow at roughness 0.30 measured C* over 35).  The joints take no coat.
    rr = N.new("ShaderNodeMapRange")
    K.new(joint, rr.inputs["Value"])
    rr.inputs["To Min"].default_value = 0.62
    rr.inputs["To Max"].default_value = float(os.environ.get("TC_FLOOR_ROUGH", "0.50"))
    K.new(rr.outputs["Result"], bs.inputs["Roughness"])
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.40
        cw = N.new("ShaderNodeMapRange")
        K.new(joint, cw.inputs["Value"])
        cw.inputs["To Min"].default_value = 0.0
        cw.inputs["To Max"].default_value = float(os.environ.get("TC_COAT", "0.28"))
        K.new(cw.outputs["Result"], bs.inputs["Coat Weight"])
        bs.inputs["Coat Roughness"].default_value = float(os.environ.get("TC_COAT_R", "0.05"))
        bs.inputs["Coat IOR"].default_value = 1.5
    except KeyError:
        pass
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.25
    bp.inputs["Distance"].default_value = 0.0015
    K.new(joint, bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    return m


# ---------------------------------------------------------------- simple and painted materials
def flat_material(name, hexcol, rough=0.8, spec=0.3, metal=0.0, cloud=0.0):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, K = m.node_tree.nodes, m.node_tree.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = srgb(hexcol)
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    try:
        bs.inputs["Specular IOR Level"].default_value = spec
    except KeyError:
        pass
    if cloud:                                             # weathering: a broad soft cloud, nothing fine
        tc = N.new("ShaderNodeTexCoord")
        nz = N.new("ShaderNodeTexNoise")
        K.new(tc.outputs["Object"], nz.inputs["Vector"])
        nz.inputs["Scale"].default_value = 3.0
        nz.inputs["Detail"].default_value = 2.0
        mr = N.new("ShaderNodeMapRange")
        K.new(nz.outputs["Fac"], mr.inputs["Value"])
        mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1.0 - cloud, 1.0 + cloud * 0.5
        cc = N.new("ShaderNodeCombineColor")
        for i in range(3):
            K.new(mr.outputs["Result"], cc.inputs[i])
        K.new(_mix(N, K, srgb(hexcol), cc.outputs[0], 1.0, "MULTIPLY"), bs.inputs["Base Color"])
    return m


def painted_material(name, fn, rough=0.82, uv="UVMap"):
    """paint on plaster: an image on the mesh's UVs (mipmapped), multiplied by the cool pre-tint"""
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, K = m.node_tree.nodes, m.node_tree.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    uvn = N.new("ShaderNodeUVMap")
    uvn.uv_map = uv
    tx = N.new("ShaderNodeTexImage")
    tx.image = _img(fn)
    tx.interpolation = "Linear"
    tx.extension = "REPEAT"
    K.new(uvn.outputs[0], tx.inputs["Vector"])
    hs = N.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = float(os.environ.get("TC_PAINT_SAT", "0.40"))
    K.new(tx.outputs["Color"], hs.inputs["Color"])
    K.new(_mix(N, K, hs.outputs[0], PAINT_TINT + (1.0,), 1.0, "MULTIPLY"), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = rough
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.3
    except KeyError:
        pass
    return m


def _mats():
    return dict(
        lime=flat_material("TC_limestone", LIME, 0.86, 0.3, cloud=0.06),
        ochre=flat_material("TC_dado", DADO, 0.6, 0.4, cloud=0.04),
        black=flat_material("TC_black_granite", BLACK_GRANITE, 0.32, 0.5),
        frieze=painted_material("TC_lotus_frieze", "lotus_frieze.png"),
        leaves=painted_material("TC_cornice_leaves", "cornice_leaves.png"),
        column=painted_material("TC_column_paint", "column_paint.png"),
        disk=painted_material("TC_winged_disk", "winged_disk.png"),
    )


# ---------------------------------------------------------------- geometry helpers
def _obj(name, bm, mats, parent, smooth=False):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for mt in mats:
        me.materials.append(mt)
    for p in me.polygons:
        p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    return ob


def _face(bm, uvl, pts, uvs=None, mi=0):
    vs = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(vs)
    f.material_index = mi
    if uvs is not None:
        for lp, uv in zip(f.loops, uvs):
            lp[uvl].uv = uv
    return f


def _box(bm, uvl, x0, x1, y0, y1, z0, z1, mi=0, front_mi=None, front_uv=None):
    """an axis box; its -Y face may take its own material and UVs (front_uv(x, z) -> (u, v))"""
    P = lambda x, y, z: (x, y, z)
    faces = [
        ((P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)), "front"),
        ((P(x1, y1, z0), P(x0, y1, z0), P(x0, y1, z1), P(x1, y1, z1)), None),
        ((P(x0, y1, z0), P(x0, y0, z0), P(x0, y0, z1), P(x0, y1, z1)), None),
        ((P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)), None),
        ((P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)), None),
        ((P(x0, y1, z0), P(x1, y1, z0), P(x1, y0, z0), P(x0, y0, z0)), None),
    ]
    for pts, tag in faces:
        if tag == "front" and front_mi is not None:
            _face(bm, uvl, pts, [front_uv(p[0], p[2]) for p in pts], front_mi)
        else:
            _face(bm, uvl, pts, None, mi)


def _new_bm():
    bm = bmesh.new()
    return bm, bm.loops.layers.uv.new("UVMap")


# ---------------------------------------------------------------- the far wall
STYLO_H = 0.035                    # the colonnade's platform
COL_R = 0.056                      # column radius (the bulb); about 28 cm
COL_Y = BACK - 0.32                # the columns' axis line
ARCH_Z0 = Z + 0.565                # the architrave's underside
ARCH_H = 0.065                     # the architrave (the lotus frieze on its face): 0.065 = 16 cm
CORN_H = 0.10                      # the cavetto cornice above it
TOP = ARCH_Z0 + ARCH_H + CORN_H    # Z + 0.73: under the rim (Z + 0.80)
FRIEZE_REP = 0.12                  # one lotus + bud repeat
LEAF_REP = 0.075                   # three cornice leaves
LANDING = 0.80                     # the 16:9 set's open landing: |x| < LANDING
PYLON_W = 0.32                     # a pylon tower's width at its foot


def _col_profile():
    """(v, r) up the column, v as a fraction of its height (see tools/worlds_b_textures.COLUMN_ZS: foot top 0.10,
    neck bands 0.66-0.74, capital top 0.97): a narrow foot swelling into the bundle, a taper to the neck, five
    banded rings, the closed papyrus bud, the abacus on top"""
    prof = [(0.0, 0.80), (0.02, 0.88), (0.06, 0.97), (0.10, 1.00), (0.20, 1.00), (0.42, 0.95), (0.66, 0.85)]
    for k in range(5):                                  # five neck bands, each a soft ring
        a = 0.66 + 0.016 * k
        prof += [(a + 0.002, 0.885), (a + 0.008, 0.90), (a + 0.014, 0.885)]
    prof += [(0.74, 0.85), (0.78, 0.98), (0.83, 1.09), (0.875, 1.12), (0.915, 1.05), (0.945, 0.88), (0.97, 0.66)]
    return prof


def column(bm, uvl, cx, cy, z0, h, mi_paint=0, mi_lime=1, mi_black=2):
    """a papyrus-bundle column: eight stems (lobes) round, painted foot sheaths, neck bands and capital (the image
    column_paint.png, unrolled on u round / v up), a round base disk below, a square abacus above"""
    nl, per = 8, 8
    na = nl * per
    prof = _col_profile()
    rings = []
    for v, rs in prof:
        ring = []
        for i in range(na + 1):                         # a seam column of vertices so u runs 0..1
            th = 2.0 * math.pi * i / na
            lobe = 0.90 + 0.10 * math.sqrt(abs(math.cos(nl * th / 2.0)))
            r = COL_R * rs * lobe
            ring.append(bm.verts.new((cx + r * math.cos(th), cy + r * math.sin(th), z0 + v * h)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        v0, v1 = prof[k][0], prof[k + 1][0]
        for i in range(na):
            f = bm.faces.new((rings[k][i], rings[k][i + 1], rings[k + 1][i + 1], rings[k + 1][i]))
            f.material_index = mi_paint
            u0, u1 = i / na, (i + 1) / na
            for lp, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uvl].uv = uv
    # base disk (black granite) and abacus (limestone)
    seg = 24
    for (za, zb, rr, mi) in ((z0 - 0.022, z0 + 0.002, COL_R * 1.18, mi_black),):
        r0 = [bm.verts.new((cx + rr * math.cos(2 * math.pi * i / seg), cy + rr * math.sin(2 * math.pi * i / seg), za))
              for i in range(seg)]
        r1 = [bm.verts.new((v.co.x, v.co.y, zb)) for v in r0]
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((r0[i], r0[j], r1[j], r1[i])).material_index = mi
        bm.faces.new(r1).material_index = mi
    a = COL_R * 0.78
    _box(bm, uvl, cx - a, cx + a, cy - a, cy + a, z0 + 0.97 * h - 0.004, z0 + h, mi_lime)


def cavetto(bm, uvl, x0, x1, yf, zb, depth=0.05, h=CORN_H, mi_leaf=0, mi_lime=1, ends=True):
    """the Egyptian gorge cornice along X: a torus roll at its foot, the concave sweep (painted leaves) flaring forward
    `depth`, a flat fillet on top; yf = the wall face it stands on"""
    n = 8
    prof = []
    tr = 0.011                                          # the torus roll
    for k in range(7):
        a = -math.pi / 2 + math.pi * k / 6
        prof.append((yf - tr - tr * math.cos(a), zb + tr + tr * math.sin(a), "roll"))
    zc = zb + 2 * tr
    for k in range(n + 1):
        t = k / n
        prof.append((yf - depth * (1.0 - math.cos(t * math.pi / 2)) ** 1.0 * 1.0 - 0.002 * (1 - t),
                     zc + (h - 2 * tr - 0.014) * math.sin(t * math.pi / 2) ** 0.85, "leaf"))
    ztop = zb + h
    prof.append((yf - depth - 0.006, prof[-1][1], "fillet"))
    prof.append((yf - depth - 0.006, ztop, "fillet"))
    prof.append((yf + 0.001, ztop, "fillet"))
    leaf_v = [p for p in prof if p[2] == "leaf"]
    lz0, lz1 = leaf_v[0][1], leaf_v[-1][1]
    for k in range(len(prof) - 1):
        (ya, za, ta), (yb, zb_, tb) = prof[k], prof[k + 1]
        mi = mi_leaf if (ta == "leaf" and tb == "leaf") else mi_lime
        pts = ((x0, ya, za), (x1, ya, za), (x1, yb, zb_), (x0, yb, zb_))
        if mi == mi_leaf:
            uvs = [(x0 / LEAF_REP, (za - lz0) / (lz1 - lz0) * 0.94), (x1 / LEAF_REP, (za - lz0) / (lz1 - lz0) * 0.94),
                   (x1 / LEAF_REP, (zb_ - lz0) / (lz1 - lz0) * 0.94), (x0 / LEAF_REP, (zb_ - lz0) / (lz1 - lz0) * 0.94)]
            # the image's v: 0 at the bottom row; flip so the rounded leaf tops are at the top of the sweep
            uvs = [(u, 0.06 + v) for u, v in uvs]
        else:
            uvs = None
        _face(bm, uvl, pts, uvs, mi)
    if ends:                                            # close the two ends with flat caps (limestone)
        for xx, rev in ((x0, True), (x1, False)):
            ring = [(xx, p[0], p[1]) for p in prof] + [(xx, yf + 0.001, zb)]
            if rev:
                ring = ring[::-1]
            try:
                _face(bm, uvl, ring, None, mi_lime)
            except ValueError:
                pass


def entablature(bm, uvl, x0, x1, yf, mats_i, front_only=False):
    """over a run of columns from x0 to x1: the architrave (its face the lotus frieze), the cornice, the roof slab to
    the back wall"""
    mi_frieze, mi_leaf, mi_lime = mats_i
    fuv = lambda x, z: (x / FRIEZE_REP, (z - ARCH_Z0) / ARCH_H)
    _box(bm, uvl, x0, x1, yf, BACK - 0.004, ARCH_Z0, ARCH_Z0 + ARCH_H, mi_lime, front_mi=mi_frieze, front_uv=fuv)
    cavetto(bm, uvl, x0 - 0.0, x1 + 0.0, yf, ARCH_Z0 + ARCH_H, mi_leaf=mi_leaf, mi_lime=mi_lime)
    _box(bm, uvl, x0, x1, yf + 0.001, BACK - 0.004, ARCH_Z0 + ARCH_H, TOP - 0.004, mi_lime)


def screen_wall(bm, uvl, x0, x1, mats_i, z_top=None):
    """the painted back wall inside a portico (or on the landing): an ochre-red dado, the limestone field, a lotus
    frieze band near the top; flat on the court's back wall"""
    mi_frieze, mi_ochre, mi_lime = mats_i
    zt = z_top or ARCH_Z0
    y0, y1 = BACK - 0.008, BACK - 0.002
    fz0 = zt - 0.105
    fuv = lambda x, z: (x / FRIEZE_REP, (z - fz0) / ARCH_H)
    _box(bm, uvl, x0, x1, y0, y1, Z, Z + 0.085, mi_ochre)
    _box(bm, uvl, x0, x1, y0, y1, Z + 0.085, fz0, mi_lime)
    _box(bm, uvl, x0, x1, y0, y1, fz0, fz0 + ARCH_H, mi_lime, front_mi=mi_frieze, front_uv=fuv)
    _box(bm, uvl, x0, x1, y0, y1, fz0 + ARCH_H, zt, mi_lime)


def pylon(bm, uvl, sign, mats_i):
    """a battered pylon tower beside the landing (16:9 set): its gate side plumb, its front and outer faces leaning
    back, torus rolls on its corners, the cornice on top, a dado and the lotus frieze painted on its face"""
    mi_frieze, mi_leaf, mi_lime, mi_ochre = mats_i
    xi = sign * LANDING
    xo = sign * (LANDING + PYLON_W)
    yf0, yb = COL_Y - 0.14, BACK - 0.004
    zt = TOP - CORN_H                                   # the cornice sits on top at the entablature's line
    bat = 0.045                                         # how far the front and outer faces lean back at the top
    xo_t = xo - sign * bat
    yf_t = yf0 + bat
    V = lambda x, y, z: bm.verts.new((x, y, z))
    b = [V(xi, yf0, Z), V(xo, yf0, Z), V(xo, yb, Z), V(xi, yb, Z)]
    t = [V(xi, yf_t, zt), V(xo_t, yf_t, zt), V(xo_t, yb, zt), V(xi, yb, zt)]
    quads = [(b[0], b[1], t[1], t[0]), (b[1], b[2], t[2], t[1]), (b[3], b[0], t[0], t[3]), (t[0], t[1], t[2], t[3])]
    for q in quads:
        f = bm.faces.new(q if sign > 0 else q[::-1])
        f.material_index = mi_lime
    # painted bands on its battered face (thin plates following the lean): the dado and a frieze under the cornice
    def face_band(z0, z1, mi, uvf=None):
        def y_at(z):
            return yf0 + bat * (z - Z) / (zt - Z) - 0.0015
        def xo_at(z):
            return xo - sign * bat * (z - Z) / (zt - Z)
        xa0, xa1 = sorted((xi + sign * 0.02, xo_at(z0) - sign * 0.02))
        xb0, xb1 = sorted((xi + sign * 0.02, xo_at(z1) - sign * 0.02))
        pts = ((xa0, y_at(z0), z0), (xa1, y_at(z0), z0), (xb1, y_at(z1), z1), (xb0, y_at(z1), z1))
        _face(bm, uvl, pts, [uvf(p[0], p[2]) for p in pts] if uvf else None, mi)
    face_band(Z + 0.004, Z + 0.085, mi_ochre)
    fz0 = zt - 0.095
    face_band(fz0, fz0 + ARCH_H, mi_frieze, lambda x, z: (x / FRIEZE_REP, (z - fz0) / ARCH_H))
    # torus rolls up the two front corners (they lean with the batter)
    for xc0, xc1 in ((xi, xi), (xo, xo_t)):
        seg, rr = 10, 0.011
        r0 = [V(xc0 + rr * math.cos(2 * math.pi * i / seg), yf0 + rr * math.sin(2 * math.pi * i / seg), Z) for i in range(seg)]
        r1 = [V(xc1 + rr * math.cos(2 * math.pi * i / seg), yf_t + rr * math.sin(2 * math.pi * i / seg), zt) for i in range(seg)]
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((r0[i], r0[j], r1[j], r1[i])).material_index = mi_lime
    # the cornice: front and outer side
    xa, xb = sorted((xi, xo_t))
    cavetto(bm, uvl, xa - 0.004, xb + 0.004, yf_t, zt, depth=0.05, mi_leaf=mi_leaf, mi_lime=mi_lime)
    # the outer side's cornice runs along Y: build it along X and rotate the new verts
    before = set(bm.verts)
    L_ = yb - yf_t
    cavetto(bm, uvl, 0.0, L_, 0.0, zt, depth=0.05, mi_leaf=mi_leaf, mi_lime=mi_lime)
    new = [v for v in bm.verts if v not in before]
    for v in new:                                       # (x, y) -> along +Y from the front, outward in X
        x_, y_ = v.co.x, v.co.y
        v.co.x = xo_t - sign * y_
        v.co.y = yf_t + x_


def colonnade_xs():
    """the columns' x positions in this set"""
    if SIDE:
        return [s * (0.165 + 0.33 * k) for s in (-1, 1) for k in range(7)]
    return [s * x for s in (-1, 1) for x in (1.34, 1.67, 2.00, 2.33)]


def make_far_wall(root, M):
    """the building front: porticoes (and in the 16:9 set the pylon gate and the painted landing)"""
    bm, uvl = _new_bm()
    mats = [M["column"], M["lime"], M["black"], M["frieze"], M["leaves"], M["ochre"], M["disk"]]
    I = {k: i for i, k in enumerate(("column", "lime", "black", "frieze", "leaves", "ochre", "disk"))}
    yfa = COL_Y - 0.075                                 # the architrave's face
    runs = [(-HW, HW)] if SIDE else [(-HW, -LANDING - PYLON_W + 0.004), (LANDING + PYLON_W - 0.004, HW)]
    for x0, x1 in runs:
        _box(bm, uvl, x0, x1, COL_Y - 0.10, BACK - 0.004, Z, Z + STYLO_H, I["black"])         # the platform
        screen_wall(bm, uvl, x0, x1, (I["frieze"], I["ochre"], I["lime"]))
        entablature(bm, uvl, x0, x1, yfa, (I["frieze"], I["leaves"], I["lime"]))
        for xa in (x0, x1):                                                                   # antae at the run's ends
            if abs(abs(xa) - HW) < 1e-6:
                s = 1 if xa > 0 else -1
                _box(bm, uvl, min(xa, xa - s * 0.13), max(xa, xa - s * 0.13), yfa, BACK - 0.004, Z + STYLO_H,
                     ARCH_Z0, I["lime"])
    for cx in colonnade_xs():
        column(bm, uvl, cx, COL_Y, Z + STYLO_H + 0.022, ARCH_Z0 - (Z + STYLO_H + 0.022),
               I["column"], I["lime"], I["black"])
    if not SIDE:
        for sign in (-1, 1):
            pylon(bm, uvl, sign, (I["frieze"], I["leaves"], I["lime"], I["ochre"]))
        # the landing: a flat painted wall between the pylons (nothing stands out where the sand comes down)
        screen_wall(bm, uvl, -LANDING, LANDING, (I["frieze"], I["ochre"], I["lime"]), z_top=TOP - 0.03)
        # the gate's lintel band: the winged sun disk painted flat above the frieze (a symbol, no writing), 1.30 x 0.16
        wx, wz0 = 0.65, Z + 0.425               # under the landing's frieze band (Z + 0.595 .. 0.66)
        wz1 = wz0 + 0.16
        _face(bm, uvl, ((-wx, BACK - 0.0095, wz0), (wx, BACK - 0.0095, wz0), (wx, BACK - 0.0095, wz1),
                        (-wx, BACK - 0.0095, wz1)), ((0, 0), (1, 0), (1, 1), (0, 1)), I["disk"])
    ob = _obj("TC_far_wall", bm, mats, root)
    return ob


# ---------------------------------------------------------------- the pool, the pads, the turning lotus
POOL_Y0, POOL_Y1 = 2.00, 2.40      # the water from front to back (the coping outside it)
COPE = 0.032
WATER_Z = Z + 0.017


def pool_runs():
    if SIDE:
        return [(-2.42, 2.42)]
    return [(-2.42, -1.22), (1.22, 2.42)]


def water_material():
    m = bpy.data.materials.get("TC_water")
    if m is not None:
        return m
    m = bpy.data.materials.new("TC_water")
    m.use_nodes = True
    bs = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = srgb("#1B2226")    # deep still water over a dark bottom
    bs.inputs["Roughness"].default_value = float(os.environ.get("TC_WATER_R", "0.0"))
    bs.inputs["IOR"].default_value = 1.33
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.5
    except KeyError:
        pass
    return m


def make_pool(root, M):
    bm, uvl = _new_bm()
    for xa, xb in pool_runs():
        _box(bm, uvl, xa, xb, POOL_Y0, POOL_Y1, Z, Z + 0.004, 1)                          # the dark bottom
        for (x0, x1, y0, y1) in ((xa - COPE, xb + COPE, POOL_Y0 - COPE, POOL_Y0),
                                 (xa - COPE, xb + COPE, POOL_Y1, POOL_Y1 + COPE),
                                 (xa - COPE, xa, POOL_Y0, POOL_Y1), (xb, xb + COPE, POOL_Y0, POOL_Y1)):
            _box(bm, uvl, x0, x1, y0, y1, Z, Z + 0.024, 0)                                  # the coping
    pool = _obj("TC_pool", bm, [M["black"], flat_material("TC_pool_bottom", "#1A1C1D", 0.9)], root)
    bm, uvl = _new_bm()
    for xa, xb in pool_runs():
        _box(bm, uvl, xa, xb, POOL_Y0, POOL_Y1, Z + 0.004, WATER_Z, 0)
    water = _obj("TC_water", bm, [water_material()], root)
    return [pool, water]


def _pad(bm, cx, cy, r, rot, mi=0):
    """a lotus pad: a disk with its notch, a slightly raised rim, floating just on the water"""
    n = 28
    notch = 0.30                                        # radians each side of the notch
    zc = WATER_Z + 0.0015
    c = bm.verts.new((cx, cy, zc - 0.0004))
    ring = []
    for i in range(n + 1):
        a = rot + notch + (2 * math.pi - 2 * notch) * i / n
        ring.append(bm.verts.new((cx + r * math.cos(a), cy + r * math.sin(a), zc + 0.0018)))
    inner = bm.verts.new((cx + 0.15 * r * math.cos(rot), cy + 0.15 * r * math.sin(rot), zc))
    for i in range(n):
        bm.faces.new((c, ring[i], ring[i + 1])).material_index = mi
    bm.faces.new((c, ring[n], inner)).material_index = mi
    bm.faces.new((c, inner, ring[0])).material_index = mi


def _petal(bm, L, W, tilt, az, z0, cup, mi):
    """one lanceolate petal from the blossom's centre, tilted `tilt` from vertical, facing azimuth az"""
    nu, nv = 4, 6
    grid = []
    for j in range(nv + 1):
        t = j / nv
        w = W * math.sin(math.pi * min(t, 0.999)) ** 0.75 * (1.0 - 0.25 * t)
        row = []
        for i in range(nu + 1):
            s = (i / nu - 0.5) * 2.0
            x_l = s * w * 0.5
            up = cup * (s * s) * w                      # cupped across
            # along the petal: out and up, curving inward near the tip
            rad = L * t
            el = tilt - 0.35 * t * t
            px, pz = rad * math.sin(el), rad * math.cos(el) + up
            # to world: radial px along az, lateral x_l perpendicular
            ca, sa = math.cos(az), math.sin(az)
            row.append(bm.verts.new((px * ca - x_l * sa, px * sa + x_l * ca, z0 + pz)))
        grid.append(row)
    for j in range(nv):
        for i in range(nu):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])).material_index = mi


def lotus_blossom(name, parent, d=0.09):
    """the blue lotus, open: four green sepals flat on the water, eight outer petals spreading, eight inner petals
    between them more upright, a gold heart.  Eight-fold: a turn of 45 degrees looks the same."""
    bm = bmesh.new()
    z0 = WATER_Z + 0.002
    for k in range(4):
        _petal(bm, d * 0.46, d * 0.20, math.radians(84), 2 * math.pi * k / 4 + math.pi / 8, z0, 0.05, 2)
    for k in range(8):
        _petal(bm, d * 0.50, d * 0.20, math.radians(62), 2 * math.pi * k / 8, z0 + 0.001, 0.25, 0)
    for k in range(8):
        _petal(bm, d * 0.40, d * 0.17, math.radians(36), 2 * math.pi * (k + 0.5) / 8, z0 + 0.003, 0.30, 0)
    seg = 16
    hr = d * 0.10
    r0 = [bm.verts.new((hr * math.cos(2 * math.pi * i / seg), hr * math.sin(2 * math.pi * i / seg), z0 + 0.004))
          for i in range(seg)]
    r1 = [bm.verts.new((v.co.x * 0.8, v.co.y * 0.8, z0 + 0.014)) for v in r0]
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((r0[i], r0[j], r1[j], r1[i])).material_index = 1
    bm.faces.new(r1).material_index = 1
    m_pet = _petal_material()
    ob = _obj(name, bm, [m_pet, flat_material("TC_lotus_heart", "#8C7A50", 0.7),
                         flat_material("TC_lotus_sepal", "#4E5A3E", 0.75)], parent, smooth=True)
    return ob


def _petal_material():
    """pale at the petal's base to lilac-blue at its tip (by height above the water: the petals rise outward)"""
    m = bpy.data.materials.get("TC_lotus_petal")
    if m is not None:
        return m
    m = bpy.data.materials.new("TC_lotus_petal")
    m.use_nodes = True
    N, K = m.node_tree.nodes, m.node_tree.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tc = N.new("ShaderNodeTexCoord")
    sp = N.new("ShaderNodeSeparateXYZ")
    K.new(tc.outputs["Object"], sp.inputs[0])
    rad = N.new("ShaderNodeVectorMath")
    rad.operation = "LENGTH"
    K.new(tc.outputs["Object"], rad.inputs[0])
    rp = N.new("ShaderNodeValToRGB")
    K.new(rad.outputs["Value"], rp.inputs[0])
    el = rp.color_ramp.elements
    el[0].position, el[0].color = 0.012, srgb("#A3A19B")
    el[1].position, el[1].color = 0.045, srgb("#7F86AE")
    K.new(rp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.55
    try:
        bs.inputs["Subsurface Weight"].default_value = 0.15
        bs.inputs["Specular IOR Level"].default_value = 0.3
    except KeyError:
        pass
    m.use_backface_culling = False
    return m


LOTUS_TURN = math.pi / 2           # a quarter turn per station: two whole eight-fold repeats, so the loop closes


def turning_lotus(root, x, y):
    """the living detail: the blossom turns on the still water, keyed linearly a little past both ends (motion blur at
    the loop point), the same angle at f240 as at f0 up to its symmetry"""
    e = bpy.data.objects.new("TC_lotus_turning", None)
    bpy.context.scene.collection.objects.link(e)
    e.parent = root
    e.location = (x, y, 0.0)
    b = lotus_blossom("TC_lotus_blossom", e)
    e.rotation_mode = "XYZ"
    for f in (-3, NF + 3):
        e.rotation_euler = (0.0, 0.0, LOTUS_TURN * f / NF)
        e.keyframe_insert("rotation_euler", index=2, frame=f)
    ad = e.animation_data
    act = ad.action if ad else None
    fcs = []
    if act is not None:
        try:
            fcs = list(act.fcurves)
        except AttributeError:                           # layered actions (Blender 4.4+)
            for ly in act.layers:
                for stp in ly.strips:
                    for cb in stp.channelbags:
                        fcs += list(cb.fcurves)
    for fc in fcs:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        fc.extrapolation = "LINEAR"
    return e


# the pads and buds: clusters at the ends of each run, the turning blossom in the open water of the run the lens sees
def pads_layout():
    """(x, y, r, rot) of each pad, and where the blossom turns"""
    pads = []
    def cluster(xc, mirror):
        s = -1 if mirror else 1
        for dx, dy, r, rot in ((0.00, 0.06, 0.052, 0.4), (s * 0.10, -0.05, 0.044, 2.1), (s * 0.20, 0.07, 0.036, 4.0),
                               (s * 0.28, -0.03, 0.028, 5.3)):
            pads.append((xc + dx, (POOL_Y0 + POOL_Y1) / 2 + dy, r, rot))
    if SIDE:
        cluster(-0.50, True)                            # flanking the blossom in the 9:16's window (x -0.33 .. 0.3)
        cluster(0.40, False)
        cluster(-2.30, False)
        cluster(2.30, True)
        bloom = (0.0, 2.19)
    else:
        cluster(-2.30, False)                           # the left run: a cluster at its shaded outer end
        cluster(-1.34, True)                            # and a small one at its inner end, by the gate
        cluster(2.30, True)
        cluster(1.34, False)
        bloom = (-1.66, 2.21)                           # in the sun (it reaches the floor from x -1.8)
    return pads, bloom


def make_lotus(root):
    pads, bloom = pads_layout()
    bm = bmesh.new()
    for x, y, r, rot in pads:
        _pad(bm, x, y, r, rot)
    ob = _obj("TC_lotus_pads", bm, [flat_material("TC_lotus_pad", "#4D5C3C", 0.62, 0.4)], root, smooth=True)
    tl = turning_lotus(root, *bloom)
    return [ob, tl]


# ---------------------------------------------------------------- where Neon's groups stand (court frame)
# x, y, turn about Z (deg).  The 16:9 sees the left wing (x -2.7 .. -0.8) and the floor in front of it, the sun on the
# floor from x -1.8; the 9:16 side set sees the back only left of the pyramid (x -0.7 .. 0.5) and a strip of floor in
# front of it.  Each set shows what its lens sees and lights; the rest stands out of view.
PLACES_16 = {
    "obelisk_a": (-0.98, 2.30, 0.0),     # the pair flanking the gate, in front of the pylons
    "obelisk_b": (0.98, 2.30, 0.0),
    "jars":      (-1.66, 1.84, 0.0),     # the jars in size order along the pool's front, in the sun
    "cat":       (-1.14, 1.80, 0.0),     # the cat by the gate, watching the court
    "senet":     (-1.58, 1.40, 0.0),     # the game set out on the floor in front
    "palm_a":    (2.56, 2.20, 0.0),      # (the right wing, out of the 16:9's view: in the left corner a palm stands
    "palm_b":    (1.92, 1.80, 25.0),     #  in shade and is cut by the frame's top; at x 1.34 the f52 frame's right
    "chest":     (2.30, 1.62, 0.0),      #  edge cut this one: scratch/r12/edgecut.py)
}
PLACES_SIDE = {
    # the 9:16 sees the floor in front of the pool only from x -0.33 (its left edge) to about 0.3 (the pyramid):
    # a symmetric trio on the axis between two columns: the turning lotus at x 0, the obelisks either side, the cat
    "obelisk_a": (-0.205, 1.80, 0.0),
    "obelisk_b": (0.205, 1.80, 0.0),
    "cat":       (0.0, 1.58, 0.0),
    "palm_a":    (-2.56, 2.20, 0.0),     # (the rest out of the 9:16's view)
    "palm_b":    (-1.40, 1.84, 25.0),
    "jars":      (-2.00, 1.40, 0.0),
    "senet":     (-1.00, 1.30, 0.0),
    "chest":     (2.50, 1.80, 0.0),      # (clear of the pool's coping, which runs to x 2.45)
}


def places():
    return PLACES_SIDE if SIDE else PLACES_16


def keep_outs():
    if SIDE:
        s9 = (1.1, 1.0)
        return [
            ("clear ring (sculpture)", lambda x, y: math.hypot(x - s9[0], y - s9[1]) < 0.92),
            ("right wall pour edge", lambda x, y: x > 1.95 and 0.30 < y < 1.70),
            ("pocket and its sweep", lambda x, y: -1.30 < x < 0.80 and -0.40 < y < 0.90),
            ("lens-side foreground", lambda x, y: y < 0.40 and x > -1.6),
        ]
    s16 = (0.0, 1.4142857)
    return [
        ("clear ring (sculpture)", lambda x, y: math.hypot(x - s16[0], y - s16[1]) < 0.92),
        ("landing (the waiting mold)", lambda x, y: abs(x) < 0.66 and y > 1.70),
        ("lens-side foreground", lambda x, y: y < 0.40 and x > -1.6),
    ]


SIZES = {"obelisk_a": (0.12, 0.12, 0.59), "obelisk_b": (0.12, 0.12, 0.59), "palm_a": (0.50, 0.50, 0.74),
         "palm_b": (0.50, 0.50, 0.74), "jars": (0.62, 0.10, 0.17), "cat": (0.10, 0.15, 0.28),
         "senet": (0.24, 0.11, 0.09), "chest": (0.26, 0.12, 0.15)}


def _standin(k):
    sx, sy, sz = SIZES[k]
    bm, uvl = _new_bm()
    _box(bm, uvl, -sx / 2, sx / 2, -sy / 2, sy / 2, 0.0, sz, 0)
    return _obj(f"STANDIN_{k}", bm, [flat_material("TC_standin", "#7A7672", 0.9)], None)


# ---------------------------------------------------------------- the world
def make(level):
    """world 3 in the pyramid's court (level = that court's frame, floor at Z_FLOOR)"""
    root = bpy.data.objects.new("dressing_temple", None)
    bpy.context.scene.collection.objects.link(root)
    root.parent = level
    M = _mats()
    made = [make_far_wall(root, M)]
    made += make_pool(root, M)
    made += make_lotus(root)
    groups = {}
    try:
        import importlib, props_temple as pt
        importlib.reload(pt)
        groups = pt.make_temple_objects(seed=0)
        print("[worlds] temple: Neon's groups", sorted(groups))
    except Exception as e:
        print(f"[worlds] temple: no props_temple yet ({e!r}); STAND-IN boxes for the groups")
        groups = {k: _standin(k) for k in places()}
    P = places()
    for k, (x, y, rot) in P.items():
        g = groups.get(k)
        if g is None:
            continue
        g.parent = root
        g.location = (x, y, Z)
        g.rotation_euler = (0.0, 0.0, math.radians(rot))
    for k, g in groups.items():                          # a group this set does not place would stay at the scene root
        if k not in P and g is not None:
            for o in [g] + list(g.children_recursive):
                bpy.data.objects.remove(o, do_unlink=True)
    bad = [(k, nm) for k, (x, y, rot) in P.items() for nm, test in keep_outs() if test(x, y)]
    print(f"[worlds] temple built ({'side' if SIDE else '16:9'} set): {len(made)} pieces; keep-out clashes: "
          f"{bad or 'none'}")
    return root
