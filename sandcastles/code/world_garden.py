"""World 5, THE GARDEN (the turtle's court; WORLDS.md).  OWNER: loop5-worlds-b since 29 Nov 21:20 (built by loop5-fable;
its version then: scratch/worlds-b/before/world_garden_lead_2120.py).  Behind LOOP_WORLDS (worlds.py's registry).

The director's three notes (21:20), and what answers them here:
  1. "the slate reads as warm brown tile in the sun": garden_slate_material() is now this file's own: a dark blue-gray
     slate, matte, pre-cooled against the warm sun so it reads gray in it and blue-gray in shade; the material keeps
     its name "floor_garden_slate" (floors.py hooks it by key; the Boardwalk's walls are cut from it).
  2. "the 9:16 has none of the garden's own colour": moss along the gravel bed's stone edge in both sets, and in the
     9:16 a small red maple on its moss mound where that lens sees it whole (Neon's "maple_small").
  3. "the living detail must be seen on a phone": the stone basin larger (x1.5, a 64 cm tsukubai) and nearer each lens,
     and a slow drip from its bamboo spout every 80 frames whose ring crosses the well and lifts the circling maple
     leaf; three drips and one whole turn of the leaf per station, so f240 is f0.  No stream, no rocker.

A Japanese garden: honed dark slate paving; a far wall of cedar verandas (engawa) with paper screens in two wings (the
16:9 set keeps the landing open; the 9:16 side set runs across); moss green and maple red as its own colours; a bed of
raked white gravel with three rocks in its own stone edge; one slow living detail: a single maple leaf drifting round
the stone basin's water, one whole turn per station (a falling leaf cannot loop: at f240 every world must be what it
was at f0).  The objects are Neon's (props_garden.py).  Same scale, caps and flicker rule as the Boardwalk.
"""
import math, os
import bpy, bmesh
import common as C
import worlds as W
from worlds import srgb, flat_material, _box, _cyl, _obj

Z = C.Z_FLOOR
SIDE = W.SIDE
BACK, HW = C.WALL_BACK, C.COURT_HALF_W
LANDING = W.LANDING

CEDAR = "#564C46"           # weathered cedar, near neutral (C* 5.7): #5E4B3F rendered C* 36-47 in the warm sun
CEDAR_D = "#3A3430"         # (was #3F332C)
PAPER = "#ADA698"           # washi in the sun stays under the lit sand
GRAVEL = "#A9A59C"          # whiter and cooler than the sand, coarse, raked
EDGE_STONE = "#5F5C57"
MAPLE = "#74413A"

FLOOR_KEY = "garden_slate"


def floor_material(remap=None):
    return garden_slate_material(remap)


def _env3(key, default):
    return [float(v) for v in os.environ.get(key, default).split(",")]


