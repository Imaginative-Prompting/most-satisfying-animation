"""Render timelapse stills from saved steps. Runs inside Blender, one process for many steps:

  blender -b --factory-startup --python tools/timelapse_render.py -- [--steps a.blend b.blend ...] [--force]
          [--views witness,lens] [--only-new]

For each step NNNN-slug.blend it writes into timelapse/frames/:
  NNNN-witness.png  the whole set from outside, with both shot cameras standing in it (proxies + frustums)
  NNNN-lens.png     the view through CAM_16x9
  NNNN.json         stats + the witness grid projected to 2D (the compositor draws Blender's floor grid)
How each step is drawn (Blender's working looks giving way to the render) comes from timelapse/plan.json:
  "witness_cam": {"loc": [...], "target": [...], "lens": mm}, "frame": animation frame to show,
  "looks": [[from_step, witness_look, lens_look], ...]  looks: solid | texture | eevee
  "res": [w, h], "lens_scale": 0.5 (lens stills are smaller while they are the inset), "eevee_samples": 16
A step whose outputs are newer than its .blend is skipped unless --force: re-running only renders new steps.
"""
import bpy, bmesh, json, math, os, sys, time
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEPS = os.path.join(ROOT, "timelapse", "steps")
FRAMES = os.path.join(ROOT, "timelapse", "frames")
PLAN = os.path.join(ROOT, "timelapse", "plan.json")
OKABE = {"16x9": (0.902, 0.624, 0.0), "9x16": (0.337, 0.706, 0.914)}  # orange, sky blue (colorblind-safe)

DEFAULT_PLAN = {
    "witness_cam": {"loc": [-2.9, -3.35, 2.75], "target": [0.25, -0.1, 0.25], "lens": 30.0},
    "frame": 548,
    "looks": [[0, "solid", "solid"], [9999, "eevee", "eevee"]],
    "res": [1920, 1080],
    "lens_scale": 0.5,
    "witness_scale": 1.0,
    "eevee_samples": 16,
    "frustum_len": 2.2,
}


def plan():
    p = dict(DEFAULT_PLAN)
    if os.path.exists(PLAN):
        p.update(json.load(open(PLAN)))
    return p


def look_for(step_no, p):
    w, l = "solid", "solid"
    for frm, wl, ll in sorted(p["looks"]):
        if step_no >= frm:
            w, l = wl, ll
    o = p.get("overrides", {}).get(f"{step_no:04d}")
    if o:
        w, l = o.get("witness", w), o.get("lens", l)
    return w, l


def flat_mat(name, rgb):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*rgb, 1.0)
    em.inputs["Strength"].default_value = 2.0
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def camera_proxy(cam, rgb, length, coll):
    """camera body + frustum as real geometry (renders in any engine), wire-thick via Wireframe modifier"""
    sc = bpy.context.scene
    rx, ry = sc.render.resolution_x, sc.render.resolution_y
    shape = "9x16" if "9x16" in cam.name else "16x9"
    asp = (1080 / 1920) if shape == "16x9" else (1920 / 1080)  # h/w
    d = cam.data
    half_w = (d.sensor_width / 2) / d.lens  # tan of half horizontal fov (sensor fit horizontal for 16x9)
    if shape == "9x16":  # sensor fit auto: sensor_width applies to the larger (vertical) side
        half_h = half_w
        half_w = half_h * (1080 / 1920)
    else:
        half_h = half_w * asp
    L = length
    me = bpy.data.meshes.new(f"TL_FRUSTUM_{cam.name}")
    bm = bmesh.new()
    apex = bm.verts.new((0, 0, 0))
    cs = [bm.verts.new((sx * half_w * L, sy * half_h * L, -L)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    # faces, not bare edges: the Wireframe modifier only builds struts along edges of faces
    for i in range(4):
        bm.faces.new((apex, cs[i], cs[(i + 1) % 4]))
    bm.faces.new(cs)
    # 'up' triangle marker on the top edge, like Blender's camera
    t0 = bm.verts.new((-0.35 * half_w * L, half_h * L * 1.08, -L)); t1 = bm.verts.new((0.35 * half_w * L, half_h * L * 1.08, -L))
    t2 = bm.verts.new((0, half_h * L * 1.45, -L))
    bm.faces.new((t0, t1, t2))
    bm.to_mesh(me); bm.free()
    fr = bpy.data.objects.new(f"TL_FRUSTUM_{cam.name}", me)
    coll.objects.link(fr)
    fr.matrix_world = cam.matrix_world.copy()
    mod = fr.modifiers.new("wire", "WIREFRAME")
    mod.thickness = 0.011
    mod.use_even_offset = True
    mod.use_replace = True
    # body: a small box behind the apex
    bme = bpy.data.meshes.new(f"TL_BODY_{cam.name}")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * 0.10, v.co.y * 0.075, v.co.z * 0.14 + 0.07))
    bm.to_mesh(bme); bm.free()
    body = bpy.data.objects.new(f"TL_BODY_{cam.name}", bme)
    coll.objects.link(body)
    body.matrix_world = cam.matrix_world.copy()
    m = flat_mat(f"TL_MAT_{shape}", rgb)
    for o in (fr, body):
        o.data.materials.append(m)
        o.visible_shadow = False
        o.color = (*rgb, 1.0)  # Workbench 'OBJECT' color
    return [fr, body]


