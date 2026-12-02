"""Build the place around the sozu: scene/env.blend (collections ENV + LIGHTS, world WORLD).

    python3 scene/env_fetch.py                                                  # the CC0 assets, once
    blender -b --factory-startup --python scene/env_build.py                    # -> scene/env.blend (look A)
    blender -b --factory-startup --python scene/env_build.py -- --variant B --out scene/env_B.blend   # the other look
    options: --set v2|v2c|v2d (default v2 = the delivered set; see SETS)   --stage N (1-6, default 6)
             --regrow (grow new maples instead of the ones kept in env_maples.blend)
             --far_shade 0.75 (the far garden in leaf shade: an attempt, see step 0035)   --out <file>
    blender -b scene/env.blend --python scene/env_loopcheck.py                  # proves the set closes its loop

Stages add up; each one is how the set stood at one point of the run (saved for the timelapse by tools/step.py):
    1  block-out: terrain with the pond cut in, block rocks, block fence, key light, world
    2  real ground (moss, wet edge, pebble bed) and real rocks (Poly Haven, regraded to wet blue-charcoal + moss)
    3  the bamboo fence, cane by cane
    4  planting: ferns, clipped mounds, small stones on the waterline (moss strands, shrubs: tried, thrown away)
    5  the maples and their fallen leaves; the leaf canopy up-sun that dapples the light (SUN_GOBO_A/B)
    6  beyond the fence: cedar trunks, the bamboo grove, and morning haze for the light to fall through
What every later pass changed and why is in timelapse/steps.md. Things that were tried and removed are left in this
file, switched off, with the reason beside them.

How the picture is steered (all numbers near the top of each section):
    LOOKS        sun, sky fill, bounce, haze for look A (chosen) and B
    POOLS        patches of ground the low sun is let through to; POOL_C/POOL_R: the act's own pool of sun
    SHADE        ground kept in leaf shade behind the falling thread of water, so it reads
    frame_rule   where foliage may be, read from the cameras in scene/hero_params.py: never across the act
    blocks_act   nothing tall may stand in the sun's line to the act
Everything that moves (leaf flutter, the trees' sway, the canopy's drift) runs on whole cycles of the 900-frame loop.

Contract with scene/hero.blend (metres, Z up): water surface z=0; sozu pivot (0,0,0.42), tube in the XZ plane,
mouth to +X; striking stone near (-0.30,0,0.25); spout pipe along Y at x=0.385, its post on the back bank at
(0.385,0.50). Cameras stand in the +X,-Y quadrant, about a metre up, and look down across the pond toward -X,+Y.
The sun comes from back-left (-X,+Y).
"""
import bpy
import bmesh
import math
import os
import random
import sys

import numpy as np
from mathutils import Vector, Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import env_terrain as T  # noqa: E402
import env_mats as M     # noqa: E402
import env_geo as G      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
LATEST = 6
srgb = M.srgb

# look variants: A = first gold light, B = lower, redder sun in thicker, cooler mist
LOOKS = {
    # The sun is low, so on flat moss it lands at a third of its strength: it has to be much stronger than the sky
    # fill for the patches to read as sun and the shade as shade.
    "A": dict(sun_el=21.0, sun_az=150.0, sun_col="#FFCB8E", sun_e=18.0, sun_angle=0.15,
              world_e=0.65, world_tint="#8FB3C9", world_tint_f=0.70, bounce=100.0,
              haze=0.030, haze_col="#FFE9C8", haze_aniso=0.60),
    "B": dict(sun_el=16.0, sun_az=152.0, sun_col="#FFB876", sun_e=22.0, sun_angle=0.15,
              world_e=0.50, world_tint="#7FA6BF", world_tint_f=0.82, bounce=90.0,
              haze=0.045, haze_col="#F6E7D2", haze_aniso=0.66),
}
# Warm patches of sun on the ground, chosen for the two frames: (x, y, radius across the sun's line).
# Each lies on the moss as a long ellipse pointing at the cameras, because the sun is low.
# The canopy's layout is drawn around POOLS_BASE (the nine patches as they stood for v1); the later openings in
# POOLS_ADDED are then cut out of that same layout. So adding an opening never reshuffles the rest of the shade.
# (It did once: v2's new openings re-rolled the whole canopy and took the sun off the maple boughs in the tall frame.)
POOLS_BASE = [
    (-0.62, -0.72, 0.17),   # the near bank, left of the striking stone
    (-1.15, 0.45, 0.20),    # the boulder and fern behind the tail
    (1.02, 0.78, 0.17),     # the stones right of the spout
    (-0.35, 1.75, 0.24),    # deep moss behind (it turned out to lie behind the falling thread: closed again by SHADE)
    (-2.20, 0.95, 0.22),    # by the maple
    (0.85, 2.45, 0.28),     # far right
    (-1.90, -0.70, 0.18),   # near left
    (-3.40, 2.40, 0.30),    # far left, toward the fence
    (-1.30, 2.90, 0.26),
]
POOLS_ADDED = [
    (0.30, 2.35, 0.24),     # deep moss behind, right of the spout
    (0.00, 2.56, 0.30),     # the cedar behind the spout: sun along its left edge, so it is a trunk and not a black bar
    (0.78, 2.08, 0.28),     # the same trunk, half a metre up
    (0.62, 3.10, 0.30),     # a rim on the clipped mound at the right
]
POOLS = POOLS_BASE + POOLS_ADDED
# The twelve openings in the order they stood when v2 was built: v2's canopy was drawn around all of them at once.
POOLS_V2 = POOLS_BASE[:3] + [POOLS_ADDED[0]] + POOLS_BASE[4:] + POOLS_ADDED[1:]

# The sets that were rendered or proposed (--set NAME). "v2" is what was delivered and is the default.
#   canopy "reroll": drawn around POOLS_V2 at once.  "v1cut": drawn as for v1, later openings cut out of it.
#   thread_shade: the SHADE clumps behind the falling thread.  board_full: fence board up to the cap rail.
SETS = {
    "v2":  dict(canopy="reroll", thread_shade=True, board_full=False),
    # v2c: rendered as "v2b" for the tall shape's even frames and not shipped (it cured neither the dull boughs nor the
    #      blinking shaft it was built for).
    "v2c": dict(canopy="v1cut", thread_shade=True, board_full=True),
    # v2d: the boughs patch. Only the tall shape's top-left region (x 0-0.68, y 0-0.36) was rendered from this set
    #      and laid over the v2 frames (tools/render_region.py, tools/region_merge.py), so the maple boughs stand in
    #      sun there; everything else in both shapes is v2.   blender ... env_build.py -- --set v2d --out scene/env_v2d.blend
    "v2d": dict(canopy="v1cut", thread_shade=False, board_full=True),
}
HERO_FOCUS = Vector((0.20, 0.0, 0.42))   # the middle of the act: tube, pour and stone sit around it


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"stage": LATEST, "variant": "A", "out": os.path.join(ROOT, "scene", "env.blend"), "far_shade": 0.0,
         "regrow": "--regrow" in argv, "set": "v2"}
    for i, x in enumerate(argv):
        if x == "--stage":
            a["stage"] = int(argv[i + 1])
        if x == "--variant":
            a["variant"] = argv[i + 1]
        if x == "--out":
            a["out"] = os.path.abspath(argv[i + 1])
        if x == "--far_shade":
            a["far_shade"] = float(argv[i + 1])
        if x == "--set":
            a["set"] = argv[i + 1]
    return a


def coll(name, parent=None):
    c = bpy.data.collections.new(name)
    if parent is not None:
        parent.children.link(c)
    return c


def ground_z(x, y):
    return float(T.height(np.array([min(max(x, -13.9), 4.9)]), np.array([min(max(y, -4.5), 11.9)]))[0])


def sun_dir(look):
    """Unit vector from the scene toward the sun."""
    az, el = math.radians(look["sun_az"]), math.radians(look["sun_el"])
    return Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))


POOL_C = (-0.12, 0.0)      # centre of the act's pool of sun, across the sun's line from HERO_FOCUS (u, v)
POOL_R = (0.80, 0.72)      # its radii: tail, stone, tube, spout lip, thread and pour all sit inside, with margin


