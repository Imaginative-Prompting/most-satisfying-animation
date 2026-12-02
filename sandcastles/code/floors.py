"""Five hard floors and the nested sunken courts.  OWNER: loop5-fable.

build_court(st, parent, name)  -> floor ring (top + chamfer) and the pocket's walls for one level, in level units.
floor_material(key), wall_material(key)
All textures are procedural in OBJECT coordinates (level units), so they scale with the level.
"""
import os
import bpy, bmesh, math
import common as C

# tile module aligned to the pocket: the pocket is exactly 2 x 2 modules
MX = (C.POCKET_X1 - C.POCKET_X0) / 2       # 0.332
MY = (C.POCKET_Y1 - C.POCKET_Y0) / 2       # 0.34
OX, OY = C.POCKET_X0, C.POCKET_Y0          # module origin (a module corner sits on the pocket's corner)


def srgb(hexstr, a=1.0):
    h = hexstr.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    c = [(x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (c[0], c[1], c[2], a)


class NT:
    def __init__(self, name, remap=None, turn=0.0):
        self.remap = remap
        self.mat = bpy.data.materials.new(name)
        try:
            self.mat.use_nodes = True
        except Exception:
            pass
        self.t = self.mat.node_tree
        for n in list(self.t.nodes):
            self.t.nodes.remove(n)
        self.out = self.t.nodes.new("ShaderNodeOutputMaterial")
        self.bsdf = self.t.nodes.new("ShaderNodeBsdfPrincipled")
        self.t.links.new(self.bsdf.outputs[0], self.out.inputs[0])
        self.tc = self.t.nodes.new("ShaderNodeTexCoord")
        self.src = self.tc.outputs["Object"]
        _F = getattr(C, "LAYOUT_F", (0.0, 0.0))
        _obj = self.tc.outputs["Object"]
        if abs(_F[0]) + abs(_F[1]) > 1e-12:
            # the 9:16's own set: the pocket's frame is about the nesting's fixed point LAYOUT_F
            sub = self.t.nodes.new("ShaderNodeVectorMath")
            sub.operation = "SUBTRACT"
            self.t.links.new(_obj, sub.inputs[0])
            sub.inputs[1].default_value = (_F[0], _F[1], 0.0)
            _obj = sub.outputs[0]
            self.src = _obj
        if abs(turn) > 1e-9:
            # the pocket's frame: the level's own coordinates turned by `turn` about +Z (camera B's loop: the
            # pocket, the court in it and the tiles round it lie turned in every floor; common.THETA)
            import math as _m
            c_, s_ = _m.cos(turn), _m.sin(turn)
            sp = self.t.nodes.new("ShaderNodeSeparateXYZ")
            self.t.links.new(_obj, sp.inputs[0])
            cb = self.t.nodes.new("ShaderNodeCombineXYZ")
            for out_i, (a_, b_) in enumerate(((c_, -s_), (s_, c_))):
                m1 = self.t.nodes.new("ShaderNodeMath")
                m1.operation = "MULTIPLY"
                self.t.links.new(sp.outputs[0], m1.inputs[0])
                m1.inputs[1].default_value = a_
                m2 = self.t.nodes.new("ShaderNodeMath")
                m2.operation = "MULTIPLY"
                self.t.links.new(sp.outputs[1], m2.inputs[0])
                m2.inputs[1].default_value = b_
                ad = self.t.nodes.new("ShaderNodeMath")
                ad.operation = "ADD"
                self.t.links.new(m1.outputs[0], ad.inputs[0])
                self.t.links.new(m2.outputs[0], ad.inputs[1])
                self.t.links.new(ad.outputs[0], cb.inputs[out_i])
            self.t.links.new(sp.outputs[2], cb.inputs[2])
            self.src = cb.outputs[0]
        if remap:
            # walls are clad in the same floor: u runs along the wall, v is height
            sep = self.t.nodes.new("ShaderNodeSeparateXYZ")
            self.t.links.new(self.src, sep.inputs[0])
            comb = self.t.nodes.new("ShaderNodeCombineXYZ")
            self.t.links.new(sep.outputs[0 if remap == "XZ" else 1], comb.inputs[0])
            self.t.links.new(sep.outputs[2], comb.inputs[1])
            self.t.links.new(sep.outputs[1 if remap == "XZ" else 0], comb.inputs[2])
            self.src = comb.outputs[0]

    def n(self, typ, ins=None, **props):
        nd = self.t.nodes.new(typ)
        for k, v in props.items():
            setattr(nd, k, v)
        for k, v in (ins or {}).items():
            sock = nd.inputs[k]
            if hasattr(v, "is_output") or isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, sock)
            else:
                sock.default_value = v
        return nd

    def set(self, **kw):
        for k, v in kw.items():
            sock = self.bsdf.inputs[k.replace("_", " ")]
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, sock)
            else:
                sock.default_value = v

    def obj(self, scale=(1, 1, 1), loc=(0, 0, 0), rot=(0, 0, 0)):
        m = self.n("ShaderNodeMapping", {"Vector": self.src})
        m.inputs["Location"].default_value = loc
        m.inputs["Rotation"].default_value = rot
        m.inputs["Scale"].default_value = scale
        return m.outputs[0]

    def ramp(self, fac, stops, interp="LINEAR"):
        r = self.n("ShaderNodeValToRGB", {"Fac": fac})
        cr = r.color_ramp
        cr.interpolation = interp
        while len(cr.elements) < len(stops):
            cr.elements.new(0.5)
        for e, (p, col) in zip(cr.elements, stops):
            e.position = p
            e.color = col if len(col) == 4 else (*col, 1.0)
        return r.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        m = self.n("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        for idx, v in ((0, fac), (6, a), (7, b)):
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, m.inputs[idx])
            else:
                m.inputs[idx].default_value = v
        return m.outputs[2]

    def math(self, op, a, b=None, clamp=False):
        m = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        for idx, v in ((0, a), (1, b)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, m.inputs[idx])
            else:
                m.inputs[idx].default_value = v
        return m.outputs[0]

    def bump(self, height, strength=0.2, distance=0.01, normal=None):
        ins = {"Height": height, "Strength": strength, "Distance": distance}
        if normal is not None:
            ins["Normal"] = normal
        return self.n("ShaderNodeBump", ins).outputs[0]

    def grid(self, wx, wy, joint, offset=0.0, vec=None):
        """Brick texture as a tile grid aligned to the pocket. returns (per-tile random 0..1, joint mask 0..1)."""
        v = vec if vec is not None else self.obj(loc=(-OX, -OY, 0))
        b = self.n("ShaderNodeTexBrick", {"Vector": v, "Color1": (0, 0, 0, 1), "Color2": (1, 1, 1, 1),
                                           "Mortar": (0, 0, 0, 1), "Scale": 1.0, "Mortar Size": joint,
                                           "Mortar Smooth": 0.1, "Bias": 0.0, "Brick Width": wx,
                                           "Row Height": wy}, offset=offset, squash=1.0)
        return b.outputs["Color"], b.outputs["Fac"]


