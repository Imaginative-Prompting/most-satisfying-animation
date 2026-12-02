"""World 2, THE RIAD (the starfish's court; WORLDS.md).  OWNER: loop5-fable.  Behind LOOP_WORLDS (worlds.py's registry).

A Moroccan courtyard: a deep cobalt glazed-tile field with a border of eight-point stars; a far wall of horseshoe
arches over a tile dado in two wings (the 16:9 set keeps the landing open for the waiting mold; the 9:16 side set
runs the arcade across); cobalt and emerald as its own colours; an eight-point-star fountain whose thin thread of
water is the one slow living detail.  The objects are Neon's (props_riad.py).  Same scale, caps and flicker rule as
the Boardwalk: every pattern has soft edges and nothing finer than about 3 px at film distance.
"""
import math, os
import bpy, bmesh
from mathutils import Vector
import common as C
import worlds as W
from worlds import srgb, flat_material, _box, _cyl, _obj

Z = C.Z_FLOOR
SIDE = W.SIDE
BACK, HW, FRONT = C.WALL_BACK, C.COURT_HALF_W, C.COURT_FRONT

COBALT = "#33416A"          # the field's glaze (albedo L* about 28, C* about 28)
COBALT_D = "#2B3758"
EMERALD = "#435C50"         # Lab hue about 160, C* 12.8: never turquoise (#3D6250, C* 18.7, rendered C* 38 in the sun: over the cap)
CREAM = "#B3A995"
PLASTER = "#A99F92"         # cool lime plaster (L* about 66: under the lit sand)
CEDAR = "#6E5547"
GROUT = "#2A2F3D"

FLOOR_KEY = "riad_tile"


