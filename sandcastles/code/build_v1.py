"""Assemble one 7-second segment of "Sandcastles All the Way Down" and optionally render it.  OWNER: loop5-fable.

  blender -b -P build.py -- --seg 0 --shape 16x9 --still 75 --out progress/look.png
  blender -b -P build.py -- --seg 2 --shape 9x16 --frames 0 209 --tag final
  blender -b -P build.py -- --seg 0 --step "floors blocked in"        (saves a timelapse step, no render)

Segment k: station k acts at level 0 (scale 1); station k+1 is level 1 (1/8): its mold is filled, flips, lands at
frame 210 == frame 0 of segment k+1. Levels -2,-1 are the older stations (x64, x8, static), levels 2..4 wait.
The camera is fixed; ROOT scales by 8**zoom_u(s) about the origin.
"""
import bpy, sys, os, math, argparse, importlib, time, re
from mathutils import Vector, Euler

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import common as C
import floors

T0 = time.time()
LEVELS = list(range(-2, 5))
PI = math.pi


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--seg", type=int, default=0)
    p.add_argument("--shape", default="16x9")
    p.add_argument("--still", type=float, default=None, help="segment-local frame to render as a still")
    p.add_argument("--frames", type=int, nargs="+", default=None, help="a b [step]")
    p.add_argument("--out", default=None)
    p.add_argument("--tag", default="test")
    p.add_argument("--res", type=int, default=100)
    p.add_argument("--samples", type=int, default=None)
    p.add_argument("--look", default="A")
    p.add_argument("--step", default=None, help="save a timelapse step with this description")
    p.add_argument("--save", default=None)
    p.add_argument("--load", default=None, help="render a saved segment .blend instead of building")
    p.add_argument("--nosand", action="store_true")
    p.add_argument("--mblur", type=int, default=1)
    p.add_argument("--sun", type=float, default=None, help="override sun azimuth offset (deg)")
    p.add_argument("--planar", type=int, default=0)
    p.add_argument("--noprops", action="store_true")
    p.add_argument("--resume", action="store_true", help="skip frames that already exist")
    p.add_argument("--remap2", action="store_true",
                   help="60 fps in-betweens: time-remap x2 so NEW frame n is OLD frame n/2 (render the odd ones)")
    p.add_argument("--surf", type=int, default=None, help="force sand.SURFACE (opus's damp-sand skin) on/off")
    p.add_argument("--tree", type=float, nargs=3, default=[-1.75, 2.40, 0.38],
                   help="x y scale of the potted olive in each court (scale 0 = none)")
    p.add_argument("--levels", type=int, nargs=2, default=[-1, 4])
    p.add_argument("--brushpose", action="store_true", help="look frame: put the blocked brush where it shows")
    p.add_argument("--set", nargs="*", default=[], help="look/camera overrides: az=-115 sky=0.1 cam.pos=1,2,3")
    return p.parse_args(argv)


A = parse()
LEVELS = list(range(A.levels[0], A.levels[1] + 1))

# ------------------------------------------------------------------ helpers