def cameras():
    """The two cameras as scene/hero_params.py has them now (the lead owns them; the set is dressed to them)."""
    import importlib
    HP = importlib.import_module("hero_params")
    out = []
    for name, loc, tgt, lens, res in (("16x9", HP.CAM16_LOC, HP.CAM16_TGT, HP.CAM16_LENS, (1920, 1080)),
                                      ("9x16", HP.CAM916_LOC, HP.CAM916_TGT, HP.CAM916_LENS, (1080, 1920))):
        c = Vector(loc)
        f = (Vector(tgt) - c).normalized()
        r = f.cross(Vector((0, 0, 1))).normalized()
        out.append(dict(name=name, c=c, f=f, r=r, u=r.cross(f), th=18.0 / lens, tv=18.0 / lens * res[1] / res[0],
                        dact=(Vector(tgt) - c).length))
    return out


def ndc(cam, q):
    v = Vector(q) - cam["c"]
    d = v.dot(cam["f"])
    if d < 0.05:
        return None
    return v.dot(cam["r"]) / (d * cam["th"]), v.dot(cam["u"]) / (d * cam["tv"]), d


def frame_rule():
    """Where foliage may be, as the cameras see it. Nothing may hang in front of or behind the act: leaves and
    boughs are allowed only outside both frames, in the top-left corner of the wide frame (a soft near bough), and
    in the top quarter of the tall frame behind the act."""
    cams = cameras()

    def ok(q):
        for cam in cams:
            n = ndc(cam, q)
            if n is None:
                continue
            nx, ny, d = n
            if abs(nx) > 1.14 or abs(ny) > 1.14:
                continue
            if cam["name"] == "16x9":
                if not (ny > 0.50 and nx < -0.42):
                    return False
            else:
                if not (ny > 0.52 and d > cam["dact"] + 0.35):
                    return False       # (a near twig was allowed in this frame's corner: bare lines, removed)
        return True
    return ok


def sun_corridor(look):
    """(u, v) of a point across the sun's line to the act, and how far up-sun it is. |u - POOL_C[0]| < 1 and
    up-sun > 0 means it stands between the sun and the act."""
    s = sun_dir(look)
    hx = Vector((-s.y, s.x, 0)).normalized()
    hv = s.cross(hx).normalized()

    def uvw(q):
        rel = Vector(q) - HERO_FOCUS
        return rel.dot(hx), rel.dot(hv), rel.dot(s)
    return uvw


def blocks_act(look, x, y, top_z, half_width=0.0):
    """Would an upright thing at (x, y) reaching top_z shade the act?"""
    s = sun_dir(look)
    u, v, w = sun_corridor(look)((x, y, HERO_FOCUS.z))
    if w <= 0:
        return False
    line_z = HERO_FOCUS.z + (w / math.cos(math.asin(s.z))) * s.z - POOL_R[1] * 1.1
    return abs(u - POOL_C[0]) < POOL_R[0] + 0.25 + half_width and top_z > line_z


_SRC = {}


def sources(blend_rel, names, fix=None):
    """Appended Poly Haven objects, fetched once; `fix` patches each of their materials once."""
    need = [n for n in names if n not in _SRC]
    if need:
        got = G.append_objects(blend_rel, need)
        for o in got.values():
            for mat in o.data.materials:
                if mat and fix and not mat.get("f_done"):
                    fix(mat)
                    mat["f_done"] = 1
        _SRC.update(got)
    return {n: _SRC[n] for n in names if n in _SRC}


# ----------------------------------------------------------------------------------------------- terrain
def build_terrain(c_ground, mat):
    xs, ys = T.grid_axes()
    X, Y = np.meshgrid(xs, ys, indexing="xy")
    Z = T.height(X, Y)
    nx, ny = len(xs), len(ys)
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    I, J = np.meshgrid(np.arange(nx - 1), np.arange(ny - 1), indexing="xy")
    a = (J * nx + I).ravel()
    faces = np.stack([a, a + 1, a + 1 + nx, a + nx], axis=1)
    me = bpy.data.meshes.new("GROUND")
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, faces.size, 4))
    me.polygons.foreach_set("loop_total", np.full(len(faces), 4))
    me.polygons.foreach_set("use_smooth", np.ones(len(faces), dtype=bool))
    me.update(calc_edges=True)
    me.validate()
    # where the moss gets real strands: on the banks, densest around the act, none under water
    d = np.sqrt((X - 0.1) ** 2 + (Y - 0.15) ** 2).ravel()
    near = 1.0 - np.clip((d - 0.75) / 0.7, 0.0, 1.0)
    near = near * near * (3 - 2 * near)
    fuzz = near * np.clip((Z.ravel() - 0.03) / 0.03, 0.0, 1.0)
    at = me.attributes.new("fuzz", "FLOAT", "POINT")
    at.data.foreach_set("value", fuzz.astype(np.float32))
    ob = bpy.data.objects.new("GROUND", me)
    c_ground.objects.link(ob)
    me.materials.append(mat)
    return ob


# ----------------------------------------------------------------------------------------------- rocks
# stage 1 blocks: (x, y, half-size xyz, sink)
BLOCK_ROCKS = [
    (0.06, 0.50, (0.15, 0.13, 0.12), 0.03), (0.74, 0.62, (0.19, 0.15, 0.17), 0.04),
    (1.06, 0.62, (0.26, 0.20, 0.24), 0.05), (1.38, 0.52, (0.17, 0.14, 0.12), 0.03),
    (1.72, 0.22, (0.24, 0.19, 0.17), 0.04), (2.05, -0.18, (0.15, 0.12, 0.10), 0.03),
    (0.07, -0.52, (0.13, 0.11, 0.08), 0.03), (0.02, -0.86, (0.19, 0.15, 0.13), 0.04),
    (-0.05, -1.35, (0.15, 0.13, 0.10), 0.03),
    (-0.95, 0.75, (0.34, 0.27, 0.30), 0.06), (-0.30, 1.25, (0.26, 0.22, 0.20), 0.05),
    (0.75, 1.45, (0.42, 0.33, 0.36), 0.08), (-1.75, 1.55, (0.30, 0.26, 0.22), 0.05),
    (-2.55, 0.95, (0.40, 0.32, 0.30), 0.07), (1.85, 1.30, (0.28, 0.22, 0.20), 0.05),
]


def build_block_rocks(c_rocks, mat):
    for k, (x, y, s, sink) in enumerate(BLOCK_ROCKS):
        rng = random.Random(100 + k)
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        ph = [rng.uniform(0, 6.28) for _ in range(4)]
        for v in bm.verts:
            p = v.co
            n = (math.sin(p.x * 2.1 + ph[0]) * math.sin(p.y * 2.7 + ph[1]) + math.sin(p.z * 3.1 + ph[2]) * 0.6
                 + math.sin((p.x + p.z) * 4.3 + ph[3]) * 0.35)
            v.co = p * (1.0 + 0.16 * n)
        me = bpy.data.meshes.new(f"ROCK_{k:02d}")
        bm.to_mesh(me)
        bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        ob = bpy.data.objects.new(me.name, me)
        ob.location = (x, y, max(ground_z(x, y), -0.10) + s[2] * 0.55 - sink)
        ob.scale = s
        ob.rotation_euler = (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 6.28))
        me.materials.append(mat)
        c_rocks.objects.link(ob)