# ---------------------------------------------------------------- the floor: cobalt field, star border
def _soft(N, K, val, lo, hi):
    mr = N.new("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    K.new(val, mr.inputs["Value"])
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = lo, hi
    return mr.outputs["Result"]


def _math(N, K, op, a, b=None, c=None):
    n = N.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            K.new(v, n.inputs[i])
    return n.outputs[0]


def _mixc(N, K, fac, a, b):
    mx = N.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mi = {s.identifier: s for s in mx.inputs}
    if isinstance(fac, float):
        mi["Factor_Float"].default_value = fac
    else:
        K.new(fac, mi["Factor_Float"])
    for key, v in (("A_Color", a), ("B_Color", b)):
        if isinstance(v, str):
            mi[key].default_value = srgb(v)
        else:
            K.new(v, mi[key])
    return next(s for s in mx.outputs if s.enabled)


def star_tiles(N, K, xs, ys, cell):
    """the classic star-and-cross: an eight-point star in every cell (two squares, one turned 45 deg), soft-edged;
    returns (star 0..1, cell index noise source)"""
    u = _math(N, K, "SUBTRACT", _math(N, K, "FRACT", _math(N, K, "DIVIDE", xs, cell)), 0.5)
    v = _math(N, K, "SUBTRACT", _math(N, K, "FRACT", _math(N, K, "DIVIDE", ys, cell)), 0.5)
    au, av = _math(N, K, "ABSOLUTE", u), _math(N, K, "ABSOLUTE", v)
    sq = _math(N, K, "MAXIMUM", au, av)
    dia = _math(N, K, "MULTIPLY", _math(N, K, "ADD", au, av), 0.7071)
    star = _math(N, K, "MINIMUM", sq, dia)                      # < r inside the star
    return _soft(N, K, star, 0.335, 0.305)                      # 1 inside (soft edge over about 3 % of a cell)


def floor_material(remap=None):
    """the cobalt glazed field: square tiles 0.075 (19 cm at the world's scale) with soft, wide grout, each tile a
    little its own depth of glaze; a border 0.22 wide along the walls of eight-point stars (cream) on emerald, cells
    0.11.  Satin glaze (roughness 0.32) so the low sun does not glare.  remap: the same tiles on a cut wall."""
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
    sp = N.new("ShaderNodeSeparateXYZ")
    K.new(tc.outputs["Object"], sp.inputs[0])
    if remap:
        xs, ys = sp.outputs[0 if remap == "XZ" else 1], sp.outputs[2]
    else:
        xs, ys = sp.outputs[0], sp.outputs[1]
    t = 0.075
    # field: per-tile tone from a white noise on the tile index, soft grout lines 0.006 wide
    fx = _math(N, K, "FLOOR", _math(N, K, "DIVIDE", xs, t))
    fy = _math(N, K, "FLOOR", _math(N, K, "DIVIDE", ys, t))
    cb = N.new("ShaderNodeCombineXYZ")
    K.new(fx, cb.inputs[0])
    K.new(fy, cb.inputs[1])
    wn = N.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    K.new(cb.outputs[0], wn.inputs["Vector"])
    tone = _mixc(N, K, wn.outputs["Value"], COBALT_D, COBALT)
    gx = _math(N, K, "ABSOLUTE", _math(N, K, "SUBTRACT", _math(N, K, "FRACT", _math(N, K, "DIVIDE", xs, t)), 0.5))
    gy = _math(N, K, "ABSOLUTE", _math(N, K, "SUBTRACT", _math(N, K, "FRACT", _math(N, K, "DIVIDE", ys, t)), 0.5))
    g = _math(N, K, "MAXIMUM", gx, gy)
    grout = _soft(N, K, g, 0.43, 0.49)                          # 1 on the grout
    field = _mixc(N, K, grout, tone, GROUT)
    if remap:
        col = field
        border = None
    else:
        # border: within 0.22 of any wall (the court's own bounds)
        dx = _math(N, K, "MINIMUM", _math(N, K, "ADD", xs, HW), _math(N, K, "SUBTRACT", HW, xs))
        dy = _math(N, K, "MINIMUM", _math(N, K, "ADD", ys, FRONT), _math(N, K, "SUBTRACT", BACK, ys))
        dw = _math(N, K, "MINIMUM", dx, dy)
        border = _soft(N, K, dw, 0.235, 0.215)                  # 1 in the border band
        star = star_tiles(N, K, xs, ys, 0.11)
        bcol = _mixc(N, K, star, EMERALD, CREAM)
        edge = _soft(N, K, _math(N, K, "ABSOLUTE", _math(N, K, "SUBTRACT", dw, 0.225)), 0.012, 0.004)
        bcol = _mixc(N, K, edge, bcol, CREAM)                   # a cream fillet where the border meets the field
        col = _mixc(N, K, border, field, bcol)
    K.new(col, bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.32
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.35
    except KeyError:
        pass
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.25
    bp.inputs["Distance"].default_value = 0.002
    K.new(_math(N, K, "SUBTRACT", 1.0, grout), bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    return m


# ---------------------------------------------------------------- the far wall: a horseshoe-arch arcade
ARCH_W, ARCH_GAP = 0.52, 0.035
LANDING = W.LANDING
DEPTH = 0.16                 # the arcade's depth from the back wall
PIER = 0.07                  # pier width
SPRING = 0.28                # arches spring at Z + SPRING (the top under the frieze)
TOP = 0.74                   # the frieze's top above the floor (under the rim)


def zellij_material(name="RD_zellij"):
    """the dado's tiles: a small star-and-cross in cobalt, emerald and cream, soft-edged (cells 0.06, about 27 px)"""
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tc = N.new("ShaderNodeTexCoord")
    sp = N.new("ShaderNodeSeparateXYZ")
    K.new(tc.outputs["Object"], sp.inputs[0])
    xs, ys = sp.outputs[0], sp.outputs[2]
    star = star_tiles(N, K, xs, ys, 0.06)
    alt = _soft(N, K, _math(N, K, "FRACT", _math(N, K, "DIVIDE", xs, 0.12)), 0.45, 0.55)
    starcol = _mixc(N, K, alt, CREAM, "#9C927F")
    col = _mixc(N, K, star, _mixc(N, K, alt, COBALT, EMERALD), starcol)
    K.new(col, bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.3
    return m


def plaster_material():
    m = flat_material("RD_plaster", PLASTER, 0.85)
    if m.get("carved"):
        return m
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 40.0
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.08
    K.new(nz.outputs["Fac"], bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    m["carved"] = 1
    return m


def arch_bay(bm, cx, w, y0, y1):
    """one bay: a plaster spandrel panel with a horseshoe opening (to the dado and the wall behind), an emerald tile band
    round the arch; built as a front face only (the arcade is shallow), plus the reveal"""
    x0, x1 = cx - w / 2, cx + w / 2
    zs = Z + SPRING
    r = (w / 2 - PIER / 2) * 1.08
    zc = zs + 0.08
    # intrados: from the left springing up over the top to the right springing (closing in below the centre)
    th = math.asin(min(0.99, (zc - zs) / r))       # the feet sit below the circle's centre: the horseshoe
    a_lo, a_hi = math.pi - th, 2.0 * math.pi + th  # z = zc - r sin(a): left foot, over the top (3pi/2), right foot
    n = 26
    arc = []
    for i in range(n + 1):
        a = a_lo + (a_hi - a_lo) * i / n
        arc.append((cx + r * math.cos(a), zc - r * math.sin(a)))
    # spandrel: a fan between the arc and the bay's rectangle top, front face at y0
    ztop = Z + TOP - 0.10
    corners = [(x0, ztop), (x1, ztop)]
    top_pts = [(x0 + (x1 - x0) * i / n, ztop) for i in range(n + 1)]
    for i in range(n):
        a1, a2 = arc[i], arc[i + 1]
        t1, t2 = top_pts[i], top_pts[i + 1]
        v = [bm.verts.new((a1[0], y0, a1[1])), bm.verts.new((a2[0], y0, a2[1])),
             bm.verts.new((t2[0], y0, t2[1])), bm.verts.new((t1[0], y0, t1[1]))]
        bm.faces.new(v).material_index = 0
    # the piers below the springing, left and right (front faces and sides)
    for px0, px1 in ((x0, arc[0][0]), (arc[-1][0], x1)):
        _box(bm, px0, px1, y0, y1, Z, zs + 0.002, 0)
    # the reveal of the opening (the arch's soffit), a strip from y0 to y0 + 0.04
    for i in range(n):
        a1, a2 = arc[i], arc[i + 1]
        v = [bm.verts.new((a1[0], y0, a1[1])), bm.verts.new((a2[0], y0, a2[1])),
             bm.verts.new((a2[0], y0 + 0.05, a2[1])), bm.verts.new((a1[0], y0 + 0.05, a1[1]))]
        bm.faces.new(v).material_index = 2
    # the emerald tile band round the arch (0.022 wide), just proud of the spandrel
    for i in range(n):
        a1, a2 = arc[i], arc[i + 1]
        o1 = ((a1[0] - cx), (a1[1] - zc))
        o2 = ((a2[0] - cx), (a2[1] - zc))
        l1, l2 = math.hypot(*o1), math.hypot(*o2)
        b1 = (cx + o1[0] * (1 + 0.022 / l1), zc + o1[1] * (1 + 0.022 / l1))
        b2 = (cx + o2[0] * (1 + 0.022 / l2), zc + o2[1] * (1 + 0.022 / l2))
        v = [bm.verts.new((a1[0], y0 - 0.004, a1[1])), bm.verts.new((a2[0], y0 - 0.004, a2[1])),
             bm.verts.new((b2[0], y0 - 0.004, b2[1])), bm.verts.new((b1[0], y0 - 0.004, b1[1]))]
        bm.faces.new(v).material_index = 2
    return arc


def arcade(parent, xs, name):
    """the bays at the given centres, the dado behind them, a carved frieze and a cedar eave above"""
    y0 = BACK - DEPTH
    bm = bmesh.new()
    for cx in xs:
        arch_bay(bm, cx, ARCH_W + ARCH_GAP, y0, BACK - 0.005)
    xa, xb = min(xs) - (ARCH_W + ARCH_GAP) / 2, max(xs) + (ARCH_W + ARCH_GAP) / 2
    # frieze band over the bays (carved plaster: a running row of small soft lozenges in relief)
    zf0, zf1 = Z + TOP - 0.10, Z + TOP - 0.03
    _box(bm, xa, xb, y0 - 0.006, BACK - 0.005, zf0, zf1, 0)
    nlz = int((xb - xa) / 0.055)
    for i in range(nlz):
        lx = xa + (i + 0.5) * (xb - xa) / nlz
        lz = (zf0 + zf1) / 2
        v = [bm.verts.new((lx - 0.02, y0 - 0.006, lz)), bm.verts.new((lx, y0 - 0.006, lz - 0.022)),
             bm.verts.new((lx + 0.02, y0 - 0.006, lz)), bm.verts.new((lx, y0 - 0.006, lz + 0.022))]
        c = bm.verts.new((lx, y0 - 0.016, lz))
        for k in range(4):
            bm.faces.new((v[k], v[(k + 1) % 4], c)).material_index = 0
    # cedar eave with a soft row of brackets
    _box(bm, xa - 0.02, xb + 0.02, y0 - 0.05, BACK - 0.005, Z + TOP - 0.03, Z + TOP, 3)
    for i in range(int((xb - xa) / 0.09) + 1):
        bx = xa + i * 0.09
        _box(bm, bx - 0.008, bx + 0.008, y0 - 0.045, y0, Z + TOP - 0.06, Z + TOP - 0.03, 3)
    ob = _obj(name, bm, [plaster_material(), flat_material("RD_shade", "#4A4741", 0.9),
                         flat_material("RD_emerald_tile", EMERALD, 0.3), flat_material("RD_cedar", CEDAR, 0.8, grain=0.4)],
              parent)
    # the dado and the wall behind the arches: zellij to 0.16, plaster above
    bm = bmesh.new()
    # (0.002 inside the arcade's ends: flush, their end faces z-fought where a wing ends at the open landing)
    _box(bm, xa + 0.002, xb - 0.002, BACK - 0.012, BACK - 0.004, Z, Z + 0.16, 0)
    _box(bm, xa + 0.002, xb - 0.002, BACK - 0.010, BACK - 0.003, Z + 0.16, Z + TOP - 0.10, 1)
    _obj(name + "_dado", bm, [zellij_material(), plaster_material()], parent)
    return ob


def landing_panel(parent):
    """the 16:9 set's landing: a flat star-tile panel on the back wall (nothing stands out where the mold waits)"""
    x0, x1 = -LANDING + 0.03, LANDING - 0.03
    bm = bmesh.new()
    _box(bm, x0, x1, BACK - 0.008, BACK - 0.003, Z + 0.02, Z + 0.50, 0)
    _box(bm, x0 - 0.012, x1 + 0.012, BACK - 0.010, BACK - 0.003, Z + 0.50, Z + 0.53, 1)
    mats = [zellij_material(), flat_material("RD_emerald_tile", EMERALD, 0.3)]
    import floors as _fl
    if _fl.WALL_POLISH > 0 and float(os.environ.get("LOOP_LANDING_POLISH", "0")) > 0:
        # revision 4 option: the landing panel (behind the waiting mold, right under the pour edge in the 16:9)
        # glazed, so the sand curtain, the brush and the heap mirror in it
        mats = [_fl.polished(m) for m in mats]
    return _obj("RD_landing_panel", bm, mats, parent)


# ---------------------------------------------------------------- the fountain: an eight-point star, a thread of water
def fountain(parent, cx, cy, size=0.42):
    """an eight-point-star basin (two squares, one turned 45 deg, as one outline), tile-clad rim, still water inside,
    a slim spout in the middle and a thin thread of water from it, flowing at a steady rate (its texture travels a
    whole number of times per station, so frame 240 is frame 0)"""
    r_out, r_in = size / 2, size / 2 - 0.03
    h = 0.075

    def star_pts(r, n=16):
        pts = []
        for i in range(n):
            a = 2 * math.pi * i / n
            rr = r if i % 2 == 0 else r * math.cos(math.pi / 8) / math.cos(0) * 0.82
            pts.append((cx + rr * math.cos(a + math.pi / 16), cy + rr * math.sin(a + math.pi / 16)))
        return pts
    po, pi_ = star_pts(r_out), star_pts(r_in)
    bm = bmesh.new()
    vo0 = [bm.verts.new((x, y, Z)) for x, y in po]
    vo1 = [bm.verts.new((x, y, Z + h)) for x, y in po]
    vi1 = [bm.verts.new((x, y, Z + h)) for x, y in pi_]
    vi0 = [bm.verts.new((x, y, Z + 0.02)) for x, y in pi_]
    n = len(po)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vo0[i], vo0[j], vo1[j], vo1[i])).material_index = 0      # outer wall (zellij)
        bm.faces.new((vo1[i], vo1[j], vi1[j], vi1[i])).material_index = 1      # rim (cream stone)
        bm.faces.new((vi1[i], vi1[j], vi0[j], vi0[i])).material_index = 0      # inner wall
    bm.faces.new(list(reversed(vi0))).material_index = 2                       # basin floor (cobalt)
    _cyl(bm, cx, cy, Z + 0.02, Z + 0.10, 0.016, 12, 1)                          # the spout's column
    _cyl(bm, cx, cy, Z + 0.10, Z + 0.112, 0.028, 16, 1)                         # its little bowl
    basin = _obj("RD_fountain", bm, [zellij_material(), flat_material("RD_stone", "#9E968A", 0.6),
                                     flat_material("RD_cobalt_glaze", COBALT, 0.3)], parent)
    # still water in the basin
    bm = bmesh.new()
    vw = [bm.verts.new((x, y, Z + h - 0.018)) for x, y in pi_]
    bm.faces.new(vw)
    water = _obj("RD_fountain_water", bm, [W.water_material()], parent)
    # the thread: a slim tube from the bowl's lip down into the basin, on one side
    bm = bmesh.new()
    seg = 10
    z_top, z_bot = Z + 0.108, Z + h - 0.018
    for k in range(4):
        ang = k * math.pi / 2
        rings = []
        for s_ in range(seg + 1):
            t = s_ / seg
            rr = 0.028 + 0.035 * t                     # it arcs outward as it falls
            zz = z_top + (z_bot - z_top) * t ** 1.6
            ring = []
            for q in range(6):
                aq = 2 * math.pi * q / 6
                ring.append(bm.verts.new((cx + rr * math.cos(ang) + 0.0028 * math.cos(aq) * -math.sin(ang),
                                          cy + rr * math.sin(ang) + 0.0028 * math.cos(aq) * math.cos(ang),
                                          zz + 0.0028 * math.sin(aq))))
            rings.append(ring)
        for s_ in range(seg):
            for q in range(6):
                bm.faces.new((rings[s_][q], rings[s_][(q + 1) % 6], rings[s_ + 1][(q + 1) % 6], rings[s_ + 1][q]))
    thread = _obj("RD_fountain_thread", bm, [_thread_material()], parent)
    for p in thread.data.polygons:
        p.use_smooth = True
    return basin, water, thread


def _thread_material():
    m = bpy.data.materials.get("RD_thread")
    if m is not None:
        return m
    m = bpy.data.materials.new("RD_thread")
    m.use_nodes = True
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = srgb("#8E9AA0")
    bs.inputs["Roughness"].default_value = 0.08
    # a band texture flowing down the thread: travels 6 times per station, a driver on the frame (steady, looping)
    tc = N.new("ShaderNodeTexCoord")
    wv = N.new("ShaderNodeTexWave")
    wv.bands_direction = "Z"
    K.new(tc.outputs["Object"], wv.inputs["Vector"])
    wv.inputs["Scale"].default_value = 30.0
    wv.inputs["Distortion"].default_value = 2.0
    fc = wv.inputs["Phase Offset"].driver_add("default_value")
    fc.driver.type = "SCRIPTED"
    fc.driver.expression = f"frame * {2.0 * math.pi * 6 / C.SEG_FRAMES:.9f}"
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.4
    K.new(wv.outputs["Fac"], bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    return m


# ---------------------------------------------------------------- where things stand
def arcade_xs():
    """the bay centres: two wings of three (16:9 set) or one run of seven across (9:16 side set)"""
    step = ARCH_W + ARCH_GAP
    if SIDE:
        return [i * step for i in range(-3, 4)]
    left = [-(LANDING + step / 2 + i * step) for i in range(3)]
    return sorted(left) + [LANDING + step / 2 + i * step for i in range(3)]


PLACES_16 = {
    "orange_trees": (-2.05, 1.88, 0.0),     # in size order before the left wing (their crowns in the sun)
    "tea_tray":     (-0.95, 1.80, 0.0),     # toward the castle, beyond the fountain
    "lanterns":     (-1.6325, BACK - DEPTH - 0.02, 0.0), # hung in the left wing's middle arch
    "poufs":        (0.78, 2.52, 0.0),      # against the back wall at the right wing's inner end, beside the landing
    # (director 00:0x 30 Nov: at (1.40, 1.86) they stood in the court's front right at f0-35, against the
    # empty-foreground rule; here they are in view f0-90 along the wall, leave through the lens move)
    "rug_standing": (2.55, 2.55, 0.0),
    "door":         (2.70, 2.30, -90.0),    # set into the right wall
}
FOUNTAIN_16 = (-1.42, 1.60)                 # on the lit stretch of the left wing's front
PLACES_SIDE = {
    "lanterns":     (0.0, BACK - DEPTH - 0.02, 0.0),     # in the middle arch, the 9:16 sees it left of the castle
    "tea_tray":     (-0.05, 1.86, 0.0),
    "orange_trees": (-1.62, 1.86, 0.0),
    "poufs":        (-0.62, 1.88, 0.0),
    "rug_standing": (-2.55, 2.55, 0.0),
    "door":         (-2.70, 1.40, 90.0),
}
FOUNTAIN_SIDE = (0.32, 2.28)


def p_rocks_ok(gobj):
    return gobj.parent is not None


def make(level):
    root = bpy.data.objects.new("dressing_riad", None)
    bpy.context.scene.collection.objects.link(root)
    root.parent = level
    xs = arcade_xs()
    if SIDE:
        arcade(root, xs, "RD_arcade")
    else:
        arcade(root, [x for x in xs if x < 0], "RD_arcade_L")
        arcade(root, [x for x in xs if x > 0], "RD_arcade_R")
        landing_panel(root)
    fx, fy = FOUNTAIN_SIDE if SIDE else FOUNTAIN_16
    fountain(root, fx, fy)
    places = PLACES_SIDE if SIDE else PLACES_16
    groups = {}
    try:
        import importlib, props_riad as pr
        importlib.reload(pr)
        groups = pr.make_riad_objects(seed=0)
        print("[worlds] riad: Neon's groups", sorted(groups))
    except Exception as e:
        print(f"[worlds] riad: no props_riad yet ({e!r}); the objects are left out")
    for k_, (x, y, rot) in places.items():
        g = groups.get(k_)
        if g is None:
            continue
        g.parent = root
        z = Z
        if k_ == "lanterns":
            z = Z + SPRING + 0.18          # the beam hangs in the arch, the lanterns below it
        g.location = (x, y, z)
        g.rotation_euler = (0.0, 0.0, math.radians(rot))
    for k_, gobj in groups.items():               # a group this set does not place must not stand at the root
        if k_ not in places and not (k_ == "rocks" and p_rocks_ok(gobj)):
            for o_ in [gobj] + list(gobj.children_recursive):
                bpy.data.objects.remove(o_, do_unlink=True)
    bad = []
    for k_, (x, y, rot) in list(places.items()) + [("fountain", (fx, fy, 0.0))]:
        for nm, test in W.keep_outs():
            if k_ != "lanterns" and test(x, y):
                bad.append((k_, nm))
    print(f"[worlds] riad built: {len(xs)} arches; keep-out clashes: {bad or 'none'}")
    return root