def sm(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def sm2(x):
    return C._smootherstep(x)


def fcurves_of(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    out = []
    try:
        for layer in act.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out.extend(cb.fcurves)
    except Exception:
        out = list(getattr(act, "fcurves", []))
    return out


def set_interp(idb, mode="LINEAR"):
    for fc in fcurves_of(idb):
        for kp in fc.keyframe_points:
            kp.interpolation = mode


def key_vis(ob, spans, children=True):
    """Visible only inside the given [(s_on, s_off), ...] (seconds). Keyed on hide_render + hide_viewport."""
    obs = [ob] + (list(ob.children_recursive) if children else [])
    for o in obs:
        for f in range(0, C.SEG_FRAMES + 1):
            s = f / C.FPS
            vis = any(a <= s < b for a, b in spans)
            if f == 0 or f == C.SEG_FRAMES or vis != getattr(o, "_pv", None):
                pass
            o.hide_render = not vis
            o.hide_viewport = not vis
            o.keyframe_insert("hide_render", frame=f)
            o.keyframe_insert("hide_viewport", frame=f)
        set_interp(o, "CONSTANT")


def link(ob, parent=None):
    if ob.name not in bpy.context.scene.collection.objects and not ob.users_collection:
        bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def dup_hierarchy(root):
    """Duplicate an object and all its descendants (shared mesh data and actions), keeping the hierarchy."""
    m = {}
    for o in [root] + list(root.children_recursive):
        c = o.copy()
        bpy.context.scene.collection.objects.link(c)
        m[o] = c
    for o, c in m.items():
        if o is not root and o.parent in m:
            c.parent = m[o.parent]
            c.matrix_parent_inverse = o.matrix_parent_inverse.copy()
    return m[root]


def empty(name, parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.2
    bpy.context.scene.collection.objects.link(e)
    if parent:
        e.parent = parent
    return e


# ------------------------------------------------------------------ parts from the team (with stand-ins)

def _try(modname):
    try:
        return importlib.import_module(modname)
    except Exception as e:
        print(f"[build] {modname} not available: {e!r}")
        return None


sculpt = _try("sculpt")
props = None if A.noprops else _try("props")
sand = None if A.nosand else _try("sand")
if sand is not None and A.surf is not None:
    sand.SURFACE = bool(A.surf)
if sand is not None and A.brushpose:
    sand.BRUSH_TEST_POSE = (-0.66, C.SCULPT_Y - 0.05, math.radians(180), math.radians(-12), C.Z_FLOOR)

_tmpl = {}


def _standin_mat(name, hexcol, rough):
    m = bpy.data.materials.get(name)
    if m:
        return m
    nt = floors.NT(name)
    nt.set(Base_Color=floors.srgb(hexcol), Roughness=rough)
    return nt.mat


def _frustum(name, r0, r1, h, mat, shell=False):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=r0, radius2=r1, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, h / 2))
    if shell:
        low = [f for f in bm.faces if all(abs(v.co.z) < 1e-6 for v in f.verts)]
        bmesh.ops.delete(bm, geom=low, context="FACES")
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if shell:
        md = ob.modifiers.new("solid", "SOLIDIFY")
        md.thickness = C.MOLD_WALL
        md.offset = 1.0
    return ob


def template(kind, st):
    """One template object per (kind, station); instances share its mesh."""
    key = (kind, st)
    if key in _tmpl:
        return _tmpl[key]
    ob = None
    if sculpt is not None:
        try:
            ob = sculpt.make_sculpture(st) if kind == "sculpture" else sculpt.make_mold(st)
        except Exception as e:
            print(f"[build] sculpt.{kind}({st}) failed: {e!r}")
    if ob is None:
        if kind == "sculpture":
            ob = _frustum(f"standin_sculpt{st}", 0.5, 0.36, C.HS, _standin_mat("standin_sand", "#C9A46B", 0.85))
        else:
            ob = _frustum(f"standin_mold{st}", 0.53, 0.39, C.HM, _standin_mat("standin_mold", "#17B3AE", 0.3), True)
    ob.name = f"TMPL_{kind}_{st}"
    ob.hide_render = True
    ob.hide_viewport = True
    ob.location = (0, 0, -1000)
    _tmpl[key] = ob
    return ob


def instance(kind, st, name, parent):
    t = template(kind, st)
    ob = t.copy()
    ob.name = name
    ob.hide_render = False
    ob.hide_viewport = False
    ob.location = (0, 0, 0)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    return ob


# ------------------------------------------------------------------ choreography of the molds (level units)

TILT = math.radians(0.9)      # the mold touches down one edge first, then rocks flat


def lift_pose(s):
    """This station's mold (level 0): just landed over the sculpture at s=0 (edge first), rocks flat, is patted,
    then lifted straight up and away."""
    x, y, z = C.SCULPT_POS
    E = C.EV
    dz = 0.0
    ry = 0.0
    rx = 0.0
    if s < E["settle_end"]:
        q = s / E["settle_end"]
        rx = TILT * (1 - q) ** 2 * math.cos(q * PI * 1.5)
        dz += C.R_MOLD * abs(math.sin(rx))
    if s > E["lift0"]:
        dz += 0.02 * sm((s - E["lift0"]) / 0.25)
        xq = max(0.0, (s - 1.28) / 1.3)
        dz += 3.0 * xq * xq
        d = s - E["lift0"]
        ry = math.radians(1.3) * math.sin(2 * PI * d / 0.42) * math.exp(-d / 0.35)
    return (x, y, z + dz), (rx, ry, 0.0)


def flip_pose(s):
    """The next mold (level 1 units): waits opening-up against its back wall, rises, turns over toward the
    camera while travelling to the sculpture spot, comes down and touches at s = T (== lift_pose(0))."""
    E = C.EV
    y0, y1 = C.MOLD_WAIT_Y, C.SCULPT_Y
    zf = C.Z_FLOOR
    if s <= E["flip0"]:
        return (0.0, y0, zf + C.HM), (PI, 0.0, 0.0)
    p = min(1.0, (s - E["flip0"]) / (E["flip_land"] - E["flip0"]))
    y = y0 + (y1 - y0) * sm2((p - 0.03) / 0.65)
    tilt = TILT * sm((p - 0.70) / 0.30)
    rx = PI + PI * sm2((p - 0.18) / 0.60) + tilt
    lift = 0.10 * sm(p / 0.25)
    # descent: most of it eased, the last hair still arriving with a little speed (a placed thing, not a dropped one)
    d1 = sm2((p - 0.40) / 0.50)
    d2 = max(0.0, (p - 0.86) / 0.14)
    z = (C.HM + lift) * (1.0 - 0.965 * d1) * (1.0 - d2) if p < 0.9 else (C.HM + lift) * 0.035 * (1.0 - d2)
    z += C.R_MOLD * abs(math.sin(tilt))
    wob = math.radians(2.0) * math.sin(PI * min(1.0, p / 0.85)) * (1 - min(1.0, p / 0.85))
    return (0.0, y, zf + z), (rx, wob, 0.0)


def bake(ob, fn, f0=0, f1=None, scale_fn=None):
    f1 = C.SEG_FRAMES if f1 is None else f1
    ob.rotation_mode = "XYZ"
    for f in range(f0, f1 + 1):
        loc, rot = fn(f / C.FPS)
        ob.location = loc
        ob.rotation_euler = rot
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_euler", frame=f)
    set_interp(ob, "LINEAR")


# ------------------------------------------------------------------ scene

def build(seg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 0, C.SEG_FRAMES - 1
    sc.render.fps = C.FPS
    root = empty("ROOT")
    for f in range(0, C.SEG_FRAMES + 1):
        r = C.root_scale(f / C.FPS)
        root.scale = (r, r, r)
        root.keyframe_insert("scale", frame=f)
    set_interp(root, "LINEAR")

    L = {}
    made = {}
    for j in LEVELS:
        st = (seg + j) % C.N_STATIONS
        e = empty(f"L{j}_st{st}", root)
        sca = C.SCALE ** (-j)
        e.scale = (sca, sca, sca)
        L[j] = e
        # the outermost level only ever shows the strip of floor just beyond the court's walls
        outer = (-C.POCKET_HALF_W - 0.9, C.POCKET_HALF_W + 0.9, -C.POCKET_FRONT - 0.6, C.POCKET_BACK + 1.2) \
            if j == LEVELS[0] else None
        floors.build_court(st, e, f"court_L{j}", outer=outer, cap=(j == LEVELS[-1]))
        if j <= -1:
            pass
        elif j == 0:
            sp = instance("sculpture", st, "sculpt_L0", e)
            sp.location = C.SCULPT_POS
            made["sculpture"] = sp
            mo = instance("mold", st, "mold_L0", e)
            bake(mo, lift_pose)
            key_vis(mo, [(-1, C.EV["mold_gone"] + 0.3)])
            made["mold"] = mo
        elif j == 1:
            mo = instance("mold", st, "mold_L1", e)
            bake(mo, flip_pose)
            sp = instance("sculpture", st, "sand_in_mold_L1", mo)   # rides inside the mold from "full" on
            key_vis(sp, [(C.EV["flip0"], 99)])
            made["next_mold"] = mo
            made["next_sand"] = sp
        else:
            mo = instance("mold", st, f"mold_L{j}", e)
            mo.location, mo.rotation_euler = flip_pose(0.0)
    # quiet life: a potted olive tree stands on the upper floor up-sun of every court (so a tiny one stands by
    # every pocket); only its dappled, swaying shadow reaches the court, in the foreground, clear of the act
    if props is not None and A.tree and A.tree[2] > 0:
        try:
            tx, ty, tsc = A.tree
            t0 = props.make_tree(seed=0)
            for j in LEVELS:
                if j < 0:
                    continue
                tr = t0 if j == 0 else dup_hierarchy(t0)
                tr.name = f"tree_L{j}"
                tr.parent = L[j]
                tr.location = (tx, ty, C.Z_FLOOR)
                tr.scale = (tsc, tsc, tsc)
            made["tree"] = t0
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"[build] props.make_tree failed: {e!r}")
    if A.planar:
        for j in (0, 1):
            lp = bpy.data.lightprobes.new(f"refl_L{j}", "PLANE")
            lo = bpy.data.objects.new(f"refl_L{j}", lp)
            bpy.context.scene.collection.objects.link(lo)
            lo.parent = L[j]
            lo.location = (0.0, (C.WALL_BACK - C.COURT_FRONT) / 2, C.Z_FLOOR)
            lo.scale = (C.COURT_HALF_W, (C.WALL_BACK + C.COURT_FRONT) / 2, 1.0)
            for k, v in dict(influence_distance=0.02, clip_start=0.002).items():
                try:
                    setattr(lp, k, v)
                except Exception as e:
                    print("[probe]", k, e)
    if sand is not None:
        try:
            made["sand"] = sand.build(seg % C.N_STATIONS, L[0], sculpture_obj=made["sculpture"],
                                      next_sculpture_obj=template("sculpture", (seg + 1) % C.N_STATIONS),
                                      seed=seg % C.N_STATIONS)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"[build] sand.build failed: {e!r}")
    setup_world_light(seg)
    setup_cameras(seg, L, made)
    setup_render()
    return made