S1, S2 = "rock_moss_set_01_rock", "rock_moss_set_02_rock"
# (source object, x, y, footprint in metres, turn in degrees, sunk fraction of its height)
ROCKS = [
    # the back bank, behind the pour (the spout's post stands clear at x 0.25..0.52, y 0.5..0.75)
    (S2 + "08", 0.05, 0.50, 0.30, 20, 0.22),
    (S2 + "11", 0.76, 0.66, 0.40, 140, 0.20),
    (S1 + "04", 1.10, 0.70, 0.56, 65, 0.18),
    (S1 + "03", 1.46, 0.52, 0.36, 200, 0.22),
    (S2 + "12", 1.76, 0.22, 0.46, 310, 0.25),
    (S2 + "09", 2.08, -0.20, 0.34, 95, 0.25),
    # the near bank, on the cameras' side of the sozu: kept low so the tube stays clear
    (S2 + "09", 0.05, -0.52, 0.26, 250, 0.30),
    (S1 + "06", 0.00, -0.90, 0.42, 30, 0.25),
    (S2 + "10", -0.07, -1.38, 0.36, 170, 0.28),
    (S2 + "13", -0.20, -1.95, 0.44, 80, 0.25),
    # garden stones on the moss behind
    ("boulder_01_LOD2", -0.98, 0.84, 0.78, 25, 0.20),
    (S1 + "01", -0.28, 1.32, 0.56, 110, 0.22),
    (S1 + "02", 0.80, 1.52, 0.92, 205, 0.20),
    (S1 + "05", -1.78, 1.58, 0.62, 300, 0.22),
    (S2 + "07", -2.58, 0.98, 0.84, 50, 0.22),
    (S1 + "04", 1.90, 1.34, 0.56, 260, 0.20),
    (S2 + "11", -3.55, 1.75, 0.70, 10, 0.20),
    (S1 + "06", -1.55, 0.35, 0.34, 150, 0.35),
    # far stones in the haze, where the wide frame's top edge is: dark shapes for the light to fall behind
    (S1 + "03", -2.40, 2.95, 0.95, 40, 0.15),
    (S2 + "12", -1.72, 3.12, 0.62, 200, 0.20),
    (S1 + "06", -0.95, 2.86, 1.00, 300, 0.15),
    (S2 + "08", -0.30, 3.12, 0.55, 100, 0.20),
]


def build_rocks(c_rocks):
    src = {}
    src.update(sources("rock_moss_set_01/rock_moss_set_01_2k.blend", [S1 + f"{i:02d}" for i in range(1, 7)], M.regrade_rock))
    src.update(sources("rock_moss_set_02/rock_moss_set_02_2k.blend", [S2 + f"{i:02d}" for i in range(7, 14)], M.regrade_rock))
    src.update(sources("boulder_01/boulder_01_1k.blend", ["boulder_01_LOD2"], M.regrade_rock))
    for k, (name, x, y, size, turn, sink) in enumerate(ROCKS):
        s = src[name]
        d = s.dimensions
        sc = size / max(d.x, d.y)
        z = max(ground_z(x, y), -0.12) - sink * d.z * sc
        G.place(s, f"ROCK_{k:02d}", c_rocks, (x, y, z), (0, 0, math.radians(turn)), sc)


def _decimated(obj, ratio, name):
    tmp = bpy.data.objects.new(name + "_tmp", obj.data)
    bpy.context.scene.collection.objects.link(tmp)
    tmp.modifiers.new("d", "DECIMATE").ratio = ratio
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp)
    me.name = name
    ob = bpy.data.objects.new(name, me)
    return ob


def build_shore_stones(c_rocks, rng):
    """Small stones sitting in and out of the water along the banks the cameras see."""
    fix = lambda m: M.regrade_rock(m, moss=0.35, value=0.5)  # noqa: E731
    src = {}
    src.update(sources("stone_01/stone_01_1k.blend", ["stone_01_LOD3"], fix))
    src.update(sources("rock_07/rock_07_1k.blend", ["rock_07_LOD3"], fix))
    src.update(sources("rock_09/rock_09_1k.blend", ["rock_09_LOD3"], fix))
    src = {n: _decimated(o, 0.22, n + "_lite") for n, o in src.items()}   # thumb-sized in frame: 400 tris is plenty
    names = list(src)
    poly = T.POND_POLY
    n = len(poly)
    k = 0
    for i in range(n):
        p = poly[i]
        if not (p[1] > -1.6 and p[0] < 2.3):      # only the banks in view
            continue
        if rng.random() > 0.62:
            continue
        q = poly[(i + 1) % n]
        tang = Vector((q[0] - p[0], q[1] - p[1], 0)).normalized()
        nrm = Vector((tang.y, -tang.x, 0))           # outward (the polygon runs counter-clockwise)
        off = rng.uniform(-0.09, 0.05)
        x, y = p[0] + nrm.x * off, p[1] + nrm.y * off
        if 0.24 < x < 0.53 and 0.34 < y < 0.72:      # keep the spout's post clear
            continue
        if -0.62 < x < 0.14 and -0.30 < y < 0.30:    # keep the sozu's pad clear
            continue
        s = src[rng.choice(names)]
        sc = rng.uniform(0.04, 0.14) / max(s.dimensions.x, s.dimensions.y, 1e-4)
        G.place(s, f"SHORE_STONE_{k:02d}", c_rocks, (x, y, ground_z(x, y) - 0.012),
                (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 6.28)), sc)
        k += 1
    return k


# ----------------------------------------------------------------------------------------------- fence
FENCE_Y = 3.40          # (first built at y 2.25 and 1.55 high: a wall across the frame that also shaded the whole
FENCE_X0, FENCE_X1 = -10.5, 3.4   # back garden from the low sun. Now low and further back.)
FENCE_H = 0.95


def build_block_fence(c_fence, mat):
    acc = G.MeshAcc()
    n = int((FENCE_X1 - FENCE_X0) / 0.9) + 1
    for k in range(n):
        x = FENCE_X0 + k * 0.9
        z = ground_z(x, FENCE_Y)
        acc.tube([Vector((x, FENCE_Y, z - 0.1)), Vector((x, FENCE_Y, z + FENCE_H + 0.1))], 0.045, sides=12, col=0.5)
    acc.to_object("FENCE_POSTS", c_fence, mat)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new("FENCE_PANEL")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("FENCE_PANEL", me)
    ob.scale = (FENCE_X1 - FENCE_X0, 0.03, FENCE_H - 0.1)
    ob.location = ((FENCE_X0 + FENCE_X1) / 2, FENCE_Y + 0.04, ground_z(-1.0, FENCE_Y) + FENCE_H / 2)
    me.materials.append(mat)
    c_fence.objects.link(ob)


def build_fence(c_fence, mat, board_full=False):
    """A kenninji-style screen: bamboo canes side by side, three tied rails, a cap rail, posts behind.
    The canes do not quite touch, so the low sun leaks through in slivers."""
    rng = random.Random(31)
    canes = G.MeshAcc()
    x = FENCE_X0
    while x < FENCE_X1:
        r = rng.uniform(0.0150, 0.0195)
        z = ground_z(x, FENCE_Y)
        lean = Vector((rng.uniform(-0.006, 0.006), rng.uniform(-0.004, 0.004), 1.0)).normalized()
        base = Vector((x, FENCE_Y + rng.uniform(-0.004, 0.004), z - 0.06))
        top = base + lean * (FENCE_H + 0.06 + rng.uniform(-0.035, 0.02))
        G.bamboo_cane(canes, base, top, r, r * 0.94, 0.33, rng.uniform(0.1, 0.95), sides=6, bulge=1.06, rng=rng)
        x += 2 * r + rng.uniform(0.003, 0.011)
    canes.to_object("FENCE_CANES", c_fence, mat)

    rails = G.MeshAcc()
    for h, r in ((0.20, 0.024), (0.62, 0.024), (FENCE_H + 0.03, 0.032)):
        pts, rad, bands = [], [], []
        xx = FENCE_X0 - 0.05
        while xx <= FENCE_X1 + 0.05:
            m = (xx - FENCE_X0) % 0.9
            tie = m < 0.021 or m > 0.879
            pts.append(Vector((xx, FENCE_Y - 0.036 if h < FENCE_H else FENCE_Y, ground_z(xx, FENCE_Y) + h)))
            rad.append(r * (1.12 if tie else 1.0))
            bands.append(1.0 if tie else 0.0)
            xx += 0.04
        rails.tube(pts, rad, sides=10, col=0.75, bands=bands)
    rails.to_object("FENCE_RAILS", c_fence, mat)

    posts = G.MeshAcc()
    xx = FENCE_X0
    while xx <= FENCE_X1:
        z = ground_z(xx, FENCE_Y)
        posts.tube([Vector((xx, FENCE_Y + 0.07, z - 0.1)), Vector((xx, FENCE_Y + 0.07, z + FENCE_H + 0.16))], 0.048,
                   sides=12, col=0.05)
        xx += 1.8
    posts.to_object("FENCE_POSTS", c_fence, mat)

    # A dark board behind the canes. Without it the sun came through 300 slits and drew a comb of thin rays in the
    # haze, finer than the haze can be sampled: a shimmer risk. The fence now reads as closed, and the light comes
    # over it.
    back = G.MeshAcc()
    xx = FENCE_X0
    pts_lo, pts_hi = [], []
    while xx <= FENCE_X1 + 0.01:
        z = ground_z(xx, FENCE_Y)
        pts_lo.append(Vector((xx, FENCE_Y + 0.024, z - 0.1)))
        # The board stops 5 cm under the cap rail's middle in the delivered set. That leaves a slit 2 cm high along
        # the fence where the sun comes through as a thin sheet (found by ray test); closing it (board_full) was
        # rendered for the tall shape and did not cure the blinking shaft it was suspected of.
        pts_hi.append(Vector((xx, FENCE_Y + 0.024, z + FENCE_H + (0.03 if board_full else -0.02))))
        xx += 0.3
    n = len(pts_lo)
    back.v = pts_lo + pts_hi
    back.c = [(0.0, 0.0, 0.0, 1.0)] * (2 * n)
    back.f = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
    back.to_object("FENCE_BACK", c_fence, mat, smooth=False)