def setup_look(look, p, transparent):
    sc = bpy.context.scene
    r = sc.render
    r.use_motion_blur = False
    if look == "eevee":
        r.engine = "BLENDER_EEVEE"
        sc.eevee.taa_render_samples = int(p["eevee_samples"])
        r.film_transparent = False
    else:
        r.engine = "BLENDER_WORKBENCH"
        sh = sc.display.shading
        sh.light = "STUDIO"
        sh.color_type = "OBJECT" if look == "solid" else "TEXTURE"
        sh.single_color = (0.62, 0.62, 0.62)
        sh.show_cavity = True
        sh.cavity_type = "BOTH"
        sh.show_object_outline = True
        sh.object_outline_color = (0.05, 0.05, 0.05)
        sh.show_shadows = False
        sh.show_specular_highlight = True
        sc.display.render_aa = "8"
        r.film_transparent = transparent
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.look = "None"
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA" if r.film_transparent else "RGB"


def project_grid(cam, step=0.5, extent=8.0, samples=48):
    sc = bpy.context.scene
    lines = []
    n = int(extent / step)
    for axis in (0, 1):
        for i in range(-n, n + 1):
            c = i * step
            pts = []
            for k in range(samples + 1):
                u = -extent + 2 * extent * k / samples
                w = Vector((c, u, 0.0)) if axis == 0 else Vector((u, c, 0.0))
                q = world_to_camera_view(sc, cam, w)
                if q.z > 0.05:
                    pts.append((round(q.x, 5), round(1 - q.y, 5)))
                elif pts:
                    break
            if len(pts) > 1:
                lines.append({"major": i % 2 == 0, "axis": "xy"[axis] if c == 0 else "", "pts": pts})
    return lines


def render_to(path, cam, res, scale):
    sc = bpy.context.scene
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = int(round(scale * 100))
    sc.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    return time.time() - t


def set_cam(obj, c):
    obj.data.lens = c["lens"]
    obj.location = Vector(c["loc"])
    obj.rotation_euler = (Vector(c["target"]) - obj.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()


def prepare(p):
    """after loading a step: object colors, camera proxies, a witness camera. Returns (shot, witness, proxies)"""
    sc = bpy.context.scene
    sc.frame_set(int(p["frame"]))
    for o in sc.objects:  # Workbench 'OBJECT' color: the set in Blender's clay grey, proxies in their own colors
        o.color = (0.62, 0.62, 0.62, 1.0)
        # shadow-only helpers (e.g. the sun's leaf gobos) are never seen by a camera; Workbench ignores ray
        # visibility, so hide them or they float over the set in the clay view
        if o.type == "MESH" and not o.visible_camera:
            o.hide_render = True
    coll = bpy.data.collections.new("TL_HELPERS")
    sc.collection.children.link(coll)
    shot = bpy.data.objects.get("CAM_16x9") or sc.camera
    hero = bpy.data.collections.get("HERO")
    hc = None
    if hero and hero.all_objects:
        pts = [o.matrix_world @ Vector(v) for o in hero.all_objects if o.type == "MESH" and o.name != "PondWater"
               for v in o.bound_box]
        if pts:
            hc = sum(pts, Vector()) / len(pts)
    proxies = []
    for c in [o for o in sc.objects if o.type == "CAMERA" and o.name.startswith("CAM_")]:
        L = 0.5 * (c.matrix_world.translation - hc).length if hc is not None else p["frustum_len"]
        proxies += camera_proxy(c, OKABE["9x16" if "9x16" in c.name else "16x9"], L, coll)
    for o in proxies:
        o.visible_glossy = False
        o.visible_diffuse = False
        o.visible_transmission = False
        o.visible_volume_scatter = False
    wd = bpy.data.cameras.new("TL_WITNESS")
    wd.clip_start, wd.clip_end = 0.05, 200
    wit = bpy.data.objects.new("TL_WITNESS", wd)
    coll.objects.link(wit)
    set_cam(wit, p["witness_cam"])
    return shot, wit, proxies


def stats():
    sc = bpy.context.scene
    meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render and not o.name.startswith("TL_")]
    return {
        "objects": len(meshes),
        "verts": sum(len(o.data.vertices) for o in meshes),
        "materials": len([m for m in bpy.data.materials if m.users and not m.name.startswith("TL_")]),
        "lights": len([o for o in sc.objects if o.type == "LIGHT"]),
        "images": len([i for i in bpy.data.images if i.users and i.source == "FILE"]),
        "animated": len([o for o in sc.objects if o.animation_data and o.animation_data.action]),
    }


