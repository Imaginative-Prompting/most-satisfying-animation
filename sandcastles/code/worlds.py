"""The five designed worlds (WORLDS.md; revision 3 notes, his word of 29 Nov ~18:10).  OWNER: loop5-fable.

Switched on by the environment variable LOOP_WORLDS=1 (off: nothing here is used and every scene builds as
delivered).  So far: world 1, THE BOARDWALK (the castle's court, station 0).

Rules (WORLDS.md and the lead's corrections the director took):
  * one scale: 1 unit is about 2.5 m, so the castle (0.775) reads as a two-metre sand sculpture and the cabanas fit
    under the pit's rim (0.80 above the floor);
  * the far wall is two symmetric wings of cabanas with an open LANDING in the middle (x -0.80 .. 0.80): there the
    sand comes down from the world before into the waiting mold (the 16:9 layout); the side layout's pour edge is the
    right wall, whose middle (y 0.3 .. 1.7) stays clear;
  * a clear ring of about one sculpture width round both sculpture spots, the lens-side foreground empty;
  * nothing brighter than the lit sand (L* 75) or more saturated (C* 35); turquoise only for the molds;
  * one slow living detail: ripples on the long shallow pool under the cabanas, looped over the station (240 frames).
"""
import math, os
import bpy, bmesh
import numpy as np
import common as C

ROOT = os.path.dirname(os.path.abspath(__file__))
ON = bool(os.environ.get("LOOP_WORLDS"))

# ---------------------------------------------------------------- the registry: one file per world
# A world is a module with  FLOOR_KEY (str), floor_material(remap=None) -> bpy material (named "floor_<key>" or
# "floor_<key>_wall<remap>"), and make(level) -> the root of its dressing, built in that level's court frame (floor at
# Z_FLOOR).  make may be None (the floor only).  LOOP_WORLDS=1 (or "all") turns on every world whose file exists;
# LOOP_WORLDS=0,1 only those stations.  Station 0's world (the boardwalk) lives in this file.
REGISTRY = {0: "worlds", 1: "world_riad", 2: "world_temple", 3: "world_sanctuary", 4: "world_garden"}


def world_module(st):
    """the world module of station st when LOOP_WORLDS selects it and its file exists, else None"""
    v = os.environ.get("LOOP_WORLDS", "")
    if not v:
        return None
    st = st % C.N_STATIONS
    if v not in ("1", "all") and str(st) not in v.split(","):
        return None
    name = REGISTRY.get(st)
    if name is None:
        return None
    if name == "worlds":
        import sys as _s
        return _s.modules[__name__]
    try:
        import importlib
        return importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name == name:
            return None
        raise


def floor_keys():
    """{floor key: its world module} for every selected world"""
    out = {}
    for st in REGISTRY:
        wm = world_module(st)
        if wm is not None:
            out[wm.FLOOR_KEY] = wm
    return out
PH = os.path.join(ROOT, "assets", "polyhaven")

Z = C.Z_FLOOR
SIDE = getattr(C, "LAYOUT", "") == "side"   # the 9:16's own set: no landing needed at the back (its pour edge is the right wall)
RIM = Z + C.WALL_H                 # 0.914: the parent's floor
BACK = C.WALL_BACK                 # 2.914
HW = C.COURT_HALF_W                # 2.72

# ---------------------------------------------------------------- palette (albedo, sRGB hex) under the caps
BRICK = "#796566"                  # sun-faded brick red (albedo L* about 44, C* about 15: the warm sun adds the rest)
CREAM = "#B6AA94"                  # sun-bleached cream (albedo L* about 70: in the sun never lighter than the sand)
STEEL = "#5B6F7D"                  # steel blue (the pool's painted bottom, seen through the water; the stamp's band)
TEAK = "#767170"                   # weathered gray-brown teak
WATER = "#2E3B44"


