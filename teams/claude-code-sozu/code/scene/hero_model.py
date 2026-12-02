"""The modelled hero: bamboo tube with its oblique mouth, posts, axle, cord lashings, the spout, the striking stone,
the pond water (with ring shader) and the cameras. Called by hero_build.py."""
import bpy, bmesh, json, math, os, random
from mathutils import Vector, Matrix, noise
import hero_params as P
import hero_motion as M
import hero_mats as MT

HERE = os.path.dirname(os.path.abspath(__file__))


def obj_from_bm(name, bm, coll):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


# ----------------------------------------------------------------------------- bamboo
def bamboo(name, coll, x0, x1, R, nodes, mats, seg=48, step=0.0025, cut1=None, cap0=True, cap1=False,
           wall=0.006, taper=0.0, seed=0, hollow=True):
    """A bamboo culm along local +X from x0 to x1. nodes: x positions of the rings.
    cut1 = (point, normal): oblique cut at the far end (keeps the side the normal points away from).
    cap0/cap1: end closed just past a node, with the shallow cup of a cut culm."""
    rnd = random.Random(seed)
    bm = bmesh.new()
    lay = bm.verts.layers.float.new("node")
    lay2 = bm.verts.layers.float.new("bloom")
    n = max(8, int(round((x1 - x0) / step)))
    xs = [x0 + (x1 - x0) * i / n for i in range(n + 1)]
    wob = [rnd.uniform(-1, 1) for _ in nodes]

    def prof(x):
        u = (x - x0) / (x1 - x0)
        r = R * (1.0 - taper * u)
        nd = 0.0
        bl = 0.0
        # internodes are very slightly waisted; each node is a raised ring with a groove under it
        prev = x0
        for k, xn in enumerate(sorted(nodes) + [x1 + 1]):
            if x < xn:
                seglen = max(1e-3, min(xn, x1) - prev)
                w = (x - prev) / seglen
                r *= 1.0 - 0.014 * math.sin(math.pi * min(1.0, max(0.0, w)))
                break
            prev = xn
        for k, xn in enumerate(nodes):
            d = x - xn
            ridge = math.exp(-(d / 0.0042) ** 2)
            groove = math.exp(-((d + 0.0075) / 0.0035) ** 2)
            r += R * (0.058 + 0.01 * wob[k]) * ridge - R * 0.022 * groove
            nd = max(nd, math.exp(-(d / 0.0045) ** 2))
            if d < 0:
                bl = max(bl, math.exp(-((d + 0.004) / (R * 0.55)) ** 2))
        return r, nd, bl

    rings = []
    for x in xs:
        r, nd, bl = prof(x)
        ring = []
        for j in range(seg):
            a = 2 * math.pi * j / seg
            # bamboo is never a perfect circle
            rr = r * (1.0 + 0.012 * math.sin(2 * a + seed) + 0.006 * math.sin(3 * a + 1.7 * seed))
            v = bm.verts.new((x, rr * math.cos(a), rr * math.sin(a)))
            v[lay] = nd
            v[lay2] = bl
            ring.append(v)
        rings.append(ring)
    for i in range(n):
        a, b = rings[i], rings[i + 1]
        for j in range(seg):
            bm.faces.new((a[j], a[(j + 1) % seg], b[(j + 1) % seg], b[j]))

    def cup(ring, x, sign):
        """Cut end of a culm: the wall's end grain, then a shallow cup down to the node's diaphragm."""
        ri = [bm.verts.new((x, v.co.y * (1 - wall / R), v.co.z * (1 - wall / R))) for v in ring]
        dz = [bm.verts.new((x - sign * 0.006, v.co.y * (1 - wall / R) * 0.96, v.co.z * (1 - wall / R) * 0.96)) for v in ring]
        c = bm.verts.new((x - sign * 0.0075, 0, 0))
        for vs in (ri, dz):
            for v in vs:
                v[lay] = 0.0
        c[lay] = 0.0
        fs_rim, fs_in = [], []
        for j in range(seg):
            k = (j + 1) % seg
            q1 = (ring[j], ring[k], ri[k], ri[j]) if sign > 0 else (ring[k], ring[j], ri[j], ri[k])
            q2 = (ri[j], ri[k], dz[k], dz[j]) if sign > 0 else (ri[k], ri[j], dz[j], dz[k])
            q3 = (dz[j], dz[k], c) if sign > 0 else (dz[k], dz[j], c)
            fs_rim.append(bm.faces.new(q1))
            fs_in.append(bm.faces.new(q2))
            fs_in.append(bm.faces.new(q3))
        for f in fs_rim:
            f.material_index = 2
        for f in fs_in:
            f.material_index = 1

    if cap0:
        cup(rings[0], x0, -1)
    if cap1:
        cup(rings[-1], x1, +1)
    if cut1:
        co, no = cut1
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=Vector(co), plane_no=Vector(no).normalized(),
                               clear_outer=True, clear_inner=False)
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if cut1 and hollow:
        md = ob.modifiers.new("Wall", "SOLIDIFY")
        md.thickness = wall
        md.offset = -1.0
        md.use_rim = True
        md.material_offset = 1
        md.material_offset_rim = 2
        md.use_quality_normals = True
    bv = ob.modifiers.new("Soften", "BEVEL")
    bv.limit_method = "ANGLE"
    bv.angle_limit = math.radians(50)
    bv.width = 0.0011
    bv.segments = 2
    return ob