LOOKS = {
    # name: sun elevation, azimuth (deg, light travels toward (-sin a, cos a)), sun energy, sun colour, sky strength
    "A": dict(elev=21.0, az=-112.0, sun=9.0, col="#FFD3A1", sky=0.14, view="AgX", look="AgX - Medium High Contrast",
              exposure=0.0, angle=2.2, skysat=0.6),
    "B": dict(elev=29.0, az=-126.0, sun=8.0, col="#FFE8D0", sky=0.22, view="AgX", look="AgX - Base Contrast",
              exposure=0.0, angle=3.0, skysat=0.85),
}


def _overrides():
    for kv in A.set:
        k, v = kv.split("=", 1)
        val = tuple(float(x) for x in v.split(",")) if "," in v else (float(v) if re.match(r"^-?[0-9.]+$", v) else v)
        if k.startswith("cam."):
            CAMS[A.shape][k[4:]] = val
        elif k.startswith("ee."):
            EEV[k[3:]] = (int(val) if float(val).is_integer() and k[3:] not in ("bokeh_max_size",) else val) if not isinstance(val, str) else (val == "True" if val in ("True", "False") else val)
        else:
            LOOKS[A.look][k] = val


EEV = {}


def setup_world_light(seg):
    sc = bpy.context.scene
    lk = LOOKS[A.look]
    w = bpy.data.worlds.new("World")
    sc.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    for typ in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE"):
        try:
            sky.sky_type = typ
            break
        except Exception:
            continue
    for k, v in dict(sun_disc=False, sun_elevation=math.radians(lk["elev"]),
                     sun_rotation=math.radians(180.0 - lk["az"]), altitude=0.0, air_density=1.0,
                     aerosol_density=1.6, dust_density=1.6, ozone_density=1.0).items():
        try:
            setattr(sky, k, v)
        except Exception:
            pass
    bg.inputs["Strength"].default_value = lk["sky"]
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = lk.get("skysat", 1.0)
    nt.links.new(sky.outputs[0], hsv.inputs["Color"])
    nt.links.new(hsv.outputs[0], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])

    ld = bpy.data.lights.new("Sun", "SUN")
    ld.energy = lk["sun"]
    ld.color = floors.srgb(lk["col"])[:3]
    ld.angle = math.radians(lk["angle"])
    sun = bpy.data.objects.new("Sun", ld)
    sc.collection.objects.link(sun)
    sun.rotation_mode = "XYZ"
    for f in range(0, C.SEG_FRAMES + 1):
        tg = seg * C.T + f / C.FPS
        ph = 2 * PI * tg / C.LOOP_SECONDS
        az = lk["az"] + (A.sun if A.sun is not None else 0.0) + 5.0 * math.sin(ph)
        sun.rotation_euler = (PI / 2 - math.radians(lk["elev"] + 0.8 * math.sin(ph + 1.3)), 0.0, math.radians(az))
        sun.keyframe_insert("rotation_euler", frame=f)
        ld.energy = lk["sun"] * (1.0 + 0.04 * math.sin(2 * ph + 0.6))
        ld.keyframe_insert("energy", frame=f)
    set_interp(sun, "LINEAR")
    set_interp(ld, "LINEAR")
    for k, v in dict(shadow_maximum_resolution=0.0005, use_shadow_jitter=True, shadow_jitter_overblur=10.0,
                     shadow_filter_radius=1.0).items():
        try:
            setattr(ld, k, v)
        except Exception as e:
            print("[light]", k, e)


