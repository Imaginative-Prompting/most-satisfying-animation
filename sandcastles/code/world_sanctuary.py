"""World 4, THE SANCTUARY (station 3, the fluted dome).   OWNER: loop5-worlds-b.   (WORLDS.md, WORLDS-BUILD.md)

Ancient Greece, respectfully: real Doric proportions and motifs, no writing, no figures.  On with LOOP_WORLDS=1 (or a
list holding 3); worlds.REGISTRY imports this file by name.

  * THE FLOOR: white marble in square slabs, soft gray veins (an image drawn by tools/worlds_b_textures.py, so the mip
    chain averages the fine veins at a distance), a GREEK-KEY border inlaid in dark marble round the court's edge
    (an image too: the key's line is about 6 px at the film's distance), plain dark squares at the corners.  From
    above at 1/8 the court reads as a white square with a dark key border: its stamp.
  * THE FAR WALL, two matching wings of a Doric stoa on three steps: fluted columns (twenty flutes with sharp arrises:
    THE RHYME, the dome's flutes are the columns' flutes), echinus and abacus, a plain architrave, a frieze of dark
    triglyphs and plain metopes, a cornice, and a terracotta sima painted with a black palmette chain, under a low
    terracotta roof.  In the 16:9 set the landing (|x| < 0.80) stays open and flat; the side set's stoa runs the whole
    width (its pour edge is the right wall).
  * THE LIVING DETAIL: the olive tree's leaves stirring: each of Neon's leaf clusters (GS_olive_cluster_<n>) turns a
    few degrees about its branch joint on a slow loop that closes over the station (240 frames).
  * Neon's objects (props_sanctuary.py, spec NEON-SANCTUARY.md): a column drum on its side, the olive in a tall jar,
    black-figure vases in size order on a step, a bronze tripod, a marble bench with a folded cloth, a laurel wreath.
Colours: WHITE with BLACK-FIGURE TERRACOTTA; nothing lighter than the lit sand (L* 75), C* 35 at most, no turquoise.
"""
import math, os
import bpy, bmesh
import common as C
import world_temple as T          # the shared helpers (srgb, nodes, boxes, faces, objects): same author

ROOT = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(ROOT, "assets", "worlds-b", "sanctuary")
FLOOR_KEY = "sanctuary_marble"

Z = C.Z_FLOOR
SIDE = getattr(C, "LAYOUT", "") == "side"
BACK = C.WALL_BACK
HW = C.COURT_HALF_W
NF = C.SEG_FRAMES
srgb, _mix, _math, _face, _box, _new_bm, _obj = T.srgb, T._mix, T._math, T._face, T._box, T._new_bm, T._obj

MARBLE = "#ABABA9"                 # the stoa's marble (albedo): light gray-white, in the sun darker than the lit sand
TERRA = "#755F57"                  # terracotta (muted: the warm sun turns it orange)
BLACK_GLAZE = "#24201E"
DARK_MARBLE = "#3C3A38"


def _img(fn, colour=True):
    im = bpy.data.images.get("GS_" + fn)
    if im is None:
        im = bpy.data.images.load(os.path.join(TEX, fn), check_existing=False)
        im.name = "GS_" + fn
    if not colour:
        im.colorspace_settings.name = "Non-Color"
    return im


def _tex(N, K, fn, vec):
    tx = N.new("ShaderNodeTexImage")
    tx.image = _img(fn)
    tx.interpolation = "Linear"                       # through the mip chain
    tx.extension = "REPEAT"
    K.new(vec, tx.inputs["Vector"])
    return tx.outputs["Color"]


def _vec2(N, K, u, v):
    cb = N.new("ShaderNodeCombineXYZ")
    for i, s in enumerate((u, v)):
        if isinstance(s, (int, float)):
            cb.inputs[i].default_value = s
        else:
            K.new(s, cb.inputs[i])
    return cb.outputs[0]


# ---------------------------------------------------------------- the floor: white marble with the Greek key
SLAB = 0.48                        # 1.2 m square slabs
MARBLE_TILE = 1.2                  # the marble image covers 1.2 units (3 m)
KEY_OUT = 0.05                     # plain margin between the wall and the key band
KEY_W = 0.14                       # the band (one repeat is as long as the band is wide)