def run_job(j, p, shot, wit, proxies):
    """one render: kind 'still' (view witness|lens) or 'orbit' (witness at j['cam']); look solid|texture|eevee"""
    sc = bpy.context.scene
    out = os.path.join(FRAMES, j["out"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    view = j.get("view", "witness")
    look = j["look"]
    if view == "witness":
        for o in proxies:
            o.hide_render = False
        set_cam(wit, j.get("cam", p["witness_cam"]))
        setup_look(look, p, transparent=(look != "eevee"))
        cam = wit
    else:
        if shot is None:
            return None
        for o in proxies:
            o.hide_render = True
        setup_look(look, p, transparent=False)
        if look != "eevee":
            sc.display.shading.show_object_outline = False
            sc.render.image_settings.color_mode = "RGB"
            if sc.world:
                sc.world.color = (0.23, 0.23, 0.24)
        cam = shot
    fmt = j.get("format", "PNG")
    cm = sc.render.image_settings.color_mode
    sc.render.image_settings.file_format = fmt
    sc.render.image_settings.color_mode = cm
    if fmt == "WEBP":
        sc.render.image_settings.quality = 92
    elif fmt == "PNG":
        sc.render.image_settings.compression = 15
    sc.render.resolution_x, sc.render.resolution_y = p["res"]
    side = {}
    if view == "witness" and look != "eevee":
        side["grid"] = project_grid(cam)
    dt = render_to(out, cam, p["res"], j.get("scale", 1.0))
    if side:
        json.dump(side, open(os.path.splitext(out)[0] + ".json", "w"))
    return dt


ONLY = set()


def run_schedule(sched, p, force):
    t_all = time.time()
    for st in sched["steps"]:
        if ONLY and st["step"] not in ONLY:
            continue
        path = os.path.join(STEPS, st["file"])
        mt = os.path.getmtime(path)
        todo = [j for j in st["jobs"] if force or not (os.path.exists(os.path.join(FRAMES, j["out"]))
                                                       and os.path.getmtime(os.path.join(FRAMES, j["out"])) > mt)]
        if not todo:
            print(f"TL skip {st['file']} ({len(st['jobs'])} cached)")
            continue
        t0 = time.time()
        try:
            bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
            tl = time.time() - t0
            meta_p = os.path.join(FRAMES, f"{st['step']:04d}.json")
            json.dump({"step": st["step"], "file": st["file"], "load_s": round(tl, 2), "stats": stats()}, open(meta_p, "w"))
            shot, wit, proxies = prepare(p)
            ts = []
            for j in todo:
                ts.append(run_job(j, p, shot, wit, proxies) or 0)
            print(f"TL done {st['file']} jobs={len(todo)} load={tl:.1f}s render={sum(ts):.1f}s max={max(ts):.2f}s"
                  f" total={time.time() - t0:.1f}s")
        except Exception as e:  # keep going: one broken step must not stop the film
            print(f"TL FAIL {st['file']}: {e!r}")
    print(f"TL all done in {time.time() - t_all:.1f}s")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    force = "--force" in argv
    global ONLY
    if "--only" in argv:
        ONLY = {int(v) for v in argv[argv.index("--only") + 1].split(",")}
    sched_p = os.path.join(ROOT, "timelapse", "schedule.json")
    if "--schedule" in argv:
        sched_p = os.path.abspath(argv[argv.index("--schedule") + 1])
    os.makedirs(FRAMES, exist_ok=True)
    if "--test-cams" in argv:  # try witness poses on the --only steps: frames/test/NNNN-k.png
        cams = json.loads(argv[argv.index("--test-cams") + 1])
        look = argv[argv.index("--look") + 1] if "--look" in argv else "eevee"
        p = plan()
        for f in sorted(os.listdir(STEPS)):
            if f.endswith(".blend") and f[:4].isdigit() and int(f[:4]) in ONLY:
                bpy.ops.wm.open_mainfile(filepath=os.path.join(STEPS, f), load_ui=False)
                shot, wit, proxies = prepare(p)
                for k, c in enumerate(cams):
                    dt = run_job({"view": "witness", "look": look, "cam": c, "out": f"test/{f[:4]}-{k}.png",
                                  "scale": 0.5}, p, shot, wit, proxies)
                    print(f"TL test {f[:4]} cam {k} {dt:.2f}s")
        return
    run_schedule(json.load(open(sched_p)), plan(), force)


main()