CAMS = {
    # position, look-at target, lens (mm, 36 mm sensor on the long side), f-stop
    "16x9": dict(pos=(2.85, -2.95, 2.75), tgt=(0.10, 0.80, 0.44), lens=44.0, fstop=0.8),
    "9x16": dict(pos=(0.95, -2.45, 3.55), tgt=(0.0, 0.80, 0.34), lens=40.0, fstop=0.8),
}


def setup_cameras(seg, L, made):
    sc = bpy.context.scene
    # focus target: the sculpture early, then the next mold as it fills and flips (which ends up at the same spot)
    foc = empty("FOCUS")
    sx, sy, sz = C.SCULPT_POS
    for f in range(0, C.SEG_FRAMES + 1):
        s = f / C.FPS
        r = C.root_scale(s)
        a = Vector((sx, sy, sz + 0.30)) * r
        (mx, my, mz), _ = flip_pose(s)
        hgt = -0.45 if s <= C.EV["flip0"] else -0.45 + 0.75 * sm((s - C.EV["flip0"]) / 0.8)
        b = Vector((mx, my, mz + hgt)) * (r / C.SCALE)
        w = sm2((s - 3.0) / 2.2)
        foc.location = a.lerp(b, w)
        foc.keyframe_insert("location", frame=f)
    set_interp(foc, "LINEAR")
    for name, cd in CAMS.items():
        cam_d = bpy.data.cameras.new("CAM" + name)
        cam = bpy.data.objects.new("CAM" + name, cam_d)
        sc.collection.objects.link(cam)
        cam.location = cd["pos"]
        d = Vector(cd["tgt"]) - Vector(cd["pos"])
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        cam_d.sensor_fit = "HORIZONTAL" if name == "16x9" else "VERTICAL"
        cam_d.sensor_width = 36.0
        cam_d.sensor_height = 36.0
        cam_d.lens = cd["lens"]
        cam_d.clip_start = 0.05
        cam_d.clip_end = 3000.0
        cam_d.dof.use_dof = True
        cam_d.dof.focus_object = foc
        cam_d.dof.aperture_fstop = cd["fstop"]
        cam_d.dof.aperture_blades = 0
    sc.camera = bpy.data.objects["CAM" + A.shape]
    w, h = (1920, 1080) if A.shape == "16x9" else (1080, 1920)
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = A.res