# ----------------------------------------------------------------------------------------------- planting
def build_moss_fuzz(c_plants, ground):
    names = [f"moss_strand_{c}_LOD1" for c in "abcdefghij"]
    src = sources("moss_01/moss_01_1k.blend", names,
                  lambda m: M.make_translucent(m, amount=0.45, sat=0.95, value=0.85, tint="#B9D98A"))
    c_src = coll("ENV_src_moss")           # not linked into the scene: only the scatter uses it
    for o in src.values():
        c_src.objects.link(o)
    ob = bpy.data.objects.new("MOSS_FUZZ", ground.data)   # same mesh as the ground, shows only the strands
    c_plants.objects.link(ob)
    mod = ob.modifiers.new("scatter", "NODES")
    mod.node_group = G.gn_scatter("GN_MOSS_FUZZ", c_src, density=20000.0, seed=5, scale=(0.42, 0.85))
    try:
        ob.visible_shadow = False
    except AttributeError:
        pass
    return ob


FERNS = [  # (variant, x, y, scale, turn)
    ("b", -0.62, 0.58, 0.55, 40), ("c", 0.92, 1.02, 0.62, 200), ("a", 1.56, 0.92, 0.70, 100),
    ("d", -0.24, -1.12, 0.60, 310), ("b", -1.32, 0.16, 0.60, 150), ("c", 0.26, 1.02, 0.55, 20),
    ("a", -1.95, 1.05, 0.9, 260), ("c", 1.32, 1.85, 0.8, 330),   # (one at (-0.95,1.75) read as a pale cut-out in the haze)
    ("b", -3.05, 1.52, 0.9, 190), ("d", 2.25, 0.62, 0.8, 30), ("a", -0.72, -0.62, 0.50, 215),
    ("c", 0.10, 1.80, 0.7, 120), ("b", -2.3, 0.25, 0.75, 5), ("d", -1.15, -1.45, 0.7, 95),
    ("d", -0.10, -1.16, 0.34, 20), ("a", 1.58, 0.36, 0.30, 250),     # small ones where moss meets water
]
SHRUBS = [  # (source, x, y, scale, turn)
    ("shrub_02_b_LOD2", -1.25, 1.98, 0.62, 0), ("shrub_02_c_LOD2", 0.35, 2.02, 0.55, 140),
    ("shrub_02_a_LOD2", 1.75, 2.0, 0.6, 220), ("shrub_02_d_LOD2", -2.75, 1.95, 0.7, 80),
    ("shrub_02_b_LOD2", -4.0, 1.7, 0.8, 300), ("shrub_02_c_LOD2", -4.6, 0.6, 0.8, 30),
]
SMALL_PLANTS = [  # shrub_03 / shrub_04 tufts by the stones
    ("shrub_03_a_LOD2", -0.62, 0.95, 0.9, 0), ("shrub_04_b_LOD2", 0.55, 0.92, 1.0, 50),
    ("shrub_03_c_LOD2", 1.30, 0.78, 0.9, 120), ("shrub_04_d_LOD2", -1.25, 0.62, 1.0, 200),
    ("shrub_03_b_LOD2", -0.05, 1.05, 0.8, 280), ("shrub_04_a_LOD2", 1.62, 0.55, 1.1, 10),
    ("shrub_03_d_LOD2", -0.38, -0.62, 0.8, 90), ("shrub_04_c_LOD2", -0.85, -0.25, 0.9, 170),
]
SHRUB_NAMES = ["shrub_02_a_LOD2", "shrub_02_b_LOD2", "shrub_02_c_LOD2", "shrub_02_d_LOD2"]


def _leafy(m):
    M.make_translucent(m, amount=0.35, sat=0.95, value=0.75, tint="#B5D08C")


def build_plants(c_plants):
    ferns = sources("fern_02/fern_02_1k.blend", [f"fern_02_{c}" for c in "abcd"],
                    lambda m: M.make_translucent(m, amount=0.45, sat=1.0, value=0.8, tint="#A9CF7A"))
    for k, (v, x, y, sc, turn) in enumerate(FERNS):
        G.place(ferns[f"fern_02_{v}"], f"FERN_{k:02d}", c_plants, (x, y, ground_z(x, y) - 0.01),
                (0, 0, math.radians(turn)), sc)
    shr = {}
    shr.update(sources("shrub_02/shrub_02_1k.blend", SHRUB_NAMES, _leafy))
    shr.update(sources("shrub_03/shrub_03_1k.blend", [s[0] for s in SMALL_PLANTS if "shrub_03" in s[0]], _leafy))
    shr.update(sources("shrub_04/shrub_04_1k.blend", [s[0] for s in SMALL_PLANTS if "shrub_04" in s[0]], _leafy))
    for k, (name, x, y, sc, turn) in enumerate(SMALL_PLANTS[:0]):   # tried: twiggy weeds beside the act. Removed.
        if name in shr:
            G.place(shr[name], f"PLANT_{k:02d}", c_plants, (x, y, ground_z(x, y) - 0.02), (0, 0, math.radians(turn)), sc)


KARIKOMI = [  # clipped azalea mounds at the foot of the fence: (x, y, half-width, half-depth, height)
    (-6.9, 2.75, 0.62, 0.50, 0.50), (-5.3, 3.02, 0.50, 0.42, 0.40), (-3.75, 2.95, 0.58, 0.44, 0.52),
    (0.35, 3.05, 0.48, 0.40, 0.38),      # (two more stood at x -2.3 and -0.95: pale haystacks in the haze, now stones)
    (-8.4, 2.5, 0.7, 0.5, 0.55),
]


def build_karikomi(c_plants, mat):
    for k, (x, y, hw, hd, h) in enumerate(KARIKOMI):
        rng = random.Random(600 + k)
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
        ph = [rng.uniform(0, 6.28) for _ in range(6)]
        for v in bm.verts:
            p = v.co
            n = (math.sin(p.x * 3.1 + ph[0]) * math.sin(p.y * 2.9 + ph[1]) * 0.5 + math.sin(p.z * 4.0 + ph[2]) * 0.3
                 + math.sin((p.x - p.y) * 6.3 + ph[3]) * 0.22 + math.sin((p.y + p.z) * 9.0 + ph[4]) * 0.10)
            lump = math.sin(p.x * 1.7 + ph[5]) * math.sin(p.y * 1.9 + ph[0] * 0.7) * 0.9
            v.co = p * (1.0 + 0.10 * n + 0.14 * lump)
            if v.co.z > 0.55:
                v.co.z = 0.55 + (v.co.z - 0.55) * 0.55          # clipped: flatter on top than a ball
        me = bpy.data.meshes.new(f"KARIKOMI_{k:02d}")
        bm.to_mesh(me)
        bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        ob = bpy.data.objects.new(me.name, me)
        ob.scale = (hw, hd, h * 0.62)
        ob.location = (x, y, ground_z(x, y) + h * 0.38)
        ob.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        me.materials.append(mat)
        c_plants.objects.link(ob)


# ----------------------------------------------------------------------------------------------- the maple
def _perp(v, rng):
    a = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
    p = a - v * a.dot(v)
    return p.normalized() if p.length > 1e-6 else Vector((0, 0, 1))