def floor_material(remap=None):
    """white marble.  remap "XZ"/"YZ": the same stone on a vertical face (the next court's walls are cut from this
    floor): there it is plain marble, no border."""
    name = "floor_" + FLOOR_KEY + (("_wall" + remap) if remap else "")
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, K = m.node_tree.nodes, m.node_tree.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    tc = N.new("ShaderNodeTexCoord")
    src = tc.outputs["Object"]
    sep = N.new("ShaderNodeSeparateXYZ")
    K.new(src, sep.inputs[0])
    X, Y = sep.outputs[0], sep.outputs[1]
    if remap:
        X, Y = (sep.outputs[0] if remap == "XZ" else sep.outputs[1]), sep.outputs[2]
    # slabs: one random value per slab from a brick texture (square slabs, joints aligned)
    br = N.new("ShaderNodeTexBrick")
    K.new(_vec2(N, K, X, Y), br.inputs["Vector"])
    br.offset, br.offset_frequency = 0.0, 1
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = SLAB
    br.inputs["Row Height"].default_value = SLAB
    br.inputs["Mortar Size"].default_value = 0.0
    br.inputs["Bias"].default_value = 0.0
    br.inputs["Color1"].default_value = (0, 0, 0, 1)
    br.inputs["Color2"].default_value = (1, 1, 1, 1)
    bw = N.new("ShaderNodeRGBToBW")
    K.new(br.outputs["Color"], bw.inputs[0])
    rnd = bw.outputs[0]
    u = _math(N, K, "DIVIDE", _math(N, K, "ADD", X, _math(N, K, "MULTIPLY", rnd, 2.93)), MARBLE_TILE)
    v = _math(N, K, "DIVIDE", _math(N, K, "ADD", Y, _math(N, K, "MULTIPLY", rnd, 4.17)), MARBLE_TILE)
    col = _tex(N, K, "white_marble.png", _vec2(N, K, u, v))
    tone = _math(N, K, "ADD", _math(N, K, "MULTIPLY", rnd, 0.06), 0.97)
    tcc = N.new("ShaderNodeCombineColor")
    for i in range(3):
        K.new(tone, tcc.inputs[i])
    col = _mix(N, K, col, tcc.outputs[0], 1.0, "MULTIPLY")
    # faint soft joints (6 mm, at most 10 % darker)
    def jdist(c):
        q = _math(N, K, "DIVIDE", c, SLAB)
        f = _math(N, K, "SUBTRACT", q, _math(N, K, "FLOOR", q))
        return _math(N, K, "MULTIPLY", _math(N, K, "MINIMUM", f, _math(N, K, "SUBTRACT", 1.0, f)), SLAB)
    dj = _math(N, K, "MINIMUM", jdist(X), jdist(Y))
    jr = N.new("ShaderNodeMapRange")
    K.new(dj, jr.inputs["Value"])
    jr.inputs["From Min"].default_value, jr.inputs["From Max"].default_value = 0.0, 0.0035
    jr.inputs["To Min"].default_value, jr.inputs["To Max"].default_value = 0.90, 1.0
    jr.interpolation_type = "SMOOTHSTEP"
    jc = N.new("ShaderNodeCombineColor")
    for i in range(3):
        K.new(jr.outputs["Result"], jc.inputs[i])
    col = _mix(N, K, col, jc.outputs[0], 1.0, "MULTIPLY")
    if not remap:
        # the Greek key, inlaid along the four walls.  Distances to each wall (court frame):
        dl = _math(N, K, "ADD", X, HW)                                 # from the left wall
        dr = _math(N, K, "SUBTRACT", HW, X)
        db = _math(N, K, "SUBTRACT", BACK, Y)
        df = _math(N, K, "ADD", Y, C.COURT_FRONT)
        def band(d):                                                  # 1 inside the band (soft edge 2 mm)
            a = N.new("ShaderNodeMapRange")
            K.new(d, a.inputs["Value"])
            a.inputs["From Min"].default_value, a.inputs["From Max"].default_value = KEY_OUT - 0.002, KEY_OUT + 0.002
            b = N.new("ShaderNodeMapRange")
            K.new(d, b.inputs["Value"])
            b.inputs["From Min"].default_value = KEY_OUT + KEY_W - 0.002
            b.inputs["From Max"].default_value = KEY_OUT + KEY_W + 0.002
            return _math(N, K, "SUBTRACT", a.outputs["Result"], b.outputs["Result"])
        bl, brr, bb, bf = band(dl), band(dr), band(db), band(df)
        # each band samples the key image along its own wall (two samples, each with smooth coordinates: no mip seam)
        vx = _math(N, K, "DIVIDE", _math(N, K, "SUBTRACT", _math(N, K, "MINIMUM", dl, dr), KEY_OUT), KEY_W)
        vy = _math(N, K, "DIVIDE", _math(N, K, "SUBTRACT", _math(N, K, "MINIMUM", db, df), KEY_OUT), KEY_W)
        key_side = _tex(N, K, "greek_key.png", _vec2(N, K, _math(N, K, "DIVIDE", Y, KEY_W), vx))
        key_end = _tex(N, K, "greek_key.png", _vec2(N, K, _math(N, K, "DIVIDE", X, KEY_W), vy))
        side = _math(N, K, "MAXIMUM", bl, brr)
        end = _math(N, K, "MAXIMUM", bb, bf)
        corner = _math(N, K, "MULTIPLY", side, end)                    # both: the corner squares
        gain_k = N.new("ShaderNodeHueSaturation")                      # the key image to the marble's own grade
        gain_k.inputs["Value"].default_value = float(os.environ.get("GS_KEY_VALUE", "1.0"))
        K.new(_mix(N, K, key_end, key_side, side), gain_k.inputs["Color"])
        col = _mix(N, K, col, gain_k.outputs[0], _math(N, K, "MAXIMUM", side, end))
        col = _mix(N, K, col, srgb(DARK_MARBLE), corner)
    g = float(os.environ.get("GS_FLOOR_GAIN", "0.68"))
    tint = [float(t) for t in os.environ.get("GS_FLOOR_TINT", "0.90,0.97,1.16").split(",")]
    col = _mix(N, K, col, (g * tint[0], g * tint[1], g * tint[2], 1.0), 1.0, "MULTIPLY")
    K.new(col, bs.inputs["Base Color"])
    rr = N.new("ShaderNodeMapRange")
    K.new(jr.outputs["Result"], rr.inputs["Value"])
    rr.inputs["From Min"].default_value, rr.inputs["From Max"].default_value = 0.90, 1.0
    rr.inputs["To Min"].default_value = 0.5
    rr.inputs["To Max"].default_value = float(os.environ.get("GS_FLOOR_ROUGH", "0.32"))
    K.new(rr.outputs["Result"], bs.inputs["Roughness"])
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.5
    except KeyError:
        pass
    return m