def _noise(nt, vec, scale, detail=4.0, rough=0.55, dist=0.0, dim="3D"):
    return nt.n("ShaderNodeTexNoise", {"Vector": vec, "Scale": scale, "Detail": detail, "Roughness": rough,
                                       "Distortion": dist}, noise_dimensions=dim)


_cache = {}
# Revision 4 (his note, 30 Nov 00:43: "the walls of the steps had more reflective surfaces ... which reflected the sand
# in an interesting way"): build.py sets WALL_POLISH from --set wall_polish=<coat weight> (0 = as delivered).  The
# pocket's walls then take a polished copy of their own world's material: the same colour and pattern (the walls still
# say which world you are in), the roughness brought down and a clear coat over it, so the sand pouring over the edge,
# the brush and the heap mirror in them as in revisions 2 and 3.
WALL_POLISH = 0.0
WALL_ROUGH = 0.30          # the polished copy's roughness = WALL_ROUGH x the material's own (floored at 0.03)
LIP_BAND = 0.0             # --set lip_band=<width>: a band of this world's floor, polished, round the court's opening
LIP_MIRROR = 0.0           # --set lip_mirror=<value factor>: the band as a near-mirror coping (roughness 0.03, full coat)


POL_FLAT = 0               # --set pol_flat=1: the polished faces flat (no bump: lacquer is flat), so the sun cannot
                           # sparkle on their grooves under a moving lens; their pattern stays in the colour