def _leaf_at(acc, rng, p, heading, turn_frac, scale, flut=0.6):
    pitch = -math.radians(rng.uniform(8, 38))
    roll = math.radians(rng.uniform(-22, 22))
    acc.point(p, isleaf=1.0, rot=(pitch, roll, heading - math.pi / 2), scl=scale * rng.uniform(0.75, 1.25),
              leaf=turn_frac, ph=rng.random(), flut=flut)


def grow(acc, rng, lrng, start, direction, length, radius, depth, max_depth, prm, stats, keep=None, ok=None, dead=False):
    """One branch: a wandering tube that tapers, throws side branches, and at the last level carries leaves.

    The tree's skeleton comes from `rng` alone and is drawn in full every time; where a branch may not be (the
    cameras' frames, the act's pool of sun) it is simply not built from that point on (`dead`). So moving a camera
    or a patch of sun trims the same tree instead of growing a different one. Leaf details come from `lrng`."""
    seg = 0.10 if depth < max_depth else 0.045
    n = max(3, int(length / seg))
    d = direction.normalized()
    pts, rad = [start.copy()], [radius]
    p = start.copy()
    for i in range(1, n + 1):
        t = i / n
        d = (d + _perp(d, rng) * prm["wander"] + Vector((0, 0, prm["lift"])) * (1 - depth / (max_depth + 1))).normalized()
        if depth >= 1:
            d.z *= prm["flatten"]
            d.normalize()
        p = p + d * (length / n)
        if ok is not None and i > 1 and not dead and not ok(p):
            dead = True                                 # it would hang across a frame: the branch ends here
        r_here = max(radius * (1 - 0.6 * t), 0.0016)
        if not dead:
            pts.append(p.copy())
            rad.append(r_here)
        if depth < max_depth and i > n * 0.3 and rng.random() < prm["branch_p"][depth]:
            side = _perp(d, rng)
            side.z *= 0.45
            cd = (d * 0.62 + side.normalized() * 0.78).normalized()
            grow(acc, rng, lrng, p, cd, length * rng.uniform(0.45, 0.68), r_here * 0.55, depth + 1, max_depth, prm, stats,
                 keep, ok, dead)
        if depth == max_depth and i >= 2:
            # opposite pairs along the twig, a fan at its tip
            hd = math.atan2(d.y, d.x)
            for sgn in (-1, 1):
                roll = rng.random()
                q = p + Vector((rng.uniform(-0.01, 0.01), rng.uniform(-0.01, 0.01), rng.uniform(-0.012, 0.004)))
                spread = math.radians(rng.uniform(35, 80))
                if roll < prm["leaf_p"] and not dead and (keep is None or keep(q)):
                    _leaf_at(acc, lrng, q, hd + sgn * spread, prm["turn"](q, lrng), prm["leaf_scale"], prm.get("flut", 0.6))
                    stats["leaves"] += 1
            if i == n:
                for a in (-0.45, 0.45):
                    w = rng.uniform(-0.2, 0.2)
                    if not dead and (keep is None or keep(p)):
                        _leaf_at(acc, lrng, p, hd + a + w, prm["turn"](p, lrng), prm["leaf_scale"], prm.get("flut", 0.6))
                        stats["leaves"] += 1
    col = rng.random()
    if len(pts) >= 2:
        acc.tube(pts, rad, sides=6 if depth < 2 else 4, col=col, caps=(depth == 0))


MAPLES = {
    # name: base (x, y), crown (x, y, z), seed, limb radius, limbs [(toward, length, kind)]
    # A: left of the garden, clear of the sun's line to the act; its trunk is the dark upright at the left edge of
    #    the tall frame. Its low red boughs, 7 m from that camera and under the sun's line, are the colour in the
    #    tall frame's top quarter; its high limbs are seen in the pond.
    "A": dict(base=(-4.60, 1.75), crown=(-4.40, 1.66, 1.62), seed=77, limb_r=0.034, limbs=[
        ((-3.3, 2.7, 1.05), 1.7, "low"), ((-2.7, 3.2, 1.25), 2.5, "low"), ((-3.9, 2.4, 0.95), 1.3, "low"),
        ((-3.0, 2.2, 0.80), 1.9, "low"),
        ((-3.2, 0.6, 1.9), 2.2, "high"), ((-5.4, 3.0, 3.2), 2.4, "high"), ((-3.6, 2.9, 2.8), 2.4, "high"),
        ((-6.0, 0.6, 2.6), 2.0, "high"), ((-4.2, 0.3, 3.3), 2.2, "high"), ((-3.0, 1.9, 2.5), 2.4, "high"),
        ((-2.6, 1.6, 3.7), 3.0, "high"), ((-1.8, 1.0, 4.0), 3.6, "high")]),
    # E: behind and to the right, outside both frames: canopy for the pond to reflect.
    "E": dict(base=(1.60, 2.40), crown=(1.48, 2.30, 1.55), seed=81, limb_r=0.034, limbs=[
        ((0.6, 1.2, 1.5), 1.8, "high"), ((2.6, 1.6, 2.5), 2.0, "high"), ((1.0, 3.4, 3.0), 2.2, "high"),
        ((2.4, 3.2, 2.9), 2.0, "high"), ((0.4, 2.2, 2.9), 2.0, "high"), ((-0.6, 1.8, 3.6), 3.0, "high"),
        ((0.2, 1.0, 3.9), 3.0, "high")]),
    # F: front-left, outside both frames; its bough is the soft red frame in the top-left corner of the wide frame.
    "F": dict(base=(-1.20, -2.45), crown=(-1.02, -2.36, 1.22), seed=83, limb_r=0.014, limbs=[
        ((0.40, -1.00, 0.86), 2.1, "near"), ((0.0, -1.1, 1.05), 1.7, "near"),
        ((-2.2, -1.6, 2.4), 2.0, "high"), ((-0.6, -3.4, 2.6), 2.0, "high"), ((-2.0, -3.0, 2.8), 2.0, "high")]),
    "C": dict(base=(-3.9, 4.6), crown=(-3.8, 4.5, 2.2), seed=79, limb_r=0.034, limbs=[
        ((-2.6, 3.5, 1.45), 2.0, "low"), ((-3.6, 3.3, 1.3), 1.6, "low"),      # two boughs over the fence
        ((-2.4, 3.7, 2.9), 2.6, "high"), ((-3.0, 5.7, 3.6), 2.4, "high"), ((-5.2, 4.1, 3.2), 2.4, "high"),
        ((-3.6, 3.1, 3.8), 2.4, "high"), ((-4.6, 5.7, 3.8), 2.2, "high"), ((-2.2, 4.9, 3.9), 2.4, "high")]),
}