# ---------------------------------------------------------------- materials of the stoa
def flat_material(name, hexcol, rough=0.8, spec=0.3, cloud=0.0):
    return T.flat_material(name, hexcol, rough, spec, cloud=cloud)


def painted_material(name, fn, rough=0.8, sat=None):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, K = m.node_tree.nodes, m.node_tree.links
    bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    uvn = N.new("ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    col = _tex(N, K, fn, uvn.outputs[0])
    hs = N.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = sat if sat is not None else float(os.environ.get("GS_PAINT_SAT", "0.55"))
    K.new(col, hs.inputs["Color"])
    K.new(_mix(N, K, hs.outputs[0], (0.97, 0.99, 1.04, 1.0), 1.0, "MULTIPLY"), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = rough
    try:
        bs.inputs["Specular IOR Level"].default_value = 0.3
    except KeyError:
        pass
    return m


def _mats():
    return dict(
        marble=flat_material("GS_marble", MARBLE, 0.55, 0.4, cloud=0.04),
        steps=flat_material("GS_marble_steps", "#A3A3A1", 0.5, 0.4, cloud=0.05),
        trig=flat_material("GS_triglyph", "#2C2C30", 0.6, 0.3),
        terra=flat_material("GS_terracotta", TERRA, 0.78, 0.3, cloud=0.05),
        sima=painted_material("GS_sima", "sima.png"),
        roof=painted_material("GS_roof_tiles", "roof_tiles.png", 0.8, sat=float(os.environ.get("GS_ROOF_SAT", "0.36"))),
        dado=flat_material("GS_dado", TERRA, 0.82, 0.3, cloud=0.04),
    )


# ---------------------------------------------------------------- the stoa
STEP_H, STEP_D = 0.025, 0.035      # three steps (the crepidoma)
COL_Y = BACK - 0.30                # the column axis
COL_R0, COL_R1 = 0.043, 0.0345     # lower / upper radius (H / D about 5.2: classical Doric)
COL_H = 0.45                       # shaft + capital, from the stylobate
N_FLUTES = 20
ARCH_H, FRZ_H, CORN_H = 0.052, 0.056, 0.026
Z_STY = Z + 3 * STEP_H             # the stylobate's top
Z_ARCH = Z_STY + COL_H             # the architrave's underside
Z_FRZ = Z_ARCH + ARCH_H
Z_CORN = Z_FRZ + FRZ_H
Z_EAVE = Z_CORN + CORN_H           # Z + 0.659
Z_RIDGE = Z + 0.755                # the lean-to roof rises to the back wall, under the rim (Z + 0.80)
LANDING = 0.80


def colonnade_xs():
    if SIDE:
        return [s * (0.18 + 0.36 * k) for s in (-1, 1) for k in range(7)]
    # five columns between the antae (0.80 .. 0.875 and 2.645 .. 2.72), six equal bays of 0.295 (2.4 diameters clear)
    return [s * (0.875 + 0.295 * k) for s in (-1, 1) for k in range(1, 6)]


def doric_column(bm, uvl, cx, cy, mi):
    """a Doric column: no base, a shaft of twenty flutes meeting in sharp arrises, with entasis; the echinus (a flared
    cushion) and the square abacus"""
    per = 4
    na = N_FLUTES * per
    zs = [0.0, 0.25, 0.5, 0.7, 0.86]                    # fractions of the shaft (the shaft is 0.86 of COL_H)
    rings = []
    hs = COL_H * 0.86
    for t in zs:
        r = COL_R0 + (COL_R1 - COL_R0) * t + 0.0016 * math.sin(math.pi * t / 0.86)     # entasis
        ring = []
        for i in range(na):
            th = 2 * math.pi * i / na
            ph = (i % per) / per                          # 0 at an arris, the flute's hollow between
            depth = 0.11 * r * math.sin(math.pi * ph) ** 0.8
            rr = r - depth
            ring.append(bm.verts.new((cx + rr * math.cos(th), cy + rr * math.sin(th), Z_STY + hs * t / 0.86)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        for i in range(na):
            j = (i + 1) % na
            bm.faces.new((rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i])).material_index = mi
    # necking and echinus (lathe), the abacus (box)
    prof = [(COL_R1 * 0.99, Z_STY + hs), (COL_R1 * 0.99, Z_STY + hs + 0.012), (COL_R1 * 1.06, Z_STY + hs + 0.016),
            (COL_R1 * 1.45, Z_STY + hs + 0.030), (COL_R1 * 1.55, Z_STY + hs + 0.036)]
    seg = 40
    prev = None
    for r, z in prof:
        ring = [bm.verts.new((cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg), z))
                for i in range(seg)]
        if prev:
            for i in range(seg):
                j = (i + 1) % seg
                bm.faces.new((prev[i], prev[j], ring[j], ring[i])).material_index = mi
        prev = ring
    bm.faces.new(prev).material_index = mi
    a = COL_R1 * 1.62
    _box(bm, uvl, cx - a, cx + a, cy - a, cy + a, Z_STY + hs + 0.036, Z_ARCH, mi)


def stoa_run(bm, uvl, x0, x1, I, xs):
    """one run of the stoa from x0 to x1: three steps, the back wall, the entablature, the sima, the roof"""
    yb = BACK - 0.004
    for k in range(3):                                  # the steps, each one STEP_D back from the one below
        yf = COL_Y - 0.075 - (2 - k) * STEP_D
        _box(bm, uvl, x0, x1, yf, yb, Z + k * STEP_H, Z + (k + 1) * STEP_H, I["steps"])
    # the back wall: a terracotta dado, marble above (flat on the court's wall)
    _box(bm, uvl, x0, x1, BACK - 0.010, yb, Z_STY, Z_STY + 0.07, I["dado"])
    _box(bm, uvl, x0, x1, BACK - 0.008, yb, Z_STY + 0.07, Z_ARCH, I["marble"])
    yfa = COL_Y - COL_R1 * 1.62 + 0.002                 # the architrave's face (flush with the abacus)
    _box(bm, uvl, x0, x1, yfa, yb, Z_ARCH, Z_FRZ, I["marble"])
    _box(bm, uvl, x0, x1, yfa - 0.006, yfa, Z_FRZ - 0.008, Z_FRZ, I["marble"])          # the taenia
    # the frieze: metopes (recessed 4 mm), triglyphs over every column and between
    _box(bm, uvl, x0, x1, yfa + 0.004, yb, Z_FRZ, Z_CORN, I["marble"])
    tw = 0.040
    tx = sorted(set([round(x, 4) for x in xs] + [round((a + b) / 2, 4) for a, b in zip(sorted(xs)[:-1], sorted(xs)[1:])
                                                   if abs(b - a) < 0.5]))
    for x in tx:
        if x0 + tw / 2 <= x <= x1 - tw / 2:
            # each triglyph a dark block (its grooves would be 2 px at the film's distance: the rhythm of dark and
            # white is what reads; no thin plates over it, nothing a hair in front of another face)
            _box(bm, uvl, x - tw / 2, x + tw / 2, yfa - 0.002, yfa + 0.004, Z_FRZ, Z_CORN - 0.0005, I["trig"])
    # the cornice (geison) projecting, the sima on it (painted palmettes), the roof back to the wall
    yc = yfa - 0.028
    _box(bm, uvl, x0, x1, yc, yb, Z_CORN, Z_EAVE, I["marble"])
    suv = lambda x, z: (x / 0.10, (z - Z_EAVE) / 0.030)
    _box(bm, uvl, x0, x1, yc - 0.002, yc + 0.03, Z_EAVE, Z_EAVE + 0.030, I["terra"], front_mi=I["sima"], front_uv=suv)
    # the lean-to roof of terracotta tiles (image: rows of pan and cover tiles), rising to the back wall
    y0r, z0r = yc + 0.03, Z_EAVE + 0.022
    ruv = [(x0 / 0.12, 0.0), (x1 / 0.12, 0.0), (x1 / 0.12, (yb - y0r) / 0.12), (x0 / 0.12, (yb - y0r) / 0.12)]
    _face(bm, uvl, ((x0, y0r, z0r), (x1, y0r, z0r), (x1, yb, Z_RIDGE), (x0, yb, Z_RIDGE)), ruv, I["roof"])
    # the run's ends: antae (square piers) and the roof's end walls
    for xa in (x0, x1):
        s = 1 if xa == x1 else -1
        # the anta stands 3 mm proud of the run's end, so its end face never lies in the same plane as the back
        # wall's, the steps' or the entablature's end faces (the Boardwalk's roof flicker was exactly that)
        xe = xa + s * 0.003
        _box(bm, uvl, min(xe, xa - s * 0.075), max(xe, xa - s * 0.075), COL_Y - 0.045, yb - 0.001, Z_STY, Z_ARCH - 0.0005,
             I["marble"])
        bm_pts = ((xa, y0r, Z_EAVE), (xa, yb, Z_EAVE), (xa, yb, Z_RIDGE), (xa, y0r, z0r))
        _face(bm, uvl, bm_pts if s > 0 else bm_pts[::-1], None, I["marble"])


def make_far_wall(root, M):
    bm, uvl = _new_bm()
    keys = ("marble", "steps", "trig", "terra", "sima", "roof", "dado")
    I = {k: i for i, k in enumerate(keys)}
    xs = colonnade_xs()
    runs = [(-HW, HW)] if SIDE else [(-HW, -LANDING), (LANDING, HW)]
    for x0, x1 in runs:
        stoa_run(bm, uvl, x0, x1, I, [x for x in xs if x0 < x < x1])
    for cx in xs:
        doric_column(bm, uvl, cx, COL_Y, I["marble"])
    if not SIDE:
        # the landing: a flat marble wall with the dado (nothing stands out where the sand comes down)
        _box(bm, uvl, -LANDING, LANDING, BACK - 0.010, BACK - 0.004, Z, Z + 0.07, I["dado"])
        _box(bm, uvl, -LANDING, LANDING, BACK - 0.008, BACK - 0.004, Z + 0.07, Z_FRZ, I["marble"])
        # the stoa's frieze line runs on across the landing as a flat painted band (the sima's black palmette chain on
        # terracotta, drawn larger), so the court's horizontals do not break; nothing stands out from the wall
        suv = lambda x, z: (x / 0.15, (z - Z_FRZ) / FRZ_H)
        _box(bm, uvl, -LANDING, LANDING, BACK - 0.009, BACK - 0.004, Z_FRZ, Z_CORN, I["marble"], front_mi=I["sima"],
             front_uv=suv)
    ob = _obj("GS_far_wall", bm, [M[k] for k in keys], root)
    for p in ob.data.polygons:
        p.use_smooth = False
    return ob


# ---------------------------------------------------------------- the living detail: the olive's leaves stirring
def stir_olive(group):
    """each leaf cluster turns about its branch joint on a slow loop: a sum of two sines whose periods divide 240
    frames (120 and 80), amplitude about 5 degrees (a leaf at a cluster's tip moves 3-4 px at the film's distance:
    seen, and slow), each cluster its own phases, keyed every frame from -3 to 243 (the loop closes at 240)"""
    if group is None:
        return 0
    cl = [o for o in group.children_recursive if o.name.startswith("GS_olive_cluster")]
    for n, o in enumerate(sorted(cl, key=lambda o: o.name)):
        o.rotation_mode = "XYZ"
        base = tuple(o.rotation_euler)
        ph = [(n * 1.7 + a * 2.3) % (2 * math.pi) for a in range(4)]
        A1 = math.radians(float(os.environ.get("GS_STIR_DEG", "5.0")) * (1.0 - 0.04 * (n % 5)))
        A2 = 0.5 * A1
        for f in range(-3, NF + 4):
            t = 2 * math.pi * f / NF
            rx = A1 * math.sin(2 * t + ph[0]) + 0.5 * A2 * math.sin(3 * t + ph[1])
            ry = A1 * math.sin(2 * t + ph[2]) + 0.5 * A2 * math.sin(3 * t + ph[3])
            o.rotation_euler = (base[0] + rx, base[1] + ry, base[2])
            o.keyframe_insert("rotation_euler", frame=f)
    return len(cl)


# ---------------------------------------------------------------- where Neon's groups stand (court frame)
PLACES_16 = {
    # the 16:9 sees the left wing and the floor in front of it, the sun on the floor from x -1.8; at f112 its frame's
    # top cuts anything taller than about 0.45 at the back, so the olive (the living detail) stands near the landing
    # where f52 shows it whole and f112 still shows its lower crown stirring
    "olive":  (-1.30, 2.00, 0.0),
    "tripod": (-0.92, 2.26, 0.0),        # beside the landing, like an offering at the gate
    "vases":  (-1.98, 1.66, 0.0),        # the vases in size order on their step, along the stoa
    "wreath": (-2.42, 2.06, 0.0),        # the pedestal at the stoa's end
    "bench":  (-1.62, 1.30, 0.0),        # the bench with its folded cloth, facing the court
    "drum":   (-1.12, 1.50, 15.0),       # the unfinished drum lying in the open, in the sun
}
PLACES_SIDE = {
    # the 9:16 sees the floor in front of the stoa only from x about -0.2 (its left edge) to 0.3 (the dome)
    "olive":  (0.02, 1.88, 0.0),         # the olive in the window, on the axis between two columns (at -0.04 the f52
                                         # frame's left edge touched its crown: scratch/r12/edgecut.py)
    "tripod": (0.23, 1.60, 0.0),
    "drum":   (0.02, 1.28, 10.0),
    "vases":  (-1.98, 1.66, 0.0),        # (the rest out of the 9:16's view)
    "bench":  (-1.62, 1.30, 0.0),
    "wreath": (-2.42, 2.06, 0.0),
}


def places():
    return PLACES_SIDE if SIDE else PLACES_16


def keep_outs():
    return T.keep_outs()


SIZES = {"olive": (0.36, 0.36, 0.74), "vases": (0.70, 0.10, 0.18), "tripod": (0.14, 0.14, 0.30),
         "bench": (0.38, 0.10, 0.13), "drum": (0.09, 0.11, 0.11), "wreath": (0.10, 0.10, 0.32)}


def _standin(k):
    sx, sy, sz = SIZES[k]
    bm, uvl = _new_bm()
    _box(bm, uvl, -sx / 2, sx / 2, -sy / 2, sy / 2, 0.0, sz, 0)
    return _obj(f"STANDIN_{k}", bm, [flat_material("GS_standin", "#8A8A8A", 0.9)], None)


def make(level):
    """world 4 in the fluted dome's court (level = that court's frame, floor at Z_FLOOR)"""
    root = bpy.data.objects.new("dressing_sanctuary", None)
    bpy.context.scene.collection.objects.link(root)
    root.parent = level
    M = _mats()
    made = [make_far_wall(root, M)]
    groups = {}
    try:
        import importlib, props_sanctuary as ps
        importlib.reload(ps)
        groups = ps.make_sanctuary_objects(seed=0)
        print("[worlds] sanctuary: Neon's groups", sorted(groups))
    except Exception as e:
        print(f"[worlds] sanctuary: no props_sanctuary yet ({e!r}); STAND-IN boxes for the groups")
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
    n = stir_olive(groups.get("olive"))
    bad = [(k, nm) for k, (x, y, rot) in P.items() for nm, test in keep_outs() if test(x, y)]
    print(f"[worlds] sanctuary built ({'side' if SIDE else '16:9'} set): {len(made)} pieces; olive clusters stirring: "
          f"{n}; keep-out clashes: {bad or 'none'}")
    return root