def _flatten(nt, bs):
    if POL_FLAT:
        for nm in ("Normal", "Coat Normal"):
            for l_ in list(bs.inputs[nm].links):
                nt.links.remove(l_)


WALL_DARK = 0.0           # variant B (--set wall_dark=<value factor>): the step walls DARK and polished, as in revision 3
WALL_RABS = 0.15          # variant B's roughness (revision 3's polished walls: marble 0.07-0.13, ceramic 0.05 + coat 0.5)


def dark_polished(mat):
    """variant B: the wall material's own pattern and hue, its value brought down to WALL_DARK of itself (wet or
    lacquered stone / wood), plain roughness WALL_RABS and a clear coat"""
    key = ("dark", mat.name, WALL_DARK, WALL_RABS, WALL_POLISH, POL_FLAT)
    if key in _cache:
        return _cache[key]
    m = mat.copy()
    m.name = mat.name + "_dark"
    nt = m.node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bc = bs.inputs["Base Color"]
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Value"].default_value = WALL_DARK
    hsv.inputs["Saturation"].default_value = 1.0
    if bc.is_linked:
        nt.links.new(bc.links[0].from_socket, hsv.inputs["Color"])
    else:
        hsv.inputs["Color"].default_value = bc.default_value
    nt.links.new(hsv.outputs["Color"], bc)
    r = bs.inputs["Roughness"]
    for l_ in list(r.links):
        nt.links.remove(l_)
    r.default_value = WALL_RABS
    bs.inputs["Coat Weight"].default_value = max(WALL_POLISH, 0.5)
    bs.inputs["Coat Roughness"].default_value = 0.04
    bs.inputs["Coat IOR"].default_value = 1.5
    _flatten(nt, bs)
    _cache[key] = m
    return m


def mirror_coping(mat):
    """the lip band as a deliberate polished coping: the floor's own pattern, its value x LIP_MIRROR, near-mirror"""
    key = ("coping", mat.name, LIP_MIRROR, POL_FLAT)
    if key in _cache:
        return _cache[key]
    m = mat.copy()
    m.name = mat.name + "_coping"
    nt = m.node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bc = bs.inputs["Base Color"]
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Value"].default_value = LIP_MIRROR
    if bc.is_linked:
        nt.links.new(bc.links[0].from_socket, hsv.inputs["Color"])
    else:
        hsv.inputs["Color"].default_value = bc.default_value
    nt.links.new(hsv.outputs["Color"], bc)
    r = bs.inputs["Roughness"]
    for l_ in list(r.links):
        nt.links.remove(l_)
    r.default_value = 0.03
    bs.inputs["Coat Weight"].default_value = 1.0
    bs.inputs["Coat Roughness"].default_value = 0.02
    _flatten(nt, bs)
    _cache[key] = m
    return m