def build_maples(c_maple, look, mats):
    """Japanese maples between the garden and the sun. Their canopies dapple the light; the leaves along the sun's
    line to the act are thinned out, so the sozu sits in its own pool of sun."""
    s = sun_dir(look)
    hx = Vector((-s.y, s.x, 0)).normalized()           # horizontal, across the sun's line
    hv = s.cross(hx).normalized()                      # up, across the sun's line

    pools = []
    for (px, py, pr) in POOLS:
        prel = Vector((px, py, ground_z(px, py))) - HERO_FOCUS
        pools.append((prel.dot(hx), prel.dot(hv), pr))

    ok = frame_rule()

    krng = random.Random(4242)

    def keep(q):
        if not ok(q):
            return False                               # never across the act, in either frame
        rel = q - HERO_FOCUS
        if rel.dot(s) < 0.3:
            return True
        u, v = rel.dot(hx), rel.dot(hv)
        if any(math.hypot(u - pu, v - pv) < pr for pu, pv, pr in pools):
            return False                               # the chosen warm patches stay open too
        e = math.hypot((u - POOL_C[0]) / POOL_R[0], (v - POOL_C[1]) / POOL_R[1])   # 1 = edge of the act's pool
        return krng.random() < min(1.0, max(0.0, (e - 0.9) / 0.5))

    def ok_branch(q):
        if not ok(q):
            return False
        rel = q - HERO_FOCUS
        if rel.dot(s) < 0.3:
            return True
        return math.hypot((rel.dot(hx) - POOL_C[0]) / POOL_R[0], (rel.dot(hv) - POOL_C[1]) / POOL_R[1]) > 1.15

    def turn(q, r):
        # mostly still green-gold; the low limbs have turned first
        low = max(0.0, min(1.0, (1.75 - q.z) / 0.7))
        return min(1.0, r.betavariate(1.6, 3.2) * 0.62 + low * r.uniform(0.25, 0.55))

    high = dict(wander=0.10, lift=0.035, flatten=0.82, branch_p=[0.50, 0.46, 0.38], leaf_p=0.50, leaf_scale=1.35, turn=turn)
    kinds = {
        "high": high,
        "shade": dict(high, leaf_scale=1.7, leaf_p=0.42, branch_p=[0.46, 0.42, 0.34]),
        "over": dict(high, lift=0.0, leaf_scale=1.1, leaf_p=0.75,
                     turn=lambda q, r: min(1.0, 0.25 + r.random() * 0.6)),
        "low": dict(high, lift=-0.016, leaf_scale=1.0, leaf_p=0.9, branch_p=[0.65, 0.6, 0.5], flut=0.35,
                    turn=lambda q, r: min(1.0, 0.55 + r.random() * 0.45)),
        "near": dict(high, lift=-0.004, leaf_scale=1.0, leaf_p=0.9, branch_p=[0.65, 0.6, 0.5], flut=0.3,
                     turn=lambda q, r: min(1.0, 0.6 + r.random() * 0.4)),
    }
    leaf = G.maple_leaf_mesh("MAPLE_LEAF_SRC", lobes_detail=1)
    leaf.data.materials.append(mats["leaf"])
    ng = G.gn_leaves("GN_MAPLE_LEAVES", leaf, flutter=0.10)
    total = 0
    for k, (name, t) in enumerate(MAPLES.items()):
        rng = random.Random(t["seed"])
        lrng = random.Random(t["seed"] + 5000)
        acc = G.MeshAcc()
        stats = {"leaves": 0}
        bx, by = t["base"]
        base = Vector((bx, by, ground_z(bx, by) - 0.1))
        crown = Vector(t["crown"])
        pts, rad = [], []
        for i in range(9):
            u = i / 8
            pts.append(base.lerp(crown, u) + Vector((0.07 * math.sin(u * 5.0 + k), 0.05 * math.sin(u * 3.7 + 1 + k), 0)))
            rad.append(0.105 - 0.035 * u)
        acc.tube(pts, rad, sides=10, col=0.5)
        for to, ln, kind in t["limbs"]:
            grow(acc, rng, lrng, crown, (Vector(to) - crown), ln, t["limb_r"], 0, 3, kinds[kind], stats, keep, ok_branch)
        ob = acc.to_object(f"MAPLE_{name}", c_maple, mats["bark_maple"], origin=base)
        mod = ob.modifiers.new("leaves", "NODES")
        mod.node_group = ng
        # the whole tree leans a hair in the air and comes back: whole cycles per loop
        G.loop_driver(ob, "rotation_euler", 0, 0.0035, 2, phase=0.7 * k)
        G.loop_driver(ob, "rotation_euler", 1, 0.0030, 3, phase=1.9 * k + 0.4)
        total += stats["leaves"]
        print(f"MAPLE {name} leaves:", stats["leaves"])
    print("MAPLE leaves total:", total)


def _pool_axes(look):
    s = sun_dir(look)
    hx = Vector((-s.y, s.x, 0)).normalized()
    hv = s.cross(hx).normalized()
    return s, hx, hv


def gobo_layout(look, far_shade=0.0, around=None):
    """The canopy's clumps as drawn around the openings `around` (default POOLS_BASE): a list of
    (layer, u, v, radius, [16 points])."""
    s, hx, hv = _pool_axes(look)
    rng = random.Random(2024)
    pools = []
    for (x, y, r) in (POOLS_BASE if around is None else around):
        rel = Vector((x, y, ground_z(x, y))) - HERO_FOCUS
        pools.append((rel.dot(hx), rel.dot(hv), r))
    us, vs = [], []
    for gx in (-7.0, 4.2):
        for gy in (-4.2, 4.8):
            rel = Vector((gx, gy, 0.2)) - HERO_FOCUS
            us.append(rel.dot(hx))
            vs.append(rel.dot(hv))
    u0, u1, v0, v1 = min(us) - 0.5, max(us) + 0.5, min(vs) - 0.5, max(vs) + 0.5
    area = (u1 - u0) * (v1 - v0)
    target = int(2.3 * area / 0.36 * (1.7 if far_shade > 0 else 1.0))
    blobs = []
    made = tries = 0
    while made < target and tries < target * 6:
        tries += 1
        u, v = rng.uniform(u0, u1), rng.uniform(v0, v1)
        br = rng.uniform(0.20, 0.55)     # coarse clumps and a small sun disc: clean, steady patch edges
        if math.hypot((u - POOL_C[0]) / (POOL_R[0] + 1.2 * br), (v - POOL_C[1]) / (POOL_R[1] + 1.2 * br)) < 1.0:
            continue                                   # the act's own pool of sun: no clump's edge reaches into it
        if any(math.hypot(u - pu, v - pv) < pr + 0.9 * br for pu, pv, pr in pools):
            continue
        far = far_shade > 0 and rng.random() < 0.41
        c = HERO_FOCUS + hx * u + hv * v + s * (rng.uniform(9.5, 14.5) if far else rng.uniform(6.5, 9.5))
        if c.z < 2.0 or (far and rng.random() > far_shade):
            continue
        tilt_a, tilt_b = rng.uniform(-0.45, 0.45), rng.uniform(-0.45, 0.45)
        ax = (hx + s * tilt_a).normalized()
        ay = (hv + s * tilt_b).normalized()
        n = 16
        ph = rng.uniform(0, 6.28)
        w1, w2, p1, p2 = rng.uniform(0.08, 0.2), rng.uniform(0.04, 0.12), rng.uniform(0, 6.28), rng.uniform(0, 6.28)
        pts = []
        for k in range(n):
            ang = ph + 2 * math.pi * k / n
            rr = br * (0.9 + w1 * math.sin(2 * ang + p1) + w2 * math.sin(3 * ang + p2))   # a soft lobed outline
            pts.append(c + ax * math.cos(ang) * rr + ay * math.sin(ang) * rr)
        blobs.append((made % 2, u, v, br, pts))
        made += 1
    return blobs


def build_gobo(c_lights, look, far_shade=0.0, canopy="reroll", thread_shade=True):
    """The shade of trees that stand up-sun, out of every frame: a layer of leaf-clump shapes 2-5 m up, seen by the
    sun only (not by the cameras, not by the pond's mirror). It leaves the act in a clear pool of sun and opens the
    chosen warm patches (POOLS); everything else falls into cool shade. Two layers drift a few centimetres against
    each other on whole cycles of the loop, so the patches breathe."""
    s, hx, hv = _pool_axes(look)
    added = []
    for (x, y, r) in (POOLS_ADDED if canopy == "v1cut" else []):
        rel = Vector((x, y, ground_z(x, y))) - HERO_FOCUS
        added.append((rel.dot(hx), rel.dot(hv), r))
    layers = [G.MeshAcc(), G.MeshAcc()]
    made = cut = 0
    for layer, u, v, br, pts in gobo_layout(look, far_shade, None if canopy == "v1cut" else POOLS_V2):
        if any(math.hypot(u - pu, v - pv) < pr + 0.9 * br for pu, pv, pr in added):
            cut += 1
            continue                                   # a later opening: this clump is taken out, the rest stay put
        acc = layers[layer]
        base = len(acc.v)
        acc.v.extend(pts)
        acc.c.extend([(0, 0, 0, 0)] * len(pts))
        acc.f.append(tuple(range(base, base + len(pts))))
        made += 1
    for (x, y, br) in (SHADE if thread_shade else []):    # the deliberate shade behind the thread of water
        rel = Vector((x, y, ground_z(x, y))) - HERO_FOCUS
        u, v = rel.dot(hx), rel.dot(hv)
        if math.hypot((u - POOL_C[0]) / (POOL_R[0] + 1.15 * br), (v - POOL_C[1]) / (POOL_R[1] + 1.15 * br)) < 1.0:
            print("SHADE skipped, it would reach into the act's sun:", x, y)
            continue
        c = HERO_FOCUS + hx * u + hv * v + s * 8.0
        acc = layers[0]
        base = len(acc.v)
        for k in range(16):
            ang = 2 * math.pi * k / 16
            rr = br * (0.95 + 0.1 * math.sin(3 * ang + x))
            acc.v.append(c + hx * math.cos(ang) * rr + hv * math.sin(ang) * rr)
            acc.c.append((0, 0, 0, 0))
        acc.f.append(tuple(range(base, base + 16)))
    mat = M.mat_flat("GOBO", "#1A2414", 0.9)
    for i, acc in enumerate(layers):
        ob = acc.to_object(f"SUN_GOBO_{'AB'[i]}", c_lights, mat, smooth=False)
        for k, v in (("visible_camera", False), ("hide_probe_plane", True), ("hide_probe_sphere", True),
                     ("hide_probe_volume", True)):
            try:
                setattr(ob, k, v)
            except (AttributeError, TypeError):
                pass
        G.loop_driver(ob, "location", 0, 0.022, 2, phase=1.1 + 2.3 * i)
        G.loop_driver(ob, "location", 1, 0.018, 3, phase=0.3 + 1.7 * i)
    print("GOBO shapes:", made, "cut for later openings:", cut)