def setup_render():
    sc = bpy.context.scene
    lk = LOOKS[A.look]
    sc.render.engine = "BLENDER_EEVEE"
    ee = sc.eevee
    opts = dict(taa_render_samples=A.samples or 32, use_raytracing=True, ray_tracing_method="SCREEN",
                use_shadows=True, shadow_ray_count=2, shadow_step_count=6, use_fast_gi=False,
                bokeh_max_size=60.0, bokeh_threshold=1.0, use_bokeh_jittered=False,
                use_volumetric_shadows=False, light_threshold=0.01, use_overscan=True, overscan_size=6.0,
                motion_blur_steps=1, motion_blur_shutter=0.5, motion_blur_depth_scale=100.0, motion_blur_max=96)
    opts.update(EEV)
    for k, v in opts.items():
        try:
            setattr(ee, k, v)
        except Exception as e:
            print("[eevee]", k, e)
    try:
        rt = ee.ray_tracing_options
        rt.resolution_scale = "1"
        rt.use_denoise = True
        rt.screen_trace_quality = 0.5
        rt.trace_max_roughness = 0.4
    except Exception as e:
        print("[eevee rt]", e)
    sc.render.use_motion_blur = bool(A.mblur)
    try:
        sc.render.motion_blur_shutter = 0.4
    except Exception:
        pass
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.compression = 15
    sc.view_settings.view_transform = lk["view"]
    try:
        sc.view_settings.look = lk["look"]
    except Exception as e:
        print("[look]", e)
    sc.view_settings.exposure = lk["exposure"]
    sc.render.use_file_extension = True


