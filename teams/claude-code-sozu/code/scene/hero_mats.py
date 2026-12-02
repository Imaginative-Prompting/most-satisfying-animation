"""Materials for the hero, all procedural (no image textures): aged and green bamboo, end grain, palm cord, the
striking stone, and the pond water with its travelling rings."""
import bpy, json, math, os
import hero_params as P

HERE = os.path.dirname(os.path.abspath(__file__))


def srgb(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [(x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (lin[0], lin[1], lin[2], a)


class NT:
    """A thin wrapper to write node trees compactly."""

    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.t = self.mat.node_tree
        self.t.nodes.clear()
        self.x = 0

    def new(self, typ, **kw):
        n = self.t.nodes.new(typ)
        self.x += 30
        n.location = (self.x, -(self.x % 600))
        for k, v in kw.items():
            if k.startswith("in_"):
                key = k[3:]
                key = int(key) if key.isdigit() else key.replace("_", " ")
                sock = n.inputs[key]
                if hasattr(v, "is_output"):
                    self.t.links.new(v, sock)
                else:
                    sock.default_value = v
            else:
                setattr(n, k, v)
        return n

    def link(self, a, b):
        self.t.links.new(a, b)

    def m(self, op, a, b=None, c=None, clamp=False):
        n = self.t.nodes.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if hasattr(v, "is_output"):
                self.t.links.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        n = self.t.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend
        n.clamp_factor = True
        for sock, v in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
            if hasattr(v, "is_output"):
                self.t.links.new(v, sock)
            else:
                sock.default_value = v
        return n.outputs[2]

    def ramp(self, fac, stops, interp="LINEAR"):
        n = self.t.nodes.new("ShaderNodeValToRGB")
        cr = n.color_ramp
        cr.interpolation = interp
        while len(cr.elements) < len(stops):
            cr.elements.new(0.5)
        for e, (pos, col) in zip(cr.elements, stops):
            e.position = pos
            e.color = col if len(col) == 4 else (col[0], col[1], col[2], 1.0)
        self.t.links.new(fac, n.inputs[0])
        return n.outputs[0]

    def noise(self, vec, scale, detail=3.0, rough=0.55, dim="3D", w=None):
        n = self.t.nodes.new("ShaderNodeTexNoise")
        n.noise_dimensions = dim
        self.t.links.new(vec, n.inputs["Vector"])
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        if w is not None:
            self.t.links.new(w, n.inputs["W"])
        return n.outputs[0]

    def mapping(self, vec, scale=(1, 1, 1), loc=(0, 0, 0), rot=(0, 0, 0)):
        n = self.t.nodes.new("ShaderNodeMapping")
        self.t.links.new(vec, n.inputs["Vector"])
        n.inputs["Scale"].default_value = scale
        n.inputs["Location"].default_value = loc
        n.inputs["Rotation"].default_value = rot
        return n.outputs[0]

    def out(self, shader):
        o = self.t.nodes.new("ShaderNodeOutputMaterial")
        self.t.links.new(shader, o.inputs["Surface"])
        return o


def grey(name, v=0.6):
    nt = NT(name)
    b = nt.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (v, v, v, 1)
    b.inputs["Roughness"].default_value = 0.6
    nt.out(b.outputs[0])
    return nt.mat


# ----------------------------------------------------------------------------- bamboo
def bamboo(name, c_dark, c_mid, c_pale, c_node, c_weather, weather=0.25, wet_from=None, rough=0.40, coat=0.35,
           speck=0.6, underside=0.0, seed=0.0):
    """Bamboo skin. The culm runs along object X: fibres are long in X, fine around. Old bamboo is not one colour:
    sun-bleached streaks, grey weathering, a dark line and a pale waxy bloom at every node, drip stains below the
    nodes, mould specks, fine scratches, and a damp, greener underside."""
    nt = NT(name)
    tc = nt.new("ShaderNodeTexCoord")
    obj = nt.mapping(tc.outputs["Object"], (1, 1, 1), loc=(seed, seed * 0.37, seed * 0.73))
    fib = nt.noise(nt.mapping(obj, (3.0, 140, 140)), 1.0, 5.0, 0.6)
    fib2 = nt.noise(nt.mapping(obj, (0.35, 26, 26), loc=(3, 1, 7)), 1.0, 3.0, 0.5)
    stain = nt.noise(nt.mapping(obj, (0.9, 9, 9), loc=(5, 8, 1)), 1.0, 4.0, 0.65)
    patch = nt.noise(nt.mapping(obj, (1.6, 5, 5), loc=(11, 3, 2)), 1.0, 4.0, 0.6)
    patch2 = nt.noise(nt.mapping(obj, (2.5, 9, 9), loc=(1, 13, 5)), 1.0, 3.0, 0.6)
    spk = nt.noise(nt.mapping(obj, (60, 60, 60)), 1.0, 2.0, 0.5)
    scr = nt.noise(nt.mapping(obj, (2.2, 260, 260), loc=(9, 2, 4)), 1.0, 1.0, 0.5)
    att = nt.new("ShaderNodeAttribute", attribute_name="node")
    nd = att.outputs[2]
    att2 = nt.new("ShaderNodeAttribute", attribute_name="bloom")
    bloom = att2.outputs[2]
    base = nt.ramp(patch, [(0.22, c_dark), (0.5, c_mid), (0.8, c_pale)])
    base = nt.mix(nt.m("MULTIPLY", nt.ramp(fib2, [(0.32, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), 0.72), base, c_dark)
    base = nt.mix(nt.m("MULTIPLY", nt.m("SUBTRACT", fib, 0.45, clamp=True), 0.9), base, c_pale)   # fine pale fibres
    wmask = nt.ramp(patch2, [(0.46, (0, 0, 0, 1)), (0.72, (1, 1, 1, 1))])
    base = nt.mix(nt.m("MULTIPLY", wmask, weather), base, c_weather)                               # grey weathering
    smask = nt.ramp(spk, [(0.69, (0, 0, 0, 1)), (0.74, (1, 1, 1, 1))])
    base = nt.mix(nt.m("MULTIPLY", smask, speck), base, srgb("#2B2416"))                            # mould specks
    # drip stains hanging under each node, and the pale waxy bloom
    drip = nt.m("MULTIPLY", bloom, nt.ramp(stain, [(0.35, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]))
    base = nt.mix(nt.m("MULTIPLY", drip, 0.5), base, c_node)
    base = nt.mix(nt.m("MULTIPLY", nt.m("MULTIPLY", bloom, bloom), 0.30), base, srgb("#D9D2B4"))
    line = nt.m("POWER", nd, 2.2)
    base = nt.mix(nt.m("MULTIPLY", line, 0.92), base, c_node)                                       # the node line
    sline = nt.ramp(scr, [(0.76, (0, 0, 0, 1)), (0.80, (1, 1, 1, 1))])
    base = nt.mix(nt.m("MULTIPLY", sline, 0.22), base, c_pale)                                      # fine scratches
    rgh = nt.m("ADD", nt.m("MULTIPLY", nd, 0.2), nt.m("ADD", nt.m("MULTIPLY", patch2, 0.22),
               nt.m("ADD", nt.m("MULTIPLY", fib, 0.10), rough - 0.14)))
    sep = nt.new("ShaderNodeSeparateXYZ")
    nt.link(tc.outputs["Object"], sep.inputs[0])
    if underside > 0:
        low = nt.m("MULTIPLY", nt.m("SUBTRACT", 0.004, sep.outputs[2]), 30.0, clamp=True)
        low = nt.m("MULTIPLY", low, nt.m("ADD", nt.m("MULTIPLY", stain, 0.9), 0.3), clamp=True)
        base = nt.mix(nt.m("MULTIPLY", low, underside), base, srgb("#4E5230"))
    b = nt.new("ShaderNodeBsdfPrincipled")
    if wet_from is not None:
        wet = nt.m("MULTIPLY", nt.m("SUBTRACT", sep.outputs[0], wet_from), 1.0 / 0.16, clamp=True)
        wet = nt.m("MULTIPLY", wet, nt.m("ADD", nt.m("MULTIPLY", patch, 0.6), 0.55), clamp=True)
        base = nt.mix(nt.m("MULTIPLY", wet, 0.5), base, (0.03, 0.022, 0.01, 1), "MIX")
        rgh = nt.m("SUBTRACT", rgh, nt.m("MULTIPLY", wet, 0.2), clamp=True)
    nt.link(base, b.inputs["Base Color"])
    nt.link(rgh, b.inputs["Roughness"])
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.2
    bump = nt.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.0008
    nt.link(nt.m("ADD", nt.m("ADD", nt.m("ADD", fib, nt.m("MULTIPLY", fib2, 0.8)), nt.m("MULTIPLY", smask, -0.5)),
                 nt.m("MULTIPLY", sline, -0.6)), bump.inputs["Height"])
    nt.link(bump.outputs[0], b.inputs["Normal"])
    nt.out(b.outputs[0])
    return nt.mat


def bamboo_inner():
    nt = NT("Bamboo_Inner")
    tc = nt.new("ShaderNodeTexCoord")
    n = nt.noise(nt.mapping(tc.outputs["Object"], (4, 60, 60)), 1.0, 3.0, 0.6)
    col = nt.ramp(n, [(0.3, srgb("#3B2C17")), (0.7, srgb("#6E5630"))])
    b = nt.new("ShaderNodeBsdfPrincipled")
    nt.link(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.28   # it is wet in there
    b.inputs["Coat Weight"].default_value = 0.5
    b.inputs["Coat Roughness"].default_value = 0.1
    nt.out(b.outputs[0])
    return nt.mat


def bamboo_end():
    """Cut end grain: pale, matte, dotted with vascular bundles."""
    nt = NT("Bamboo_EndGrain")
    tc = nt.new("ShaderNodeTexCoord")
    v = nt.new("ShaderNodeTexVoronoi")
    nt.link(tc.outputs["Object"], v.inputs["Vector"])
    v.inputs["Scale"].default_value = 900.0
    dots = nt.ramp(v.outputs[0], [(0.10, (1, 1, 1, 1)), (0.30, (0, 0, 0, 1))])
    n = nt.noise(tc.outputs["Object"], 25.0, 3.0, 0.6)
    col = nt.ramp(n, [(0.3, srgb("#B89A5E")), (0.7, srgb("#DEC78C"))])
    col = nt.mix(nt.m("MULTIPLY", dots, 0.55), col, srgb("#6B5226"))
    b = nt.new("ShaderNodeBsdfPrincipled")
    nt.link(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.62
    nt.out(b.outputs[0])
    return nt.mat


def cord():
    nt = NT("PalmCord")
    tc = nt.new("ShaderNodeTexCoord")
    n = nt.noise(tc.outputs["Object"], 900.0, 3.0, 0.7)
    col = nt.ramp(n, [(0.3, srgb("#0E0C0A")), (0.75, srgb("#2A221A"))])
    b = nt.new("ShaderNodeBsdfPrincipled")
    nt.link(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.85
    b.inputs["Sheen Weight"].default_value = 0.4
    bump = nt.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.8
    bump.inputs["Distance"].default_value = 0.0004
    nt.link(n, bump.inputs["Height"])
    nt.link(bump.outputs[0], b.inputs["Normal"])
    nt.out(b.outputs[0])
    return nt.mat


# ----------------------------------------------------------------------------- stone
def stone():
    """The striking stone: a dark granite garden rock. Mottled, flecked with mica, lichen on the shoulders, moss
    climbing from the ground, the top worn smooth and a little damp where the tail lands."""
    nt = NT("StrikeStone")
    tc = nt.new("ShaderNodeTexCoord")
    geo = nt.new("ShaderNodeNewGeometry")
    obj = tc.outputs["Object"]
    big = nt.noise(obj, 5.0, 6.0, 0.65)
    mid = nt.noise(nt.mapping(obj, (1, 1, 1), loc=(7, 1, 3)), 19.0, 5.0, 0.7)
    fine = nt.noise(obj, 70.0, 5.0, 0.7)
    grit = nt.noise(obj, 170.0, 2.0, 0.6)   # nothing finer than a few pixels: sub-pixel grit under a grazing sun shimmers
    col = nt.ramp(big, [(0.25, srgb("#202326")), (0.5, srgb("#3B4045")), (0.76, srgb("#63686B"))])
    col = nt.mix(nt.m("MULTIPLY", nt.ramp(mid, [(0.4, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), 0.45), col, srgb("#4C4A45"))
    flk = nt.new("ShaderNodeTexVoronoi")
    nt.link(obj, flk.inputs["Vector"])
    flk.inputs["Scale"].default_value = 240.0
    fl = nt.ramp(flk.outputs[0], [(0.08, (1, 1, 1, 1)), (0.2, (0, 0, 0, 1))])
    col = nt.mix(nt.m("MULTIPLY", nt.m("MULTIPLY", fl, grit), 0.9), col, srgb("#A9ADAA"))    # pale mineral flecks
    col = nt.mix(nt.m("MULTIPLY", nt.ramp(grit, [(0.62, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), 0.5), col, srgb("#14171A"))
    vor = nt.new("ShaderNodeTexVoronoi")
    nt.link(nt.mapping(obj, (1, 1, 1), loc=(4, 2, 9)), vor.inputs["Vector"])
    vor.inputs["Scale"].default_value = 34.0
    lich = nt.m("MULTIPLY", nt.ramp(vor.outputs[0], [(0.10, (1, 1, 1, 1)), (0.24, (0, 0, 0, 1))]),
                nt.ramp(mid, [(0.45, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))]))
    lich = nt.m("MULTIPLY", lich, nt.ramp(fine, [(0.35, (0.4, 0.4, 0.4, 1)), (0.6, (1, 1, 1, 1))]))
    col = nt.mix(nt.m("MULTIPLY", lich, 0.5), col, srgb("#8E9684"))
    sep = nt.new("ShaderNodeSeparateXYZ")
    nt.link(geo.outputs["Position"], sep.inputs[0])
    hgt = nt.m("SUBTRACT", 0.215, sep.outputs[2])
    moss = nt.m("ADD", nt.m("MULTIPLY", hgt, 10.0), nt.m("MULTIPLY", nt.m("SUBTRACT", big, 0.5), 2.2), clamp=True)
    moss = nt.ramp(moss, [(0.35, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))])
    mossc = nt.ramp(fine, [(0.3, srgb("#1F3214")), (0.7, srgb("#4F6E2C"))])
    col = nt.mix(moss, col, mossc)
    b = nt.new("ShaderNodeBsdfPrincipled")
    nt.link(col, b.inputs["Base Color"])
    top = nt.m("MULTIPLY", nt.m("SUBTRACT", sep.outputs[2], P.STONE_TOP - 0.03), 30.0, clamp=True)
    rgh = nt.m("SUBTRACT", nt.m("ADD", 0.62, nt.m("MULTIPLY", moss, 0.3)),
               nt.m("ADD", nt.m("MULTIPLY", top, 0.12), nt.m("MULTIPLY", nt.m("SUBTRACT", mid, 0.5), 0.16)))
    nt.link(rgh, b.inputs["Roughness"])
    bump = nt.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.7
    bump.inputs["Distance"].default_value = 0.006
    h = nt.m("ADD", nt.m("MULTIPLY", mid, 0.85), nt.m("ADD", nt.m("MULTIPLY", fine, 0.2), nt.m("MULTIPLY", moss, 0.6)))
    nt.link(h, bump.inputs["Height"])
    nt.link(bump.outputs[0], b.inputs["Normal"])
    nt.out(b.outputs[0])
    return nt.mat


# ----------------------------------------------------------------------------- water
RING_C = 0.27       # m/s, speed the ring packet travels out
RING_K = 2 * math.pi / 0.062   # crest spacing 6.2 cm
RING_TAU = 2.3      # s, how long a ring train lives


def water(stage="full"):
    """The pond: a dark mirror. Rings are analytic wave packets from each impact, periodic in the loop."""
    nt = NT("PondWater")
    mat = nt.mat
    T = P.T_LOOP
    time = nt.new("ShaderNodeValue")
    time.name = "TIME"
    time.label = "loop time (s), keyed"
    time.outputs[0].default_value = 0.0
    geo = nt.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    imp_path = os.path.join(HERE, "cache", "impulses.json")
    imps = json.load(open(imp_path)) if os.path.exists(imp_path) else []
    height = None
    agit = None
    energy = None
    for im in imps:
        dt = nt.m("MODULO", nt.m("ADD", time.outputs[0], T - im["t0"]), T)
        dist = nt.new("ShaderNodeVectorMath", operation="DISTANCE")
        nt.link(pos, dist.inputs[0])
        dist.inputs[1].default_value = (im["x"], im["y"], 0.0)
        r = dist.outputs["Value"]
        a = nt.m("SUBTRACT", r, nt.m("MULTIPLY", dt, im.get("c", RING_C)))
        wave = nt.m("SINE", nt.m("MULTIPLY", a, im.get("k", RING_K)))
        w = nt.m("ADD", nt.m("MULTIPLY", dt, im.get("w1", 0.045)), im.get("w0", 0.05))
        g = nt.m("DIVIDE", a, w)
        env = nt.m("EXPONENT", nt.m("MULTIPLY", nt.m("MULTIPLY", g, g), -1.0))
        life = nt.m("MULTIPLY", nt.m("MINIMUM", nt.m("MULTIPLY", dt, 12.0), 1.0),
                    nt.m("EXPONENT", nt.m("MULTIPLY", dt, -1.0 / im.get("tau", RING_TAU))))
        geo_f = nt.m("DIVIDE", im["amp"], nt.m("ADD", nt.m("MULTIPLY", r, 3.0), 1.0))
        eg = nt.m("MULTIPLY", env, nt.m("MULTIPLY", life, geo_f))      # how much wave is here, without its sign
        h = nt.m("MULTIPLY", wave, eg)
        height = h if height is None else nt.m("ADD", height, h)
        energy = eg if energy is None else nt.m("ADD", energy, eg)
        if im.get("foam", 0) > 0:
            near = nt.m("EXPONENT", nt.m("MULTIPLY", nt.m("MULTIPLY", r, r), -1.0 / (im.get("fr", 0.085) ** 2)))
            win = nt.m("MULTIPLY", nt.m("MINIMUM", nt.m("MULTIPLY", dt, 14.0), 1.0),
                       nt.m("EXPONENT", nt.m("MULTIPLY", dt, -1.0 / im.get("ft", 0.42))))
            s = nt.m("MULTIPLY", nt.m("MULTIPLY", near, win), im["foam"])
            agit = s if agit is None else nt.m("ADD", agit, s)
    # A dark pond is mostly mirror: depth colour underneath, a clean gloss on top, more mirror at grazing angles.
    b = nt.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = srgb("#0C1714")
    b.inputs["Roughness"].default_value = 0.6
    b.inputs["Specular IOR Level"].default_value = 0.0
    gl = nt.new("ShaderNodeBsdfGlossy")
    gl.inputs["Color"].default_value = (1, 1, 1, 1)
    gl.inputs["Roughness"].default_value = 0.012
    lw = nt.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.72
    mir = nt.m("ADD", nt.m("MULTIPLY", lw.outputs["Fresnel"], 0.72), 0.26, clamp=True)
    base_mix = nt.new("ShaderNodeMixShader")
    nt.link(mir, base_mix.inputs[0])
    nt.link(b.outputs[0], base_mix.inputs[1])
    nt.link(gl.outputs[0], base_mix.inputs[2])
    shader = base_mix.outputs[0]
    if height is not None:
        if agit is not None:
            # churned water under the pour: small chop, and a little white. The noise's Scale also scales its W
            # (time) axis, so W is divided by the scale: before that every bubble was re-rolled on every frame.
            chop = nt.noise(nt.mapping(pos, (1, 1, 1)), 55.0, 2.0, 0.6, dim="4D", w=nt.m("MULTIPLY", time.outputs[0], 1.6 / 55.0))
            height = nt.m("ADD", height, nt.m("MULTIPLY", nt.m("SUBTRACT", chop, 0.5),
                                              nt.m("MULTIPLY", nt.m("MINIMUM", agit, 1.5), 0.0045)))
        bump = nt.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 1.0
        bump.inputs["Distance"].default_value = 1.0
        nt.link(height, bump.inputs["Height"])
        nt.link(bump.outputs[0], b.inputs["Normal"])
        nt.link(bump.outputs[0], gl.inputs["Normal"])
        nt.link(bump.outputs[0], lw.inputs["Normal"])
        # Steep young rings swing the mirrored sky past each pixel faster than a frame can follow: they buzzed
        # (g's flip-rate map). Churned water is not a clean mirror anyway: where the waves are tall the gloss
        # softens, and it clears back to glass as they flatten.
        # (Tried: softening the gloss where the waves are tall, to stop the young rings strobing. Thrown away: facing
        #  the low sun, rough water lights up as one broad glare cut by the posts' shadows. The mirror stays a
        #  mirror; the rings are made lower instead, so the sky swings less.)
        rough = nt.m("ADD", nt.m("MINIMUM", nt.m("MULTIPLY", energy, 0.0), 0.0), 0.012)
        nt.link(rough, gl.inputs["Roughness"])
        if agit is not None:
            foamn = nt.noise(nt.mapping(pos, (1, 1, 1)), 210.0, 2.0, 0.55, dim="4D", w=nt.m("MULTIPLY", time.outputs[0], 1.8 / 210.0))
            foamb = nt.noise(nt.mapping(pos, (1, 1, 1)), 38.0, 2.0, 0.6, dim="4D", w=nt.m("MULTIPLY", time.outputs[0], 0.9 / 38.0))
            dens = nt.m("MULTIPLY", nt.m("MINIMUM", agit, 1.3), nt.m("ADD", nt.m("MULTIPLY", foamb, 0.9), 0.1))
            fmask = nt.m("MULTIPLY", nt.m("SUBTRACT", nt.m("ADD", foamn, nt.m("MULTIPLY", dens, 0.5)), 0.86), 9.0, clamp=True)
            fb = nt.new("ShaderNodeBsdfPrincipled")
            fb.inputs["Base Color"].default_value = (0.86, 0.9, 0.88, 1)
            fb.inputs["Roughness"].default_value = 0.35
            nt.link(bump.outputs[0], fb.inputs["Normal"])
            mx = nt.new("ShaderNodeMixShader")
            nt.link(nt.m("MULTIPLY", fmask, 0.7), mx.inputs[0])
            nt.link(base_mix.outputs[0], mx.inputs[1])
            nt.link(fb.outputs[0], mx.inputs[2])
            shader = mx.outputs[0]
    nt.out(shader)
    # key the loop time: 0 s at frame 0, T at frame N, straight line (no drivers, nothing to auto-run)
    v = time.outputs[0]
    v.default_value = 0.0
    v.keyframe_insert("default_value", frame=0)
    v.default_value = T
    v.keyframe_insert("default_value", frame=P.N_FRAMES)
    linearize(nt.t.animation_data)
    return mat


def linearize(ad, extrap=True):
    """Make every F-curve of an animation-data block linear (works with Blender 5 layered actions)."""
    if not ad or not ad.action:
        return
    act = ad.action
    curves = []
    try:
        for layer in act.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    curves += list(bag.fcurves)
    except Exception:
        curves = list(getattr(act, "fcurves", []))
    for fc in curves:
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
        fc.extrapolation = "LINEAR" if extrap else "CONSTANT"


def water_stream(name="FallingWater", edge_gain=0.7, edge_base=0.16, edge_pow=1.3):
    """Water in the air: the thread and the pour. Clear in the middle with a mirror sheen that grows toward the
    edges, and bright along its silhouette, where a stream is a stack of small facets that carry the light.
    Alpha-blended, not dithered: the dithered glass version rendered as a frosted rod with a stipple on it.
    The light it carries is two plain diffuse lobes, one facing the lens and one facing away, so it glows whether
    the sun is in front or behind (EEVEE's own Translucent BSDF is sampled at random and would crawl)."""
    nt = NT(name)
    clear = nt.new("ShaderNodeBsdfTransparent")
    clear.inputs["Color"].default_value = (0.97, 0.99, 1.0, 1)
    gl = nt.new("ShaderNodeBsdfGlossy")
    gl.inputs["Color"].default_value = (1, 1, 1, 1)
    gl.inputs["Roughness"].default_value = 0.03
    fr = nt.new("ShaderNodeLayerWeight")
    fr.inputs["Blend"].default_value = 0.42
    body = nt.new("ShaderNodeMixShader")
    nt.link(fr.outputs["Fresnel"], body.inputs[0])
    nt.link(clear.outputs[0], body.inputs[1])
    nt.link(gl.outputs[0], body.inputs[2])
    geo = nt.new("ShaderNodeNewGeometry")
    flip = nt.new("ShaderNodeVectorMath", operation="SCALE")
    nt.link(geo.outputs["Normal"], flip.inputs[0])
    flip.inputs["Scale"].default_value = -1.0
    d_front = nt.new("ShaderNodeBsdfDiffuse")
    d_front.inputs["Color"].default_value = (0.9, 0.94, 0.95, 1)
    d_back = nt.new("ShaderNodeBsdfDiffuse")
    d_back.inputs["Color"].default_value = (0.9, 0.94, 0.95, 1)
    nt.link(flip.outputs["Vector"], d_back.inputs["Normal"])
    carry = nt.new("ShaderNodeMixShader")
    carry.inputs[0].default_value = 0.6
    nt.link(d_front.outputs[0], carry.inputs[1])
    nt.link(d_back.outputs[0], carry.inputs[2])
    lw = nt.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    edge = nt.m("ADD", nt.m("MULTIPLY", nt.m("POWER", lw.outputs["Facing"], edge_pow), edge_gain, clamp=True), edge_base)
    mx = nt.new("ShaderNodeMixShader")
    nt.link(edge, mx.inputs[0])
    nt.link(body.outputs[0], mx.inputs[1])
    nt.link(carry.outputs[0], mx.inputs[2])
    nt.out(mx.outputs[0])
    nt.mat.surface_render_method = "BLENDED"
    try:
        nt.mat.use_transparency_overlap = False
        nt.mat.use_transparent_shadow = True
    except Exception:
        pass
    return nt.mat


def make_all(stage="full"):
    if stage == "model":
        keys = ["bamboo", "bamboo_post", "bamboo_green", "bamboo_in", "bamboo_end", "axle", "cord", "stone"]
        m = {k: grey("Grey_" + k, 0.62 if "bamboo" in k else 0.4) for k in keys}
        w = grey("Grey_water", 0.25)
        m["water"] = w
        m["stream"] = grey("Grey_stream", 0.8)
        m["bead"] = m["stream"]
        return m
    return {
        "bamboo": bamboo("Bamboo_Aged", srgb("#5F4620"), srgb("#A07E3C"), srgb("#D2B872"), srgb("#2E1F0E"),
                         srgb("#7E7A5E"), weather=0.42, wet_from=0.30, underside=0.5, rough=0.36, coat=0.5, seed=0.0),
        "bamboo_post": bamboo("Bamboo_Post", srgb("#523E1E"), srgb("#8C7038"), srgb("#BFA668"), srgb("#291C0C"),
                              srgb("#77745A"), weather=0.5, rough=0.44, coat=0.3, seed=3.1),
        "bamboo_green": bamboo("Bamboo_Green", srgb("#4A5626"), srgb("#7C8742"), srgb("#B0A96A"), srgb("#35301A"),
                               srgb("#9C9472"), weather=0.5, rough=0.4, coat=0.35, speck=0.55, seed=6.2),
        "axle": bamboo("Bamboo_Dark", srgb("#3A2A14"), srgb("#5A4220"), srgb("#7A5E30"), srgb("#22170B"),
                       srgb("#4A4630"), weather=0.15, rough=0.5, coat=0.15, seed=9.4),
        "bamboo_in": bamboo_inner(),
        "bamboo_end": bamboo_end(),
        "cord": cord(),
        "stone": stone(),
        "water": water(stage),
        "stream": water_stream(),
        # drops are a few pixels across: they need more body than the rope to be seen at all
        "bead": water_stream("WaterBead", edge_gain=0.45, edge_base=0.42, edge_pow=1.0),
    }