# Ground the cameras see directly behind the falling thread and the spout's lip (wide frame, tall frame, between):
# kept in leaf shade, so the bright thread of water has something dark and calm to be seen against.
SHADE = [(-0.81, 1.96, 0.40), (-1.65, 1.73, 0.40), (-1.22, 1.86, 0.40), (-0.45, 2.25, 0.34)]
# What it cost, found too late to change the delivered picture: the same rays of sun that reach that ground pass
# through the maple's red boughs on the way, so shading the ground put out the boughs in the tall frame (662 leaves in
# its top quarter: 49% in sun without these clumps, 22% with them - measured by ray, scene/env_boughs.py).
# `--set v2d` is the set without them.


FALLEN = [  # red and gold leaves lying on the moss: (x, y) centres of loose scatters and how many
    ((-1.75, 0.55), 0.55, 14), ((-0.85, -0.55), 0.30, 3), ((-1.05, 0.40), 0.35, 3), ((0.80, 0.90), 0.30, 3),
    ((-0.25, 1.15), 0.45, 6), ((-2.4, 1.2), 0.7, 12), ((-0.45, -1.05), 0.30, 4), ((1.35, 1.25), 0.5, 5),
    ((-1.2, 1.9), 0.7, 8),
]


def _leaf_may_lie(x, y):
    """Not on the water (the rings pass there), and not within a hand and a half of the tube's posts, the striking
    stone or the spout's post: the act stands on clean moss."""
    if float(T.pond_sdf(np.array([x]), np.array([y]))[0]) < 0.08:
        return False
    if -0.82 < x < 0.22 and -0.50 < y < 0.50:
        return False
    return math.hypot(x - 0.385, y - 0.50) > 0.32


def build_fallen_leaves(c_plants, leaf_mat):
    rng = random.Random(606)
    acc = G.MeshAcc()
    n = 0
    for (cx, cy), spread, count in FALLEN:
        for _ in range(count):
            x, y = cx + rng.gauss(0, spread * 0.5), cy + rng.gauss(0, spread * 0.5)
            if not _leaf_may_lie(x, y):
                continue
            e = 0.02
            nx = -(ground_z(x + e, y) - ground_z(x - e, y)) / (2 * e)
            ny = -(ground_z(x, y + e) - ground_z(x, y - e)) / (2 * e)
            nrm = Vector((nx, ny, 1.0)).normalized()
            h = rng.uniform(0, 6.28)
            ax = Vector((math.cos(h), math.sin(h), 0))
            ax = (ax - nrm * ax.dot(nrm)).normalized()
            ay = nrm.cross(ax)
            rot = Matrix((ax, ay, nrm)).transposed().to_euler("XYZ")
            acc.point((x, y, ground_z(x, y) + 0.006), isleaf=1.0, rot=(rot.x, rot.y, rot.z), scl=rng.uniform(0.8, 1.15),
                      leaf=rng.choice([0.62, 0.72, 0.8, 0.86, 0.95, 1.0]), ph=rng.random(), flut=0.0)
            n += 1
    # and a thin, even fall across the whole garden floor, so no stretch of moss is a bare carpet
    spots = [(rng.uniform(-3.6, 2.4), rng.uniform(-1.9, 3.0)) for _ in range(150)]
    for (x, y) in spots:
        if not _leaf_may_lie(x, y):
            continue
        if rng.random() > min(1.0, max(0.25, (math.hypot(x - 0.1, y - 0.1) - 0.5) / 1.0)):
            continue                                   # sparser toward the act: it stays calm there
        e = 0.02
        nrm = Vector((-(ground_z(x + e, y) - ground_z(x - e, y)) / (2 * e),
                      -(ground_z(x, y + e) - ground_z(x, y - e)) / (2 * e), 1.0)).normalized()
        h = rng.uniform(0, 6.28)
        ax = Vector((math.cos(h), math.sin(h), 0))
        ax = (ax - nrm * ax.dot(nrm)).normalized()
        rot = Matrix((ax, nrm.cross(ax), nrm)).transposed().to_euler("XYZ")
        acc.point((x, y, ground_z(x, y) + 0.006), isleaf=1.0, rot=(rot.x, rot.y, rot.z), scl=rng.uniform(0.6, 1.0),
                  leaf=rng.choice([0.5, 0.58, 0.64, 0.7, 0.8, 0.9, 1.0]), ph=rng.random(), flut=0.0)
        n += 1
    leaf = G.maple_leaf_mesh("MAPLE_LEAF_FALLEN_SRC", lobes_detail=2)
    leaf.data.materials.append(leaf_mat)
    ob = acc.to_object("FALLEN_LEAVES", c_plants, None)
    mod = ob.modifiers.new("leaves", "NODES")
    mod.node_group = G.gn_leaves("GN_FALLEN_LEAVES", leaf, flutter=0.0)
    print("fallen leaves:", n)


MAPLES_FILE = os.path.join(ROOT, "scene", "env_maples.blend")


def import_maples(c_maple, leaf_mat):
    """The four maples exactly as they were grown for the first final (v1, 17:05): scene/env_maples.blend.
    build_maples() grows them from MAPLES, but until 17:28 a tree's skeleton depended on where the cameras stood
    when it was grown, so the trees of that hour cannot be regrown leaf for leaf; they are kept as grown.
    `--regrow` grows new ones with the stable grower instead."""
    with bpy.data.libraries.load(MAPLES_FILE, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n.startswith("MAPLE_") and not n.endswith("_SRC")]
    for o in dst.objects:
        c_maple.objects.link(o)
    leaf = bpy.data.objects.get("MAPLE_LEAF_SRC")
    leaf.data.materials.clear()
    leaf.data.materials.append(leaf_mat)       # today's leaf, with its veins
    print("MAPLES imported as grown:", sorted(o.name for o in dst.objects))


TRUNKS = [  # old cedars standing in the garden and beyond: (x, y, radius at the foot, height)
    (-5.9, 1.3, 0.17, 7.5), (-7.2, 0.2, 0.21, 8.0), (-8.6, 2.2, 0.19, 8.0), (-5.0, 5.0, 0.20, 8.0),
    (-1.5, 4.7, 0.18, 7.5), (0.8, 5.0, 0.22, 8.0), (-3.0, 5.6, 0.16, 7.0), (-10.5, 0.2, 0.2, 8.0),
    (-9.4, 4.0, 0.18, 8.0), (2.6, 4.4, 0.17, 7.0),
    # two that stand in the wide frame's top edge, right of the spout, so the haze there has something in it
    (0.03, 2.54, 0.16, 7.5), (-0.68, 3.32, 0.19, 8.0),
]


def build_trunks(c_far, mat, look):
    rng = random.Random(55)
    acc = G.MeshAcc()
    for (x, y, r, h) in TRUNKS:
        z = ground_z(x, y)
        if blocks_act(look, x, y, z + h, r):
            print("TRUNK skipped, it would shade the act:", x, y)
            continue
        lean = Vector((rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02), 1)).normalized()
        pts, rad = [], []
        n = 12
        for i in range(n + 1):
            t = i / n
            flare = 1.0 + 0.9 * math.exp(-t * h / 0.22)          # the root flare where it meets the moss
            pts.append(Vector((x, y, z - 0.25)) + lean * (t * (h + 0.25)))
            rad.append(r * flare * (1 - 0.45 * t))
        acc.tube(pts, rad, sides=14, col=rng.random())
    acc.to_object("TRUNKS", c_far, mat)