def garden_slate_material(remap=None):
    """honed dark slate paving: slabs in a running bond (0.30 x 0.15 of its units: 75 by 37 cm), each a little its own
    tone, soft dark joints (6 mm, faint: no hairline to alias).  Its albedo is a deep blue-gray (the warm sun turns a
    neutral gray brown: the lit slate must still read gray, the shaded slate blue-gray); matte (roughness 0.8).  From
    the boardwalk it is the floor of the world above and the walls cut down from it."""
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
    c1 = os.environ.get("GD_SLATE_C1", "#2E3848")
    c2 = os.environ.get("GD_SLATE_C2", "#36404F")
    br = N.new("ShaderNodeTexBrick")
    K.new(src, br.inputs["Vector"])
    br.offset, br.offset_frequency = 0.5, 2
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = 0.30
    br.inputs["Row Height"].default_value = 0.15
    br.inputs["Mortar Size"].default_value = 0.006
    br.inputs["Mortar Smooth"].default_value = 0.8
    br.inputs["Bias"].default_value = 0.0
    br.inputs["Color1"].default_value = srgb(c1)
    br.inputs["Color2"].default_value = srgb(c2)
    br.inputs["Mortar"].default_value = srgb(os.environ.get("GD_SLATE_JOINT", "#232A35"))
    nz = N.new("ShaderNodeTexNoise")                 # the honed cleft: broad and soft (no fine octaves to shimmer)
    K.new(src, nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 5.0
    nz.inputs["Detail"].default_value = 2.0
    mx = N.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mi = {s_.identifier: s_ for s_ in mx.inputs}
    mi["Factor_Float"].default_value = 0.22
    K.new(br.outputs["Color"], mi["A_Color"])
    K.new(nz.outputs["Color"], mi["B_Color"])
    g = float(os.environ.get("GD_SLATE_GAIN", "1.15"))
    t = _env3("GD_SLATE_TINT", "0.90,0.96,1.16")
    gm = N.new("ShaderNodeMix")
    gm.data_type = "RGBA"
    gm.blend_type = "MULTIPLY"
    gi = {s_.identifier: s_ for s_ in gm.inputs}
    gi["Factor_Float"].default_value = 1.0
    K.new(next(s_ for s_ in mx.outputs if s_.enabled), gi["A_Color"])
    gi["B_Color"].default_value = (g * t[0], g * t[1], g * t[2], 1.0)
    K.new(next(s_ for s_ in gm.outputs if s_.enabled), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = float(os.environ.get("GD_SLATE_ROUGH", "0.80"))
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.35
    except KeyError:
        pass
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.30
    bp.inputs["Distance"].default_value = 0.002
    K.new(br.outputs["Fac"], bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    return m


# ---------------------------------------------------------------- the veranda with paper screens
BAY_W, BAY_GAP = 0.52, 0.035
DEPTH = 0.20                 # the veranda's floor (engawa) depth from the back wall
DECK_H = 0.075               # the engawa's height
POST = 0.032
TOP = 0.74


def shoji_material():
    """washi in a kumiko frame: the lattice as soft lines (0.008 wide, about 4 px at film distance) in a 0.065 grid"""
    m = bpy.data.materials.get("GD_shoji")
    if m is not None:
        return m
    m = bpy.data.materials.new("GD_shoji")
    m.use_nodes = True
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tc = N.new("ShaderNodeTexCoord")
    sp = N.new("ShaderNodeSeparateXYZ")
    K.new(tc.outputs["Object"], sp.inputs[0])

    def line(coord, period):
        a = N.new("ShaderNodeMath"); a.operation = "DIVIDE"; K.new(coord, a.inputs[0]); a.inputs[1].default_value = period
        f = N.new("ShaderNodeMath"); f.operation = "FRACT"; K.new(a.outputs[0], f.inputs[0])
        d = N.new("ShaderNodeMath"); d.operation = "SUBTRACT"; K.new(f.outputs[0], d.inputs[0]); d.inputs[1].default_value = 0.5
        ab = N.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; K.new(d.outputs[0], ab.inputs[0])
        mr = N.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
        K.new(ab.outputs[0], mr.inputs["Value"])
        w = 0.004 / period
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.5 - w * 1.8, 0.5 - w * 0.6
        return mr.outputs["Result"]
    lx, lz = line(sp.outputs[0], 0.065), line(sp.outputs[2], 0.085)
    mx = N.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; K.new(lx, mx.inputs[0]); K.new(lz, mx.inputs[1])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
    mi = {s.identifier: s for s in mix.inputs}
    K.new(mx.outputs[0], mi["Factor_Float"])
    mi["A_Color"].default_value = srgb(PAPER)
    mi["B_Color"].default_value = srgb(CEDAR)
    K.new(next(s for s in mix.outputs if s.enabled), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.9
    try:
        bs.inputs["Subsurface Weight"].default_value = 0.05       # the paper's glow where the sun is behind it
    except KeyError:
        pass
    return m


def veranda(parent, xs, name):
    """bays at the given centres: the engawa deck on short stone footings, cedar posts, a sill and a lintel, shoji
    panels set back, a deep cedar eave with a dark shingled edge above"""
    y0 = BACK - DEPTH
    bm = bmesh.new()
    w = BAY_W + BAY_GAP
    xa, xb = min(xs) - w / 2, max(xs) + w / 2
    _box(bm, xa, xb, y0, BACK - 0.005, Z + DECK_H - 0.014, Z + DECK_H, 0)          # the engawa's boards
    for x in [xa + 0.04 + i * (xb - xa - 0.08) / max(1, int((xb - xa) / 0.3)) for i in range(int((xb - xa) / 0.3) + 1)]:
        _box(bm, x - 0.018, x + 0.018, y0 + 0.02, y0 + 0.056, Z, Z + DECK_H - 0.014, 3)   # stone footings
    ys = BACK - 0.07                                                               # the screens' plane
    posts = sorted({round(cx + sgn * w / 2, 6) for cx in xs for sgn in (-1, 1)})      # one post per shared edge
    for px in posts:
        _box(bm, px - POST / 2, px + POST / 2, y0 + 0.01, y0 + 0.01 + POST, Z + DECK_H, Z + TOP - 0.06, 0)
    for cx in xs:
        x0, x1 = cx - w / 2, cx + w / 2
        _box(bm, x0, x1, ys - 0.01, ys + 0.01, Z + DECK_H, Z + DECK_H + 0.02, 0)      # sill
        _box(bm, x0, x1, ys - 0.012, ys + 0.012, Z + TOP - 0.16, Z + TOP - 0.13, 0)   # lintel
        _box(bm, x0 + 0.01, x1 - 0.01, ys - 0.004, ys + 0.004, Z + DECK_H + 0.02, Z + TOP - 0.16, 1)   # shoji
        _box(bm, x0 + 0.01, x1 - 0.01, ys - 0.004, ys + 0.004, Z + TOP - 0.13, Z + TOP - 0.07, 2)      # ranma (dark)
    # the eave: a deep cedar overhang, its front edge a dark shingled fascia
    _box(bm, xa - 0.03, xb + 0.03, y0 - 0.07, BACK - 0.005, Z + TOP - 0.06, Z + TOP - 0.035, 0)
    _box(bm, xa - 0.035, xb + 0.035, y0 - 0.085, y0 - 0.06, Z + TOP - 0.065, Z + TOP - 0.02, 2)
    ob = _obj(name, bm, [flat_material("GD_cedar", CEDAR, 0.8, grain=0.4), shoji_material(),
                         flat_material("GD_cedar_dark", CEDAR_D, 0.85), flat_material("GD_stone", EDGE_STONE, 0.8)],
              parent)
    return ob


def landing_panel(parent):
    """the 16:9 set's landing: a flat cedar-framed plaster panel on the back wall with one round window of shoji"""
    x0, x1 = -LANDING + 0.03, LANDING - 0.03
    bm = bmesh.new()
    # the plaster sits 0.004 inside the frame on every side: flush, their top and side faces z-fought
    _box(bm, x0 + 0.004, x1 - 0.004, BACK - 0.008, BACK - 0.0035, Z + 0.024, Z + TOP - 0.064, 0)
    for (a, b, c, d) in ((x0, x1, Z + 0.02, Z + 0.045), (x0, x1, Z + TOP - 0.085, Z + TOP - 0.06),
                         (x0, x0 + 0.025, Z + 0.045, Z + TOP - 0.085), (x1 - 0.025, x1, Z + 0.045, Z + TOP - 0.085)):
        _box(bm, a, b, BACK - 0.011, BACK - 0.003, c, d, 1)
    # the round window (a flat disc of shoji, flush)
    cz, r = Z + 0.40, 0.16
    ring = [bm.verts.new((r * math.cos(2 * math.pi * i / 40), BACK - 0.0095, cz + r * math.sin(2 * math.pi * i / 40)))
            for i in range(40)]
    f = bm.faces.new(ring)
    f.material_index = 2
    return _obj("GD_landing_panel", bm, [flat_material("GD_plaster", "#8F877C", 0.9),
                                         flat_material("GD_cedar_dark", CEDAR_D, 0.85), shoji_material()], parent)


# ---------------------------------------------------------------- the raked gravel bed
def gravel_material():
    """coarse white gravel raked in straight lines (ridges every 0.022, about 10 px) that curve round the rocks: the
    ridges are a soft sine in height and tone (no hard step), the grains a fine still noise"""
    m = bpy.data.materials.get("GD_gravel")
    if m is not None:
        return m
    m = bpy.data.materials.new("GD_gravel")
    m.use_nodes = True
    nt = m.node_tree
    N, K = nt.nodes, nt.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    at = N.new("ShaderNodeAttribute")
    at.attribute_name = "rake"                       # distance coordinate along which the ridges run (set per vertex)
    wv = N.new("ShaderNodeMath"); wv.operation = "MULTIPLY"; K.new(at.outputs["Fac"], wv.inputs[0])
    wv.inputs[1].default_value = 2 * math.pi / 0.022
    sn = N.new("ShaderNodeMath"); sn.operation = "SINE"; K.new(wv.outputs[0], sn.inputs[0])
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 260.0
    nz.inputs["Detail"].default_value = 2.0
    tone = N.new("ShaderNodeMix"); tone.data_type = "RGBA"
    ti = {s.identifier: s for s in tone.inputs}
    rr = N.new("ShaderNodeMapRange"); K.new(sn.outputs[0], rr.inputs["Value"])
    rr.inputs["From Min"].default_value, rr.inputs["From Max"].default_value = -1.0, 1.0
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = 0.0, 0.35
    K.new(rr.outputs["Result"], ti["Factor_Float"])
    ti["A_Color"].default_value = srgb(GRAVEL)
    ti["B_Color"].default_value = srgb("#8E8A82")
    g2 = N.new("ShaderNodeMix"); g2.data_type = "RGBA"; g2.blend_type = "MULTIPLY"
    gi = {s.identifier: s for s in g2.inputs}
    gi["Factor_Float"].default_value = 0.35
    K.new(next(s for s in tone.outputs if s.enabled), gi["A_Color"])
    K.new(nz.outputs["Color"], gi["B_Color"])
    K.new(next(s for s in g2.outputs if s.enabled), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.92
    hh = N.new("ShaderNodeMath"); hh.operation = "MULTIPLY_ADD"; K.new(sn.outputs[0], hh.inputs[0])
    hh.inputs[1].default_value = 0.6
    K.new(nz.outputs["Fac"], hh.inputs[2])
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.6
    bp.inputs["Distance"].default_value = 0.004
    K.new(hh.outputs[0], bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    return m


def gravel_bed(parent, x0, x1, y0, y1, rocks):
    """a rectangular bed, stone-edged, filled to just under the edge; the rake runs parallel to the long side and rings
    round each rock (rocks: [(x, y, r)])"""
    nx, ny = int((x1 - x0) / 0.008), int((y1 - y0) / 0.008)
    bm = bmesh.new()
    lay = bm.verts.layers.float.new("rake")
    zg = Z + 0.018
    vs = [[None] * (ny + 1) for _ in range(nx + 1)]
    for i in range(nx + 1):
        for j in range(ny + 1):
            x, y = x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny
            v = bm.verts.new((x, y, zg))
            d = y - y0                                   # straight lines along X
            for (rx, ry, rr) in rocks:                    # near a rock the lines become rings round it
                dist = math.hypot(x - rx, y - ry)
                if dist < rr * 2.6:
                    t = max(0.0, min(1.0, (dist - rr * 1.6) / (rr * 1.0)))
                    d = (1 - t) * dist + t * d
            v[lay] = d
            vs[i][j] = v
    for i in range(nx):
        for j in range(ny):
            bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
    bed = _obj("GD_gravel", bm, [gravel_material()], parent)
    for p in bed.data.polygons:
        p.use_smooth = True
    # the stone edge: four low kerbs of dressed stone
    bm = bmesh.new()
    e = 0.03
    for (a, b, c, d) in ((x0 - e, x1 + e, y0 - e, y0), (x0 - e, x1 + e, y1, y1 + e), (x0 - e, x0, y0, y1),
                         (x1, x1 + e, y0, y1)):
        _box(bm, a, b, c, d, Z, Z + 0.028, 0)
    _obj("GD_gravel_edge", bm, [flat_material("GD_edge", EDGE_STONE, 0.8)], parent)
    moss_band(parent, x0 - e, x1 + e, y0 - e, y1 + e)
    return bed


MOSS = "#4A5B36"            # moss green (albedo): olive-green, never toward teal; the warm sun yellows it a little


def moss_material():
    """velvety moss: a soft two-tone green (broad noise, no fine grain to shimmer), matte, a touch of sheen"""
    m = bpy.data.materials.get("GD_moss")
    if m is not None:
        return m
    m = bpy.data.materials.new("GD_moss")
    m.use_nodes = True
    N, K = m.node_tree.nodes, m.node_tree.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise")
    K.new(tc.outputs["Object"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 18.0
    nz.inputs["Detail"].default_value = 1.5
    rp = N.new("ShaderNodeValToRGB")
    K.new(nz.outputs["Fac"], rp.inputs[0])
    el = rp.color_ramp.elements
    el[0].position, el[0].color = 0.35, srgb(os.environ.get("GD_MOSS_A", "#2C4630"))
    el[1].position, el[1].color = 0.65, srgb(os.environ.get("GD_MOSS_B", "#38563A"))
    K.new(rp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.9
    try:
        bs.inputs["Sheen Weight"].default_value = 0.3
        bs.inputs["Specular IOR Level"].default_value = 0.2
    except KeyError:
        pass
    return m


def moss_band(parent, x0, x1, y0, y1, w=0.05, h=0.012):
    """moss grown along the outside of the bed's stone edge (front and both ends; the back runs under the veranda):
    a low rounded cushion, its width swelling and thinning slowly (a deterministic wave, no noise to crawl)"""
    bm = bmesh.new()

    def strip(pts, outward):                      # pts along the edge, outward = unit normal away from the bed
        rows = []
        for k, (px, py) in enumerate(pts):
            ww = w * (0.75 + 0.25 * math.sin(7.3 * px + 11.1 * py) + 0.12 * math.sin(23.0 * (px + py)))
            row = []
            for j in range(5):                    # across the cushion: 0 at the stone, 1 at its outer edge
                u = j / 4
                z = Z + 0.001 + h * math.sin(math.pi * (0.15 + 0.85 * u)) ** 0.8 * (1.0 - 0.6 * u)
                row.append(bm.verts.new((px + outward[0] * ww * u, py + outward[1] * ww * u, z)))
            rows.append(row)
        for k in range(len(rows) - 1):
            for j in range(4):
                bm.faces.new((rows[k][j], rows[k + 1][j], rows[k + 1][j + 1], rows[k][j + 1]))
    n = max(8, int((x1 - x0) / 0.012))
    strip([(x0 + (x1 - x0) * i / n, y0) for i in range(n + 1)], (0.0, -1.0))          # the front
    m_ = max(6, int((y1 - y0) / 0.012))
    strip([(x0, y0 + (y1 - y0) * i / m_) for i in range(m_ + 1)][::-1], (-1.0, 0.0))   # the left end
    strip([(x1, y0 + (y1 - y0) * i / m_) for i in range(m_ + 1)], (1.0, 0.0))          # the right end
    ob = _obj("GD_moss_edge", bm, [moss_material()], parent)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


# ---------------------------------------------------------------- the living detail: the drip and the leaf
BASIN_SCALE = float(os.environ.get("GD_BASIN_SCALE", "1.8"))   # Neon's basin x1.8: 0.31 across (77 cm), well 0.15
DRIP_EVERY = 80                    # frames between drips: three per station
DRIP_F0 = 14                       # the first drip lands here (then 94, 174)
FALL = 6                           # frames a drop falls from the spout's lip to the water (0.069 units at g)


def basin_water_material():
    """the basin's still dark water with the drip's ring: a soft crest of radius RING_SPEED * age from the drop's
    landing point, fading as it spreads; `age` is keyed per frame (a saw of period 80: f240 is f0).  The crest is a
    bump on a sharp mirror, so the ring shows as a moving highlight; nothing in it is finer than the crest (0.012)."""
    m = bpy.data.materials.get("GD_basin_water")
    if m is not None:
        return m
    m = bpy.data.materials.new("GD_basin_water")
    m.use_nodes = True
    N, K = m.node_tree.nodes, m.node_tree.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = srgb("#151B1E")
    bs.inputs["Roughness"].default_value = 0.03
    bs.inputs["IOR"].default_value = 1.33
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.6
    except KeyError:
        pass
    tc = N.new("ShaderNodeTexCoord")
    vm = N.new("ShaderNodeVectorMath")             # distance from the drop's landing point (object space)
    vm.operation = "DISTANCE"
    K.new(tc.outputs["Object"], vm.inputs[0])
    vm.inputs[1].default_value = (0.0, 0.022 * BASIN_SCALE, 0.0)
    age = N.new("ShaderNodeValue")
    age.name = "drip_age"
    rad = N.new("ShaderNodeMath"); rad.operation = "MULTIPLY"        # the ring spreads 0.0028 x S per frame
    K.new(age.outputs[0], rad.inputs[0]); rad.inputs[1].default_value = 0.0028 * BASIN_SCALE
    d = N.new("ShaderNodeMath"); d.operation = "SUBTRACT"
    K.new(vm.outputs["Value"], d.inputs[0]); K.new(rad.outputs[0], d.inputs[1])
    g = N.new("ShaderNodeMath"); g.operation = "DIVIDE"
    K.new(d.outputs[0], g.inputs[0]); g.inputs[1].default_value = 0.008 * BASIN_SCALE
    g2 = N.new("ShaderNodeMath"); g2.operation = "MULTIPLY"; K.new(g.outputs[0], g2.inputs[0]); K.new(g.outputs[0], g2.inputs[1])
    ex = N.new("ShaderNodeMath"); ex.operation = "EXPONENT"
    neg = N.new("ShaderNodeMath"); neg.operation = "MULTIPLY"; K.new(g2.outputs[0], neg.inputs[0]); neg.inputs[1].default_value = -1.0
    K.new(neg.outputs[0], ex.inputs[0])            # exp(-((dist - r) / w)^2): the crest
    fade = N.new("ShaderNodeMath"); fade.operation = "EXPONENT"
    fa = N.new("ShaderNodeMath"); fa.operation = "MULTIPLY"; K.new(age.outputs[0], fa.inputs[0]); fa.inputs[1].default_value = -1.0 / 22.0
    K.new(fa.outputs[0], fade.inputs[0])
    amp = N.new("ShaderNodeMath"); amp.operation = "MULTIPLY"; K.new(ex.outputs[0], amp.inputs[0]); K.new(fade.outputs[0], amp.inputs[1])
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = float(os.environ.get("GD_RING_STRENGTH", "1.0"))
    bp.inputs["Distance"].default_value = 0.004
    K.new(amp.outputs[0], bp.inputs["Height"])
    K.new(bp.outputs[0], bs.inputs["Normal"])
    return m


def drip_age(f):
    """frames since the last drop landed (a saw of period DRIP_EVERY; before the first landing, the one of the loop
    before), and how far into its fall the next drop is (0..1, or None)"""
    a = (f - DRIP_F0) % DRIP_EVERY
    t = (f - (DRIP_F0 - FALL)) % DRIP_EVERY
    falling = t / FALL if t < FALL else None
    return a, falling


def basin_water_and_leaf(parent, basin_root, bx, by, rot=0.0):
    """in the scaled basin: still water in the well with the drip's ring, the drop falling from the spout every 80
    frames, and one maple leaf going once round the well per station, lifted a little as each ring passes"""
    S = BASIN_SCALE
    zw = Z + 0.068 * S                             # Neon's water_anchor, scaled
    hw = 0.040 * S                                 # the well is 0.084 x S across: the water fills it
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    W_ = bpy.data.objects.new("GD_basin_water_root", None)
    bpy.context.scene.collection.objects.link(W_)
    W_.parent = parent
    W_.location = (bx, by, zw)
    W_.rotation_euler = (0.0, 0.0, math.radians(rot))
    bm = bmesh.new()
    n = 16                                         # a fine grid so the crest's bump has room to show
    vs = [[bm.verts.new((-hw + 2 * hw * i / n, -hw + 2 * hw * j / n, 0.0)) for j in range(n + 1)] for i in range(n + 1)]
    for i in range(n):
        for j in range(n):
            bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
    water = _obj("GD_basin_water", bm, [basin_water_material()], W_)
    for p in water.data.polygons:
        p.use_smooth = True
    agen = water.active_material.node_tree.nodes["drip_age"]
    # the leaf: a five-lobed maple leaf, 0.034 across (a large leaf: it must read on a phone), a soft cup
    bm = bmesh.new()
    pts = []
    L = 0.017 * S / 1.5
    for i in range(40):
        a = 2 * math.pi * i / 40
        lobe = 0.55 + 0.45 * abs(math.cos(2.5 * a)) ** 0.6
        pts.append(bm.verts.new((L * lobe * math.cos(a), L * lobe * math.sin(a), 0.0012 * lobe)))
    c = bm.verts.new((0, 0, 0.0))
    for i in range(40):
        bm.faces.new((pts[i], pts[(i + 1) % 40], c))
    leaf = _obj("GD_leaf", bm, [flat_material("GD_leaf_crimson", "#8C4034", 0.55)], W_)   # brighter than MAPLE: it must read
    for p in leaf.data.polygons:
        p.use_smooth = True
    # the drop: a small elongated bead that falls from the spout's lip (scaled (0, 0.022, 0.114)) to the water
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.0042 * S)
    for v in bm.verts:
        v.co.z *= 1.5
    drop = _obj("GD_drop", bm, [flat_material("GD_drop", "#5D6A70", 0.08)], W_)
    for p in drop.data.polygons:
        p.use_smooth = True
    z_lip = (0.114 - 0.068) * S - 0.012 * S        # just under the spout's mouth
    rr = 0.024 * S                                 # the leaf's round
    for f in range(-3, C.SEG_FRAMES + 4):
        th = 2 * math.pi * f / C.SEG_FRAMES
        a_, falling = drip_age(f)
        # the ring reaches the leaf's round about 8-12 frames after landing: a small lift (2 mm) as it passes
        lift = 0.0018 * S * math.exp(-((a_ - 11.0) / 4.0) ** 2)
        leaf.location = (rr * math.cos(th), rr * math.sin(th), 0.0012 + lift)
        leaf.rotation_euler = (0.0, 0.0, th + 0.4)     # one whole turn per loop: frame 240 is frame 0
        leaf.keyframe_insert("location", frame=f)
        leaf.keyframe_insert("rotation_euler", frame=f)
        agen.outputs[0].default_value = float(a_)
        agen.outputs[0].keyframe_insert("default_value", frame=f)
        if falling is None:
            drop.location = (0.0, 0.022 * S, z_lip)
            drop.scale = (0.0, 0.0, 0.0)               # hidden in the spout between drops
        else:
            drop.location = (0.0, 0.022 * S, z_lip - (z_lip - 0.002) * falling ** 2)
            drop.scale = (1.0, 1.0, 1.0)
        drop.keyframe_insert("location", frame=f)
        drop.keyframe_insert("scale", frame=f)
    _linear(leaf); _linear(drop); _linear_tree(water.active_material)
    return water, leaf, drop


def _fcurves(idb):
    ad = idb.animation_data
    act = ad.action if ad else None
    if act is None:
        return []
    try:
        return list(act.fcurves)
    except AttributeError:
        out = []
        for ly in act.layers:
            for stp in ly.strips:
                for cb in stp.channelbags:
                    out += list(cb.fcurves)
        return out


def _linear(ob):
    for fc in _fcurves(ob):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def _linear_tree(mat):
    """the age saw must step straight from 79 to 0 at a landing: CONSTANT keys (one per frame)"""
    for fc in _fcurves(mat.node_tree):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"


# ---------------------------------------------------------------- placement
def bay_xs():
    step = BAY_W + BAY_GAP
    if SIDE:
        return [i * step for i in range(-3, 4)]
    left = [-(LANDING + step / 2 + i * step) for i in range(3)]
    return sorted(left) + [LANDING + step / 2 + i * step for i in range(3)]


# the 16:9 sees the back from x -2.7 to about 0.8 and, in the sun, the left wing's front from x -2.25 (high) /
# -1.8 (floor) to the castle's ring; the 9:16 the back only at x -0.3 to 0.6
GRAVEL_16 = (-2.30, -1.25, 1.50, 1.96)
ROCKS_16 = [(-2.00, 1.72, 0.06), (-1.72, 1.80, 0.045), (-1.48, 1.68, 0.03)]
PLACES_16 = {
    "maple":           (-0.80, 2.02, 0.0),      # maple red on its moss by the landing, in the sun (whole at f52)
    "basin":           (-1.08, 0.98, 20.0),     # nearer the lens and in the sun, x1.8: the drip and the leaf read
    "lantern":         (-2.45, 2.05, 0.0),      # in the shaded corner (a stone lantern belongs in shade)
    "bonsai":          (1.95, 1.88, 0.0),       # the rest out of the 16:9's view
    "fence":           (2.30, 1.40, 90.0),
    "stepping_stones": (2.05, 0.90, 30.0),
    "maple_small":     (1.60, 2.10, 0.0),
}
GRAVEL_SIDE = (-0.30, 0.50, 1.98, 2.40)        # the 9:16 sees the back only at x -0.3 to 0.6: the raked gravel there
ROCKS_SIDE = [(-0.05, 2.20, 0.06), (0.18, 2.28, 0.045), (0.36, 2.14, 0.03)]
PLACES_SIDE = {
    "maple_small":     (-0.12, 1.86, 0.0),      # the red and the moss whole in the 9:16 (crown at screen x 0.04-0.15)
    "basin":           (0.22, 1.66, 15.0),      # beside it, nearer the lens, x1.8, its rim clear of the ring
    "maple":           (-0.95, 2.12, 0.0),      # out of view: at -0.55 the 9:16's left edge cut it in half
    "lantern":         (0.70, 2.30, 0.0),
    "bonsai":          (-1.50, 1.95, 0.0),
    "fence":           (-2.55, 0.90, 90.0),
    "stepping_stones": (-1.00, 1.45, 15.0),
}
GROUP_SCALE = {"basin": BASIN_SCALE}


def p_rocks_ok(gobj):
    return gobj.parent is not None


def make(level):
    root = bpy.data.objects.new("dressing_garden", None)
    bpy.context.scene.collection.objects.link(root)
    root.parent = level
    xs = bay_xs()
    if SIDE:
        veranda(root, xs, "GD_veranda")
    else:
        veranda(root, [x for x in xs if x < 0], "GD_veranda_L")
        veranda(root, [x for x in xs if x > 0], "GD_veranda_R")
        landing_panel(root)
    g = GRAVEL_SIDE if SIDE else GRAVEL_16
    rocks = ROCKS_SIDE if SIDE else ROCKS_16
    gravel_bed(root, *g, rocks)
    places = PLACES_SIDE if SIDE else PLACES_16
    groups = {}
    try:
        import importlib, props_garden as pg
        importlib.reload(pg)
        groups = pg.make_garden_objects(seed=0)
        print("[worlds] garden: Neon's groups", sorted(groups))
        if "maple_small" not in groups and hasattr(pg, "make_maple"):
            ms = pg.make_maple(seed=7)            # STAND-IN until Neon's small maple lands: her maple at 0.55
            ms.scale = (0.55, 0.55, 0.55)
            groups["maple_small"] = ms
            print("[worlds] garden: maple_small is a STAND-IN (Neon's maple x0.55)")
    except Exception as e:
        print(f"[worlds] garden: no props_garden yet ({e!r}); the objects are left out")
    for k_, (x, y, rot) in places.items():
        gobj = groups.get(k_)
        if gobj is None:
            continue
        gobj.parent = root
        # (the stepping stones' moss rings lay in the floor's own plane and z-fought with it: lifted 0.0012)
        gobj.location = (x, y, Z + (0.0012 if k_ == "stepping_stones" else 0.0))
        gobj.rotation_euler = (0.0, 0.0, math.radians(rot))
        if k_ in GROUP_SCALE:
            sc_ = GROUP_SCALE[k_]
            gobj.scale = (sc_, sc_, sc_)
    rk = groups.get("rocks")
    if rk is not None:
        rk.parent = root
        rk.location = (rocks[1][0], rocks[1][1], Z + 0.01)
    bx, by, brot = places["basin"]
    basin_water_and_leaf(root, groups.get("basin"), bx, by, brot)   # at Neon's water_anchor, scaled
    for k_, gobj in groups.items():               # a group this set does not place must not stand at the root
        if k_ not in places and not (k_ == "rocks" and p_rocks_ok(gobj)):
            for o_ in [gobj] + list(gobj.children_recursive):
                bpy.data.objects.remove(o_, do_unlink=True)
    bad = []
    for k_, (x, y, rot) in places.items():
        for nm, test in W.keep_outs():
            if test(x, y):
                bad.append((k_, nm))
    gx0, gx1, gy0, gy1 = g
    for nm, test in W.keep_outs():
        if any(test(x, y) for x in (gx0, gx1) for y in (gy0, gy1)):
            bad.append(("gravel bed", nm))
    print(f"[worlds] garden built: {len(xs)} bays; keep-out clashes: {bad or 'none'}")
    return root