def main():
    _overrides()
    if A.load:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(A.load))
        sc = bpy.context.scene
        sc.camera = bpy.data.objects["CAM" + A.shape]
        w, h = (1920, 1080) if A.shape == "16x9" else (1080, 1920)
        sc.render.resolution_x, sc.render.resolution_y = w, h
        sc.render.resolution_percentage = A.res
        if A.samples:
            sc.eevee.taa_render_samples = A.samples
        for k, v in EEV.items():
            setattr(sc.eevee, k, v)
        sc.render.use_motion_blur = bool(A.mblur)
    else:
        build(A.seg)
    sc = bpy.context.scene
    if A.remap2:
        sc.render.frame_map_old = 1
        sc.render.frame_map_new = 2
        sc.render.motion_blur_shutter = 0.8      # same exposure time as 0.4 of a 30 fps frame
    print(f"[build] seg {A.seg} built in {time.time() - T0:.1f}s; objects={len(bpy.data.objects)}")
    if A.step:
        sc.frame_set(75)
        print("[build] step ->", C.save_step(A.step, who="fable"))
    if A.save:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(A.save), compress=True)
    if A.still is not None:
        f = int(A.still)
        sc.frame_set(f)
        out = A.out or os.path.join(ROOT, "renders", A.tag, f"seg{A.seg}_{A.shape}_{f:04d}.png")
        sc.render.filepath = os.path.abspath(out)
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[build] still f{f} -> {out}  render {time.time() - t:.2f}s")
    if A.frames:
        a, b = A.frames[0], A.frames[1]
        sc.frame_start, sc.frame_end = a, b
        sc.frame_step = A.frames[2] if len(A.frames) > 2 else 1
        d = A.out or os.path.join(ROOT, "renders", A.tag, A.shape)
        os.makedirs(d, exist_ok=True)
        sc.render.filepath = os.path.join(os.path.abspath(d), f"seg{A.seg}_")
        sc.render.use_overwrite = not A.resume
        sc.render.use_placeholder = False
        t = time.time()
        bpy.ops.render.render(animation=True)
        n = len(range(a, b + 1, sc.frame_step))
        print(f"[build] frames {a}..{b} step {sc.frame_step}: {time.time() - t:.1f}s total, "
              f"{(time.time() - t) / n:.2f}s/frame")


main()