# ----------------------------------------------------------------------------------------------- beyond the fence
def build_grove(c_far, look, mat):
    rng = random.Random(404)
    acc = G.MeshAcc()
    s = sun_dir(look)
    k = 0
    while k < 90:
        x, y = rng.uniform(-13.0, 3.4), rng.uniform(FENCE_Y + 0.6, 11.0)
        if blocks_act(look, x, y, 99.0, 0.3):
            continue             # (first the culms were crowded toward the sun for shafts: together they dimmed the act)
        r0 = rng.uniform(0.032, 0.058)
        lean = Vector((rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), 1)).normalized()
        base = Vector((x, y, ground_z(x, y) - 0.1))
        G.bamboo_cane(acc, base, base + lean * rng.uniform(5.5, 7.5), r0, r0 * 0.55, 0.40, rng.random(), sides=8,
                      bulge=1.05, rng=rng)
        k += 1
    acc.to_object("GROVE", c_far, mat)


def build_far_bushes(c_far):
    src = sources("shrub_02/shrub_02_1k.blend", SHRUB_NAMES, _leafy)
    rng = random.Random(9)
    for k in range(40):
        x, y = rng.uniform(-12.5, 3.2), rng.uniform(FENCE_Y + 0.35, 8.0)
        G.place(src[rng.choice(SHRUB_NAMES)], f"FAR_BUSH_{k:02d}", c_far, (x, y, ground_z(x, y) - 0.05),
                (0, 0, rng.uniform(0, 6.28)), rng.uniform(1.0, 2.2))


def build_haze(c_far, look):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new("HAZE")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("HAZE", me)
    # a slab that starts 0.9 m behind the act as both cameras see it (they look along azimuths 118 and 145 degrees),
    # so the act itself stays clear and everything past it sinks into lit air
    az = math.radians(131.0)
    n = Vector((math.cos(az), math.sin(az), 0))
    depth, width, height = 18.0, 30.0, 2.9      # low: the sun reaches the act through little of it
    ob.scale = (width, depth, height)
    ob.rotation_euler = (0, 0, az - math.pi / 2)
    ob.location = Vector((HERO_FOCUS.x, HERO_FOCUS.y, height / 2 - 0.5)) + n * (1.6 + depth / 2)   # top at 2.4 m
    me.materials.append(M.mat_haze(look["haze"], look["haze_col"], look["haze_aniso"]))
    ob.display_type = "BOUNDS"
    c_far.objects.link(ob)
    return ob


# ----------------------------------------------------------------------------------------------- light, world
def build_lights(c_lights, look):
    d = bpy.data.lights.new("SUN_KEY", "SUN")
    d.color = srgb(look["sun_col"])[:3]
    d.energy = look["sun_e"]
    d.angle = math.radians(look["sun_angle"])
    d.use_shadow = True
    ob = bpy.data.objects.new("SUN_KEY", d)
    s = sun_dir(look)
    ob.location = s * 6.0 + Vector((0, 0, 0.4))
    ob.rotation_euler = (-s).to_track_quat("-Z", "Y").to_euler()
    c_lights.objects.link(ob)
    # the backlit act needs its near side lifted: a broad, soft, warm bounce from camera-left, as if off sunlit
    # moss and water out of frame. No shadows: it only fills.
    b = bpy.data.lights.new("BOUNCE_WARM", "AREA")
    b.shape = "DISK"
    b.size = 2.4
    b.color = srgb("#FFE2BF")[:3]
    b.energy = look["bounce"]
    b.use_shadow = False
    bo = bpy.data.objects.new("BOUNCE_WARM", b)
    bo.location = (-1.0, -2.5, 0.95)
    bo.rotation_euler = (HERO_FOCUS - Vector(bo.location)).to_track_quat("-Z", "Y").to_euler()
    c_lights.objects.link(bo)
    return ob


def build_world(look):
    w = bpy.data.worlds.new("WORLD")
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(os.path.join(ASSETS, "hdri", "ninomaru_teien_2k.hdr"), check_existing=True)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.name = "WORLD_ROT"
    coord = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    tinted = M.mix_col(nt, env.outputs["Color"], srgb(look["world_tint"]), look["world_tint_f"], "MULTIPLY")
    nt.links.new(tinted, bg.inputs["Color"])
    bg.inputs["Strength"].default_value = look["world_e"]
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    # the key is SUN_KEY alone: do not let EEVEE pull a second sun out of the HDRI
    for k, v in (("sun_threshold", 0.0), ("use_sun_shadow", False)):
        try:
            setattr(w, k, v)
        except (AttributeError, TypeError):
            pass
    w.use_fake_user = True
    return w


# ----------------------------------------------------------------------------------------------- main
def main():
    a = args()
    stage = a["stage"]
    look = LOOKS[a["variant"]]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 litter
    scene = bpy.data.scenes[0]
    ENV = coll("ENV", scene.collection)
    LIGHTS = coll("LIGHTS", scene.collection)
    c_ground = coll("ENV_ground", ENV)
    c_rocks = coll("ENV_rocks", ENV)
    c_fence = coll("ENV_fence", ENV)

    if stage >= 2:
        ground = build_terrain(c_ground, M.mat_ground())
        build_rocks(c_rocks)
    else:
        ground = build_terrain(c_ground, M.mat_flat("MOSS", "#3E5A2B", 0.9))
        build_block_rocks(c_rocks, M.mat_flat("STONE", "#3A4148", 0.7))
    if stage >= 3:
        build_fence(c_fence, M.mat_fence_bamboo(), SETS[a["set"]]["board_full"])
    else:
        build_block_fence(c_fence, M.mat_flat("FENCE_BLOCK", "#5A4A30", 0.6))
    if stage >= 4:
        c_plants = coll("ENV_plants", ENV)
        # build_moss_fuzz(c_plants, ground)   # thrown away: at a metre per 1000 pixels the strands read as coarse
        #                                      # grass, not moss. The cushion shader carries the moss instead.
        build_plants(c_plants)
        build_karikomi(c_plants, M.mat_karikomi())
        print("shore stones:", build_shore_stones(c_rocks, random.Random(12)))
    if stage >= 5:
        c_maple = coll("ENV_maple", ENV)
        leaf_mat = M.mat_maple_leaf()
        if a["regrow"] or not os.path.exists(MAPLES_FILE) or a["variant"] != "A":
            build_maples(c_maple, look, {"leaf": leaf_mat, "bark_maple": M.mat_bark("BARK_MAPLE", "trident_maple_bark",
                                                                                    scale=3.0, value=0.55)})
        else:
            import_maples(c_maple, leaf_mat)
        build_fallen_leaves(c_maple, leaf_mat)
    if stage >= 6:
        c_far = coll("ENV_far", ENV)
        build_trunks(c_far, M.mat_bark("BARK_CEDAR", "japanese_cedar_bark", scale=1.6, value=0.85, tint="#A39A92"), look)
        build_grove(c_far, look, M.mat_grove_bamboo())
        # build_far_bushes(c_far)   # thrown away: sparse scanned shrubs, scaled up, read as pale palm cut-outs in the haze
        build_haze(c_far, look)

    build_lights(LIGHTS, look)
    if stage >= 5:
        build_gobo(LIGHTS, look, a["far_shade"], SETS[a["set"]]["canopy"], SETS[a["set"]]["thread_shade"])
    scene.world = build_world(look)

    tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for inst in dg.object_instances:
        o = inst.object
        if o.type == "MESH" and o.data:
            tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
    print(f"ENV stage {stage} look {a['variant']} set {a['set']}: {len(bpy.data.objects)} objects, about {tris} tris with instances")
    os.makedirs(os.path.dirname(a["out"]), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=a["out"], compress=True)
    try:
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_mainfile()
    except Exception as e:
        print("paths:", e)
    print("SAVED:", a["out"])


if __name__ == "__main__":
    main()
