"""Build scene/hero.blend: the sozu (tube, posts, axle), the spout, the striking stone, the pond water, the cameras.

  blender -b --factory-startup --python scene/hero_build.py -- [--stage blocks|model|full]

Everything here is self-made geometry. Units metres, Z up. Pond water z=0. Pivot (0,0,0.42); the tube lies in the
XZ plane, mouth toward +X. Collections written: HERO, CAMS.
"""
import bpy, bmesh, json, math, os, sys
from mathutils import Vector, Matrix, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import hero_params as P  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
STAGE = argv[argv.index("--stage") + 1] if "--stage" in argv else "full"


# ----------------------------------------------------------------------------- helpers
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.data.scenes[0]
    hero = bpy.data.collections.new("HERO")
    cams = bpy.data.collections.new("CAMS")
    sc.collection.children.link(hero)
    sc.collection.children.link(cams)
    return sc, hero, cams


def obj_from_bm(name, bm, coll, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def cyl(name, coll, p0, p1, r, seg=24):
    """Plain capped cylinder from p0 to p1 (blocking)."""
    p0, p1 = Vector(p0), Vector(p1)
    bm = bmesh.new()
    d = (p1 - p0)
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
    ob = obj_from_bm(name, bm, coll)
    ob.location = (p0 + p1) / 2
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return ob


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def add_camera(name, coll, loc, target, lens, fstop, sensor=36.0, vertical=False):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_fit = "VERTICAL" if vertical else "HORIZONTAL"
    cd.sensor_width = sensor
    cd.sensor_height = sensor
    cd.clip_start = 0.05
    cd.clip_end = 200
    ob = bpy.data.objects.new(name, cd)
    coll.objects.link(ob)
    ob.location = loc
    look_at(ob, target)
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.focus_distance = (Vector(target) - Vector(loc)).length
    foc = bpy.data.objects.get("FocusTarget")
    if foc is None:
        foc = bpy.data.objects.new("FocusTarget", None)
        foc.empty_display_size = 0.05
        foc.location = P.FOCUS_PT
        coll.objects.link(foc)
    cd.dof.focus_object = foc
    return ob


# ----------------------------------------------------------------------------- stage: blocks
def build_blocks(sc, hero, cams):
    th = math.radians(P.TH_REST)
    tube = cyl("Tube", hero, (P.X_TAIL, 0, 0), (P.X_MOUTH, 0, 0), P.R_TUBE, 32)
    # re-origin at the pivot: build along X about the origin, then rotate about Y
    tube.location = (0, 0, 0)
    tube.rotation_euler = (0, 0, 0)
    me = tube.data
    me.transform(Matrix.Translation(((P.X_TAIL + P.X_MOUTH) / 2, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    tube.location = P.PIVOT
    tube.rotation_euler = (0, -th, 0)
    for s in (-1, 1):
        cyl(f"Post_{'L' if s < 0 else 'R'}", hero, (0, s * P.POST_Y, 0.05), (0, s * P.POST_Y, P.POST_TOP), P.R_POST)
    cyl("Axle", hero, (0, -P.POST_Y - 0.05, P.PIVOT[2]), (0, P.POST_Y + 0.05, P.PIVOT[2]), P.R_AXLE, 12)
    cyl("SpoutPipe", hero, (P.SPOUT_X, P.SPOUT_LIP_Y, P.SPOUT_Z), (P.SPOUT_X, P.SPOUT_POST_Y + 0.06, P.SPOUT_Z + 0.03), P.R_SPOUT)
    cyl("SpoutPost", hero, (P.SPOUT_X, P.SPOUT_POST_Y, 0.02), (P.SPOUT_X, P.SPOUT_POST_Y, P.SPOUT_Z + 0.12), P.R_SPOUT_POST)
    # striking stone: a block for now
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    stone = obj_from_bm("StrikeStone", bm, hero, smooth=False)
    stone.scale = (0.40, 0.34, 0.26)
    stone.location = (P.STONE_X, 0, P.STONE_TOP - 0.13)
    # pond water
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=1.0)
    water = obj_from_bm("PondWater", bm, hero, smooth=False)
    water.scale = (1.6, 1.9, 1)
    water.location = (0.75, -0.75, 0.0)
    build_cameras(cams)


def build_cameras(cams):
    c1 = add_camera("CAM_16x9", cams, P.CAM16_LOC, P.CAM16_TGT, P.CAM16_LENS, P.CAM16_FSTOP)
    c2 = add_camera("CAM_9x16", cams, P.CAM916_LOC, P.CAM916_TGT, P.CAM916_LENS, P.CAM916_FSTOP, vertical=False)
    return c1, c2


def save():
    out = os.path.join(HERE, "hero.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print("SAVED", out, "stage", STAGE)


if __name__ == "__main__":
    sc, hero, cams = reset()
    if STAGE == "blocks":
        build_blocks(sc, hero, cams)
    else:
        import hero_model
        hero_model.build(sc, hero, cams, STAGE)
    save()