def polished(mat):
    """a polished copy of a wall material (cached by name)"""
    key = ("polish", mat.name, WALL_POLISH, WALL_ROUGH)
    if key in _cache:
        return _cache[key]
    m = mat.copy()
    m.name = mat.name + "_polished"
    nt = m.node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    r = bs.inputs["Roughness"]
    if r.is_linked:
        src = r.links[0].from_socket
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = WALL_ROUGH
        mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; mx.inputs[1].default_value = 0.03
        nt.links.new(src, mul.inputs[0]); nt.links.new(mul.outputs[0], mx.inputs[0]); nt.links.new(mx.outputs[0], r)
    else:
        r.default_value = max(0.03, r.default_value * WALL_ROUGH)
    bs.inputs["Coat Weight"].default_value = WALL_POLISH
    bs.inputs["Coat Roughness"].default_value = 0.035
    bs.inputs["Coat IOR"].default_value = 1.5
    _cache[key] = m
    return m


def floor_material(key, remap=None):
    if os.environ.get("LOOP_WORLDS"):      # the designed worlds (worlds.py's registry): a world's own floor
        import worlds
        wm = worlds.floor_keys().get(key)
        if wm is not None:
            return wm.floor_material(remap)
    if ("f", key, remap) in _cache:
        return _cache[("f", key, remap)]
    nt = NT("floor_" + key + (("_wall" + remap) if remap else ""), remap, turn=-C.THETA)   # into the pocket's frame
    o = nt.obj()
    if key == "marble":
        # polished white Carrara: soft clouds, thin grey veins, big slabs (4 x 4 modules) with hairline joints
        clouds = _noise(nt, o, 0.7, 5, 0.55, 0.3).outputs["Fac"]
        vn = _noise(nt, nt.obj(scale=(1.0, 0.45, 1.0), rot=(0, 0, math.radians(31))), 0.8, 7, 0.55, 0.9).outputs["Fac"]
        vein = nt.ramp(nt.math("ABSOLUTE", nt.math("SUBTRACT", vn, 0.5)),
                       [(0.0, (0.85, 0.85, 0.85)), (0.006, (0.45, 0.45, 0.45)), (0.035, (0, 0, 0))])
        vn2 = _noise(nt, nt.obj(scale=(0.6, 1.0, 1.0), rot=(0, 0, math.radians(-52))), 1.9, 6, 0.6, 0.7).outputs["Fac"]
        vein2 = nt.ramp(nt.math("ABSOLUTE", nt.math("SUBTRACT", vn2, 0.5)), [(0.0, (0.35, 0.35, 0.35)), (0.012, (0, 0, 0))])
        base = nt.ramp(clouds, [(0.3, srgb("#F3F0EB")), (0.7, srgb("#E6E3DF"))])
        col = nt.mix(vein, base, srgb("#9C9FA3"))
        col = nt.mix(vein2, col, srgb("#B4B0AB"))
        _, jf = nt.grid(MX * 4, MY * 4, 0.004)
        col = nt.mix(jf, col, srgb("#8B8780"))
        rough = nt.math("ADD", nt.math("MULTIPLY", jf, 0.5), nt.math("ADD", 0.07, nt.math("MULTIPLY", clouds, 0.06)))
        nt.set(Base_Color=col, Roughness=rough, Normal=nt.bump(nt.math("MULTIPLY", jf, -1.0), 0.6, 0.002))
        nt.bsdf.inputs["Specular IOR Level"].default_value = 1.0
        nt.bsdf.inputs["IOR"].default_value = 1.6
    elif key == "slate":
        # honed dark slate: 2x1 module tiles, running bond, soft cleft, slight sheen
        tile, jf = nt.grid(MX * 2, MY, 0.006, offset=0.5)
        cleft = _noise(nt, nt.obj(scale=(1.0, 2.6, 1.0)), 3.5, 7, 0.6, 0.8).outputs["Fac"]
        fine = _noise(nt, o, 60, 3, 0.6).outputs["Fac"]
        base = nt.ramp(nt.math("ADD", nt.math("MULTIPLY", nt.n("ShaderNodeSeparateColor", {"Color": tile}).outputs[0], 0.5),
                               nt.math("MULTIPLY", cleft, 0.5)),
                       [(0.2, srgb("#252B31")), (0.55, srgb("#333B42")), (0.9, srgb("#46505A"))] if not nt.remap else
                       # as a wall it stands in shade lit by sky only: lifted so the court's corners don't crush
                       [(0.2, srgb("#39424B")), (0.55, srgb("#4A555F")), (0.9, srgb("#5F6B77"))])
        col = nt.mix(jf, base, srgb("#15181B"))
        rough = nt.math("ADD", 0.30, nt.math("MULTIPLY", cleft, 0.22))
        h = nt.math("ADD", nt.math("MULTIPLY", cleft, 0.5), nt.math("ADD", nt.math("MULTIPLY", fine, 0.05),
                                                                    nt.math("MULTIPLY", jf, -1.5)))
        nt.set(Base_Color=col, Roughness=rough, Normal=nt.bump(h, 0.35, 0.004))
    elif key == "oak":
        # smoked oak planks laid along X, 1/4-module wide, staggered; long grain; satin lacquer
        plank, jf = nt.grid(MX * 3, MY / 3, 0.0025, offset=0.37)
        pr = nt.n("ShaderNodeSeparateColor", {"Color": plank}).outputs[0]
        grain = _noise(nt, nt.obj(scale=(0.9, 14.0, 1.0)), 4.0, 8, 0.65, 1.2).outputs["Fac"]
        ring = _noise(nt, nt.obj(scale=(0.35, 3.0, 1.0)), 2.2, 3, 0.5, 2.5).outputs["Fac"]
        tone = nt.math("ADD", nt.math("MULTIPLY", grain, 0.55), nt.math("ADD", nt.math("MULTIPLY", pr, 0.3),
                                                                        nt.math("MULTIPLY", ring, 0.25)))
        base = nt.ramp(tone, [(0.25, srgb("#3A2619")), (0.55, srgb("#5F4129")), (0.85, srgb("#7C5836"))] if not nt.remap else
                       [(0.25, srgb("#4B3323")), (0.55, srgb("#735136"))  , (0.85, srgb("#916A44"))])
        col = nt.mix(jf, base, srgb("#1B110B"))
        rough = nt.math("ADD", 0.22, nt.math("MULTIPLY", grain, 0.16))
        h = nt.math("ADD", nt.math("MULTIPLY", grain, 0.12), nt.math("MULTIPLY", jf, -1.0))
        nt.set(Base_Color=col, Roughness=rough, Normal=nt.bump(h, 0.5, 0.0025))
    elif key == "ceramic":
        # glazed checker: ivory / deep navy, pale grout, pillowed glaze
        # one tile = the pocket's footprint exactly: the pocket is a lifted tile
        tile, jf = nt.grid(MX * 2, MY * 2, 0.014)
        chk = nt.n("ShaderNodeTexChecker", {"Vector": nt.obj(scale=(0.5 / MX, 0.5 / MY, 1.0),
                                                              loc=(-0.5 * OX / MX, -0.5 * OY / MY, 0.3)),
                                            "Color1": (0, 0, 0, 1), "Color2": (1, 1, 1, 1), "Scale": 1.0}).outputs["Fac"]
        tr = nt.n("ShaderNodeSeparateColor", {"Color": tile}).outputs[0]
        wob = _noise(nt, o, 2.3, 2, 0.5).outputs["Fac"]
        ivory = nt.ramp(tr, [(0.0, srgb("#F1E9D6")), (1.0, srgb("#E7DCC4"))])
        navy = nt.ramp(tr, [(0.0, srgb("#1B2B40")), (1.0, srgb("#24384F"))])
        base = nt.mix(chk, navy, ivory)
        col = nt.mix(jf, base, srgb("#B9B2A2"))
        rough = nt.math("ADD", 0.05, nt.math("MULTIPLY", jf, 0.6))
        h = nt.math("ADD", nt.math("MULTIPLY", wob, 0.15), nt.math("MULTIPLY", jf, -1.0))
        nt.set(Base_Color=col, Roughness=rough, Normal=nt.bump(h, 0.55, 0.004))
        nt.bsdf.inputs["Coat Weight"].default_value = 0.5
        nt.bsdf.inputs["Coat Roughness"].default_value = 0.03
    elif key == "terrazzo":
        # cream cement with marble chips of three colours, ground flat and polished; brass divider strips
        def chips(scale, thresh, seed):
            v = nt.n("ShaderNodeTexVoronoi", {"Vector": nt.obj(loc=(seed, seed * 2.0, 0)), "Scale": scale,
                                              "Randomness": 1.0}, voronoi_dimensions="2D", feature="F1")
            d = nt.n("ShaderNodeTexVoronoi", {"Vector": nt.obj(loc=(seed, seed * 2.0, 0)), "Scale": scale,
                                              "Randomness": 1.0}, voronoi_dimensions="2D", feature="DISTANCE_TO_EDGE")
            cr = nt.n("ShaderNodeSeparateColor", {"Color": v.outputs["Color"]})
            pick = nt.math("LESS_THAN", cr.outputs[0], thresh)
            edge = nt.math("GREATER_THAN", d.outputs["Distance"], 0.09)
            return nt.math("MULTIPLY", pick, edge), cr.outputs[1]
        m1, h1 = chips(64, 0.30, 0.0)
        m2, h2 = chips(140, 0.45, 3.7)
        cement = nt.ramp(_noise(nt, o, 3, 4, 0.6).outputs["Fac"], [(0.3, srgb("#E9DFCE")), (0.7, srgb("#DDD1BD"))])
        pal1 = nt.ramp(h1, [(0.0, srgb("#D3B5A4")), (0.33, srgb("#D3B5A4")), (0.34, srgb("#B3B1AD")),
                            (0.6, srgb("#B3B1AD")), (0.61, srgb("#F4F1EA")), (0.8, srgb("#F4F1EA")),
                            (0.81, srgb("#C3C9BC")), (1.0, srgb("#C3C9BC"))], "CONSTANT")
        pal2 = nt.ramp(h2, [(0.0, srgb("#D1AE96")), (0.4, srgb("#D1AE96")), (0.41, srgb("#A29E98")),
                            (0.7, srgb("#A29E98")), (0.71, srgb("#F6F2EA")), (1.0, srgb("#F6F2EA"))], "CONSTANT")
        col = nt.mix(m2, cement, pal2)
        col = nt.mix(m1, col, pal1)
        _, jf = nt.grid(MX * 4, MY * 4, 0.006)
        col = nt.mix(jf, col, srgb("#B08D57"))
        nt.set(Base_Color=col, Roughness=nt.math("ADD", 0.10, nt.math("MULTIPLY", m1, -0.04)),
               Metallic=jf, Normal=nt.bump(nt.math("MULTIPLY", jf, 1.0), 0.2, 0.001))
    _cache[("f", key, remap)] = nt.mat
    return nt.mat