def apply_mods(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    bpy.data.meshes.remove(old)
    me.name = ob.name
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(48))
    except Exception:
        pass


def coil(name, coll, center, axis, radius, turns, pitch, cord_r, mat, seed=0, seg=8, per_turn=28):
    """Wraps of black palm cord: a tube swept along a slightly uneven helix."""
    rnd = random.Random(seed)
    axis = Vector(axis).normalized()
    u = axis.orthogonal().normalized()
    v = axis.cross(u)
    pts = []
    n = int(turns * per_turn)
    for i in range(n + 1):
        a = 2 * math.pi * i / per_turn
        t = i / per_turn
        rr = radius + cord_r * (0.9 + 0.25 * math.sin(7.3 * t + seed))
        pts.append(Vector(center) + axis * (pitch * (t - turns / 2) + rnd.uniform(-1, 1) * cord_r * 0.12)
                   + (u * math.cos(a) + v * math.sin(a)) * rr)
    bm = bmesh.new()
    rings = []
    for i, p in enumerate(pts):
        tan = (pts[min(i + 1, n)] - pts[max(i - 1, 0)]).normalized()
        nrm = (p - Vector(center))
        nrm = (nrm - axis * nrm.dot(axis)).normalized()
        bn = tan.cross(nrm).normalized()
        ring = [bm.verts.new(p + (nrm * math.cos(2 * math.pi * j / seg) + bn * math.sin(2 * math.pi * j / seg)) * cord_r)
                for j in range(seg)]
        rings.append(ring)
    for i in range(n):
        for j in range(seg):
            bm.faces.new((rings[i][j], rings[i][(j + 1) % seg], rings[i + 1][(j + 1) % seg], rings[i + 1][j]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


# ----------------------------------------------------------------------------- stone
def strike_stone(coll, mat, tube):
    """A river boulder, half sunk in the moss, with the hollow the tail has worn in it."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=6, radius=1.0)
    top = P.STONE_TOP
    cx, cy = P.STONE_X - 0.015, 0.012
    sx, sy, sz = 0.255, 0.215, 0.24
    cz = top - sz * 0.80
    for v in bm.verts:
        d = v.co.normalized()
        f = 1.0
        f += 0.20 * noise.noise(d * 1.3 + Vector((3.1, 0.7, 5.2)))
        f += 0.10 * noise.noise(d * 3.1 + Vector((1.2, 9.4, 2.2)))
        f += 0.045 * noise.noise(d * 7.0 + Vector((7.7, 1.1, 0.3)))
        f += 0.022 * noise.noise(d * 16.0 + Vector((2.7, 4.1, 8.3)))
        f += 0.010 * noise.noise(d * 37.0 + Vector((5.7, 3.3, 1.3)))
        p = Vector((d.x * sx * f, d.y * sy * f, d.z * sz * f))
        # a river stone: a broad, gently domed top, round shoulders
        z0 = sz * 0.52
        if p.z > z0:
            p.z = z0 + (p.z - z0) * 0.22
        v.co = Vector((cx, cy, cz)) + p
    ztop = max(v.co.z for v in bm.verts)
    lift = top + 0.004 - ztop
    for v in bm.verts:
        v.co.z += lift
    # The worn hollow. Years of the same knock have pressed the tail's own shape into the stone: the top is lifted
    # until it would cut into the resting tube, then the tube itself is pressed out of it, so the tail seats in a
    # trough of exactly its own radius (0.4 mm of air), running a little way out past its end.
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    tbvh = BVHTree.FromObject(tube, dg)
    mw = tube.matrix_world.copy()
    imw = mw.inverted()
    up_local = (imw.to_3x3() @ Vector((0, 0, 1))).normalized()
    th = math.radians(P.TH_REST)
    ca, sa = math.cos(th), math.sin(th)

    def tube_bottom(x, y):
        hit = tbvh.ray_cast(imw @ Vector((x, y, top - 0.2)), up_local)
        return (mw @ hit[0]).z if hit[0] is not None else None

    gaps = []
    for v in bm.verts:
        if v.co.z > top - 0.08:
            zb = tube_bottom(v.co.x, v.co.y)
            if zb is not None:
                gaps.append(zb - v.co.z)
    lift2 = (min(gaps) if gaps else 0.0) + 0.006          # the stone would cut 6 mm into the tail...
    for v in bm.verts:
        v.co.z += lift2 * min(1.0, max(0.0, (v.co.z - (top - 0.16)) / 0.08))
    rfit = P.R_TUBE * 1.075
    for v in bm.verts:
        if v.co.z < top - 0.07:
            continue
        lo = tube_bottom(v.co.x, v.co.y)                  # ...so the tail is pressed out of it
        # ...and the same trough carried on 4 cm beyond the tail's end
        dx, dy = v.co.x - P.PIVOT[0], v.co.y - P.PIVOT[1]
        if abs(dy) < rfit:
            dz = (dx * sa - math.sqrt(rfit * rfit - dy * dy)) / ca
            sdist = dx * ca + dz * sa
            if P.X_TAIL - 0.04 < sdist < P.X_TAIL + 0.03:
                zc = P.PIVOT[2] + dz
                lo = zc if lo is None else min(lo, zc)
        if lo is not None and v.co.z > lo - 0.0004:
            v.co.z = lo - 0.0004
    bm.normal_update()
    me = bpy.data.meshes.new("StrikeStone")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new("StrikeStone", me)
    coll.objects.link(ob)
    return ob


# ----------------------------------------------------------------------------- build
def build(sc, hero, cams, stage="full"):
    fx = None
    if stage == "full":
        import hero_water
        fx = hero_water.compute()       # caches + ring impulses, before the water material is built
    mats = MT.make_all(stage)
    th = math.radians(P.TH_REST)

    # --- the tube -------------------------------------------------------------------------------------------
    R = P.R_TUBE
    cut_top = Vector((P.X_CUT_TOP, 0, R * 1.05))
    cut_bot = Vector((P.X_MOUTH, 0, -R * 1.05))
    d = cut_bot - cut_top
    cut_no = Vector((-d.z, 0, d.x))   # points up and out of the mouth
    tube = bamboo("Tube", hero, P.X_TAIL, P.X_MOUTH + 0.02, R, [P.X_TAIL + 0.014, -0.068, 0.172],
                  [mats["bamboo"], mats["bamboo_in"], mats["bamboo_end"]], seg=64, cut1=(cut_top, cut_no),
                  cap0=True, wall=P.WALL, seed=3)
    apply_mods(tube)
    tube.location = P.PIVOT
    tube.rotation_euler = (0, -th, 0)

    # --- its two posts and the axle ---------------------------------------------------------------------------
    posts = []
    for s, nodes, seed in ((-1, [0.205, 0.378, 0.548], 11), (1, [0.172, 0.352, 0.552], 17)):
        top = P.POST_TOP + (0.006 if s > 0 else 0.0)
        p = bamboo(f"Post_{'N' if s < 0 else 'F'}", hero, 0.0, top, P.R_POST, nodes,
                   [mats["bamboo_post"], mats["bamboo_in"], mats["bamboo_end"]], seg=40, cap0=False, cap1=True,
                   wall=0.004, taper=0.05, seed=seed)
        apply_mods(p)
        p.matrix_world = Matrix.Translation((0.0, s * P.POST_Y, 0.0)) @ Matrix.Rotation(-math.pi / 2, 4, "Y") @ \
            Matrix.Rotation(0.6 * seed, 4, "X")
        # each post leans a hair: nobody drives bamboo perfectly plumb
        p.rotation_euler.rotate_axis("Z", math.radians(0.8 * s))
        posts.append(p)
    axle = bamboo("Axle", hero, -P.POST_Y - 0.055, P.POST_Y + 0.055, P.R_AXLE, [-0.085, 0.07],
                  [mats["axle"], mats["bamboo_in"], mats["bamboo_end"]], seg=20, cap0=True, cap1=True,
                  wall=0.002, seed=5)
    apply_mods(axle)
    axle.matrix_world = Matrix.Translation(P.PIVOT) @ Matrix.Rotation(math.pi / 2, 4, "Z")
    k = 0
    for s in (-1, 1):
        for dz in (-0.024, 0.024):
            coil(f"Lash_{k}", hero, (0, s * P.POST_Y, P.PIVOT[2] + dz), (0, 0, 1), P.R_POST * 1.03, 4.0, 0.0047,
                 0.0021, mats["cord"], seed=k)
            k += 1
        coil(f"LashAxle_{k}", hero, (0, s * (P.POST_Y + 0.031), P.PIVOT[2]), (0, 1, 0), P.R_AXLE * 1.04, 3.0, 0.0044,
             0.0019, mats["cord"], seed=20 + k)

    # --- the spout (kakei): comes from behind, pours toward the lens ------------------------------------------
    rs = P.R_SPOUT
    L = 0.585
    slope = math.radians(3.0)
    lip_floor = Vector((P.SPOUT_X, P.SPOUT_LIP_Y, P.SPOUT_Z - 0.0035))
    cut_top = Vector((L - 0.045, 0, rs * 1.1))
    cut_bot = Vector((L, 0, -rs * 1.1))
    d = cut_bot - cut_top
    spout = bamboo("SpoutPipe", hero, 0.0, L + 0.01, rs, [0.07, 0.275, 0.47],
                   [mats["bamboo_green"], mats["bamboo_in"], mats["bamboo_end"]], seg=40,
                   cut1=(cut_top, Vector((-d.z, 0, d.x))), cap0=True, wall=0.0035, seed=8)
    apply_mods(spout)
    # local +X -> world -Y, tilted down toward the lip; put the lip's inner floor exactly where the water leaves
    rot = Matrix.Rotation(-math.pi / 2, 4, "Z") @ Matrix.Rotation(slope, 4, "Y")
    lip_local = Vector((L - 0.002, 0, -(rs - 0.0035)))
    spout.matrix_world = Matrix.Translation(lip_floor - (rot @ lip_local)) @ rot
    spost = bamboo("SpoutPost", hero, 0.0, 0.875, P.R_SPOUT_POST, [0.245, 0.455, 0.655, 0.858],
                   [mats["bamboo_green"], mats["bamboo_in"], mats["bamboo_end"]], seg=44, cap0=False, cap1=True,
                   wall=0.005, taper=0.04, seed=21)
    apply_mods(spost)
    spost.matrix_world = Matrix.Translation((P.SPOUT_X, P.SPOUT_POST_Y, 0.0)) @ Matrix.Rotation(-math.pi / 2, 4, "Y")
    zj = (spout.matrix_world @ Vector((L - (P.SPOUT_POST_Y - P.SPOUT_LIP_Y), 0, 0))).z
    for i, dz in enumerate((-0.034, 0.034)):
        coil(f"LashSpout_{i}", hero, (P.SPOUT_X, P.SPOUT_POST_Y, zj + dz), (0, 0, 1), P.R_SPOUT_POST * 1.02, 5.0,
             0.0047, 0.0021, mats["cord"], seed=40 + i)
    for i, dy in enumerate((-0.047, 0.047)):
        coil(f"LashSpoutP_{i}", hero, (P.SPOUT_X, P.SPOUT_POST_Y + dy, zj + 0.002 * (1 if dy < 0 else -1)),
             (0, 1, 0), rs * 1.04, 3.0, 0.0044, 0.0019, mats["cord"], seed=50 + i)

    # --- the striking stone -----------------------------------------------------------------------------------
    strike_stone(hero, mats["stone"], tube)

    # --- the pond water and its mirror probe ------------------------------------------------------------------
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=1.0)
    me = bpy.data.meshes.new("PondWater")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mats["water"])
    water = bpy.data.objects.new("PondWater", me)
    hero.objects.link(water)
    water.scale = (2.1, 2.5, 1)
    water.location = (1.5, -1.7, 0.0)
    water.visible_shadow = False
    # (a planar mirror probe was tried here twice and thrown away: the first time it reflected only the dark fence,
    #  the second time, with the finished set, a murky brown-grey; plain screen-space reflection with the sky
    #  behind it gives the mirror: the bamboo upside down in blue)

    # --- cameras ----------------------------------------------------------------------------------------------
    import hero_build
    hero_build.build_cameras(cams)
    # where the thread lands inside the mouth: a film of water spreading on the floor and running down into the dark
    bm = bmesh.new()
    n_l, n_w = 26, 7
    grid = []
    for i in range(n_l):
        u = i / (n_l - 1)
        xl = 0.455 - 0.21 * u
        half = 0.0125 * (1 - 0.55 * u) * (0.75 + 0.25 * math.sin(9 * u + 1.0))
        row = []
        for j in range(n_w):
            w = (j / (n_w - 1)) * 2 - 1
            y = w * half + 0.0015 * math.sin(14 * u)
            thick = 0.0013 * (1 - w * w) * (1 - 0.5 * u)
            z = -P.R_IN + (P.R_IN - math.sqrt(max(P.R_IN ** 2 - y * y, 0.0))) + 0.0003 + thick
            row.append(bm.verts.new((xl, y, z)))
        grid.append(row)
    for i in range(n_l - 1):
        for j in range(n_w - 1):
            bm.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]))
    film = obj_from_bm("WaterFilm", bm, hero)
    film.data.materials.append(mats["stream"])
    film.parent = tube
    film.visible_shadow = False

    if stage == "full":
        import hero_anim, hero_leaf
        hero_water.attach(fx, hero, mats["stream"], mats["bead"])
        hero_leaf.build(hero, fx["impulses"])
        hero_anim.animate(sc, hero, cams)