def srgb(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return (c[0], c[1], c[2], a)


# ---------------------------------------------------------------- the boardwalk floor
def _img(path, colour=True):
    im = bpy.data.images.get(os.path.basename(path)) or bpy.data.images.load(path, check_existing=True)
    if not colour:
        im.colorspace_settings.name = "Non-Color"
    return im


def boardwalk_material(remap=None):
    """Weathered planks (Poly Haven weathered_planks, CC0) graded to a silvery mid gray, laid along the court's Y (the
    boards lead from the lens to the cabanas and the sea), one 2 m tile = 0.8 units (boards about 0.09 wide), with a
    second, offset sample mixed in by a soft noise so the tile never repeats visibly.  remap "XZ"/"YZ": the same
    boards on a vertical wall (the next court's walls are cut from this floor)."""
    name = "floor_boardwalk" + (("_wall" + remap) if remap else "")
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    N.clear()
    out = N.new("ShaderNodeOutputMaterial")
    bs = N.new("ShaderNodeBsdfPrincipled")
    K.new(bs.outputs[0], out.inputs[0])
    tc = N.new("ShaderNodeTexCoord")
    src = tc.outputs["Object"]
    if remap:
        sep = N.new("ShaderNodeSeparateXYZ")
        K.new(src, sep.inputs[0])
        cb = N.new("ShaderNodeCombineXYZ")
        K.new(sep.outputs[0 if remap == "XZ" else 1], cb.inputs[0])
        K.new(sep.outputs[2], cb.inputs[1])
        src = cb.outputs[0]
    tile = float(os.environ.get("BW_TILE", "0.8"))

    def mapping(offset, rot=0.0):
        mp = N.new("ShaderNodeMapping")
        K.new(src, mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (1.0 / tile, 1.0 / tile, 1.0)
        mp.inputs["Location"].default_value = (offset[0], offset[1], 0.0)
        mp.inputs["Rotation"].default_value = (0.0, 0.0, rot)
        return mp.outputs[0]
    base = os.path.join(PH, "weathered_planks")

    def tex(fn, uv, colour=True):
        t = N.new("ShaderNodeTexImage")
        t.image = _img(os.path.join(base, fn), colour)
        t.interpolation = "Cubic"
        K.new(uv, t.inputs["Vector"])
        return t
    uv1, uv2 = mapping((0.0, 0.0)), mapping((0.37, 0.613))
    # the blend between the two samples: a soft noise in the court's own space
    nz = N.new("ShaderNodeTexNoise")
    K.new(src, nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 0.9
    nz.inputs["Detail"].default_value = 1.0
    rmp = N.new("ShaderNodeMapRange")
    K.new(nz.outputs["Fac"], rmp.inputs["Value"])
    rmp.inputs["From Min"].default_value, rmp.inputs["From Max"].default_value = 0.42, 0.58
    rmp.interpolation_type = "SMOOTHSTEP"
    fac = rmp.outputs["Result"]

    def mixc(a, b):
        mx = N.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        ins = {s.identifier: s for s in mx.inputs}
        K.new(fac, ins["Factor_Float"])
        K.new(a, ins["A_Color"])
        K.new(b, ins["B_Color"])
        return next(s for s in mx.outputs if s.enabled)
    dif = mixc(tex("weathered_planks_diff_2k.jpg", uv1).outputs["Color"],
               tex("weathered_planks_diff_2k.jpg", uv2).outputs["Color"])
    ao = mixc(tex("weathered_planks_ao_2k.jpg", uv1, False).outputs["Color"],
              tex("weathered_planks_ao_2k.jpg", uv2, False).outputs["Color"])
    rough = mixc(tex("weathered_planks_rough_2k.jpg", uv1, False).outputs["Color"],
                 tex("weathered_planks_rough_2k.jpg", uv2, False).outputs["Color"])
    nor = mixc(tex("weathered_planks_nor_gl_2k.jpg", uv1, False).outputs["Color"],
               tex("weathered_planks_nor_gl_2k.jpg", uv2, False).outputs["Color"])
    # grade: weathered silver gray (saturation down), lifted to a mid gray; the AO darkens the joints a little
    hs = N.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = float(os.environ.get("BW_SAT", "0.05"))
    hs.inputs["Value"].default_value = 1.0
    K.new(dif, hs.inputs["Color"])
    gain = N.new("ShaderNodeMix")
    gain.data_type = "RGBA"
    gain.blend_type = "MULTIPLY"
    gi = {s.identifier: s for s in gain.inputs}
    gi["Factor_Float"].default_value = 1.0
    K.new(hs.outputs[0], gi["A_Color"])
    g_ = float(os.environ.get("BW_GAIN", "1.85"))
    tint = [float(v) for v in os.environ.get("BW_TINT", "0.78,0.93,1.30").split(",")]
    # weathered wood goes silver and a little cool; under the warm sun a cool gray reads as a mid gray, not brown
    gi["B_Color"].default_value = (g_ * tint[0], g_ * tint[1], g_ * tint[2], 1.0)
    aom = N.new("ShaderNodeMix")
    aom.data_type = "RGBA"
    aom.blend_type = "MULTIPLY"
    ai = {s.identifier: s for s in aom.inputs}
    ai["Factor_Float"].default_value = 0.6
    K.new(next(s for s in gain.outputs if s.enabled), ai["A_Color"])
    K.new(ao, ai["B_Color"])
    K.new(next(s for s in aom.outputs if s.enabled), bs.inputs["Base Color"])
    rr = N.new("ShaderNodeMapRange")
    K.new(rough, rr.inputs["Value"])
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = 0.62, 0.95
    K.new(rr.outputs["Result"], bs.inputs["Roughness"])
    nm = N.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.9
    K.new(nor, nm.inputs["Color"])
    K.new(nm.outputs[0], bs.inputs["Normal"])
    return m


# ---------------------------------------------------------------- world 5's floor, seen from world 1
def garden_slate_material(remap=None):
    """the garden's honed dark slate paving (world 5): slabs in a running bond (0.30 x 0.15 of its own units: 75 by 37
    cm at its scale), each a little its own tone, fine dark joints.  From the boardwalk it is the floor of the larger
    world above the walls (eight times larger) and the walls themselves, cut down from it."""
    name = "floor_garden_slate" + (("_wall" + remap) if remap else "")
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
    if remap:
        sep = N.new("ShaderNodeSeparateXYZ")
        K.new(src, sep.inputs[0])
        cb = N.new("ShaderNodeCombineXYZ")
        K.new(sep.outputs[0 if remap == "XZ" else 1], cb.inputs[0])
        K.new(sep.outputs[2], cb.inputs[1])
        src = cb.outputs[0]
    br = N.new("ShaderNodeTexBrick")
    K.new(src, br.inputs["Vector"])
    br.offset, br.offset_frequency = 0.5, 2
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = 0.30
    br.inputs["Row Height"].default_value = 0.15
    br.inputs["Mortar Size"].default_value = 0.0035
    br.inputs["Mortar Smooth"].default_value = 0.3
    br.inputs["Bias"].default_value = 0.0
    br.inputs["Color1"].default_value = srgb("#3E4448")
    br.inputs["Color2"].default_value = srgb("#4A5054")
    br.inputs["Mortar"].default_value = srgb("#25292B")
    nz = N.new("ShaderNodeTexNoise")
    K.new(src, nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 6.0
    nz.inputs["Detail"].default_value = 6.0
    mx = N.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mi = {s_.identifier: s_ for s_ in mx.inputs}
    mi["Factor_Float"].default_value = 0.25
    K.new(br.outputs["Color"], mi["A_Color"])
    K.new(nz.outputs["Color"], mi["B_Color"])
    K.new(next(s_ for s_ in mx.outputs if s_.enabled), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.62
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.35
    bp.inputs["Distance"].default_value = 0.002
    K.new(br.outputs["Fac"], bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    return m


# ---------------------------------------------------------------- simple materials
def flat_material(name, hexcol, rough=0.8, spec=0.3, grain=None):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = srgb(hexcol)
    bs.inputs["Roughness"].default_value = rough
    try:
        bs.inputs["Specular IOR Level"].default_value = spec
    except KeyError:
        pass
    if grain:
        _wood_grain(m, bs, hexcol, grain)
    return m


def _wood_grain(m, bs, hexcol, amount):
    """paint or wood weathered by the siding texture (Poly Haven weathered_plank_siding, CC0): its light and dark,
    desaturated, multiplied into the colour by `amount`; its normal map for the boards' relief"""
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    K.new(tc.outputs["Object"], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (1.6, 1.6, 1.6)
    t = N.new("ShaderNodeTexImage")
    t.image = _img(os.path.join(PH, "weathered_plank_siding", "weathered_plank_siding_diff_2k.jpg"))
    t.projection = "BOX"
    t.projection_blend = 0.3
    K.new(mp.outputs[0], t.inputs["Vector"])
    bw = N.new("ShaderNodeRGBToBW")
    K.new(t.outputs["Color"], bw.inputs[0])
    lv = N.new("ShaderNodeMapRange")
    K.new(bw.outputs[0], lv.inputs["Value"])
    lv.inputs["From Min"].default_value, lv.inputs["From Max"].default_value = 0.05, 0.45
    lv.inputs["To Min"].default_value, lv.inputs["To Max"].default_value = 1.0 - amount, 1.0
    mx = N.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mi = {s.identifier: s for s in mx.inputs}
    mi["Factor_Float"].default_value = 1.0
    src = bs.inputs["Base Color"].links[0].from_socket if bs.inputs["Base Color"].links else None
    if src is not None:
        K.new(src, mi["A_Color"])
    else:
        mi["A_Color"].default_value = srgb(hexcol)
    cb = N.new("ShaderNodeCombineColor")
    for i in range(3):
        K.new(lv.outputs["Result"], cb.inputs[i])
    K.new(cb.outputs[0], mi["B_Color"])
    K.new(next(s for s in mx.outputs if s.enabled), bs.inputs["Base Color"])
    tn = N.new("ShaderNodeTexImage")
    tn.image = _img(os.path.join(PH, "weathered_plank_siding", "weathered_plank_siding_nor_gl_2k.jpg"), False)
    tn.projection = "BOX"
    tn.projection_blend = 0.3
    K.new(mp.outputs[0], tn.inputs["Vector"])
    nm = N.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.6
    K.new(tn.outputs["Color"], nm.inputs["Color"])
    K.new(nm.outputs[0], bs.inputs["Normal"])


def stripe_material(name, axis="X", width=0.058, phase=0.0, grain=0.35, soft=0.06):
    """painted bands alternately faded brick red and cream, with SOFT edges (each change spread over 2 x soft of a
    band, about 4 px at film distance) so they never alias or shimmer under a moving lens (his note: the striped roof
    flickered: the bands were hard steps along X, and on the roof's side slopes they compressed to a few pixels).
    axis "X"/"Y"/"Z": object space; "U": the UV map's U in units (per-face bands, set by the geometry)"""
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Roughness"].default_value = 0.78
    if axis == "U":
        uv = N.new("ShaderNodeUVMap")
        sp = N.new("ShaderNodeSeparateXYZ")
        K.new(uv.outputs[0], sp.inputs[0])
        coord = sp.outputs[0]
    else:
        tc = N.new("ShaderNodeTexCoord")
        sp = N.new("ShaderNodeSeparateXYZ")
        K.new(tc.outputs["Object"], sp.inputs[0])
        coord = sp.outputs["XYZ".index(axis)]
    a = N.new("ShaderNodeMath")
    a.operation = "MULTIPLY_ADD"
    K.new(coord, a.inputs[0])
    a.inputs[1].default_value = 0.5 / width             # one period = two bands
    a.inputs[2].default_value = phase * 0.5
    fr = N.new("ShaderNodeMath")
    fr.operation = "FRACT"
    K.new(a.outputs[0], fr.inputs[0])
    # band = smoothstep(0.25-soft, 0.25+soft, f) - smoothstep(0.75-soft, 0.75+soft, f)
    def ss(lo, hi):
        mr = N.new("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        K.new(fr.outputs[0], mr.inputs["Value"])
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = lo, hi
        return mr.outputs["Result"]
    d = N.new("ShaderNodeMath")
    d.operation = "SUBTRACT"
    K.new(ss(0.25 - soft, 0.25 + soft), d.inputs[0])
    K.new(ss(0.75 - soft, 0.75 + soft), d.inputs[1])
    mx = N.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mi = {s_.identifier: s_ for s_ in mx.inputs}
    K.new(d.outputs[0], mi["Factor_Float"])
    mi["A_Color"].default_value = srgb(BRICK)
    mi["B_Color"].default_value = srgb(CREAM)
    K.new(next(s_ for s_ in mx.outputs if s_.enabled), bs.inputs["Base Color"])
    if grain:
        _wood_grain(m, bs, CREAM, grain)
    return m


# ---------------------------------------------------------------- geometry helpers
def _obj(name, bm, mats, parent):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for mt in mats:
        me.materials.append(mt)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    return ob


def _box(bm, x0, x1, y0, y1, z0, z1, mi=0):
    vs = [bm.verts.new(p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                    (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
    for q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        f = bm.faces.new([vs[i] for i in q])
        f.material_index = mi
    return vs


def _cyl(bm, x, y, z0, z1, r, seg=10, mi=0):
    ring0 = [bm.verts.new((x + r * math.cos(2 * math.pi * i / seg), y + r * math.sin(2 * math.pi * i / seg), z0))
             for i in range(seg)]
    ring1 = [bm.verts.new((v.co.x, v.co.y, z1)) for v in ring0]
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i])).material_index = mi
    bm.faces.new(list(reversed(ring0))).material_index = mi
    bm.faces.new(ring1).material_index = mi


# ---------------------------------------------------------------- the far wall: two wings of cabanas
CAB_W, CAB_D, CAB_GAP = 0.52, 0.46, 0.035
LANDING = 0.80                     # the open landing: |x| < LANDING
DECK_H = 0.065                     # the cabanas stand on stilts: their floor this far above the court's
WALL_HH = 0.43                     # wall height above their floor
ROOF_H = 0.235                     # eaves to peak  (top = Z + 0.065 + 0.43 + 0.235 = Z + 0.73, under the rim)
POOL_Y0 = 1.99                     # the pool: from the rail to the back wall, under the cabanas
CAB_Y0 = BACK - 0.02 - CAB_D       # the cabanas' fronts


def wing_xs(sign):
    xs = []
    x = LANDING
    for i in range(3):
        xs.append(sign * (x + CAB_W / 2))
        x += CAB_W + CAB_GAP
    return xs                      # inner to outer


def cabana(parent, cx, idx):
    """one cabana: weathered boards painted in vertical stripes, a hipped roof of striped canvas, a louvered double
    door in cream, a small porch over the water, six stilts standing in the pool"""
    x0, x1 = cx - CAB_W / 2, cx + CAB_W / 2
    y0, y1 = CAB_Y0, CAB_Y0 + CAB_D
    zf = Z + DECK_H
    ze = zf + WALL_HH
    m_str = stripe_material("BW_cabana_boards", "X", 0.0578, phase=0.5 if idx % 2 else 0.0)
    m_cream = flat_material("BW_cream_paint", CREAM, 0.7, grain=0.3)
    m_teak = flat_material("BW_teak", TEAK, 0.85, grain=0.5)
    m_roof = stripe_material("BW_roof_canvas", "U", 0.0578, grain=0.0)
    bm = bmesh.new()
    # body (boards painted in stripes): walls as a closed box, the front with board seams (thin grooves)
    _box(bm, x0, x1, y0, y1, zf, ze, 0)
    # (no seam lines between the boards: at film distance they were about 1 px and shimmered; the boards' relief is
    # in the siding texture's normal map, the bands are the boards)
    # louvered double door
    dw, dh = 0.25, 0.33
    dx0, dx1 = cx - dw / 2, cx + dw / 2
    _box(bm, dx0 - 0.012, dx1 + 0.012, y0 - 0.008, y0 + 0.002, zf, zf + dh + 0.012, 1)          # frame
    for leaf in (0, 1):
        lx0 = dx0 + leaf * dw / 2 + 0.004
        lx1 = lx0 + dw / 2 - 0.008
        _box(bm, lx0, lx1, y0 - 0.014, y0 - 0.008, zf + 0.006, zf + dh, 1)                      # leaf
        for s in range(13):
            zz = zf + 0.03 + s * 0.022
            v = _box(bm, lx0 + 0.01, lx1 - 0.01, y0 - 0.024, y0 - 0.016, zz, zz + 0.012, 1)        # slats
            for vv in v[4:]:
                vv.co.y += 0.006
    # eaves trim and corner posts in cream
    # (inset 0.005 behind the valance: at x0-0.03 / x1+0.03 / y0-0.03 its faces lay in the valance's own planes and
    # z-fought with its top band, jagged teeth that changed every frame: the roof's flicker in his note)
    _box(bm, x0 - 0.025, x1 + 0.025, y0 - 0.025, y1 + 0.01, ze, ze + 0.018, 1)
    for xx in (x0, x1):
        _box(bm, xx - 0.012, xx + 0.012, y0 - 0.012, y0 + 0.012, zf, ze, 1)
    # hipped roof of striped canvas
    ov = 0.03 + (0.002 if idx % 2 else -0.002)       # neighbours' overhangs alternate: equal, their front valances
    # and back slopes overlapped in one plane where they meet and z-fought (scratch/r12/zfight.py)
    rx0, rx1, ry0, ry1 = x0 - ov, x1 + ov, y0 - ov, y1 + 0.005
    zr = ze + 0.018
    pk = bm.verts.new((cx, (ry0 + ry1) / 2, zr + ROOF_H))
    c4 = [bm.verts.new(p) for p in ((rx0, ry0, zr), (rx1, ry0, zr), (rx1, ry1, zr), (rx0, ry1, zr))]
    uvl = bm.loops.layers.uv.verify()
    for i in range(4):
        f_ = bm.faces.new((c4[i], c4[(i + 1) % 4], pk))
        f_.material_index = 3
        # the canvas's bands run up each slope at one width: U = distance along this face's eave
        e0, e1 = c4[i].co, c4[(i + 1) % 4].co
        ev = (e1 - e0).normalized()
        for lp in f_.loops:
            lp[uvl].uv = ((lp.vert.co - e0).dot(ev), lp.vert.co.z)
    # finial
    _cyl(bm, cx, (ry0 + ry1) / 2, zr + ROOF_H - 0.01, zr + ROOF_H + 0.035, 0.008, 8, 1)
    # a scalloped valance of the roof's canvas round the front and the sides, just under the eaves (as approved)
    vh, sw = 0.042, 0.0578 / 2
    for (ax, ay), (bx, by) in (((rx0, ry0), (rx1, ry0)), ((rx0, ry1), (rx0, ry0)), ((rx1, ry0), (rx1, ry1))):
        L_ = math.hypot(bx - ax, by - ay)
        n_ = max(2, int(round(L_ / sw)))
        top, bot = [], []
        for i in range(n_ * 6 + 1):
            u = i / (n_ * 6)
            x_, y_ = ax + (bx - ax) * u, ay + (by - ay) * u
            ph = (u * n_) % 1.0
            dz = vh * (0.62 + 0.38 * math.sin(math.pi * ph))       # each scallop a half-round tongue
            top.append(bm.verts.new((x_, y_, zr + 0.002)))
            bot.append(bm.verts.new((x_, y_, zr + 0.002 - dz)))
        for i in range(len(top) - 1):
            f_ = bm.faces.new((bot[i], bot[i + 1], top[i + 1], top[i]))
            f_.material_index = 3
            for lp in f_.loops:
                lp[uvl].uv = (math.hypot(lp.vert.co.x - ax, lp.vert.co.y - ay), lp.vert.co.z)
    # the stilts, standing in the water (the band in front is open water, no porch over it)
    _box(bm, x0, x1, y0, y1, zf - 0.014, zf, 4)                                 # the cabana's own floor deck
    for xx in (x0 + 0.03, cx, x1 - 0.03):
        for yy in (y0 + 0.02, y1 - 0.03):
            _cyl(bm, xx, yy, Z + 0.004, zf - 0.014, 0.012, 8, 4)
    ob = _obj(f"BW_cabana_{idx}", bm, [m_str, m_cream, flat_material("BW_seam", "#3A3532", 0.9), m_roof, m_teak], parent)
    for p in ob.data.polygons:
        p.use_smooth = False
    return ob


# ---------------------------------------------------------------- the pool (the sea) and its ripples
def water_material():
    m = bpy.data.materials.get("BW_water")
    if m is not None:
        return m
    m = bpy.data.materials.new("BW_water")
    m.use_nodes = True
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = srgb(os.environ.get("BW_WATER", "#4C6574"))   # steel blue: shallow water over a painted bottom
    bs.inputs["Roughness"].default_value = float(os.environ.get("BW_WATER_R", "0.045"))
    bs.inputs["IOR"].default_value = 1.33
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.65
        bs.inputs["Coat Weight"].default_value = 0.4                   # the wet sheen that mirrors the stripes
        bs.inputs["Coat Roughness"].default_value = 0.02
    except KeyError:
        pass
    # SLOW, STEADY ripples (his note: "the water looks a bit unstable"): the 4D noise boiled, changing about 0.35 of
    # a noise cell every frame.  Now two long wave trains that only TRAVEL, each a whole number of wavelengths per
    # station (so frame 240 is frame 0 again), plus a faint still texture for irregularity.  Their phase is a driver
    # on the frame, so the motion is exactly uniform, sub-frames included.
    tc = N.new("ShaderNodeTexCoord")
    height = None
    for k_, (sc_, ang, cyc, amp) in enumerate(((float(os.environ.get("BW_WAVE_A", "3.4")), 0.30, 2, 0.70),
                                                (float(os.environ.get("BW_WAVE_B", "5.5")), 1.95, -3, 0.20))):
        mp = N.new("ShaderNodeMapping")
        K.new(tc.outputs["Object"], mp.inputs["Vector"])
        mp.inputs["Rotation"].default_value = (0.0, 0.0, ang)
        wv = N.new("ShaderNodeTexWave")
        wv.name = f"ripple_wave_{k_}"
        wv.wave_type, wv.bands_direction, wv.wave_profile = "BANDS", "X", "SIN"
        K.new(mp.outputs[0], wv.inputs["Vector"])
        wv.inputs["Scale"].default_value = sc_
        wv.inputs["Distortion"].default_value = 3.0       # long, wandering crests, not a woven grid
        wv.inputs["Detail"].default_value = 2.0
        wv.inputs["Detail Scale"].default_value = 1.0
        fc = wv.inputs["Phase Offset"].driver_add("default_value")
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = f"frame * {2.0 * math.pi * cyc / C.SEG_FRAMES:.9f}"
        ml = N.new("ShaderNodeMath")
        ml.operation = "MULTIPLY"
        K.new(wv.outputs["Fac"], ml.inputs[0])
        ml.inputs[1].default_value = amp
        if height is None:
            height = ml.outputs[0]
        else:
            ad = N.new("ShaderNodeMath")
            ad.operation = "ADD"
            K.new(height, ad.inputs[0])
            K.new(ml.outputs[0], ad.inputs[1])
            height = ad.outputs[0]
    nz = N.new("ShaderNodeTexNoise")                    # still: gives the trains an irregular face, never moves
    K.new(tc.outputs["Object"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 9.0
    ad = N.new("ShaderNodeMath")
    ad.operation = "MULTIPLY_ADD"
    K.new(nz.outputs["Fac"], ad.inputs[0])
    ad.inputs[1].default_value = 0.32
    K.new(height, ad.inputs[2])
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = float(os.environ.get("BW_WAVE_STR", "0.55"))
    bp.inputs["Distance"].default_value = 0.01
    K.new(ad.outputs[0], bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    return m


def pool(parent, sign):
    """the sea: a long shallow band of water at the deck's edge, open in front of the cabanas and running on under
    them to the back wall: a low teak kerb, a steel-blue painted bottom, a glossy surface with slow ripples that
    mirrors the stripes.  sign -1 / +1: one wing's half (the 16:9 set keeps its landing dry); 0: the whole length
    (the 9:16's side set, whose back wall needs no landing)"""
    if sign == 0:
        xa, xb = -(LANDING + 3 * CAB_W + 2 * CAB_GAP) - 0.01, LANDING + 3 * CAB_W + 2 * CAB_GAP + 0.01
    else:
        xs = wing_xs(sign)
        xa, xb = sorted((xs[0] - sign * (CAB_W / 2 + 0.01), xs[-1] + sign * (CAB_W / 2 + 0.01)))
    y0, y1 = POOL_Y0, BACK - 0.003
    kh, kw = 0.022, 0.028
    bm = bmesh.new()
    _box(bm, xa, xb, y0, y1, Z + 0.001, Z + 0.006, 0)                                     # painted bottom
    _box(bm, xa - kw, xb + kw, y0 - kw, y0, Z, Z + kh, 1)                                 # front kerb
    for xx in (xa - kw, xb):
        _box(bm, xx, xx + kw, y0, y1, Z, Z + kh, 1)          # side kerbs (from the front kerb's back: they shared its corners)
    tag_ = "L" if sign < 0 else ("R" if sign > 0 else "all")
    ob = _obj(f"BW_pool_{tag_}", bm,
              [flat_material("BW_pool_bottom", STEEL, 0.6), flat_material("BW_teak", TEAK, 0.85, grain=0.5)], parent)
    bm = bmesh.new()
    _box(bm, xa, xb, y0, y1, Z + 0.006, Z + 0.018, 0)
    w = _obj(f"BW_water_{tag_}", bm, [water_material()], parent)
    return ob, w


# ---------------------------------------------------------------- where Neon's groups stand (court frame)
# x, y of the group's origin, its turn about Z (degrees; 0 = facing -Y, the lenses), and why there
# the 16:9 (present layout) sees the back from x -2.7 to about 0.9 and, in the sun, the left wing's front from x
# -2.25 (above 0.35; -1.8 at the floor) to the castle's clear ring; the 9:16 (side set) sees the back only where the
# castle does not stand in front of it: x -0.3 to 0.6.  So each set shows the groups it can light and see, each one a
# clean run; the rest stand in the same world out of that lens's view
PLACES_16 = {
    "surfboards":     (-1.95, 2.34, 0.0),    # standing in the shallow water against the first two cabanas, in the sun,
                                             # a colour run with the open band of water in front of them
    "towels":         (-1.04, 1.93, 0.0),    # the warm-to-cool towel run at the rail, toward the castle
    "parasol":        (1.40, 1.86, 0.0),     # the rest along the right wing, past x 1.1 (out of the 16:9's view)
    "buckets_spades": (1.95, 1.87, 0.0),
    "life_ring":      (2.42, 1.955, 0.0),
    "shell_tray":     (2.40, 1.70, 0.0),
    "deck_chairs":    (2.60, 1.20, 90.0),    # leaning on the right wall
}
PLACES_SIDE = {
    "buckets_spades": (0.15, 1.86, 0.0),     # in the 9:16, in front of the water, pails stepping up
    "life_ring":      (0.00, 1.955, 0.0),    # on the rail post behind them
    "deck_chairs":    (2.62, 2.30, 90.0),    # leaning on the right wall beyond the pour edge (out of the 9:16)
    "surfboards":     (-1.95, 2.34, 0.0),    # the left wing, as in the 16:9 set
    "towels":         (-1.04, 1.93, 0.0),
    "parasol":        (-0.62, 1.86, 0.0),
    "shell_tray":     (2.45, 1.84, 0.0),
}
PLACES = PLACES_SIDE if SIDE else PLACES_16
RAIL_Y = 1.955                               # the rope rail along the water's front edge


def keep_outs():
    """(name, test(x, y) -> True if forbidden) for this set's layout"""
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


def windbreak(parent):
    """the landing: a striped canvas windbreak hung flat on the back wall between two poles at its ends (nothing stands
    out from the wall where the next mold waits; the sand from the world before comes down in front of it)"""
    x0, x1 = -LANDING + 0.03, LANDING - 0.03
    h = 0.50
    bm = bmesh.new()
    nseg = 112

    def cy(x, z):                                           # slack between the poles and one soft pleat a stripe pair
        u = (x - x0) / (x1 - x0)
        sl = 0.004 * math.sin(math.pi * u)
        pl = 0.0028 * (0.5 + 0.5 * math.cos(2.0 * math.pi * (x - x0) / 0.1156)) * (0.35 + 0.65 * (z - Z) / h)
        return BACK - 0.006 - sl - pl
    zs = [Z + 0.035 + (h - 0.035) * j / 6 for j in range(7)]
    grid = [[bm.verts.new((x0 + (x1 - x0) * i / nseg, cy(x0 + (x1 - x0) * i / nseg, z), z)) for z in zs]
            for i in range(nseg + 1)]
    for i in range(nseg):
        for j in range(len(zs) - 1):
            bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1])).material_index = 0
    for xx in (x0 - 0.012, x1 + 0.012):
        _cyl(bm, xx, BACK - 0.014, Z, Z + h + 0.05, 0.012, 10, 1)
    _box(bm, x0, x1, BACK - 0.012, BACK - 0.004, Z + h - 0.008, Z + h + 0.004, 1)   # the top batten
    for xx in (x0 - 0.012, x1 + 0.012):                     # rope lashings: three turns at the top and the bottom
        for zc in (Z + h - 0.02, Z + 0.06):
            for t in range(3):
                zz = zc + (t - 1) * 0.006
                ring = [bm.verts.new((xx + 0.0155 * math.cos(2 * math.pi * i / 12),
                                      BACK - 0.014 + 0.0155 * math.sin(2 * math.pi * i / 12), zz - 0.0022))
                        for i in range(12)]
                ring2 = [bm.verts.new((v.co.x, v.co.y, zz + 0.0022)) for v in ring]
                for i in range(12):
                    j = (i + 1) % 12
                    bm.faces.new((ring[i], ring[j], ring2[j], ring2[i])).material_index = 2
    ob = _obj("BW_windbreak", bm, [stripe_material("BW_windbreak_canvas", "X", 0.0578, grain=0.0),
                                   flat_material("BW_teak", TEAK, 0.85, grain=0.5),
                                   flat_material("BW_lashing", "#6E6A62", 0.9)], parent)
    for p in ob.data.polygons:
        p.use_smooth = p.material_index == 0
    return ob


FLOOR_KEY = "boardwalk"


def floor_material(remap=None):
    return boardwalk_material(remap)


def make(level):
    return make_boardwalk(level)


def make_boardwalk(parent):
    """world 1 in the castle's court (parent = the court's own frame, floor at Z_FLOOR)"""
    root = bpy.data.objects.new("dressing_boardwalk", None)
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent
    made = []
    for sign in (-1, 1):
        for i, cx in enumerate(wing_xs(sign)):
            made.append(cabana(root, cx, i + (0 if sign < 0 else 3)))
        if not SIDE:
            made.extend(pool(root, sign))
    if SIDE:
        made.extend(pool(root, 0))
    made.append(windbreak(root))
    groups = {}
    try:
        import importlib, props_boardwalk as pb
        importlib.reload(pb)
        groups = pb.make_boardwalk_objects(seed=0)
        if SIDE:                                   # one rail the whole length, a post at x = 0 for the ring
            half = LANDING + 3 * CAB_W + 2 * CAB_GAP - 0.02
            r = pb.make_rope_rail(-half, half, RAIL_Y, 13)
            r.parent = root
        else:
            for sign in (-1, 1):
                xs = wing_xs(sign)
                xa, xb = sorted((xs[0] - sign * CAB_W / 2, xs[-1] + sign * CAB_W / 2))
                r = pb.make_rope_rail(xa + 0.02, xb - 0.02, RAIL_Y, 5)
                r.parent = root
        print("[worlds] boardwalk: Neon's groups", sorted(groups))
    except Exception as e:
        print(f"[worlds] boardwalk: no props_boardwalk yet ({e!r}); STAND-IN boxes for the groups")
        groups = {k: _standin(k) for k in PLACES}
    for k, (x, y, rot) in PLACES.items():
        g = groups.get(k)
        if g is None:
            continue
        g.parent = root
        g.location = (x, y, Z)
        g.rotation_euler = (0.0, 0.0, math.radians(rot))
    bad = []
    for k, (x, y, rot) in PLACES.items():
        for nm, test in keep_outs():
            if test(x, y):
                bad.append((k, nm))
    print(f"[worlds] boardwalk built: {len(made)} pieces of architecture; keep-out clashes: {bad or 'none'}")
    return root


SIZES = {"parasol": (0.12, 0.12, 0.78), "surfboards": (0.95, 0.20, 0.72), "towels": (0.50, 0.14, 0.30),
         "deck_chairs": (1.23, 0.12, 0.44), "buckets_spades": (0.65, 0.12, 0.22), "shell_tray": (0.36, 0.22, 0.03),
         "life_ring": (0.30, 0.04, 0.30)}


def _standin(k):
    sx, sy, sz = SIZES[k]
    bm = bmesh.new()
    _box(bm, -sx / 2, sx / 2, -sy / 2, sy / 2, 0.0, sz, 0)
    return _obj(f"STANDIN_{k}", bm, [flat_material("BW_standin", "#8A8A8A", 0.9)], None)