WALL_COLS = dict(marble=("#E4E0DA", "#CFCBC6", 0.25), slate=("#2A3036", "#3A434B", 0.45),
                 oak=("#4A3221", "#6B4A2E", 0.4), ceramic=("#D9D0BC", "#C4BBA8", 0.3),
                 terrazzo=("#E0D5C2", "#CFC3AE", 0.3))


def wall_material(key):
    """The cut edge of the floor: the same stone, honed, with faint horizontal bedding."""
    if ("w", key) in _cache:
        return _cache[("w", key)]
    nt = NT("wall_" + key)
    a, b, r = WALL_COLS[key]
    bed = _noise(nt, nt.obj(scale=(0.6, 0.6, 9.0)), 2.5, 6, 0.6, 0.5).outputs["Fac"]
    fine = _noise(nt, nt.obj(), 40, 3, 0.5).outputs["Fac"]
    col = nt.ramp(bed, [(0.3, srgb(a)), (0.7, srgb(b))])
    nt.set(Base_Color=col, Roughness=r,
           Normal=nt.bump(nt.math("ADD", bed, nt.math("MULTIPLY", fine, 0.2)), 0.25, 0.004))
    _cache[("w", key)] = nt.mat
    return nt.mat


def brass_material():
    if "brass" in _cache:
        return _cache["brass"]
    nt = NT("inlay_brass")
    brushed = _noise(nt, nt.obj(scale=(60.0, 60.0, 4.0)), 3.0, 3, 0.5).outputs["Fac"]
    nt.set(Base_Color=srgb("#C8A45A"), Metallic=1.0,
           Roughness=nt.math("ADD", 0.22, nt.math("MULTIPLY", brushed, 0.18)))
    _cache["brass"] = nt.mat
    return nt.mat


def build_court(st, parent, name, outer=None, cap=False):
    """Floor ring of station st in level units with the pocket cut in it, chamfered rim and the pocket's walls.
    outer: (x0, x1, y0, y1) of the slab (default: this level's own court footprint, slightly oversized so it tucks
    under the parent's pocket walls). cap=True closes the pocket's bottom with the next floor's material."""
    key = C.FLOOR_KEYS[st % C.N_STATIONS]
    if os.environ.get("LOOP_WORLDS"):      # the designed worlds: this station's world has its own floor
        import worlds
        wm = worlds.world_module(st)
        if wm is not None:
            key = wm.FLOOR_KEY
    Z = C.Z_FLOOR
    Zb = C.Z_FLOOR / C.SCALE
    ch = 0.006
    x0, x1, y0, y1 = outer or (-C.COURT_HALF_W, C.COURT_HALF_W, -C.COURT_FRONT, C.WALL_BACK)
    hx0, hx1, hy0, hy1 = C.POCKET_X0, C.POCKET_X1, C.POCKET_Y0, C.POCKET_Y1
    bm = bmesh.new()

    def rect(ax0, ax1, ay0, ay1, z):
        return [bm.verts.new((ax0, ay0, z)), bm.verts.new((ax1, ay0, z)), bm.verts.new((ax1, ay1, z)),
                bm.verts.new((ax0, ay1, z))]
    tw = 0.014                                      # inlaid brass frame round the pocket, flush with the floor
    O = rect(x0, x1, y0, y1, Z)
    bw = LIP_BAND if WALL_POLISH > 0 else 0.0
    Tb = rect(hx0 - ch - tw - bw, hx1 + ch + tw + bw, hy0 - ch - tw - bw, hy1 + ch + tw + bw, Z) if bw > 0 else None
    T0 = rect(hx0 - ch - tw, hx1 + ch + tw, hy0 - ch - tw, hy1 + ch + tw, Z)
    I1 = rect(hx0 - ch, hx1 + ch, hy0 - ch, hy1 + ch, Z)
    I2 = rect(hx0, hx1, hy0, hy1, Z - ch)
    I3 = rect(hx0, hx1, hy0, hy1, Zb - 0.002)
    if abs(C.THETA) > 1e-9:       # camera B's loop: the pocket (the court below) lies turned by THETA about the origin
        import math as _m
        c_, s_ = _m.cos(C.THETA), _m.sin(C.THETA)
        for ring in (T0, I1, I2, I3) + ((Tb,) if Tb else ()):
            for v in ring:
                v.co.x, v.co.y = c_ * v.co.x - s_ * v.co.y, s_ * v.co.x + c_ * v.co.y
    _F = getattr(C, "LAYOUT_F", (0.0, 0.0))
    if abs(_F[0]) + abs(_F[1]) > 1e-12:          # the 9:16's own set: the pocket lies about the fixed point
        for ring in (T0, I1, I2, I3) + ((Tb,) if Tb else ()):
            for v in ring:
                v.co.x += _F[0]
                v.co.y += _F[1]
        assert getattr(C, "KERB_H", 0.0) == 0 and getattr(C, "RAIL_H", 0.0) == 0, "kerb / rails are not turned"
    for i in range(4):
        j = (i + 1) % 4
        if Tb:                                     # revision 4: the polished band round the opening (slot 5)
            bm.faces.new((O[i], O[j], Tb[j], Tb[i])).material_index = 0
            bm.faces.new((Tb[i], Tb[j], T0[j], T0[i])).material_index = 5
        else:
            bm.faces.new((O[i], O[j], T0[j], T0[i])).material_index = 0
        bm.faces.new((T0[i], T0[j], I1[j], I1[i])).material_index = 4
        bm.faces.new((I1[i], I1[j], I2[j], I2[i])).material_index = 4
        bm.faces.new((I2[i], I2[j], I3[j], I3[i])).material_index = 1 + (i % 2)
    if cap:
        f = bm.faces.new((I3[0], I3[1], I3[2], I3[3]))
        f.material_index = 3
    # v3: the kerb on the pocket's back edge, with the gate over the next mold's mouth (common.KERB_*, GATE_HALF)
    kh, kt, gh = getattr(C, "KERB_H", 0.0), getattr(C, "KERB_T", 0.006), getattr(C, "GATE_HALF", 0.05)
    if kh > 0:
        for xa, xb in ((hx0 - ch - tw, -gh), (gh, hx1 + ch + tw)):
            ya, yb, za, zb = hy1 - 0.0008, hy1 + kt, Z - 0.002, Z + kh
            v = [bm.verts.new(p) for p in ((xa, ya, za), (xb, ya, za), (xb, yb, za), (xa, yb, za),
                                           (xa, ya, zb), (xb, ya, zb), (xb, yb, zb), (xa, yb, zb))]
            for q in ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                bm.faces.new([v[i] for i in q]).material_index = 4
    # v3: the funnel's two rails (common.FUNNEL_*, RAIL_*): low brass bars from the V's mouth to the edge
    rh = getattr(C, "RAIL_H", 0.0)
    if rh > 0:
        import math as _m
        rt, ft, fm, fl = C.RAIL_T, C.FUNNEL_THROAT, C.FUNNEL_MOUTH, C.FUNNEL_LEN
        for sgn in (-1.0, 1.0):
            ax, ay = sgn * ft, hy1 + ch
            bx, by = sgn * fm, hy1 + ch + fl
            L_ = _m.hypot(bx - ax, by - ay)
            ux, uy = (bx - ax) / L_, (by - ay) / L_
            nx_, ny_ = -uy * rt * 0.5, ux * rt * 0.5
            ax, ay = ax - ux * 0.004, ay - uy * 0.004          # the rail's end stands on the chamfer
            base = [(ax - nx_, ay - ny_), (bx - nx_, by - ny_), (bx + nx_, by + ny_), (ax + nx_, ay + ny_)]
            v = [bm.verts.new((x_, y_, Z - 0.002)) for x_, y_ in base] + \
                [bm.verts.new((x_, y_, Z + rh)) for x_, y_ in base]
            for q in ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                bm.faces.new([v[i] for i in q]).material_index = 4
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(floor_material(key))
    wx, wy = floor_material(key, "XZ"), floor_material(key, "YZ")
    if WALL_POLISH > 0:                    # revision 4: the pocket's walls polished (--set wall_polish=<coat>)
        wx, wy = (dark_polished(wx), dark_polished(wy)) if WALL_DARK > 0 else (polished(wx), polished(wy))
    me.materials.append(wx)
    me.materials.append(wy)
    me.materials.append(floor_material(C.FLOOR_KEYS[(st + 1) % C.N_STATIONS]))   # slot 3: cap (innermost level only)
    me.materials.append(brass_material())
    if bw > 0:                                                  # slot 5: the lip band (or the mirror coping)
        me.materials.append(mirror_coping(floor_material(key)) if LIP_MIRROR > 0 else polished(floor_material(key)))
    ob = bpy.data.objects.new(name, me)
    ob.parent = parent
    bpy.context.scene.collection.objects.link(ob)
    return ob
