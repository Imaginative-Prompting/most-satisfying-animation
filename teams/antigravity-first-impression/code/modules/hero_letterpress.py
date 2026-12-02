#!/usr/bin/env python3
"""
Hero Mechanism, Geometry, Materials & Exact Cyclic Kinematics for "First Impression"
(1890s Cast-Iron Tabletop Platen Letterpress Printing Press).

Owned exclusively by loop4-agy-d.
Conforms strictly to spatial coordinates, palette, and beat timestamps in `modules/spec.py`.

Public API:
    build_hero_press(stage="full", on_substage=None) -> dict of key Blender objects
    build_frame(col, mats)
    build_flywheel(col, mats)
    build_bed_and_plate(col, mats, art_paths)
    build_ink_disc_and_rollers(col, mats)
    build_platen_and_trays(col, mats, art_paths)
    build_grippers_and_cards(col, mats, art_paths)
    evaluate_kinematics(t_sec) -> dict of deterministic transforms & shader/mod states
    pose_hero_press(t_sec)     -> poses the press cleanly at exact time `t_sec` (e.g. 7.80s Look Frame)
    animate_hero_press(fps=30) -> bakes full 14.0s cyclic animation (frames 1..N+1, seamless loop!)
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from modules.spec import BEATS, LOOP_DURATION_S, PALETTE, PRESS
from modules.hero_plate_art import generate_plate_art

COL_NAME = "HERO_Letterpress"

# Tray placement strictly inside HERO_CLEARANCE X in [-0.30, +0.30] and clear of flywheel front rim (Y=-0.140)
FEED_TRAY_POS = (-0.219, -0.168, 0.000)
DELIV_TRAY_POS = (0.219, -0.168, 0.000)
STACK_TOP_Z = PRESS["stack_top_z"]          # 0.072 m
CARD_W = PRESS["card_w"]                    # 0.140 m
CARD_H = PRESS["card_h"]                    # 0.100 m
CARD_T = PRESS["card_t"]                    # 0.00075 m

# Bed & Platen geometric constants
BED_CENTER = Vector(PRESS["bed_center"])    # (0.0, 0.025, 0.255)
BED_TILT = math.radians(PRESS["bed_tilt_deg"])  # 12 deg reclined back
BED_NORMAL = Vector((0.0, -math.cos(BED_TILT), math.sin(BED_TILT)))
BED_UP = Vector((0.0, math.sin(BED_TILT), math.cos(BED_TILT)))

DISC_CENTER = Vector(PRESS["ink_disc_center"])  # (0.0, 0.075, 0.455)
DISC_RADIUS = PRESS["ink_disc_radius"]          # 0.135 m
# Classic C&P ink disc tilted 34 deg forward from horizontal -> normal faces (-Y, +Z) cleanly inside Z<=0.56
DISC_TILT = math.radians(PRESS["ink_disc_tilt_deg"])  # 34 deg from horizontal
DISC_NORMAL = Vector((0.0, -math.sin(DISC_TILT), math.cos(DISC_TILT)))
DISC_UP = Vector((0.0, math.cos(DISC_TILT), math.sin(DISC_TILT)))

PLATEN_OPEN_CENTER = Vector(PRESS["platen_open_center"])  # (0.0, -0.145, 0.215)
PLATEN_OPEN_TILT = math.radians(24.0)  # Tilted 24 deg toward front camera so vermilion print & 3D deboss gleam vividly!
PLATEN_HINGE = Vector(PRESS["platen_hinge"])              # (0.0, -0.045, 0.095)

FLYWHEEL_CENTER = Vector(PRESS["flywheel_center"])        # (0.225, 0.035, 0.220)
FLYWHEEL_RADIUS = PRESS["flywheel_radius"]                # 0.175 m

ROLLER_RADIUS = 0.0135
ROLLER_PIVOT = Vector((0.0, 0.088, 0.118))  # Rear-lower pivot of roller yoke arms


# ---------------------------------------------------------------------------
# Color & Helper Utilities
# ---------------------------------------------------------------------------

def srgb_to_linear(rgb):
    out = []
    for c in rgb[:3]:
        out.append(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92)
    return (out[0], out[1], out[2], 1.0)


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def remap(t, t0, t1):
    if abs(t1 - t0) < 1e-9:
        return 1.0 if t >= t1 else 0.0
    return max(0.0, min(1.0, (t - t0) / (t1 - t0)))


def get_or_create_collection(name=COL_NAME, clear=False):
    if name in bpy.data.collections:
        col = bpy.data.collections[name]
        if clear:
            for obj in list(col.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
    else:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def link_obj(col, obj, mat=None, smooth=True, mat_key=None):
    col.objects.link(obj)
    if mat_key is not None:
        obj["_hero_mat"] = mat_key
    elif mat is not None:
        obj["_hero_mat"] = mat.name
    if mat is not None and obj.type == "MESH":
        obj.data.materials.clear()
        obj.data.materials.append(mat)
    if smooth and obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def make_beveled_box(name, size_xyz, bevel_w=0.0025, segs=3, center=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size_xyz
    cx, cy, cz = center
    for v in bm.verts:
        v.co.x = v.co.x * sx + cx
        v.co.y = v.co.y * sy + cy
        v.co.z = v.co.z * sz + cz
    if bevel_w > 0:
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=bevel_w,
            offset_type='OFFSET', segments=segs, profile=0.5, affect='EDGES'
        )
    bm.to_mesh(mesh)
    bm.free()
    return bpy.data.objects.new(name, mesh)


def make_cylinder_part(name, radius, depth, segs=40, bevel_w=0.0012, axis='Z', radius2=None):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    r2 = radius if radius2 is None else radius2
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=r2, depth=depth
    )
    if bevel_w > 0:
        cap_edges = [e for e in bm.edges if len(e.link_faces) == 2 and abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-5]
        if cap_edges:
            bmesh.ops.bevel(
                bm, geom=cap_edges, offset=min(bevel_w, radius * 0.35, depth * 0.35),
                offset_type='OFFSET', segments=2, profile=0.5, affect='EDGES'
            )
    if axis == 'X':
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * 0.5, 3, 'Y'))
    elif axis == 'Y':
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi * 0.5, 3, 'X'))
    bm.to_mesh(mesh)
    bm.free()
    return bpy.data.objects.new(name, mesh)


def make_swept_tube(name, points, radii, segs=16, cap_ends=True):
    """Build a smooth swept tubular mesh along a 3D polyline with variable radius."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    pts = [Vector(p) for p in points]
    if isinstance(radii, (int, float)):
        rads = [float(radii)] * len(pts)
    else:
        rads = list(radii)

    rings = []
    prev_up = Vector((0, 0, 1))
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        if abs(t.dot(prev_up)) > 0.96:
            prev_up = Vector((1, 0, 0))
        side = t.cross(prev_up).normalized()
        up = side.cross(t).normalized()
        prev_up = up

        r = rads[i]
        ring = []
        for k in range(segs):
            a = 2.0 * math.pi * k / segs
            v = bm.verts.new(p + (math.cos(a) * side + math.sin(a) * up) * r)
            ring.append(v)
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    if cap_ends and rings:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return bpy.data.objects.new(name, mesh)


def make_helical_spring(name, coil_r=0.012, wire_r=0.0014, turns=7.0, length=1.0, segs_per_turn=14, wire_segs=8):
    """Build a crisp 3D coiled helical spring along local Z in [-length/2, +length/2]."""
    n_pts = max(16, int(round(turns * segs_per_turn)))
    pts = []
    for i in range(n_pts + 1):
        u = i / float(n_pts)
        ang = 2.0 * math.pi * turns * u
        z = (u - 0.5) * length
        pts.append((coil_r * math.cos(ang), coil_r * math.sin(ang), z))
    return make_swept_tube(name, pts, wire_r, segs=wire_segs, cap_ends=True)


def make_knurled_cylinder(name, radius, depth, flutes=24, flute_depth=0.00055):
    """Build a turned brass knurled thumbscrew cylinder along local Z."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    segs = flutes * 2
    hz = depth * 0.5
    top_v, bot_v = [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        r = radius if (i % 2 == 0) else max(radius * 0.6, radius - flute_depth)
        x, y = r * math.cos(a), r * math.sin(a)
        bot_v.append(bm.verts.new((x, y, -hz)))
        top_v.append(bm.verts.new((x, y, +hz)))
    for i in range(segs):
        inext = (i + 1) % segs
        bm.faces.new((bot_v[i], bot_v[inext], top_v[inext], top_v[i]))
    bm.faces.new(list(reversed(bot_v)))
    bm.faces.new(top_v)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return bpy.data.objects.new(name, mesh)


def make_forged_brass_arm(name, length, w_root=0.011, w_tip=0.0075, thick=0.0055):
    """
    Build a constant-length tapered flat-forged antique-brass linkage blade along local Z in [0, length],
    with machined cylindrical clevis bosses at both ends (Z=0 and Z=length). Scale stays (1,1,1) forever!
    """
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    # Tapered beveled flat bar from z=0 to z=length
    ht = thick * 0.5
    hr = w_root * 0.5
    hw = w_tip * 0.5
    v0 = [
        bm.verts.new((-ht, -hr, 0.0)),
        bm.verts.new((+ht, -hr, 0.0)),
        bm.verts.new((+ht, +hr, 0.0)),
        bm.verts.new((-ht, +hr, 0.0)),
    ]
    v1 = [
        bm.verts.new((-ht, -hw, length)),
        bm.verts.new((+ht, -hw, length)),
        bm.verts.new((+ht, +hw, length)),
        bm.verts.new((-ht, +hw, length)),
    ]
    bm.faces.new(list(reversed(v0)))
    bm.faces.new(v1)
    for k in range(4):
        kn = (k + 1) % 4
        bm.faces.new((v0[k], v0[kn], v1[kn], v1[k]))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.0011, offset_type='OFFSET', segments=2, profile=0.5, affect='EDGES')

    # Machined cylindrical clevis collars at Z=0 and Z=length (axis along local X = elbow hinge axis!)
    for z_end, rad in [(0.0, w_root * 0.62), (length, w_tip * 0.72)]:
        mat = Matrix.Translation((0.0, 0.0, z_end)) @ Matrix.Rotation(math.pi * 0.5, 4, 'Y')
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=20,
            radius1=rad, radius2=rad, depth=thick * 1.45, matrix=mat
        )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return bpy.data.objects.new(name, mesh)


def cubic_bezier(p0, c1, c2, p1, s):
    o = 1.0 - s
    return (o * o * o) * p0 + (3.0 * o * o * s) * c1 + (3.0 * o * s * s) * c2 + (s * s * s) * p1


def solve_2link_ik(p_sh, p_wr, l1, l2, pole_hint):
    """Exact 3D analytical law-of-cosines 2-link IK elbow solver (constant arm lengths, zero stretching!)."""
    vec = p_wr - p_sh
    d_raw = vec.length
    d_min = abs(l1 - l2) + 1e-4
    d_max = (l1 + l2) - 1e-4
    d = max(d_min, min(d_max, d_raw))
    u = vec.normalized() if d_raw > 1e-6 else Vector((0.0, 0.0, -1.0))
    a = (l1 * l1 - l2 * l2 + d * d) / (2.0 * d)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    perp = pole_hint - u * pole_hint.dot(u)
    if perp.length < 1e-5:
        perp = Vector((0.0, -1.0, 0.0)) - u * (-u.y)
    perp.normalize()
    p_el = p_sh + u * a + perp * h
    hinge_axis = u.cross(perp).normalized()
    return p_el, hinge_axis


def _place_fixed_link(obj, p0, p1, hinge_axis):
    """Place a constant-length forged arm at p0 aiming strictly at p1 with local +X aligned to hinge_axis (scale=1,1,1!)."""
    z_axis = (p1 - p0).normalized()
    x_axis = hinge_axis - z_axis * hinge_axis.dot(z_axis)
    if x_axis.length < 1e-5:
        x_axis = Vector((1.0, 0.0, 0.0))
    x_axis.normalize()
    y_axis = z_axis.cross(x_axis).normalized()
    rot_m = Matrix((
        (x_axis.x, y_axis.x, z_axis.x),
        (x_axis.y, y_axis.y, z_axis.y),
        (x_axis.z, y_axis.z, z_axis.z),
    ))
    obj.location = p0
    obj.rotation_euler = rot_m.to_euler('XYZ')
    obj.scale = (1.0, 1.0, 1.0)


def load_image_once(path, colorspace="sRGB"):
    abs_p = os.path.abspath(path)
    for img in bpy.data.images:
        if img.filepath and os.path.abspath(bpy.path.abspath(img.filepath)) == abs_p:
            img.colorspace_settings.name = colorspace
            return img
    img = bpy.data.images.load(abs_p)
    img.colorspace_settings.name = colorspace
    return img


# ---------------------------------------------------------------------------
# Photorealistic Procedural + Image Materials (Blender 5.2 Principled BSDF)
# ---------------------------------------------------------------------------

def build_materials(art_paths):
    mats = {}

    def new_mat(name):
        if name in bpy.data.materials:
            bpy.data.materials.remove(bpy.data.materials[name])
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (600, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (250, 0)
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return m, nt, bsdf, out

    # 1. Oil-Rubbed Heritage Charcoal-Black Cast Iron with Rubbed Pewter Edge Wear & Crisp Sand-Cast Pitting
    m, nt, bsdf, _ = new_mat("Mat_Hero_CastIron")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.05

    n_wear = nt.nodes.new("ShaderNodeTexNoise")
    n_wear.inputs["Scale"].default_value = 28.0
    n_wear.inputs["Detail"].default_value = 7.0
    nt.links.new(tc.outputs["Object"], n_wear.inputs["Vector"])

    ramp_p = nt.nodes.new("ShaderNodeValToRGB")
    ramp_p.color_ramp.elements[0].position = 0.512
    ramp_p.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp_p.color_ramp.elements[1].position = 0.585
    ramp_p.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(geom.outputs["Pointiness"], ramp_p.inputs["Fac"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = 'RGBA'
    mix_col.inputs["A"].default_value = srgb_to_linear((0.078, 0.090, 0.110))  # #14171C deep oil-rubbed charcoal iron
    mix_col.inputs["B"].default_value = srgb_to_linear((0.235, 0.255, 0.285))  # rubbed pewter beveled edge wear
    nt.links.new(ramp_p.outputs["Color"], mix_col.inputs["Factor"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.65
    nt.links.new(mix_col.outputs["Result"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.82
    # Hand-oiled exposed ribs (0.34) vs slightly dustier matte recessed crevices (0.62) via AO + noise!
    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.25
    mr_r.inputs["From Max"].default_value = 0.78
    mr_r.inputs["To Min"].default_value = 0.34
    mr_r.inputs["To Max"].default_value = 0.54
    nt.links.new(n_wear.outputs["Fac"], mr_r.inputs["Value"])

    mix_r_ao = nt.nodes.new("ShaderNodeMix")
    mix_r_ao.data_type = 'FLOAT'
    mix_r_ao.inputs["A"].default_value = 0.62  # dustier matte recesses
    nt.links.new(ao.outputs["AO"], mix_r_ao.inputs["Factor"])
    nt.links.new(mr_r.outputs["Result"], mix_r_ao.inputs["B"])
    nt.links.new(mix_r_ao.outputs["Result"], bsdf.inputs["Roughness"])

    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.20
        bsdf.inputs["Coat Roughness"].default_value = 0.26

    # Crisp fine sand-cast orange-peel micro-pitting
    n_cast1 = nt.nodes.new("ShaderNodeTexNoise")
    n_cast1.inputs["Scale"].default_value = 315.0
    n_cast1.inputs["Detail"].default_value = 11.0
    n_cast1.inputs["Roughness"].default_value = 0.72
    nt.links.new(tc.outputs["Object"], n_cast1.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.24
    bump.inputs["Distance"].default_value = 0.0005
    nt.links.new(n_cast1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["cast_iron"] = m

    # 2. Machined Brushed Forged Steel (rails, shafts, chase, flywheel rim, pitman draw-bars)
    m, nt, bsdf, _ = new_mat("Mat_Hero_MachinedSteel")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (12.0, 120.0, 12.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    n_st = nt.nodes.new("ShaderNodeTexNoise")
    n_st.inputs["Scale"].default_value = 18.0
    n_st.inputs["Detail"].default_value = 8.0
    nt.links.new(mp.outputs["Vector"], n_st.inputs["Vector"])
    bsdf.inputs["Base Color"].default_value = (0.43, 0.45, 0.49, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.95
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.18
    mr.inputs["To Max"].default_value = 0.34
    nt.links.new(n_st.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.05
    bump.inputs["Distance"].default_value = 0.00015
    nt.links.new(n_st.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["steel"] = m

    # 3. Blued Dark Steel (tie-rods, springs, bale springs, hex bolts)
    m, nt, bsdf, _ = new_mat("Mat_Hero_BluedSteel")
    bsdf.inputs["Base Color"].default_value = (0.075, 0.090, 0.115, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.92
    bsdf.inputs["Roughness"].default_value = 0.26
    mats["blued_steel"] = m

    # 4. Antique Hand-Rubbed Brass (gauge pins, grippers, oil cups, quoins, pawl, hub cap)
    m, nt, bsdf, _ = new_mat("Mat_Hero_AntiqueBrass")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.03
    n_br = nt.nodes.new("ShaderNodeTexNoise")
    n_br.inputs["Scale"].default_value = 65.0
    n_br.inputs["Detail"].default_value = 7.0
    nt.links.new(tc.outputs["Object"], n_br.inputs["Vector"])
    mix_b = nt.nodes.new("ShaderNodeMix")
    mix_b.data_type = 'RGBA'
    mix_b.inputs["A"].default_value = srgb_to_linear((0.40, 0.27, 0.12))  # aged tarnish in corners
    mix_b.inputs["B"].default_value = srgb_to_linear(PALETTE["antique_brass"])
    nt.links.new(ao.outputs["AO"], mix_b.inputs["Factor"])
    nt.links.new(mix_b.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.96
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.14
    mr.inputs["To Max"].default_value = 0.28
    nt.links.new(n_br.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    bump.inputs["Distance"].default_value = 0.0001
    nt.links.new(n_br.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["brass"] = m

    # 4b. Lathe-Turned Concentric Micro-Grooved Brass (Z-axis for rear platen boss, X-axis for flywheel hub cap!)
    def build_lathe_brass(mname, rings_dir='Z'):
        ml, ntl, bsdfl, _ = new_mat(mname)
        tcl = ntl.nodes.new("ShaderNodeTexCoord")
        aol = ntl.nodes.new("ShaderNodeAmbientOcclusion")
        aol.samples = 8
        aol.inputs["Distance"].default_value = 0.025
        wl = ntl.nodes.new("ShaderNodeTexWave")
        wl.wave_type = 'RINGS'
        wl.rings_direction = rings_dir
        wl.inputs["Scale"].default_value = 460.0
        wl.inputs["Distortion"].default_value = 0.08
        ntl.links.new(tcl.outputs["Object"], wl.inputs["Vector"])

        mix_lb = ntl.nodes.new("ShaderNodeMix")
        mix_lb.data_type = 'RGBA'
        mix_lb.inputs["A"].default_value = srgb_to_linear((0.44, 0.30, 0.14))
        mix_lb.inputs["B"].default_value = srgb_to_linear((0.82, 0.62, 0.31))
        ntl.links.new(aol.outputs["AO"], mix_lb.inputs["Factor"])
        ntl.links.new(mix_lb.outputs["Result"], bsdfl.inputs["Base Color"])
        bsdfl.inputs["Metallic"].default_value = 0.97

        mrl = ntl.nodes.new("ShaderNodeMapRange")
        mrl.inputs["To Min"].default_value = 0.11
        mrl.inputs["To Max"].default_value = 0.24
        ntl.links.new(wl.outputs["Fac"], mrl.inputs["Value"])
        ntl.links.new(mrl.outputs["Result"], bsdfl.inputs["Roughness"])
        if "Anisotropic" in bsdfl.inputs:
            bsdfl.inputs["Anisotropic"].default_value = 0.65
        bl = ntl.nodes.new("ShaderNodeBump")
        bl.inputs["Strength"].default_value = 0.15
        bl.inputs["Distance"].default_value = 0.00018
        ntl.links.new(wl.outputs["Fac"], bl.inputs["Height"])
        ntl.links.new(bl.outputs["Normal"], bsdfl.inputs["Normal"])
        return ml

    mats["lathe_brass_z"] = build_lathe_brass("Mat_Hero_LatheBrass_Z", rings_dir='Z')
    mats["lathe_brass_x"] = build_lathe_brass("Mat_Hero_LatheBrass_X", rings_dir='X')

    # 4c. Natural Oiled Braided Cotton Oil-Cup Wick
    mw, ntw, bsdfw, _ = new_mat("Mat_Hero_CottonWick")
    bsdfw.inputs["Base Color"].default_value = srgb_to_linear((0.68, 0.56, 0.39))
    bsdfw.inputs["Roughness"].default_value = 0.88
    if "Sheen Weight" in bsdfw.inputs:
        bsdfw.inputs["Sheen Weight"].default_value = 0.35
    mats["cotton_wick"] = mw

    # 5. Acid-Etched Copper Relief Printing Plate (gleaming bare copper rim glint <-> viscous glossy wet vermilion!)
    m, nt, bsdf, _ = new_mat("Mat_Hero_CopperPlate")
    mats["copper_plate"] = m
    polish_copper_wet_ink_shader(mat=m, art_paths=art_paths)

    # 6. Deep Wet Viscous Oxblood-Vermilion Ink on Heavy Cast-Iron Disc (12-fold symmetry, ZERO cartoon bullseye!)
    m, nt, bsdf, _ = new_mat("Mat_Hero_InkDiscTop")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], comb.inputs["X"])
    nt.links.new(sep.outputs["Y"], comb.inputs["Y"])
    vlen = nt.nodes.new("ShaderNodeVectorMath")
    vlen.operation = 'LENGTH'
    nt.links.new(comb.outputs["Vector"], vlen.inputs[0])

    # Smooth subtle radial ink-thickness tonal gradient from deep oxblood edge to rich crimson center
    mr_rad = nt.nodes.new("ShaderNodeMapRange")
    mr_rad.inputs["From Min"].default_value = 0.02
    mr_rad.inputs["From Max"].default_value = 0.132
    mr_rad.inputs["To Min"].default_value = 0.85
    mr_rad.inputs["To Max"].default_value = 0.15
    nt.links.new(vlen.outputs["Value"], mr_rad.inputs["Value"])

    # Polar 12-fold subtle wet gloss variation so 30 deg ratchet catches subtle moving sheen & wraps seamlessly!
    atan2 = nt.nodes.new("ShaderNodeMath")
    atan2.operation = 'ARCTAN2'
    nt.links.new(sep.outputs["Y"], atan2.inputs[0])
    nt.links.new(sep.outputs["X"], atan2.inputs[1])
    mul12 = nt.nodes.new("ShaderNodeMath")
    mul12.operation = 'MULTIPLY'
    mul12.inputs[1].default_value = 12.0
    nt.links.new(atan2.outputs["Value"], mul12.inputs[0])
    cos12 = nt.nodes.new("ShaderNodeMath")
    cos12.operation = 'COSINE'
    nt.links.new(mul12.outputs["Value"], cos12.inputs[0])

    # Authentic fine tacky rubber-roller ink stipple (high-freq organic orange-peel!)
    n_stip = nt.nodes.new("ShaderNodeTexNoise")
    n_stip.inputs["Scale"].default_value = 480.0
    n_stip.inputs["Detail"].default_value = 8.0
    n_stip.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n_stip.inputs["Vector"])

    # Whisper-subtle lathe-turned circular micro-grooves underneath wet ink
    wave_fine = nt.nodes.new("ShaderNodeTexWave")
    wave_fine.wave_type = 'RINGS'
    wave_fine.rings_direction = 'Z'
    wave_fine.inputs["Scale"].default_value = 340.0
    wave_fine.inputs["Distortion"].default_value = 0.15
    nt.links.new(tc.outputs["Object"], wave_fine.inputs["Vector"])

    mix_disc = nt.nodes.new("ShaderNodeMix")
    mix_disc.data_type = 'RGBA'
    mix_disc.inputs["A"].default_value = srgb_to_linear((0.26, 0.038, 0.030))  # #420A08 deep oxblood iron-ink edge
    mix_disc.inputs["B"].default_value = srgb_to_linear((0.44, 0.072, 0.052))  # #70120D rich dark crimson-vermilion center
    nt.links.new(mr_rad.outputs["Result"], mix_disc.inputs["Factor"])
    nt.links.new(mix_disc.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.05
    # Blend 12-fold sheen + tacky roller stipple into authentic wet roughness breakup (0.06..0.21)
    mr_dr = nt.nodes.new("ShaderNodeMapRange")
    mr_dr.inputs["From Min"].default_value = -1.0
    mr_dr.inputs["From Max"].default_value = 1.0
    mr_dr.inputs["To Min"].default_value = 0.06
    mr_dr.inputs["To Max"].default_value = 0.165
    nt.links.new(cos12.outputs["Value"], mr_dr.inputs["Value"])

    mix_dr = nt.nodes.new("ShaderNodeMix")
    mix_dr.data_type = 'FLOAT'
    mix_dr.inputs["Factor"].default_value = 0.45
    nt.links.new(mr_dr.outputs["Result"], mix_dr.inputs["A"])
    mr_st_r = nt.nodes.new("ShaderNodeMapRange")
    mr_st_r.inputs["To Min"].default_value = 0.065
    mr_st_r.inputs["To Max"].default_value = 0.21
    nt.links.new(n_stip.outputs["Fac"], mr_st_r.inputs["Value"])
    nt.links.new(mr_st_r.outputs["Result"], mix_dr.inputs["B"])
    nt.links.new(mix_dr.outputs["Result"], bsdf.inputs["Roughness"])

    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.045

    bump_groove = nt.nodes.new("ShaderNodeBump")
    bump_groove.inputs["Strength"].default_value = 0.025
    bump_groove.inputs["Distance"].default_value = 0.0001
    nt.links.new(wave_fine.outputs["Fac"], bump_groove.inputs["Height"])

    bump_stip = nt.nodes.new("ShaderNodeBump")
    bump_stip.inputs["Strength"].default_value = 0.058
    bump_stip.inputs["Distance"].default_value = 0.00014
    nt.links.new(n_stip.outputs["Fac"], bump_stip.inputs["Height"])
    nt.links.new(bump_groove.outputs["Normal"], bump_stip.inputs["Normal"])
    nt.links.new(bump_stip.outputs["Normal"], bsdf.inputs["Normal"])
    mats["ink_disc_top"] = m

    # 7. Deep Vulcanized Charcoal-Maroon Rubber Ink Rollers (glossy wet ink glaze, NOT bright red!)
    m, nt, bsdf, _ = new_mat("Mat_Hero_InkRoller")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    abs_x = nt.nodes.new("ShaderNodeMath")
    abs_x.operation = 'ABSOLUTE'
    nt.links.new(sep.outputs["X"], abs_x.inputs[0])
    mr_belt = nt.nodes.new("ShaderNodeMapRange")
    mr_belt.inputs["From Min"].default_value = 0.070
    mr_belt.inputs["From Max"].default_value = 0.082
    mr_belt.inputs["To Min"].default_value = 1.0
    mr_belt.inputs["To Max"].default_value = 0.0
    nt.links.new(abs_x.outputs["Value"], mr_belt.inputs["Value"])

    n_rl = nt.nodes.new("ShaderNodeTexNoise")
    n_rl.inputs["Scale"].default_value = 420.0
    n_rl.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n_rl.inputs["Vector"])

    mix_rl = nt.nodes.new("ShaderNodeMix")
    mix_rl.data_type = 'RGBA'
    mix_rl.inputs["A"].default_value = srgb_to_linear((0.055, 0.058, 0.064))   # matte black vulcanized rubber ends
    mix_rl.inputs["B"].default_value = srgb_to_linear((0.235, 0.052, 0.044))   # #3C0D0B deep oxblood-maroon wet ink glaze
    nt.links.new(mr_belt.outputs["Result"], mix_rl.inputs["Factor"])
    nt.links.new(mix_rl.outputs["Result"], bsdf.inputs["Base Color"])

    mr_rlr = nt.nodes.new("ShaderNodeMapRange")
    mr_rlr.inputs["To Min"].default_value = 0.44
    mr_rlr.inputs["To Max"].default_value = 0.12
    nt.links.new(mr_belt.outputs["Result"], mr_rlr.inputs["Value"])
    nt.links.new(mr_rlr.outputs["Result"], bsdf.inputs["Roughness"])
    if "Coat Weight" in bsdf.inputs:
        nt.links.new(mr_belt.outputs["Result"], bsdf.inputs["Coat Weight"])
        bsdf.inputs["Coat Roughness"].default_value = 0.055
    bump_rl = nt.nodes.new("ShaderNodeBump")
    bump_rl.inputs["Strength"].default_value = 0.04
    bump_rl.inputs["Distance"].default_value = 0.0001
    nt.links.new(n_rl.outputs["Fac"], bump_rl.inputs["Height"])
    nt.links.new(bump_rl.outputs["Normal"], bsdf.inputs["Normal"])
    mats["rubber_roller"] = m

    # 8. Authentic Oiled Honey-Manila Tympan Parchment (#C6AC80) with subtle printshop registration pencil rules!
    m, nt, bsdf, _ = new_mat("Mat_Hero_Tympan")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_ty = nt.nodes.new("ShaderNodeTexNoise")
    n_ty.inputs["Scale"].default_value = 140.0
    n_ty.inputs["Detail"].default_value = 9.0
    nt.links.new(tc.outputs["Object"], n_ty.inputs["Vector"])

    # Faint printmaker registration crop lines at exact card footprint |x|=0.070m, |y|=0.050m!
    sep_t = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep_t.inputs["Vector"])
    ax = nt.nodes.new("ShaderNodeMath"); ax.operation = 'ABSOLUTE'
    ay = nt.nodes.new("ShaderNodeMath"); ay.operation = 'ABSOLUTE'
    nt.links.new(sep_t.outputs["X"], ax.inputs[0])
    nt.links.new(sep_t.outputs["Y"], ay.inputs[0])

    # Distance to x=0.070 vertical rule & y=0.050 horizontal rule
    dx = nt.nodes.new("ShaderNodeMath"); dx.operation = 'SUBTRACT'; dx.inputs[1].default_value = CARD_W * 0.5
    nt.links.new(ax.outputs["Value"], dx.inputs[0])
    adx = nt.nodes.new("ShaderNodeMath"); adx.operation = 'ABSOLUTE'
    nt.links.new(dx.outputs["Value"], adx.inputs[0])
    dy = nt.nodes.new("ShaderNodeMath"); dy.operation = 'SUBTRACT'; dy.inputs[1].default_value = CARD_H * 0.5
    nt.links.new(ay.outputs["Value"], dy.inputs[0])
    ady = nt.nodes.new("ShaderNodeMath"); ady.operation = 'ABSOLUTE'
    nt.links.new(dy.outputs["Value"], ady.inputs[0])

    dmin = nt.nodes.new("ShaderNodeMath"); dmin.operation = 'MINIMUM'
    nt.links.new(adx.outputs["Value"], dmin.inputs[0])
    nt.links.new(ady.outputs["Value"], dmin.inputs[1])

    # Hairline pencil rule mask (0.6mm wide, clipped neatly inside card margin)
    mr_line = nt.nodes.new("ShaderNodeMapRange")
    mr_line.inputs["From Min"].default_value = 0.00025
    mr_line.inputs["From Max"].default_value = 0.00075
    mr_line.inputs["To Min"].default_value = 0.42
    mr_line.inputs["To Max"].default_value = 0.0
    nt.links.new(dmin.outputs["Value"], mr_line.inputs["Value"])

    # Center crosshair accent at |x| or |y| < 0.0004 (faint pencil guide)
    d_cross = nt.nodes.new("ShaderNodeMath"); d_cross.operation = 'MINIMUM'
    nt.links.new(ax.outputs["Value"], d_cross.inputs[0])
    nt.links.new(ay.outputs["Value"], d_cross.inputs[1])
    mr_cross = nt.nodes.new("ShaderNodeMapRange")
    mr_cross.inputs["From Min"].default_value = 0.00020
    mr_cross.inputs["From Max"].default_value = 0.00060
    mr_cross.inputs["To Min"].default_value = 0.20
    mr_cross.inputs["To Max"].default_value = 0.0
    nt.links.new(d_cross.outputs["Value"], mr_cross.inputs["Value"])

    rule_fac = nt.nodes.new("ShaderNodeMath"); rule_fac.operation = 'MAXIMUM'
    nt.links.new(mr_line.outputs["Result"], rule_fac.inputs[0])
    nt.links.new(mr_cross.outputs["Result"], rule_fac.inputs[1])

    mix_ty = nt.nodes.new("ShaderNodeMix")
    mix_ty.data_type = 'RGBA'
    mix_ty.inputs["A"].default_value = srgb_to_linear((0.68, 0.56, 0.39))   # warm oiled honey-manila grain dark
    mix_ty.inputs["B"].default_value = srgb_to_linear((0.776, 0.675, 0.502)) # #C6AC80 authentic oiled tympan buff!
    nt.links.new(n_ty.outputs["Fac"], mix_ty.inputs["Factor"])

    mix_ty_rule = nt.nodes.new("ShaderNodeMix")
    mix_ty_rule.data_type = 'RGBA'
    mix_ty_rule.inputs["B"].default_value = srgb_to_linear((0.28, 0.22, 0.16))  # soft graphite registration lines
    nt.links.new(rule_fac.outputs["Value"], mix_ty_rule.inputs["Factor"])
    nt.links.new(mix_ty.outputs["Result"], mix_ty_rule.inputs["A"])
    nt.links.new(mix_ty_rule.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.35
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.18
        bsdf.inputs["Coat Roughness"].default_value = 0.28
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.00022
    nt.links.new(n_ty.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["tympan"] = m

    # 9. Oiled Heritage Walnut (spring feed/delivery boxes & wooden chase furniture)
    m, nt, bsdf, _ = new_mat("Mat_Hero_Walnut")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (14.0, 2.5, 2.5)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    n_w = nt.nodes.new("ShaderNodeTexNoise")
    n_w.inputs["Scale"].default_value = 10.0
    n_w.inputs["Detail"].default_value = 9.0
    n_w.inputs["Distortion"].default_value = 1.4
    nt.links.new(mp.outputs["Vector"], n_w.inputs["Vector"])
    mix_w = nt.nodes.new("ShaderNodeMix")
    mix_w.data_type = 'RGBA'
    mix_w.inputs["A"].default_value = srgb_to_linear((0.115, 0.065, 0.036))  # deep antique walnut dark grain
    mix_w.inputs["B"].default_value = srgb_to_linear((0.228, 0.137, 0.082))  # #3A2315 warm oiled walnut
    nt.links.new(n_w.outputs["Fac"], mix_w.inputs["Factor"])
    nt.links.new(mix_w.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.30
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.22
        bsdf.inputs["Coat Roughness"].default_value = 0.25
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.0003
    nt.links.new(n_w.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["walnut"] = m

    # 10. Cotton Rag Card Materials (Blank, Printed Static, and Animatable Active Hero Card!)
    def build_card_mat(mat_name, ink_init=0.0, deboss_bump_init=0.0, wet_init=0.0, animatable=False):
        mc, ntc, bsdfc, _ = new_mat(mat_name)
        tcc = ntc.nodes.new("ShaderNodeTexCoord")

        # Multi-scale cotton rag paper fiber tooth
        n_pap1 = ntc.nodes.new("ShaderNodeTexNoise")
        n_pap1.inputs["Scale"].default_value = 280.0
        n_pap1.inputs["Detail"].default_value = 10.0
        n_pap1.inputs["Roughness"].default_value = 0.72
        ntc.links.new(tcc.outputs["Object"], n_pap1.inputs["Vector"])

        n_pap2 = ntc.nodes.new("ShaderNodeTexNoise")
        n_pap2.inputs["Scale"].default_value = 1100.0
        n_pap2.inputs["Detail"].default_value = 6.0
        ntc.links.new(tcc.outputs["Object"], n_pap2.inputs["Vector"])

        ivory_a = srgb_to_linear((0.894, 0.847, 0.773))  # #E4D8C5 warm rich 600gsm cotton rag (never blows out!)
        ivory_b = srgb_to_linear((0.835, 0.780, 0.698))  # subtle cotton fiber tonal variation
        mix_iv = ntc.nodes.new("ShaderNodeMix")
        mix_iv.data_type = 'RGBA'
        mix_iv.inputs["A"].default_value = ivory_a
        mix_iv.inputs["B"].default_value = ivory_b
        ntc.links.new(n_pap1.outputs["Fac"], mix_iv.inputs["Factor"])

        # Paper micro-fiber bump (rich tactile tooth)
        bump_fib = ntc.nodes.new("ShaderNodeBump")
        bump_fib.inputs["Strength"].default_value = 0.20
        bump_fib.inputs["Distance"].default_value = 0.00022
        ntc.links.new(n_pap2.outputs["Fac"], bump_fib.inputs["Height"])

        if "Specular IOR Level" in bsdfc.inputs:
            bsdfc.inputs["Specular IOR Level"].default_value = 0.22

        if ink_init > 0.0 or animatable:
            img_ink = ntc.nodes.new("ShaderNodeTexImage")
            img_ink.image = load_image_once(art_paths["ink_mask"], "Non-Color")
            ntc.links.new(tcc.outputs["UV"], img_ink.inputs["Vector"])

            img_edge = ntc.nodes.new("ShaderNodeTexImage")
            img_edge.image = load_image_once(art_paths["ink_edge"], "Non-Color")
            ntc.links.new(tcc.outputs["UV"], img_edge.inputs["Vector"])

            img_deb = ntc.nodes.new("ShaderNodeTexImage")
            img_deb.image = load_image_once(art_paths["deboss_height"], "Non-Color")
            ntc.links.new(tcc.outputs["UV"], img_deb.inputs["Vector"])

            val_ink_mix = ntc.nodes.new("ShaderNodeValue")
            val_ink_mix.name = "HERO_CardInkMix"
            val_ink_mix.outputs[0].default_value = ink_init

            val_wet = ntc.nodes.new("ShaderNodeValue")
            val_wet.name = "HERO_CardWetGloss"
            val_wet.outputs[0].default_value = wet_init

            val_bump = ntc.nodes.new("ShaderNodeValue")
            val_bump.name = "HERO_CardDebossBump"
            val_bump.outputs[0].default_value = deboss_bump_init

            # Crisp warm cavity AO inside ALL debossed recesses (makes blind-debossed inner star pop vividly!)
            mr_cav = ntc.nodes.new("ShaderNodeMapRange")
            mr_cav.inputs["From Min"].default_value = 0.05
            mr_cav.inputs["From Max"].default_value = 0.85
            mr_cav.inputs["To Min"].default_value = 0.72
            mr_cav.inputs["To Max"].default_value = 1.00
            ntc.links.new(img_deb.outputs["Color"], mr_cav.inputs["Value"])

            mix_cav_en = ntc.nodes.new("ShaderNodeMix")
            mix_cav_en.data_type = 'FLOAT'
            mix_cav_en.inputs["A"].default_value = 1.0
            ntc.links.new(val_ink_mix.outputs[0], mix_cav_en.inputs["Factor"])
            ntc.links.new(mr_cav.outputs["Result"], mix_cav_en.inputs["B"])

            mix_iv_cav = ntc.nodes.new("ShaderNodeMix")
            mix_iv_cav.data_type = 'RGBA'
            mix_iv_cav.blend_type = 'MULTIPLY'
            mix_iv_cav.inputs["Factor"].default_value = 1.0
            ntc.links.new(mix_iv.outputs["Result"], mix_iv_cav.inputs["A"])
            ntc.links.new(mix_cav_en.outputs["Result"], mix_iv_cav.inputs["B"])

            # Deep, jewel-like Heritage Crimson-Vermilion ink (#85150F core + #4F0A07 letterpress edge squeeze!)
            mix_ink_tone = ntc.nodes.new("ShaderNodeMix")
            mix_ink_tone.data_type = 'RGBA'
            mix_ink_tone.inputs["A"].default_value = srgb_to_linear((0.522, 0.082, 0.059))  # #85150F rich crimson-vermilion
            mix_ink_tone.inputs["B"].default_value = srgb_to_linear((0.310, 0.039, 0.027))  # #4F0A07 ink-squeeze rim bead
            ntc.links.new(img_edge.outputs["Color"], mix_ink_tone.inputs["Factor"])

            mul_im = ntc.nodes.new("ShaderNodeMath")
            mul_im.operation = 'MULTIPLY'
            ntc.links.new(img_ink.outputs["Color"], mul_im.inputs[0])
            ntc.links.new(val_ink_mix.outputs[0], mul_im.inputs[1])

            mix_final_col = ntc.nodes.new("ShaderNodeMix")
            mix_final_col.data_type = 'RGBA'
            ntc.links.new(mul_im.outputs["Value"], mix_final_col.inputs["Factor"])
            ntc.links.new(mix_iv_cav.outputs["Result"], mix_final_col.inputs["A"])
            ntc.links.new(mix_ink_tone.outputs["Result"], mix_final_col.inputs["B"])
            ntc.links.new(mix_final_col.outputs["Result"], bsdfc.inputs["Base Color"])

            # Roughness: cotton rag matte (0.88); freshly peeled ink gleams wet (0.13) -> absorbs to velvet matte (0.40)!
            mix_ink_r = ntc.nodes.new("ShaderNodeMix")
            mix_ink_r.data_type = 'FLOAT'
            mix_ink_r.inputs["A"].default_value = 0.40
            mix_ink_r.inputs["B"].default_value = 0.13
            ntc.links.new(val_wet.outputs[0], mix_ink_r.inputs["Factor"])

            mix_r = ntc.nodes.new("ShaderNodeMix")
            mix_r.data_type = 'FLOAT'
            mix_r.inputs["A"].default_value = 0.88
            ntc.links.new(mul_im.outputs["Value"], mix_r.inputs["Factor"])
            ntc.links.new(mix_ink_r.outputs["Result"], mix_r.inputs["B"])
            ntc.links.new(mix_r.outputs["Result"], bsdfc.inputs["Roughness"])

            if "Coat Weight" in bsdfc.inputs:
                mul_coat = ntc.nodes.new("ShaderNodeMath")
                mul_coat.operation = 'MULTIPLY'
                ntc.links.new(mul_im.outputs["Value"], mul_coat.inputs[0])
                ntc.links.new(val_wet.outputs[0], mul_coat.inputs[1])
                mul_coat2 = ntc.nodes.new("ShaderNodeMath")
                mul_coat2.operation = 'MULTIPLY'
                mul_coat2.inputs[1].default_value = 0.85
                ntc.links.new(mul_coat.outputs["Value"], mul_coat2.inputs[0])
                ntc.links.new(mul_coat2.outputs["Value"], bsdfc.inputs["Coat Weight"])
                bsdfc.inputs["Coat Roughness"].default_value = 0.08

            # Crisp sculptural deboss normal bump reinforcing the -0.68mm real 3D mesh displacement!
            bump_deb = ntc.nodes.new("ShaderNodeBump")
            bump_deb.inputs["Distance"].default_value = 0.0011
            ntc.links.new(val_bump.outputs[0], bump_deb.inputs["Strength"])
            ntc.links.new(img_deb.outputs["Color"], bump_deb.inputs["Height"])
            ntc.links.new(bump_fib.outputs["Normal"], bump_deb.inputs["Normal"])
            ntc.links.new(bump_deb.outputs["Normal"], bsdfc.inputs["Normal"])
        else:
            ntc.links.new(mix_iv.outputs["Result"], bsdfc.inputs["Base Color"])
            bsdfc.inputs["Roughness"].default_value = 0.88
            ntc.links.new(bump_fib.outputs["Normal"], bsdfc.inputs["Normal"])

        if "Subsurface Weight" in bsdfc.inputs:
            bsdfc.inputs["Subsurface Weight"].default_value = 0.04
            bsdfc.inputs["Subsurface Scale"].default_value = 0.0006
        if "Sheen Weight" in bsdfc.inputs:
            bsdfc.inputs["Sheen Weight"].default_value = 0.12
            bsdfc.inputs["Sheen Roughness"].default_value = 0.80
        return mc

    mats["card_blank"] = build_card_mat("Mat_Hero_CardBlank", 0.0, 0.0, 0.0, animatable=False)
    mats["card_printed"] = build_card_mat("Mat_Hero_CardPrinted", 1.0, 1.0, 0.0, animatable=False)
    mats["card_active"] = build_card_mat("Mat_Hero_CardActive", 0.0, 0.0, 0.0, animatable=True)

    # 11. High-Contrast Layered Cotton Rag Stack Side Edge Shader (1080p-crisp below Nyquist + zero seam error!)
    # Uses World/Generated Z strata (pitch=1.45mm = ~2px/sheet at 1080p -> NEVER aliases out!) with deep
    # #5C4D3B shadowed sheet crevasses + subtle deckle organic variation so BOTH stacks read as 40 stacked thick cards!
    ms, nts, bsdfs, _ = new_mat("Mat_Hero_CardStackSide")
    tcs = nts.nodes.new("ShaderNodeTexCoord")
    # Generated coords span [0, 1] across the 40mm stack height (so 27 crisp visible cotton strata = 0.037/band!)
    # Using World Z via Geometry Position guarantees t=0.0 and t=14.0 match to the sub-pixel with zero phase jump!
    geom_s = nts.nodes.new("ShaderNodeNewGeometry")
    sep_s = nts.nodes.new("ShaderNodeSeparateXYZ")
    nts.links.new(geom_s.outputs["Position"], sep_s.inputs["Vector"])

    # Primary razor-crisp horizontal sheet grooves (~1.42mm spacing -> ~28 crisp handmade cotton cards visible!)
    mul_z = nts.nodes.new("ShaderNodeMath")
    mul_z.operation = 'MULTIPLY'
    mul_z.inputs[1].default_value = (2.0 * math.pi) / 0.00142
    nts.links.new(sep_s.outputs["Z"], mul_z.inputs[0])

    # Subtle deckle micro-undulation along card edges
    n_deck = nts.nodes.new("ShaderNodeTexNoise")
    n_deck.inputs["Scale"].default_value = 95.0
    n_deck.inputs["Detail"].default_value = 8.0
    nts.links.new(geom_s.outputs["Position"], n_deck.inputs["Vector"])
    mul_dn = nts.nodes.new("ShaderNodeMath")
    mul_dn.operation = 'MULTIPLY'
    mul_dn.inputs[1].default_value = 0.65
    nts.links.new(n_deck.outputs["Fac"], mul_dn.inputs[0])

    add_z = nts.nodes.new("ShaderNodeMath")
    add_z.operation = 'ADD'
    nts.links.new(mul_z.outputs["Value"], add_z.inputs[0])
    nts.links.new(mul_dn.outputs["Value"], add_z.inputs[1])

    sin_z = nts.nodes.new("ShaderNodeMath")
    sin_z.operation = 'SINE'
    nts.links.new(add_z.outputs["Value"], sin_z.inputs[0])

    mr_s01 = nts.nodes.new("ShaderNodeMapRange")
    mr_s01.inputs["From Min"].default_value = -1.0
    mr_s01.inputs["From Max"].default_value = 1.0
    nts.links.new(sin_z.outputs["Value"], mr_s01.inputs["Value"])

    # High-contrast beveled trough profile: deep crisp #5C4D3B shadow groove (bottom 34%) -> warm #E3D7C3 deckle edge!
    ramp_s = nts.nodes.new("ShaderNodeValToRGB")
    ramp_s.color_ramp.elements[0].position = 0.28
    ramp_s.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp_s.color_ramp.elements[1].position = 0.56
    ramp_s.color_ramp.elements[1].color = (1, 1, 1, 1)
    nts.links.new(mr_s01.outputs["Result"], ramp_s.inputs["Fac"])

    # Secondary gentle warm/ivory sheet-to-sheet handmade tonal variation (every 3-4 sheets)
    mul_z2 = nts.nodes.new("ShaderNodeMath")
    mul_z2.operation = 'MULTIPLY'
    mul_z2.inputs[1].default_value = (2.0 * math.pi) / 0.0049
    nts.links.new(sep_s.outputs["Z"], mul_z2.inputs[0])
    cos_z2 = nts.nodes.new("ShaderNodeMath")
    cos_z2.operation = 'COSINE'
    nts.links.new(mul_z2.outputs["Value"], cos_z2.inputs[0])
    mr_s2 = nts.nodes.new("ShaderNodeMapRange")
    mr_s2.inputs["From Min"].default_value = -1.0
    mr_s2.inputs["From Max"].default_value = 1.0
    mr_s2.inputs["To Min"].default_value = 0.88
    mr_s2.inputs["To Max"].default_value = 1.00
    nts.links.new(cos_z2.outputs["Value"], mr_s2.inputs["Value"])

    mix_ss = nts.nodes.new("ShaderNodeMix")
    mix_ss.data_type = 'RGBA'
    mix_ss.inputs["A"].default_value = srgb_to_linear((0.361, 0.302, 0.231))  # #5C4D3B deep crisp sheet shadow trough!
    mix_ss.inputs["B"].default_value = srgb_to_linear((0.885, 0.835, 0.758))  # warm handmade 600gsm cotton rag edge
    nts.links.new(ramp_s.outputs["Color"], mix_ss.inputs["Factor"])

    mix_var = nts.nodes.new("ShaderNodeMix")
    mix_var.data_type = 'RGBA'
    mix_var.blend_type = 'MULTIPLY'
    mix_var.inputs["Factor"].default_value = 0.85
    nts.links.new(mix_ss.outputs["Result"], mix_var.inputs["A"])
    nts.links.new(mr_s2.outputs["Result"], mix_var.inputs["B"])
    nts.links.new(mix_var.outputs["Result"], bsdfs.inputs["Base Color"])

    bsdfs.inputs["Roughness"].default_value = 0.90
    if "Specular IOR Level" in bsdfs.inputs:
        bsdfs.inputs["Specular IOR Level"].default_value = 0.14
    bump_s = nts.nodes.new("ShaderNodeBump")
    bump_s.inputs["Strength"].default_value = 1.00
    bump_s.inputs["Distance"].default_value = 0.0014
    nts.links.new(ramp_s.outputs["Color"], bump_s.inputs["Height"])
    nts.links.new(bump_s.outputs["Normal"], bsdfs.inputs["Normal"])
    mats["card_stack_side"] = ms

    return mats


def build_clay_proxy_mats(real_mats):
    """Create neutral warm sculpting-clay preview materials mapped to each hero mat key for staged timelapse."""
    clay = bpy.data.materials.get("Mat_Hero_ClayPreview")
    if clay is None:
        clay = bpy.data.materials.new("Mat_Hero_ClayPreview")
        clay.use_nodes = True
        bsdf = clay.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.52, 0.49, 0.45, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.62
        clay.diffuse_color = (0.72, 0.69, 0.65, 1.0)
    return {k: clay for k in real_mats.keys()}


def apply_hero_materials(col, real_mats):
    """Replace clay preview materials on all hero meshes with their final photorealistic shaders."""
    by_name = {m.name: m for m in real_mats.values()}
    for obj in col.objects:
        if obj.type != "MESH":
            continue
        key = obj.get("_hero_mat")
        if key in real_mats:
            obj.data.materials.clear()
            obj.data.materials.append(real_mats[key])
        elif key in by_name:
            obj.data.materials.clear()
            obj.data.materials.append(by_name[key])


# ---------------------------------------------------------------------------
# Sub-Builder 1: Cast-Iron Frame, Feet, Side Cheeks, Tie-Rods, Oil Cups
# ---------------------------------------------------------------------------

def build_frame(col, mats):
    objs = {}
    root = bpy.data.objects.new("HeroPress_Root", None)
    root.empty_display_size = 0.05
    col.objects.link(root)
    objs["root"] = root

    # Build twin sculpted Victorian cast-iron side cheeks (left X=-0.115, right X=+0.115)
    # Profile in YZ plane: flared foot -> rear arch -> reclined bed spine -> top ink-disc pedestal shoulder
    cheek_profile_yz = [
        (-0.185, 0.000),  # front foot toe
        (-0.185, 0.022),  # foot pad height
        (-0.145, 0.036),  # front curved foot fillet
        (-0.115, 0.095),  # front platen rocker boss
        (-0.070, 0.135),  # throat curve under platen
        (-0.020, 0.195),  # front edge of bed cheek
        ( 0.005, 0.320),  # upper bed shoulder
        (-0.010, 0.375),  # roller-track neck
        ( 0.045, 0.425),  # ink-disc support cradle
        ( 0.135, 0.410),  # upper rear crown
        ( 0.155, 0.310),  # rear sweeping spine
        ( 0.175, 0.185),  # flywheel axle boss swell
        ( 0.195, 0.055),  # rear flared leg
        ( 0.210, 0.022),  # rear foot pad
        ( 0.210, 0.000),  # rear foot heel
        ( 0.115, 0.000),  # rear foot inner edge
        ( 0.095, 0.032),  # under-arch bridge
        (-0.085, 0.032),  # under-arch bridge front
        (-0.105, 0.000),  # front foot inner edge
    ]

    for side_name, sx in [("L", -1.0), ("R", 1.0)]:
        # Main cheek body
        mesh = bpy.data.meshes.new(f"Press_Cheek_{side_name}_Mesh")
        bm = bmesh.new()
        verts = [bm.verts.new((0.0, y, z)) for (y, z) in cheek_profile_yz]
        face = bm.faces.new(verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        # Extrude cheek thickness 24mm
        ret = bmesh.ops.extrude_face_region(bm, geom=[face])
        ext_verts = [e for e in ret["geom"] if isinstance(e, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=ext_verts, vec=(0.024, 0.0, 0.0))
        bmesh.ops.translate(bm, verts=bm.verts, vec=(-0.012, 0.0, 0.0))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=0.0032,
            offset_type='OFFSET', segments=3, profile=0.5, affect='EDGES'
        )
        bm.to_mesh(mesh)
        bm.free()

        cheek = bpy.data.objects.new(f"Press_Cheek_{side_name}", mesh)
        cheek.location = (sx * 0.115, 0.0, 0.0)
        cheek.parent = root
        link_obj(col, cheek, mats["cast_iron"])
        objs[f"cheek_{side_name}"] = cheek

        # Raised outer foundry rib boss around main drive shaft & platen hinge (classic cast-iron detail!)
        for bname, by, bz, br, bdep in [
            ("AxleBoss", 0.035, 0.220, 0.034, 0.036),
            ("HingeBoss", -0.045, 0.095, 0.026, 0.034),
            ("RollerBoss", 0.088, 0.118, 0.022, 0.032),
            ("Medallion", 0.080, 0.275, 0.032, 0.030),
        ]:
            boss = make_cylinder_part(f"Press_{bname}_{side_name}", br, bdep, segs=32, bevel_w=0.003, axis='X')
            boss.location = (sx * 0.115, by, bz)
            boss.parent = root
            link_obj(col, boss, mats["cast_iron"])

        # Flared cast-iron anchor foot pads + gleaming brass lag bolts & washers resting flush at Z=0
        for fy in (-0.145, 0.165):
            pad = make_beveled_box(f"Press_FootPad_{side_name}_{fy:+.2f}", (0.056, 0.072, 0.016), bevel_w=0.0025, segs=2)
            pad.location = (sx * 0.115, fy, 0.008)
            pad.parent = root
            link_obj(col, pad, mats["cast_iron"])

            # Brass washer + hex bolt on outer ear of foot pad
            washer = make_cylinder_part(f"Press_FootWasher_{side_name}_{fy:+.2f}", 0.0085, 0.0025, segs=20, bevel_w=0.0005)
            washer.location = (sx * 0.130, fy, 0.017)
            washer.parent = root
            link_obj(col, washer, mats["brass"])
            bolt = make_cylinder_part(f"Press_FootBolt_{side_name}_{fy:+.2f}", 0.0055, 0.0075, segs=6, bevel_w=0.0008)
            bolt.location = (sx * 0.130, fy, 0.0215)
            bolt.parent = root
            link_obj(col, bolt, mats["brass"])

        # Antique brass drip oil-cup lubricators perched atop main axle & hinge bosses!
        cup_stem = make_cylinder_part(f"Press_OilStem_{side_name}", 0.004, 0.012, segs=16, bevel_w=0.0005)
        cup_stem.location = (sx * 0.115, 0.035, 0.258)
        cup_stem.parent = root
        link_obj(col, cup_stem, mats["brass"])
        cup_bowl = make_cylinder_part(f"Press_OilBowl_{side_name}", 0.009, 0.014, segs=24, bevel_w=0.0018, radius2=0.011)
        cup_bowl.location = (sx * 0.115, 0.035, 0.270)
        cup_bowl.parent = root
        link_obj(col, cup_bowl, mats["brass"])
        cup_cap = make_cylinder_part(f"Press_OilCap_{side_name}", 0.0115, 0.004, segs=24, bevel_w=0.001)
        cup_cap.location = (sx * 0.115, 0.035, 0.279)
        cup_cap.parent = root
        link_obj(col, cup_cap, mats["brass"])

    # Heavy cast-iron base cross-stretcher & upper bed bridge tying cheeks together cleanly
    for bname, size, loc in [
        ("Press_BaseCrossFront", (0.215, 0.042, 0.028), (0.0, -0.140, 0.022)),
        ("Press_BaseCrossRear",  (0.215, 0.048, 0.032), (0.0,  0.155, 0.024)),
        ("Press_UpperCrossBrace",(0.215, 0.038, 0.036), (0.0,  0.115, 0.365)),
    ]:
        cb = make_beveled_box(bname, size, bevel_w=0.003, segs=2)
        cb.location = loc
        cb.parent = root
        link_obj(col, cb, mats["cast_iron"], mat_key="cast_iron")

    # Riveted antique brass foundry nameplate plaque on the front cross-stretcher (classic 1890s craft detail!)
    plaque = make_beveled_box("Press_BrassFoundryPlaque", (0.088, 0.0035, 0.017), bevel_w=0.0008, segs=2)
    plaque.location = (0.0, -0.162, 0.022)
    plaque.parent = root
    link_obj(col, plaque, mats["brass"], mat_key="brass")
    for rx in (-0.038, 0.038):
        for rz in (-0.005, 0.005):
            riv = make_cylinder_part(f"Press_PlaqueRivet_{rx:+.3f}_{rz:+.3f}", 0.0018, 0.003, segs=12, bevel_w=0.0005, axis='Y')
            riv.location = (rx, -0.164, 0.022 + rz)
            riv.parent = root
            link_obj(col, riv, mats["brass"], mat_key="brass")

    # Machined steel tie-rods & drive shafts with gleaming brass end nuts
    for sname, rad, length, loc, mat_k in [
        ("Press_MainAxle",     0.014, 0.385, (0.048, 0.035, 0.220), "steel"),  # extends cleanly to flywheel hub at X=0.225!
        ("Press_HingeShaft",   0.011, 0.268, (0.000, -0.045, 0.095), "steel"),
        ("Press_RollerShaft",  0.009, 0.262, (0.000, 0.088, 0.118), "blued_steel"),
        ("Press_LowerTieRod",  0.008, 0.264, (0.000, 0.155, 0.068), "blued_steel"),
    ]:
        sh = make_cylinder_part(sname, rad, length, segs=28, bevel_w=0.0012, axis='X')
        sh.location = loc
        sh.parent = root
        link_obj(col, sh, mats[mat_k])
        # Brass hex end-caps on protruding shaft ends (skip flywheel end of MainAxle)
        for sx in (-1.0, 1.0):
            if sname == "Press_MainAxle" and sx > 0:
                continue
            nut = make_cylinder_part(f"{sname}_Nut_{'L' if sx < 0 else 'R'}", rad * 1.45, 0.010, segs=6, bevel_w=0.001, axis='X')
            nut.location = (loc[0] + sx * (length * 0.5 + 0.003), loc[1], loc[2])
            nut.parent = root
            link_obj(col, nut, mats["brass"])

    return objs


# ---------------------------------------------------------------------------
# Sub-Builder 2: 6 S-Curved Spoke Cast-Iron Flywheel + Crank Linkage
# ---------------------------------------------------------------------------

def build_flywheel(col, mats, parent=None):
    objs = {}
    fw_piv = bpy.data.objects.new("Hero_Flywheel_Pivot", None)
    fw_piv.location = FLYWHEEL_CENTER
    fw_piv.empty_display_size = 0.04
    if parent:
        fw_piv.parent = parent
    col.objects.link(fw_piv)
    objs["flywheel_pivot"] = fw_piv

    # 1. Cast-iron inner stepped flywheel rim (YZ plane around X axis)
    R = FLYWHEEL_RADIUS  # 0.175 m
    rim_mesh = bpy.data.meshes.new("Flywheel_Rim_Mesh")
    bm = bmesh.new()
    segs_ring = 72
    # Cross-section in (x_width, radius) for classic heavy beaded cast-iron flywheel rim
    profile_xr = [
        (-0.015, R - 0.003),
        (-0.017, R - 0.011),
        (-0.013, R - 0.023),
        (-0.007, R - 0.028),
        ( 0.007, R - 0.028),
        ( 0.013, R - 0.023),
        ( 0.017, R - 0.011),
        ( 0.015, R - 0.003),
    ]
    n_p = len(profile_xr)
    rings = []
    for i in range(segs_ring):
        a = 2.0 * math.pi * i / segs_ring
        ca, sa = math.cos(a), math.sin(a)
        ring = [bm.verts.new((px, pr * ca, pr * sa)) for (px, pr) in profile_xr]
        rings.append(ring)
    for i in range(segs_ring):
        r0, r1 = rings[i], rings[(i + 1) % segs_ring]
        for k in range(n_p):
            kn = (k + 1) % n_p
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(rim_mesh)
    bm.free()
    rim = bpy.data.objects.new("Flywheel_Rim", rim_mesh)
    rim.parent = fw_piv
    link_obj(col, rim, mats["cast_iron"])
    objs["flywheel_rim"] = rim

    # 2. Machined gleaming brushed-steel outer tire band (catches spinning golden window highlights!)
    band_mesh = bpy.data.meshes.new("Flywheel_SteelBand_Mesh")
    bm = bmesh.new()
    prof_b = [
        (-0.015, R - 0.0032),
        (-0.015, R),
        ( 0.015, R),
        ( 0.015, R - 0.0032),
    ]
    rings = []
    for i in range(segs_ring):
        a = 2.0 * math.pi * i / segs_ring
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new((px, pr * ca, pr * sa)) for (px, pr) in prof_b])
    for i in range(segs_ring):
        r0, r1 = rings[i], rings[(i + 1) % segs_ring]
        for k in range(len(prof_b)):
            kn = (k + 1) % len(prof_b)
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(band_mesh)
    bm.free()
    band = bpy.data.objects.new("Flywheel_SteelBand", band_mesh)
    band.parent = fw_piv
    link_obj(col, band, mats["steel"])

    # 3. Six graceful S-curved vintage Chandler & Price cast-iron spokes!
    for k in range(6):
        base_a = 2.0 * math.pi * k / 6.0
        pts = []
        rads = []
        steps = 18
        for i in range(steps + 1):
            t = i / steps
            r = 0.026 + (R - 0.024 - 0.026) * t
            # Classic S-curve angular sweep: curves forward then gracefully back into rim
            da = 0.24 * math.sin(2.0 * math.pi * t)
            ang = base_a + da
            pts.append((0.0, r * math.cos(ang), r * math.sin(ang)))
            # Tapered elliptical-like spoke thickness (stout near hub, slender near rim)
            rads.append(0.0115 * (1.0 - 0.34 * t))
        spoke = make_swept_tube(f"Flywheel_Spoke_{k+1}", pts, rads, segs=14, cap_ends=True)
        spoke.scale = (0.68, 1.0, 1.0)  # flattened oval section like genuine cast-iron spokes
        spoke.parent = fw_piv
        link_obj(col, spoke, mats["cast_iron"])

    # 4. Central cast-iron hub + turned antique brass hub cap & crank pin boss
    hub = make_cylinder_part("Flywheel_Hub", 0.032, 0.044, segs=36, bevel_w=0.003, axis='X')
    hub.parent = fw_piv
    link_obj(col, hub, mats["cast_iron"])

    brass_cap = make_cylinder_part("Flywheel_BrassHubCap", 0.020, 0.018, segs=32, bevel_w=0.0025, axis='X', radius2=0.017)
    brass_cap.location = (0.026, 0.0, 0.0)
    brass_cap.parent = fw_piv
    link_obj(col, brass_cap, mats["lathe_brass_x"], mat_key="lathe_brass_x")

    brass_nut = make_cylinder_part("Flywheel_BrassNut", 0.010, 0.010, segs=6, bevel_w=0.0012, axis='X')
    brass_nut.location = (0.037, 0.0, 0.0)
    brass_nut.parent = fw_piv
    link_obj(col, brass_nut, mats["brass"])

    # Cast-iron counterweight crescent & brass hand-crank handle pin on outer spoke (gives crisp visual spin cue!)
    handle_pin = make_cylinder_part("Flywheel_CrankPin", 0.0075, 0.036, segs=20, bevel_w=0.0015, axis='X')
    handle_pin.location = (0.024, 0.0, R - 0.016)
    handle_pin.parent = fw_piv
    link_obj(col, handle_pin, mats["brass"])

    handle_knob = make_cylinder_part("Flywheel_CrankGrip", 0.010, 0.028, segs=24, bevel_w=0.003, axis='X')
    handle_knob.location = (0.046, 0.0, R - 0.016)
    handle_knob.parent = fw_piv
    link_obj(col, handle_knob, mats["walnut"])

    # Inner cast-iron bull-gear wheel right beside right cheek (X = +0.160) driving toggle crank
    gear_wheel = make_cylinder_part("Flywheel_BullGear", 0.072, 0.016, segs=48, bevel_w=0.0018, axis='X')
    gear_wheel.location = (-0.056, 0.0, 0.0)
    gear_wheel.parent = fw_piv
    link_obj(col, gear_wheel, mats["cast_iron"])

    gear_pin = make_cylinder_part("Flywheel_EccentricPin", 0.0085, 0.022, segs=20, bevel_w=0.0012, axis='X')
    gear_pin.location = (-0.068, 0.048, 0.0)
    gear_pin.parent = fw_piv
    link_obj(col, gear_pin, mats["brass"])

    return objs


# ---------------------------------------------------------------------------
# Sub-Builder 3: Tilted Type Bed, Steel Chase, Wooden Furniture, Quoins & Copper Relief Plate
# ---------------------------------------------------------------------------

def build_bed_and_plate(col, mats, art_paths, parent=None):
    objs = {}
    # Bed frame pivot at BED_CENTER, oriented with local +Z = BED_NORMAL (facing front-up), local +Y = BED_UP
    bed_piv = bpy.data.objects.new("Hero_Bed_Pivot", None)
    bed_piv.location = BED_CENTER
    # rot_x = 90 - 12 = +78 deg maps local +Z -> (0, -cos(12), sin(12)) = BED_NORMAL and local +Y -> BED_UP!
    bed_piv.rotation_euler = Euler((math.pi * 0.5 - BED_TILT, 0.0, 0.0), 'XYZ')
    bed_piv.empty_display_size = 0.03
    if parent:
        bed_piv.parent = parent
    col.objects.link(bed_piv)
    objs["bed_pivot"] = bed_piv

    # 1. Heavy cast-iron type bed slab (sits behind local Z = -0.012..-0.036)
    bed_slab = make_beveled_box("Press_TypeBed", (0.218, 0.172, 0.026), bevel_w=0.0035, segs=3)
    bed_slab.location = (0.0, 0.0, -0.025)
    bed_slab.parent = bed_piv
    link_obj(col, bed_slab, mats["cast_iron"])

    # Cast-iron chase-retaining hook latch at top center of bed
    latch = make_beveled_box("Press_ChaseLatch", (0.028, 0.022, 0.014), bevel_w=0.002, segs=2)
    latch.location = (0.0, 0.088, -0.007)
    latch.parent = bed_piv
    link_obj(col, latch, mats["brass"])

    # 2. Machined steel chase frame (4 perimeter bars around inner lockup opening 174 x 134 mm)
    chase_t = 0.013  # local Z from -0.012 to +0.001
    for cname, size, loc in [
        ("Chase_Top",   (0.204, 0.015, chase_t), (0.0,  0.0745, -0.0055)),
        ("Chase_Bot",   (0.204, 0.015, chase_t), (0.0, -0.0745, -0.0055)),
        ("Chase_Left",  (0.015, 0.136, chase_t), (-0.0945, 0.0, -0.0055)),
        ("Chase_Right", (0.015, 0.136, chase_t), ( 0.0945, 0.0, -0.0055)),
    ]:
        bar = make_beveled_box(cname, size, bevel_w=0.0014, segs=2)
        bar.location = loc
        bar.parent = bed_piv
        link_obj(col, bar, mats["steel"])

    # 3. Oiled hardwood letterpress furniture blocks packing the chase around the 140x100mm plate
    for fname, size, loc in [
        ("Furniture_Left",  (0.015, 0.128, 0.010), (-0.0785, 0.0, -0.007)),
        ("Furniture_Right", (0.015, 0.128, 0.010), ( 0.0785, 0.0, -0.007)),
        ("Furniture_Bot",   (0.142, 0.014, 0.010), ( 0.0, -0.059, -0.007)),
        ("Furniture_Top",   (0.142, 0.012, 0.010), ( 0.0,  0.058, -0.007)),
    ]:
        fb = make_beveled_box(fname, size, bevel_w=0.0010, segs=2)
        fb.location = loc
        fb.parent = bed_piv
        link_obj(col, fb, mats["walnut"])

    # 4. Gleaming antique brass Hempel-style wedge quoins locking the chase tight!
    for qx in (-0.042, 0.042):
        quoin = make_beveled_box(f"Chase_BrassQuoin_{qx:+.2f}", (0.032, 0.011, 0.011), bevel_w=0.0012, segs=2)
        quoin.location = (qx, 0.060, -0.0055)
        quoin.parent = bed_piv
        link_obj(col, quoin, mats["brass"])
        # Keyhole socket pin
        qpin = make_cylinder_part(f"Chase_QuoinPin_{qx:+.2f}", 0.0035, 0.004, segs=12, bevel_w=0.0005)
        qpin.location = (qx, 0.060, 0.001)
        qpin.parent = bed_piv
        link_obj(col, qpin, mats["blued_steel"])

    # 5. Curved machined steel roller tracks on left & right of bed (X = ±0.104m)
    for sname, sx in [("L", -1.0), ("R", 1.0)]:
        rail = make_beveled_box(f"Press_RollerRail_{sname}", (0.012, 0.188, 0.014), bevel_w=0.0015, segs=2)
        rail.location = (sx * 0.108, 0.006, -0.005)
        rail.parent = bed_piv
        link_obj(col, rail, mats["steel"])

    # 6. ACID-ETCHED COPPER RELIEF PRINTING PLATE (Real 3D Displaced Mesh!)
    # Base wood/metal mount block sitting cleanly behind plate (-0.012..-0.003)
    mount = make_beveled_box("CopperPlate_Mount", (CARD_W + 0.004, CARD_H + 0.004, 0.009), bevel_w=0.001, segs=2)
    mount.location = (0.0, 0.0, -0.0075)
    mount.parent = bed_piv
    link_obj(col, mount, mats["walnut"])

    # Subdivided high-res copper plate mesh (220 x 160 grid on top face) so emblem relief physically protrudes in 3D!
    nx, ny = 220, 160
    pmesh = bpy.data.meshes.new("Hero_CopperPlate_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=nx, y_segments=ny, size=0.5)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for v in bm.verts:
        # Grid spans [-0.5, +0.5] -> scale to CARD_W x CARD_H, sitting at local Z = 0.000
        v.co.x *= CARD_W
        v.co.y *= CARD_H
        v.co.z = 0.0
    for f in bm.faces:
        for loop in f.loops:
            u = (loop.vert.co.x / CARD_W) + 0.5
            v_uv = (loop.vert.co.y / CARD_H) + 0.5
            loop[uv_layer].uv = (u, v_uv)

    # Extrude plate skirt downward 3.5mm so copper plate has solid metallic beveled edges
    border_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    ret = bmesh.ops.extrude_edge_only(bm, edges=border_edges)
    ext_v = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=ext_v, vec=(0.0, 0.0, -0.0035))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(pmesh)
    bm.free()

    plate = bpy.data.objects.new("Hero_CopperPlate", pmesh)
    plate.location = (0.0, 0.0, 0.000)
    plate.parent = bed_piv
    link_obj(col, plate, mats["copper_plate"])

    # Vertex group containing ONLY top surface verts (z > -0.001) for clean relief displacement
    vg = plate.vertex_groups.new(name="ReliefTop")
    top_idxs = [v.index for v in plate.data.vertices if v.co.z > -0.001]
    vg.add(top_idxs, 1.0, 'REPLACE')

    # Real 3D relief displacement modifier driven by 16-bit plate_relief_height.png
    tex = bpy.data.textures.get("Tex_PlateRelief") or bpy.data.textures.new("Tex_PlateRelief", type='IMAGE')
    tex.image = load_image_once(art_paths["plate_relief"], "Non-Color")
    tex.extension = 'EXTEND'
    mod = plate.modifiers.new(name="ReliefDisplace", type='DISPLACE')
    mod.texture = tex
    mod.texture_coords = 'UV'
    mod.uv_layer = "UVMap"
    mod.vertex_group = "ReliefTop"
    mod.direction = 'Z'
    mod.mid_level = 0.12
    mod.strength = 0.0016  # 1.4mm physical raised copper relief!

    objs["copper_plate"] = plate
    return objs


# ---------------------------------------------------------------------------
# Sub-Builder 4a & 4b: Angled Rotating Ink Disc (12-Fold Symmetry) & Twin Rubber Rollers
# ---------------------------------------------------------------------------

def build_ink_disc(col, mats, parent=None):
    objs = {}

    # 1. Ink disc tilt carrier aligned cleanly to DISC_CENTER & DISC_TILT (34 deg from horizontal)
    disc_mount = bpy.data.objects.new("Hero_InkDisc_Mount", None)
    disc_mount.location = DISC_CENTER
    disc_mount.rotation_euler = Euler((DISC_TILT, 0.0, 0.0), 'XYZ')
    disc_mount.empty_display_size = 0.03
    if parent:
        disc_mount.parent = parent
    col.objects.link(disc_mount)
    objs["ink_disc_mount"] = disc_mount

    # Cast-iron pedestal bracket anchoring ink disc underside cleanly onto upper press frame
    ped = make_cylinder_part("InkDisc_Pedestal", 0.026, 0.075, segs=28, bevel_w=0.0025)
    ped.location = (0.0, 0.0, -0.048)
    ped.parent = disc_mount
    link_obj(col, ped, mats["cast_iron"], mat_key="cast_iron")

    # Rotating ink disc pivot (spins around local Z by 30 deg = 360/12 per cycle!)
    disc_piv = bpy.data.objects.new("Hero_InkDisc_Pivot", None)
    disc_piv.empty_display_size = 0.03
    disc_piv.parent = disc_mount
    col.objects.link(disc_piv)
    objs["ink_disc_pivot"] = disc_piv

    # Cast-iron outer body of ink disc (crisp 5.5mm uncoated dark charcoal cast-iron outer bevel lip around ink pool!)
    disc_body = make_cylinder_part("InkDisc_Body", DISC_RADIUS, 0.016, segs=72, bevel_w=0.0028)
    disc_body.location = (0.0, 0.0, -0.008)
    disc_body.parent = disc_piv
    link_obj(col, disc_body, mats["cast_iron"], mat_key="cast_iron")

    # Raised dark cast-iron outer containment lip ring around ink disc rim
    disc_lip = make_cylinder_part("InkDisc_IronRimLip", DISC_RADIUS - 0.0012, 0.0022, segs=72, bevel_w=0.0008)
    disc_lip.location = (0.0, 0.0, -0.0002)
    disc_lip.parent = disc_piv
    link_obj(col, disc_lip, mats["cast_iron"], mat_key="cast_iron")

    # Wet glossy oxblood-vermilion ink film top plate (leaves crisp 5.5mm dark cast-iron bevel lip visible all around!)
    disc_top = make_cylinder_part("InkDisc_InkTop", DISC_RADIUS - 0.0055, 0.0018, segs=72, bevel_w=0.0006)
    disc_top.location = (0.0, 0.0, 0.0008)
    disc_top.parent = disc_piv
    link_obj(col, disc_top, mats["ink_disc_top"], mat_key="ink_disc_top")

    # 24-tooth brass ratchet ring underneath ink disc (24 = 2 * 12 -> 30 deg rotation advances exactly 2 teeth!)
    tooth_r = DISC_RADIUS - 0.016
    ratchet_ring = make_cylinder_part("InkDisc_RatchetRing", tooth_r, 0.010, segs=48, bevel_w=0.001)
    ratchet_ring.location = (0.0, 0.0, -0.018)
    ratchet_ring.parent = disc_piv
    link_obj(col, ratchet_ring, mats["brass"], mat_key="brass")

    for k in range(24):
        ang = 2.0 * math.pi * k / 24.0
        tooth = make_beveled_box(f"InkDisc_Tooth_{k:02d}", (0.012, 0.007, 0.009), bevel_w=0.0008, segs=1)
        tooth.location = ((tooth_r + 0.004) * math.cos(ang), (tooth_r + 0.004) * math.sin(ang), -0.018)
        tooth.rotation_euler = Euler((0.0, 0.0, ang + 0.25), 'XYZ')
        tooth.parent = disc_piv
        link_obj(col, tooth, mats["brass"], mat_key="brass")

    # Visible brass ratchet pawl lever mounted to left side of ink disc mount (clicks visibly at t=3.30..3.85s!)
    pawl_piv = bpy.data.objects.new("Hero_RatchetPawl_Pivot", None)
    pawl_piv.location = (-DISC_RADIUS - 0.012, -0.025, -0.018)
    pawl_piv.empty_display_size = 0.015
    pawl_piv.parent = disc_mount
    col.objects.link(pawl_piv)
    objs["pawl_pivot"] = pawl_piv

    pawl_arm = make_beveled_box("InkDisc_BrassPawl", (0.036, 0.010, 0.008), bevel_w=0.0012, segs=2)
    pawl_arm.location = (0.014, 0.012, 0.0)
    pawl_arm.rotation_euler = Euler((0.0, 0.0, 0.42), 'XYZ')
    pawl_arm.parent = pawl_piv
    link_obj(col, pawl_arm, mats["brass"], mat_key="brass")

    pawl_pin = make_cylinder_part("InkDisc_PawlPin", 0.0055, 0.016, segs=18, bevel_w=0.001)
    pawl_pin.parent = pawl_piv
    link_obj(col, pawl_pin, mats["brass"], mat_key="brass")
    return objs


def build_rollers(col, mats, parent=None):
    objs = {}
    # Twin Glossy Black/Vermilion Rubber Ink Rollers + Spring-Loaded Telescopic Yoke Arms + Real Coiled Steel Springs!
    for idx, rname in enumerate(["Roller_Upper", "Roller_Lower"]):
        rpiv = bpy.data.objects.new(f"Hero_{rname}_Pivot", None)
        rpiv.empty_display_size = 0.025
        if parent:
            rpiv.parent = parent
        col.objects.link(rpiv)
        objs[rname.lower() + "_pivot"] = rpiv

        rbody = make_cylinder_part(f"{rname}_Rubber", ROLLER_RADIUS, 0.172, segs=36, bevel_w=0.0022, axis='X')
        rbody.parent = rpiv
        link_obj(col, rbody, mats["rubber_roller"], mat_key="rubber_roller")
        objs[rname.lower() + "_body"] = rbody

        core = make_cylinder_part(f"{rname}_Core", 0.0045, 0.244, segs=20, bevel_w=0.0008, axis='X')
        core.parent = rpiv
        link_obj(col, core, mats["steel"], mat_key="steel")

        for sname, sx in [("L", -1.0), ("R", 1.0)]:
            truck = make_cylinder_part(f"{rname}_Truck_{sname}", ROLLER_RADIUS * 0.96, 0.011, segs=28, bevel_w=0.0014, axis='X')
            truck.location = (sx * 0.108, 0.0, 0.0)
            truck.parent = rpiv
            link_obj(col, truck, mats["brass"], mat_key="brass")

            cap = make_knurled_cylinder(f"{rname}_Saddle_{sname}", 0.0085, 0.014, flutes=20, flute_depth=0.00045)
            cap.rotation_euler = Euler((0.0, math.pi * 0.5, 0.0), 'XYZ')
            cap.location = (sx * 0.122, 0.0, 0.0)
            cap.parent = rpiv
            link_obj(col, cap, mats["brass"], mat_key="brass")

    # Twin spring-loaded telescopic roller yoke linkages + 3D helical steel tension springs!
    for sname, sx in [("L", -1.0), ("R", 1.0)]:
        sleeve = make_cylinder_part(f"RollerYoke_Sleeve_{sname}", 0.0085, 1.0, segs=16, bevel_w=0.001, axis='Z')
        if parent:
            sleeve.parent = parent
        link_obj(col, sleeve, mats["cast_iron"], mat_key="cast_iron")
        objs[f"roller_sleeve_{sname.lower()}"] = sleeve

        plunger = make_cylinder_part(f"RollerYoke_Plunger_{sname}", 0.0048, 1.0, segs=14, bevel_w=0.0005, axis='Z')
        if parent:
            plunger.parent = parent
        link_obj(col, plunger, mats["steel"], mat_key="steel")
        objs[f"roller_plunger_{sname.lower()}"] = plunger

        spring = make_helical_spring(f"RollerYoke_Spring_{sname}", coil_r=0.0082, wire_r=0.0013, turns=10.0, length=1.0, segs_per_turn=12, wire_segs=6)
        if parent:
            spring.parent = parent
        link_obj(col, spring, mats["blued_steel"], mat_key="blued_steel")
        objs[f"roller_spring_{sname.lower()}"] = spring

        sbar = make_beveled_box(f"RollerYoke_Bridge_{sname}", (0.010, 0.012, 1.0), bevel_w=0.0015, segs=2)
        if parent:
            sbar.parent = parent
        link_obj(col, sbar, mats["brass"], mat_key="brass")
        objs[f"roller_bridge_{sname.lower()}"] = sbar

    return objs


def build_ink_disc_and_rollers(col, mats, parent=None):
    objs = build_ink_disc(col, mats, parent=parent)
    objs.update(build_rollers(col, mats, parent=parent))
    return objs


# ---------------------------------------------------------------------------
# Sub-Builder 5: Swinging Platen, Tympan, Brass Gauge Pins, Rocker Linkage & Spring Trays
# ---------------------------------------------------------------------------

def make_subdivided_card_mesh(name, art_paths=None, add_displace=False, init_disp_strength=0.0, add_flex_key=False, deckle=False):
    """
    Create a 140 x 100 x 0.75 mm 600gsm cotton rag card with:
      - Flat bottom face at local Z = 0.000 (never clips platen or stack!)
      - Optional authentic mould-made handmade cotton deckle waviness (±0.22mm around perimeter,
        damped to 0.000 at brass gauge-pin contact zones & deterministic across all hero cards for 0.000000 seam!)
      - High-resolution subdivided top face (180 x 130 grid) in vertex group `TopPrintZone`
        so real 3D physical deboss displacement carves cleanly downward into the cotton paper!
      - Optional Shape Key `CardFlex` for subtle natural paper bow when carried by brass grippers!
    """
    if add_displace:
        nx, ny = 180, 130
    elif deckle:
        nx, ny = 64, 48
    else:
        nx, ny = 16, 12
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=nx, y_segments=ny, size=0.5)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    hx_c = CARD_W * 0.5
    hy_c = CARD_H * 0.5
    for v in bm.verts:
        x = v.co.x * CARD_W
        y = v.co.y * CARD_H
        if deckle:
            # Subtle organic ±0.22mm handmade cotton deckle strictly near perimeter, damped cleanly to 0 at gauge pins!
            wx = max(0.0, (abs(x) / hx_c - 0.92) / 0.08)
            wy = max(0.0, (abs(y) / hy_c - 0.92) / 0.08)
            # Zero deckle right at lower gauge pins (x ~ ±0.038, y ~ -hy_c) & left side pin (x ~ -hx_c, y ~ -0.018)
            pin_damp_y = 1.0
            if y < -hy_c * 0.85 and (abs(abs(x) - 0.038) < 0.012):
                pin_damp_y = 0.0
            pin_damp_x = 1.0
            if x < -hx_c * 0.85 and abs(y + 0.018) < 0.012:
                pin_damp_x = 0.0
            if wx > 0.0 and pin_damp_x > 0.0:
                dx_w = 0.00022 * (0.55 * math.sin(y * 190.0 + 0.7) + 0.30 * math.sin(y * 430.0 + 2.1) + 0.15 * math.cos(y * 780.0))
                x += math.copysign(1.0, x) * dx_w * (wx * wx) * pin_damp_x
            if wy > 0.0 and pin_damp_y > 0.0:
                dy_w = 0.00022 * (0.55 * math.sin(x * 175.0 + 1.3) + 0.30 * math.sin(x * 395.0 + 0.4) + 0.15 * math.cos(x * 740.0))
                y += math.copysign(1.0, y) * dy_w * (wy * wy) * pin_damp_y
        v.co.x = x
        v.co.y = y
        v.co.z = CARD_T
    for f in bm.faces:
        for loop in f.loops:
            u = max(0.0, min(1.0, (loop.vert.co.x / CARD_W) + 0.5))
            v_uv = max(0.0, min(1.0, (loop.vert.co.y / CARD_H) + 0.5))
            loop[uv_layer].uv = (u, v_uv)

    # Extrude outer border down to Z = 0.000 and cap underside cleanly
    border_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    ret = bmesh.ops.extrude_edge_only(bm, edges=border_edges)
    ext_verts = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
    for v in ext_verts:
        v.co.z = 0.0
    # Cap bottom with clean single n-gon/triangulated face (bottom sits flush on platen/stack)
    ext_edges = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMEdge)]
    try:
        bmesh.ops.edgeloop_fill(bm, edges=ext_edges)
    except Exception:
        pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)

    if add_displace and art_paths is not None:
        vg = obj.vertex_groups.new(name="TopPrintZone")
        # Include only top-face verts strictly inside 2mm of edges so card perimeter rim stays crisp & flat!
        hx = CARD_W * 0.5 - 0.0025
        hy = CARD_H * 0.5 - 0.0025
        idxs = [
            v.index for v in obj.data.vertices
            if v.co.z > CARD_T * 0.5 and abs(v.co.x) < hx and abs(v.co.y) < hy
        ]
        vg.add(idxs, 1.0, 'REPLACE')

        tex = bpy.data.textures.get("Tex_CardDeboss") or bpy.data.textures.new("Tex_CardDeboss", type='IMAGE')
        tex.image = load_image_once(art_paths["deboss_height"], "Non-Color")
        tex.extension = 'EXTEND'

        mod = obj.modifiers.new(name="DebossDisplace", type='DISPLACE')
        mod.texture = tex
        mod.texture_coords = 'UV'
        mod.uv_layer = "UVMap"
        mod.vertex_group = "TopPrintZone"
        mod.direction = 'Z'
        mod.mid_level = 0.85   # Unpressed cotton paper = 0.85 -> zero shift; deboss = 0.05..0.12 -> -0.45mm bite!
        mod.strength = init_disp_strength

    if add_flex_key:
        sk_basis = obj.shape_key_add(name="Basis", from_mix=False)
        sk_flex = obj.shape_key_add(name="CardFlex", from_mix=False)
        # Gentle graceful parabolic gravity bow when card is gripped near one side edge!
        for i, v in enumerate(obj.data.vertices):
            xn = v.co.x / (CARD_W * 0.5)  # -1..+1
            yn = v.co.y / (CARD_H * 0.5)
            # Subtle graceful arch + slight corner droop (6mm max bow at value=1.0)
            dz = -0.0055 * (xn * xn) - 0.0018 * (yn * yn)
            sk_flex.data[i].co = Vector((v.co.x, v.co.y, v.co.z + dz))
        sk_flex.value = 0.0

    return obj


def build_platen(col, mats, parent=None):
    objs = {}

    platen_piv = bpy.data.objects.new("Hero_Platen_Pivot", None)
    platen_piv.location = PLATEN_OPEN_CENTER
    platen_piv.rotation_euler = Euler((+PLATEN_OPEN_TILT, 0.0, 0.0), 'XYZ')
    platen_piv.empty_display_size = 0.03
    if parent:
        platen_piv.parent = parent
    col.objects.link(platen_piv)
    objs["platen_pivot"] = platen_piv

    tympan = make_beveled_box("Platen_Tympan", (0.178, 0.130, 0.0022), bevel_w=0.0006, segs=2)
    tympan.location = (0.0, 0.0, -0.0011)
    tympan.parent = platen_piv
    link_obj(col, tympan, mats["tympan"], mat_key="tympan")

    pslab = make_beveled_box("Platen_IronBody", (0.188, 0.140, 0.016), bevel_w=0.0032, segs=3)
    pslab.location = (0.0, 0.0, -0.0102)
    pslab.parent = platen_piv
    link_obj(col, pslab, mats["cast_iron"], mat_key="cast_iron")

    pbridge = make_beveled_box("Platen_RockerBridge", (0.146, 0.088, 0.016), bevel_w=0.0032, segs=2)
    pbridge.location = (0.0, 0.004, -0.025)
    pbridge.parent = platen_piv
    link_obj(col, pslab_b := pbridge, mats["cast_iron"], mat_key="cast_iron")

    # SCULPTED REAR PLATEN FACE (hero visual during 5.75..6.15s climax impression hold!):
    # 1) Raised cast-iron perimeter bolster frame ribs
    for rname, rsize, rloc in [
        ("RearRim_Top",   (0.180, 0.014, 0.014), ( 0.000,  0.059, -0.0235)),
        ("RearRim_Bot",   (0.180, 0.014, 0.014), ( 0.000, -0.059, -0.0235)),
        ("RearRim_Left",  (0.014, 0.118, 0.014), (-0.083,  0.000, -0.0235)),
        ("RearRim_Right", (0.014, 0.118, 0.014), ( 0.083,  0.000, -0.0235)),
    ]:
        rib = make_beveled_box(f"Platen_{rname}", rsize, bevel_w=0.0024, segs=2)
        rib.location = rloc
        rib.parent = platen_piv
        link_obj(col, rib, mats["cast_iron"], mat_key="cast_iron")

    # 2) Bold crossed diagonal cast-iron X-reinforcing trusses spanning corner to corner!
    for xname, z_ang in [("RearXRib_A", math.atan2(0.112, 0.162)), ("RearXRib_B", -math.atan2(0.112, 0.162))]:
        xrib = make_beveled_box(f"Platen_{xname}", (0.194, 0.013, 0.015), bevel_w=0.0022, segs=2)
        xrib.location = (0.0, 0.0, -0.0295)
        xrib.rotation_euler = Euler((0.0, 0.0, z_ang), 'XYZ')
        xrib.parent = platen_piv
        link_obj(col, xrib, mats["cast_iron"], mat_key="cast_iron")

    # 3) Heavy central cast-iron flange + turned antique-brass impression toggle boss & knurled cap!
    c_flange = make_cylinder_part("Platen_RearCenterFlange", 0.030, 0.012, segs=36, bevel_w=0.0025)
    c_flange.location = (0.0, 0.0, -0.034)
    c_flange.parent = platen_piv
    link_obj(col, c_flange, mats["cast_iron"], mat_key="cast_iron")

    c_boss = make_cylinder_part("Platen_RearBrassBoss", 0.021, 0.011, segs=32, bevel_w=0.002, radius2=0.018)
    c_boss.location = (0.0, 0.0, -0.042)
    c_boss.parent = platen_piv
    link_obj(col, c_boss, mats["lathe_brass_z"], mat_key="lathe_brass_z")

    c_wheel = make_knurled_cylinder("Platen_RearBrassWheel", 0.0145, 0.007, flutes=24, flute_depth=0.0005)
    c_wheel.location = (0.0, 0.0, -0.048)
    c_wheel.parent = platen_piv
    link_obj(col, c_wheel, mats["brass"], mat_key="brass")

    c_nut = make_cylinder_part("Platen_RearCenterNut", 0.008, 0.006, segs=6, bevel_w=0.0008)
    c_nut.location = (0.0, 0.0, -0.053)
    c_nut.parent = platen_piv
    link_obj(col, c_nut, mats["blued_steel"], mat_key="blued_steel")

    # 4) Four corner cast bosses + KNURLED antique-brass impression leveling lock-nuts & blued studs!
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            cboss = make_cylinder_part(f"Platen_CornerBoss_{sx:+.0f}_{sy:+.0f}", 0.012, 0.012, segs=24, bevel_w=0.002)
            cboss.location = (sx * 0.068, sy * 0.045, -0.024)
            cboss.parent = platen_piv
            link_obj(col, cboss, mats["cast_iron"], mat_key="cast_iron")

            scr = make_knurled_cylinder(f"Platen_LevelScrew_{sx:+.0f}_{sy:+.0f}", 0.0085, 0.010, flutes=24, flute_depth=0.00055)
            scr.location = (sx * 0.068, sy * 0.045, -0.034)
            scr.parent = platen_piv
            link_obj(col, scr, mats["brass"], mat_key="brass")

            stud = make_cylinder_part(f"Platen_LevelStud_{sx:+.0f}_{sy:+.0f}", 0.0042, 0.008, segs=6, bevel_w=0.0006)
            stud.location = (sx * 0.068, sy * 0.045, -0.040)
            stud.parent = platen_piv
            link_obj(col, stud, mats["blued_steel"], mat_key="blued_steel")

    # Blued-steel top & bottom tympan bale clamps
    for bname, by in [("Bale_Front", -0.0665), ("Bale_Back", 0.0665)]:
        bale = make_beveled_box(f"Platen_{bname}", (0.184, 0.007, 0.0045), bevel_w=0.0008, segs=2)
        bale.location = (0.0, by, 0.0005)
        bale.parent = platen_piv
        link_obj(col, bale, mats["blued_steel"], mat_key="blued_steel")

    # TWO HERO GLEAMING BRASS GAUGE PINS along lower-front (-Y) edge of card
    for gname, gx in [("GaugePin_L", -0.038), ("GaugePin_R", 0.038)]:
        lip = make_beveled_box(f"Platen_{gname}_Stop", (0.013, 0.0032, 0.0034), bevel_w=0.0004, segs=2)
        lip.location = (gx, -CARD_H * 0.5 - 0.0020, 0.0017)
        lip.parent = platen_piv
        link_obj(col, lip, mats["brass"], mat_key="brass")

        tongue = make_beveled_box(f"Platen_{gname}_Tongue", (0.011, 0.012, 0.0010), bevel_w=0.0002, segs=1)
        tongue.location = (gx, -CARD_H * 0.5 - 0.0075, 0.0005)
        tongue.parent = platen_piv
        link_obj(col, tongue, mats["brass"], mat_key="brass")

        prong = make_knurled_cylinder(f"Platen_{gname}_Knob", 0.0030, 0.0048, flutes=16, flute_depth=0.0003)
        prong.location = (gx, -CARD_H * 0.5 - 0.009, 0.0024)
        prong.parent = platen_piv
        link_obj(col, prong, mats["brass"], mat_key="brass")

    side_pin = make_beveled_box("Platen_SideGaugePin", (0.0032, 0.013, 0.0032), bevel_w=0.0004, segs=2)
    side_pin.location = (-CARD_W * 0.5 - 0.0020, -0.018, 0.0016)
    side_pin.parent = platen_piv
    link_obj(col, side_pin, mats["brass"], mat_key="brass")

    # Rocker legs pinned dynamically between lower hinge shaft (0, -0.045, 0.095) and underside of platen bridge!
    for sname, sx in [("L", -1.0), ("R", 1.0)]:
        r_arm = make_beveled_box(f"Platen_RockerLeg_{sname}", (0.014, 0.022, 1.0), bevel_w=0.0022, segs=2)
        if parent:
            r_arm.parent = parent
        link_obj(col, r_arm, mats["cast_iron"], mat_key="cast_iron")
        objs[f"rocker_leg_{sname.lower()}"] = r_arm

    # Twin side steel toggle draw-bars (oriented point-to-point between platen side pin & main drive crank in pose_hero_press!)
    for sname, sx in [("L", -1.0), ("R", 1.0)]:
        db = make_beveled_box(f"Press_DrawBar_{sname}", (0.009, 0.018, 1.0), bevel_w=0.0016, segs=2)
        if parent:
            db.parent = parent
        link_obj(col, db, mats["steel"], mat_key="steel")
        objs[f"drawbar_{sname.lower()}"] = db

    return objs


def build_trays(col, mats, art_paths, parent=None):
    objs = {}

    def build_spring_tray(prefix, center_xyz, is_printed_stack):
        tx, ty, tz = center_xyz
        tray_root = bpy.data.objects.new(f"Hero_{prefix}_Tray", None)
        tray_root.location = (tx, ty, tz)
        tray_root.empty_display_size = 0.025
        if parent:
            tray_root.parent = parent
        col.objects.link(tray_root)

        bw = CARD_W + 0.016  # 0.156 m
        bd = CARD_H + 0.016  # 0.116 m
        bh = STACK_TOP_Z + 0.004  # 0.076 m
        wall_t = 0.007

        floor = make_beveled_box(f"{prefix}_Floor", (bw, bd, 0.010), bevel_w=0.0015, segs=2)
        floor.location = (0.0, 0.0, 0.005)
        floor.parent = tray_root
        link_obj(col, floor, mats["walnut"], mat_key="walnut")

        back_w = make_beveled_box(f"{prefix}_WallBack", (bw, wall_t, bh), bevel_w=0.0014, segs=2)
        back_w.location = (0.0, bd * 0.5 - wall_t * 0.5, bh * 0.5)
        back_w.parent = tray_root
        link_obj(col, back_w, mats["walnut"], mat_key="walnut")

        for s_tag, sx in [("L", -1.0), ("R", 1.0)]:
            sw = make_beveled_box(f"{prefix}_Wall_{s_tag}", (wall_t, bd, bh * 0.88), bevel_w=0.0014, segs=2)
            sw.location = (sx * (bw * 0.5 - wall_t * 0.5), 0.0, bh * 0.44)
            sw.parent = tray_root
            link_obj(col, sw, mats["walnut"], mat_key="walnut")

        for sx in (-1.0, 1.0):
            fp = make_beveled_box(f"{prefix}_FrontPost_{sx:+.0f}", (0.022, wall_t, bh * 0.72), bevel_w=0.0012, segs=2)
            fp.location = (sx * (bw * 0.5 - 0.011), -bd * 0.5 + wall_t * 0.5, bh * 0.36)
            fp.parent = tray_root
            link_obj(col, fp, mats["walnut"], mat_key="walnut")

            for sy in (-1.0, 1.0):
                br = make_beveled_box(f"{prefix}_CornerBrass_{sx:+.0f}_{sy:+.0f}", (0.012, 0.012, 0.014), bevel_w=0.001, segs=2)
                br.location = (sx * (bw * 0.5 - 0.004), sy * (bd * 0.5 - 0.004), bh * (0.72 if sy < 0 else 0.90))
                br.parent = tray_root
                link_obj(col, br, mats["brass"], mat_key="brass")

        # Visible gleaming antique-brass coiled compression spring sitting on walnut floor under stack plate!
        # Visually explains the Heidelberg constant-height spring tray mechanism to sharp viewers!
        top_offset = CARD_T if (not is_printed_stack) else 0.0
        stack_h = 0.040
        spring_top_z = STACK_TOP_Z - stack_h - CARD_T * 2.0 - top_offset - 0.003
        spring_bot_z = 0.010
        spring_len = max(0.012, spring_top_z - spring_bot_z)
        coil = make_helical_spring(
            f"{prefix}_CoilSpring", coil_r=0.018, wire_r=0.0016,
            turns=4.5, length=spring_len, segs_per_turn=14, wire_segs=8
        )
        coil.location = (0.0, -0.018, (spring_bot_z + spring_top_z) * 0.5)
        coil.parent = tray_root
        link_obj(col, coil, mats["brass"], mat_key="brass")

        # Movable Spring Stack Carrier (shifts cleanly by ±CARD_T during each cycle!)
        stack_piv = bpy.data.objects.new(f"Hero_{prefix}_StackPivot", None)
        stack_piv.location = (0.0, 0.0, STACK_TOP_Z)
        stack_piv.empty_display_size = 0.02
        stack_piv.parent = tray_root
        col.objects.link(stack_piv)

        # Lower stack body using 40-sheet laminated cotton-rag side shader!
        sblock = make_beveled_box(f"{prefix}_StackBlock", (CARD_W, CARD_H, stack_h), bevel_w=0.0004, segs=1)
        sblock.location = (0.0, 0.0, -stack_h * 0.5 - CARD_T * 2.0 - top_offset)
        sblock.parent = stack_piv
        link_obj(col, sblock, mats["card_stack_side"], mat_key="card_stack_side")

        for k in range(2):
            is_top = (k == 0)
            card = make_subdivided_card_mesh(
                f"{prefix}_StackCard_{k}",
                art_paths=art_paths if (is_printed_stack and is_top) else None,
                add_displace=(is_printed_stack and is_top),
                init_disp_strength=0.00086 if (is_printed_stack and is_top) else 0.0,
                add_flex_key=False,
                deckle=is_top,
            )
            card.location = (0.0, 0.0, -CARD_T * (k + 1) - top_offset)
            card.parent = stack_piv
            mkey = "card_printed" if (is_printed_stack and is_top) else "card_blank"
            link_obj(col, card, mats[mkey], mat_key=mkey)

        splate = make_beveled_box(f"{prefix}_SpringPlate", (CARD_W - 0.004, CARD_H - 0.004, 0.003), bevel_w=0.0005, segs=1)
        splate.location = (0.0, 0.0, -stack_h - CARD_T * 2.0 - top_offset - 0.0015)
        splate.parent = stack_piv
        link_obj(col, splate, mats["brass"], mat_key="brass")

        return tray_root, stack_piv

    feed_tray, feed_stack = build_spring_tray("Feed", FEED_TRAY_POS, is_printed_stack=False)
    deliv_tray, deliv_stack = build_spring_tray("Deliv", DELIV_TRAY_POS, is_printed_stack=True)
    objs["feed_tray"] = feed_tray
    objs["feed_stack_pivot"] = feed_stack
    objs["deliv_tray"] = deliv_tray
    objs["deliv_stack_pivot"] = deliv_stack

    return objs


def build_platen_and_trays(col, mats, art_paths, parent=None):
    objs = build_platen(col, mats, parent=parent)
    objs.update(build_trays(col, mats, art_paths, parent=parent))
    return objs


# ---------------------------------------------------------------------------
# Sub-Builder 6: Curved Antique Brass Gripper Arms & Active Hero 3D-Deboss Cards
# ---------------------------------------------------------------------------

def build_grippers_and_cards(col, mats, art_paths, parent=None):
    objs = {}

    # 1. TRUE 2-LINK ARTICULATED CONSTANT-LENGTH BRASS HEIDELBERG GRIPPER ARMS (Zero stretching EVER!)
    # Sculpted curved cast-iron bracket bolted solidly into front cheek throat -> turret at (±0.142, -0.138, 0.216),
    # 16mm clear in front of the moving steel drawbar on all 420 frames. Tightened L1=116mm, L2=112mm links fold
    # symmetrically DOWNWARD along the press waist (|X|<=0.175m) -> ZERO sideways whisker & +42mm flywheel clearance!
    GRIP_L1 = 0.116
    GRIP_L2 = 0.112
    for g_key, sx in [("FeedGrip", -1.0), ("DelivGrip", 1.0)]:
        brkt_pts = [
            (sx * 0.115, -0.072, 0.140),
            (sx * 0.120, -0.106, 0.174),
            (sx * 0.125, -0.136, 0.208),
            (sx * 0.142, -0.138, 0.214),
        ]
        brkt = make_swept_tube(f"Press_{g_key}_Bracket", brkt_pts, [0.0105, 0.0088, 0.0082, 0.0092], segs=12, cap_ends=True)
        if parent:
            brkt.parent = parent
        link_obj(col, brkt, mats["cast_iron"], mat_key="cast_iron")

        turret = make_cylinder_part(f"Press_{g_key}_Turret", 0.0095, 0.022, segs=24, bevel_w=0.0015)
        turret.location = (sx * 0.142, -0.138, 0.216)
        if parent:
            turret.parent = parent
        link_obj(col, turret, mats["brass"], mat_key="brass")

        # Constant-length forged upper brass arm (L1 = 0.148m, NEVER scales!)
        arm_up = make_forged_brass_arm(f"{g_key}_UpperArm", GRIP_L1, w_root=0.0115, w_tip=0.0092, thick=0.0056)
        if parent:
            arm_up.parent = parent
        link_obj(col, arm_up, mats["brass"], mat_key="brass")
        objs[g_key.lower() + "_upper_arm"] = arm_up

        # Machined round brass knuckle elbow joint + blued-steel pivot pin
        elbow = make_cylinder_part(f"{g_key}_ElbowJoint", 0.0072, 0.0115, segs=24, bevel_w=0.0012, axis='X')
        if parent:
            elbow.parent = parent
        link_obj(col, elbow, mats["brass"], mat_key="brass")
        objs[g_key.lower() + "_elbow"] = elbow

        elbow_pin = make_cylinder_part(f"{g_key}_ElbowPin", 0.0036, 0.0145, segs=16, bevel_w=0.0006, axis='X')
        elbow_pin.parent = elbow
        link_obj(col, elbow_pin, mats["blued_steel"], mat_key="blued_steel")

        # Constant-length tapered forged lower brass blade (L2 = 0.142m, NEVER scales!)
        arm_lo = make_forged_brass_arm(f"{g_key}_LowerArm", GRIP_L2, w_root=0.0090, w_tip=0.0068, thick=0.0046)
        if parent:
            arm_lo.parent = parent
        link_obj(col, arm_lo, mats["brass"], mat_key="brass")
        objs[g_key.lower() + "_lower_arm"] = arm_lo

        # Animated gripper wrist/pinch shoe head pivot
        gpiv = bpy.data.objects.new(f"Hero_{g_key}_Head", None)
        gpiv.location = (sx * 0.158, -0.154, 0.295)
        gpiv.empty_display_size = 0.02
        if parent:
            gpiv.parent = parent
        col.objects.link(gpiv)
        objs[g_key.lower() + "_head"] = gpiv

        wrist = make_cylinder_part(f"{g_key}_Wrist", 0.0052, 0.014, segs=20, bevel_w=0.0012)
        wrist.location = (0.0, -0.003, 0.008)
        wrist.parent = gpiv
        link_obj(col, wrist, mats["brass"], mat_key="brass")

        stem_pts = [
            (0.0, -0.003, 0.013),
            (sx * 0.006, -0.008, 0.025),
            (sx * 0.010, -0.008, 0.036),
        ]
        stem = make_swept_tube(f"{g_key}_Neck", stem_pts, [0.0036, 0.0032, 0.0030], segs=12)
        stem.parent = gpiv
        link_obj(col, stem, mats["brass"], mat_key="brass")

        for fx in (-0.0065, 0.0065):
            f_top = make_beveled_box(f"{g_key}_FingerTop_{fx:+.3f}", (0.0042, 0.015, 0.0014), bevel_w=0.00025, segs=1)
            f_top.location = (fx, 0.0055, 0.0016)
            f_top.parent = gpiv
            link_obj(col, f_top, mats["brass"], mat_key="brass")

            f_bot = make_beveled_box(f"{g_key}_FingerBot_{fx:+.3f}", (0.0038, 0.014, 0.0011), bevel_w=0.0002, segs=1)
            f_bot.location = (fx, 0.0050, -0.0007)
            f_bot.parent = gpiv
            link_obj(col, f_bot, mats["blued_steel"], mat_key="blued_steel")

        fbar = make_beveled_box(f"{g_key}_FingerBar", (0.019, 0.0055, 0.0042), bevel_w=0.0007, segs=2)
        fbar.location = (0.0, -0.002, 0.0026)
        fbar.parent = gpiv
        link_obj(col, fbar, mats["brass"], mat_key="brass")

    # 2. Active Hero Cotton Card (starts blank on platen -> gets inked & 3D debossed -> delivered to right stack!)
    card_active = make_subdivided_card_mesh(
        "HeroCard_Active",
        art_paths=art_paths,
        add_displace=True,
        init_disp_strength=0.0,
        add_flex_key=True,
        deckle=True,
    )
    if parent:
        card_active.parent = parent
    link_obj(col, card_active, mats["card_active"])
    objs["card_active"] = card_active

    # 3. Next Blank Cotton Card (starts as top card of left feed stack -> lifted -> slides flush to brass gauge pins!)
    card_next = make_subdivided_card_mesh(
        "HeroCard_Next",
        art_paths=None,
        add_displace=False,
        init_disp_strength=0.0,
        add_flex_key=True,
        deckle=True,
    )
    if parent:
        card_next.parent = parent
    link_obj(col, card_next, mats["card_blank"])
    objs["card_next"] = card_next

    return objs


# ---------------------------------------------------------------------------
# Master Modular Builder (supports sequential timelapse step capture!)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Sub-Builder 7: Pass 4.3 Additive Foundry Micro-Craft (Zero Kinematic Changes!)
# ---------------------------------------------------------------------------

def build_foundry_microcraft(col, mats, root=None, bed_piv=None):
    """
    Purely additive heritage foundry micro-details (zero kinematic or clearance changes!):
      - Raised cast-iron arched cheek flange ribs + recessed tie-bolt steel washers & brass jam-nuts
      - Tiny braided cotton oil wicks & flip-cap hinges peeking from top brass drip oil cups
      - Authentic toothed cast-iron Hempel mechanical wedge lockup quoins inside the steel chase
    """
    objs = {}
    if root is None:
        root = bpy.data.objects.get("HeroPress_Root")
    if bed_piv is None:
        bed_piv = bpy.data.objects.get("Hero_Bed_Pivot")

    for side_name, sx in [("L", -1.0), ("R", 1.0)]:
        # 1) Sculpted raised cast-iron arched perimeter cheek rib sweeping along outer flank
        rib_pts = [
            (sx * 0.127, -0.130, 0.055),
            (sx * 0.127, -0.075, 0.130),
            (sx * 0.127, -0.025, 0.240),
            (sx * 0.127,  0.008, 0.340),
            (sx * 0.127,  0.078, 0.390),
            (sx * 0.127,  0.135, 0.320),
            (sx * 0.127,  0.155, 0.180),
            (sx * 0.127,  0.172, 0.058),
        ]
        arib = make_swept_tube(f"Press_CheekArchRib_{side_name}", rib_pts, 0.0046, segs=10, cap_ends=True)
        if root:
            arib.parent = root
        link_obj(col, arib, mats["cast_iron"], mat_key="cast_iron")
        objs[f"arch_rib_{side_name}"] = arib

        # 2) Decorative cast-iron corner bosses, steel washers & machined brass hex jam-nuts on cheek flanks
        for b_idx, (by, bz) in enumerate([(-0.085, 0.058), (0.040, 0.355), (0.135, 0.295), (0.140, 0.105)]):
            w_sh = make_cylinder_part(f"Press_CheekWasher_{side_name}_{b_idx}", 0.0072, 0.0032, segs=20, bevel_w=0.0005, axis='X')
            w_sh.location = (sx * 0.128, by, bz)
            if root:
                w_sh.parent = root
            link_obj(col, w_sh, mats["steel"], mat_key="steel")

            jnut = make_cylinder_part(f"Press_CheekJamNut_{side_name}_{b_idx}", 0.0052, 0.0055, segs=6, bevel_w=0.0007, axis='X')
            jnut.location = (sx * 0.131, by, bz)
            if root:
                jnut.parent = root
            link_obj(col, jnut, mats["brass"], mat_key="brass")

        # 3) Braided cotton oil wick + miniature flip-lid brass hinge peeking out of top oil-cup lubricator!
        wick_pts = [
            (sx * 0.115, 0.035, 0.278),
            (sx * 0.115 + sx * 0.001, 0.034, 0.285),
            (sx * 0.115 + sx * 0.003, 0.032, 0.289),
        ]
        wick = make_swept_tube(f"Press_OilWick_{side_name}", wick_pts, [0.0022, 0.0020, 0.0015], segs=10, cap_ends=True)
        if root:
            wick.parent = root
        link_obj(col, wick, mats["cotton_wick"], mat_key="cotton_wick")

        hinge = make_cylinder_part(f"Press_OilFlipHinge_{side_name}", 0.0022, 0.007, segs=12, bevel_w=0.0004, axis='Y')
        hinge.location = (sx * 0.115 + sx * 0.011, 0.035, 0.279)
        if root:
            hinge.parent = root
        link_obj(col, hinge, mats["brass"], mat_key="brass")

    # 4) Authentic Toothed Cast-Iron Hempel Mechanical Lockup Quoins inside the steel chase!
    if bed_piv is not None:
        # Remove starter plain rectangular quoin boxes so toothed Hempel wedges sit cleanly with zero Z-fighting!
        for old_name in list(bpy.data.objects.keys()):
            if old_name.startswith("Chase_BrassQuoin_") or old_name.startswith("Chase_QuoinPin_"):
                bpy.data.objects.remove(bpy.data.objects[old_name], do_unlink=True)

        def add_hempel_quoin(tag, cx, cy, cz=-0.0055, rot_z=0.0):
            q_root = bpy.data.objects.new(f"Chase_HempelQuoin_{tag}", None)
            q_root.location = (cx, cy, cz)
            q_root.rotation_euler = Euler((0.0, 0.0, rot_z), 'XYZ')
            q_root.empty_display_size = 0.008
            q_root.parent = bed_piv
            col.objects.link(q_root)

            # Paired opposing cast-iron wedges sliding against each other
            for wi, (ox, oy) in enumerate([(-0.003, 0.0024), (+0.003, -0.0024)]):
                w_bar = make_beveled_box(f"Hempel_{tag}_Wedge_{wi}", (0.026, 0.0046, 0.0110), bevel_w=0.0006, segs=1)
                w_bar.location = (ox, oy, 0.0)
                w_bar.parent = q_root
                link_obj(col, w_bar, mats["blued_steel"], mat_key="blued_steel")
            # 6 interlocking rack gear teeth along the central mating seam!
            for ti in range(6):
                tx = -0.010 + ti * 0.0040
                tooth = make_beveled_box(f"Hempel_{tag}_Tooth_{ti}", (0.0022, 0.0030, 0.0115), bevel_w=0.0003, segs=1)
                tooth.location = (tx, 0.0, 0.0003)
                tooth.parent = q_root
                link_obj(col, tooth, mats["steel"], mat_key="steel")
            # Center square T-key drive boss
            kboss = make_cylinder_part(f"Hempel_{tag}_KeyBoss", 0.0032, 0.004, segs=8, bevel_w=0.0004)
            kboss.location = (0.0, 0.0, 0.0068)
            kboss.parent = q_root
            link_obj(col, kboss, mats["brass"], mat_key="brass")

        # Twin top lockup Hempel quoins + right side lockup Hempel quoin seated cleanly proud of furniture!
        add_hempel_quoin("TopL", -0.042, 0.060, cz=-0.0052, rot_z=0.0)
        add_hempel_quoin("TopR", +0.042, 0.060, cz=-0.0052, rot_z=0.0)
        add_hempel_quoin("SideR", +0.0785, -0.024, cz=-0.0048, rot_z=math.pi * 0.5)

    return objs


# ---------------------------------------------------------------------------
# Sub-Builder 8: Pass 4.5 Additive Macro Micro-Finishing & Copper Wet-Ink Polish
# (Pure surface micro-craft — ZERO kinematic changes, preserves 0.000000 seam!)
# ---------------------------------------------------------------------------

def polish_copper_wet_ink_shader(mat=None, art_paths=None):
    """
    Pass 4.5 Copper Relief Wet-Ink Specular Polish (safe standalone hook for incremental step capture!):
      - Freshly inked (HERO_PlateInkAmount=1.00, f0030-f0105): rich glossy dark crimson-vermilion
        lacquer specular (Roughness ~0.088 with fine roller micro-breakup, Coat Weight ~0.95,
        Coat Roughness 0.042, Coat IOR 1.54).
      - Depleted bare copper (HERO_PlateInkAmount=0.12, f0192-f0235): raised relief shoulders catch
        warm burnished-copper bevel/pointiness rim glints (#DF8E58, Roughness 0.135) directly from
        the 15-deg Light_A_CopperRelief_Glint while deep etched valleys stay dark bronze patina!
    Preserves exact `HERO_PlateInkAmount` Value node & any existing animation action/fcurves.
    """
    if art_paths is None:
        art_paths = generate_plate_art(force=False)
    if mat is None:
        mat = bpy.data.materials.get("Mat_Hero_CopperPlate")
    if mat is None:
        return None

    # Preserve current value of HERO_PlateInkAmount if already animated/posed
    cur_ink_val = 0.12
    if mat.use_nodes and mat.node_tree:
        old_val = mat.node_tree.nodes.get("HERO_PlateInkAmount")
        if old_val and old_val.outputs:
            cur_ink_val = float(old_val.outputs[0].default_value)
    else:
        mat.use_nodes = True

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    img_rel = nt.nodes.new("ShaderNodeTexImage")
    img_rel.image = load_image_once(art_paths["plate_relief"], "Non-Color")
    nt.links.new(tc.outputs["UV"], img_rel.inputs["Vector"])

    img_inkable = nt.nodes.new("ShaderNodeTexImage")
    img_inkable.image = load_image_once(art_paths["plate_inkable"], "Non-Color")
    nt.links.new(tc.outputs["UV"], img_inkable.inputs["Vector"])

    val_ink = nt.nodes.new("ShaderNodeValue")
    val_ink.name = "HERO_PlateInkAmount"
    val_ink.outputs[0].default_value = cur_ink_val

    # Crisp relief shoulder mask from 16-bit relief map
    ramp_rel = nt.nodes.new("ShaderNodeValToRGB")
    ramp_rel.color_ramp.elements[0].position = 0.34
    ramp_rel.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp_rel.color_ramp.elements[1].position = 0.70
    ramp_rel.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(img_rel.outputs["Color"], ramp_rel.inputs["Fac"])

    # Raised copper rim-edge highlight mask (Pointiness highlights exposed copper relief crests for 15-deg glint!)
    mr_pt = nt.nodes.new("ShaderNodeMapRange")
    mr_pt.inputs["From Min"].default_value = 0.502
    mr_pt.inputs["From Max"].default_value = 0.555
    mr_pt.inputs["To Min"].default_value = 0.0
    mr_pt.inputs["To Max"].default_value = 1.0
    mr_pt.clamp = True
    nt.links.new(geom.outputs["Pointiness"], mr_pt.inputs["Value"])

    # Bare copper base: deep acid-etched bronze patina valley -> burnished copper crest -> bright rim glint
    mix_cu_base = nt.nodes.new("ShaderNodeMix")
    mix_cu_base.data_type = 'RGBA'
    mix_cu_base.inputs["A"].default_value = srgb_to_linear((0.18, 0.082, 0.045))  # deep etched bronze valley
    mix_cu_base.inputs["B"].default_value = srgb_to_linear((0.80, 0.48, 0.285))   # warm burnished copper relief
    nt.links.new(ramp_rel.outputs["Color"], mix_cu_base.inputs["Factor"])

    edge_rel = nt.nodes.new("ShaderNodeMath")
    edge_rel.operation = 'MULTIPLY'
    nt.links.new(ramp_rel.outputs["Color"], edge_rel.inputs[0])
    nt.links.new(mr_pt.outputs["Result"], edge_rel.inputs[1])

    mix_cu = nt.nodes.new("ShaderNodeMix")
    mix_cu.data_type = 'RGBA'
    mix_cu.inputs["B"].default_value = srgb_to_linear((0.88, 0.56, 0.35))         # luminous bare-copper shoulder glint!
    nt.links.new(edge_rel.outputs["Value"], mix_cu.inputs["Factor"])
    nt.links.new(mix_cu_base.outputs["Result"], mix_cu.inputs["A"])

    # Ink coverage mask on raised inkable strokes
    mul_ink = nt.nodes.new("ShaderNodeMath")
    mul_ink.operation = 'MULTIPLY'
    nt.links.new(img_inkable.outputs["Color"], mul_ink.inputs[0])
    nt.links.new(val_ink.outputs[0], mul_ink.inputs[1])

    # Rich glossy dark crimson-vermilion ink when rolled (1.0) vs gleaming bare copper after impression (0.12)
    mix_ink_col = nt.nodes.new("ShaderNodeMix")
    mix_ink_col.data_type = 'RGBA'
    mix_ink_col.inputs["B"].default_value = srgb_to_linear((0.50, 0.075, 0.050))  # deep wet crimson-vermilion
    nt.links.new(mul_ink.outputs["Value"], mix_ink_col.inputs["Factor"])
    nt.links.new(mix_cu.outputs["Result"], mix_ink_col.inputs["A"])
    nt.links.new(mix_ink_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Metallic drops cleanly from 0.97 (bare copper) -> 0.01 (wet ink film)
    mr_met = nt.nodes.new("ShaderNodeMapRange")
    mr_met.inputs["From Min"].default_value = 0.0
    mr_met.inputs["From Max"].default_value = 1.0
    mr_met.inputs["To Min"].default_value = 0.97
    mr_met.inputs["To Max"].default_value = 0.01
    nt.links.new(mul_ink.outputs["Value"], mr_met.inputs["Value"])
    nt.links.new(mr_met.outputs["Result"], bsdf.inputs["Metallic"])

    # Bare copper roughness (0.58 etched valley -> 0.14 gleaming shoulder) vs viscous wet ink (~0.088 ± 0.012 breakup)
    mr_cu_r = nt.nodes.new("ShaderNodeMapRange")
    mr_cu_r.inputs["To Min"].default_value = 0.58
    mr_cu_r.inputs["To Max"].default_value = 0.135
    nt.links.new(ramp_rel.outputs["Color"], mr_cu_r.inputs["Value"])

    n_wet = nt.nodes.new("ShaderNodeTexNoise")
    n_wet.inputs["Scale"].default_value = 540.0
    n_wet.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n_wet.inputs["Vector"])

    mr_wet_r = nt.nodes.new("ShaderNodeMapRange")
    mr_wet_r.inputs["To Min"].default_value = 0.078
    mr_wet_r.inputs["To Max"].default_value = 0.102
    nt.links.new(n_wet.outputs["Fac"], mr_wet_r.inputs["Value"])

    mix_r = nt.nodes.new("ShaderNodeMix")
    mix_r.data_type = 'FLOAT'
    nt.links.new(mul_ink.outputs["Value"], mix_r.inputs["Factor"])
    nt.links.new(mr_cu_r.outputs["Result"], mix_r.inputs["A"])
    nt.links.new(mr_wet_r.outputs["Result"], mix_r.inputs["B"])
    nt.links.new(mix_r.outputs["Result"], bsdf.inputs["Roughness"])

    # Viscous linseed-oil clearcoat sheen (~0.95 when freshly inked!)
    if "Coat Weight" in bsdf.inputs:
        mul_coat = nt.nodes.new("ShaderNodeMath")
        mul_coat.operation = 'MULTIPLY'
        mul_coat.inputs[1].default_value = 0.95
        nt.links.new(mul_ink.outputs["Value"], mul_coat.inputs[0])
        nt.links.new(mul_coat.outputs["Value"], bsdf.inputs["Coat Weight"])
        bsdf.inputs["Coat Roughness"].default_value = 0.042
        if "Coat IOR" in bsdf.inputs:
            bsdf.inputs["Coat IOR"].default_value = 1.54

    # Micro-bevel normal + 16-bit relief bump so bare copper shoulders catch razor-sharp golden rim highlights!
    bev = nt.nodes.new("ShaderNodeBevel")
    bev.samples = 4
    bev.inputs["Radius"].default_value = 0.00045

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.82
    bump.inputs["Distance"].default_value = 0.0010
    nt.links.new(img_rel.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bev.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_conformal_oil_seep_ring(name, side_sx, r_inner=0.0040, r_outer=0.0138, segs_r=6, segs_a=36):
    """Build an ultra-thin conformal lubricating-oil sheen ring hugging Press_AxleBoss right under the brass oil cup."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    cx = side_sx * 0.115
    cy = 0.035
    boss_z0 = 0.220
    boss_r = 0.034

    rings = []
    for ri in range(segs_r + 1):
        u_r = ri / segs_r
        rad = r_inner + (r_outer - r_inner) * u_r
        ring_v = []
        for ai in range(segs_a):
            ang = 2.0 * math.pi * ai / segs_a
            # Subtle organic oil-creep asymmetry along cylinder flank
            wob = 1.0 + 0.08 * math.sin(3.0 * ang + side_sx) + 0.05 * math.cos(5.0 * ang)
            dx = rad * math.cos(ang) * wob
            dy = rad * math.sin(ang) * wob
            # Clamp within axle boss axial width (±0.0165) and conform tightly 0.22mm proud of R=0.034 cylinder!
            dx = max(-0.0155, min(0.0155, dx))
            dy_c = max(-boss_r * 0.92, min(boss_r * 0.92, dy))
            z = boss_z0 + math.sqrt(max(1e-6, boss_r * boss_r - dy_c * dy_c)) + 0.00022
            v = bm.verts.new((cx + dx, cy + dy_c, z))
            ring_v.append((v, u_r, ai / segs_a))
        rings.append(ring_v)

    for ri in range(segs_r):
        for ai in range(segs_a):
            ai2 = (ai + 1) % segs_a
            v00, u00, a00 = rings[ri][ai]
            v10, u10, a10 = rings[ri + 1][ai]
            v11, u11, a11 = rings[ri + 1][ai2]
            v01, u01, a01 = rings[ri][ai2]
            f = bm.faces.new((v00, v10, v11, v01))
            f.smooth = True
            for lp, (ur, ua) in zip(f.loops, [(u00, a00), (u10, a10), (u11, a11), (u01, a01)]):
                lp[uv_layer].uv = (ur, ua)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    return obj


def apply_hero_micro_finish(col=None, mats=None, root=None):
    """
    Pass 4.5 Macro Brass, Steel & Lubricating-Oil Micro-Finish (purely additive, ZERO kinematic changes!):
      1. Brushed machined cross-grain & chamfer highlights on steel chase inner bevels & tympan bale clamps.
      2. Worn-edge bright brass specular lift on the 3 gauge-pin tips & knurled leveling screws.
      3. Conformal feathered dark lubricating-oil micro-ring sheen right on the cast iron beneath top oil cups.
    Idempotent & callable standalone on an already-built scene for genuine step capture!
    """
    if col is None:
        col = bpy.data.collections.get(COL_NAME)
    if col is None:
        return {}
    if root is None:
        root = bpy.data.objects.get("HeroPress_Root")

    def make_fresh_mat(mname):
        m = bpy.data.materials.get(mname) or bpy.data.materials.new(mname)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return m, nt, bsdf, out

    # 1a. Fine Brushed Cross-Grain Machined Steel with Chamfer Glint (Chase bars & Roller rails)
    m_sf, nt, bsdf, _ = make_fresh_mat("Mat_Hero_MachinedSteelFine")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    mp1 = nt.nodes.new("ShaderNodeMapping"); mp1.inputs["Scale"].default_value = (16.0, 260.0, 16.0)
    nt.links.new(tc.outputs["Object"], mp1.inputs["Vector"])
    n1 = nt.nodes.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 24.0; n1.inputs["Detail"].default_value = 8.0
    nt.links.new(mp1.outputs["Vector"], n1.inputs["Vector"])

    mp2 = nt.nodes.new("ShaderNodeMapping"); mp2.inputs["Scale"].default_value = (240.0, 18.0, 18.0)
    nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])
    n2 = nt.nodes.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 22.0; n2.inputs["Detail"].default_value = 6.0
    nt.links.new(mp2.outputs["Vector"], n2.inputs["Vector"])

    mix_g = nt.nodes.new("ShaderNodeMix"); mix_g.data_type = 'FLOAT'; mix_g.inputs["Factor"].default_value = 0.24
    nt.links.new(n1.outputs["Fac"], mix_g.inputs["A"])
    nt.links.new(n2.outputs["Fac"], mix_g.inputs["B"])

    mr_pt = nt.nodes.new("ShaderNodeMapRange")
    mr_pt.inputs["From Min"].default_value = 0.504; mr_pt.inputs["From Max"].default_value = 0.560
    mr_pt.clamp = True
    nt.links.new(geom.outputs["Pointiness"], mr_pt.inputs["Value"])

    mix_c = nt.nodes.new("ShaderNodeMix"); mix_c.data_type = 'RGBA'
    mix_c.inputs["A"].default_value = srgb_to_linear((0.43, 0.45, 0.49))   # brushed forged steel
    mix_c.inputs["B"].default_value = srgb_to_linear((0.68, 0.71, 0.76))   # bright machined chamfer highlight!
    nt.links.new(mr_pt.outputs["Result"], mix_c.inputs["Factor"])
    nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.96
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = 0.52

    mr_r = nt.nodes.new("ShaderNodeMapRange"); mr_r.inputs["To Min"].default_value = 0.16; mr_r.inputs["To Max"].default_value = 0.30
    nt.links.new(mix_g.outputs["Result"], mr_r.inputs["Value"])
    mix_rf = nt.nodes.new("ShaderNodeMix"); mix_rf.data_type = 'FLOAT'; mix_rf.inputs["B"].default_value = 0.11
    nt.links.new(mr_pt.outputs["Result"], mix_rf.inputs["Factor"])
    nt.links.new(mr_r.outputs["Result"], mix_rf.inputs["A"])
    nt.links.new(mix_rf.outputs["Result"], bsdf.inputs["Roughness"])

    bev = nt.nodes.new("ShaderNodeBevel"); bev.samples = 4; bev.inputs["Radius"].default_value = 0.00045
    bmp = nt.nodes.new("ShaderNodeBump"); bmp.inputs["Strength"].default_value = 0.065; bmp.inputs["Distance"].default_value = 0.00014
    nt.links.new(mix_g.outputs["Result"], bmp.inputs["Height"])
    nt.links.new(bev.outputs["Normal"], bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    # 1b. Fine Brushed Gunmetal Blued-Steel with Edge Glint (Tympan Bale Clamps!)
    m_bf, nt, bsdf, _ = make_fresh_mat("Mat_Hero_BluedSteelFine")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    mp_b = nt.nodes.new("ShaderNodeMapping"); mp_b.inputs["Scale"].default_value = (180.0, 14.0, 14.0)
    nt.links.new(tc.outputs["Object"], mp_b.inputs["Vector"])
    n_b = nt.nodes.new("ShaderNodeTexNoise"); n_b.inputs["Scale"].default_value = 26.0; n_b.inputs["Detail"].default_value = 7.0
    nt.links.new(mp_b.outputs["Vector"], n_b.inputs["Vector"])
    mr_ptb = nt.nodes.new("ShaderNodeMapRange")
    mr_ptb.inputs["From Min"].default_value = 0.504; mr_ptb.inputs["From Max"].default_value = 0.560; mr_ptb.clamp = True
    nt.links.new(geom.outputs["Pointiness"], mr_ptb.inputs["Value"])

    mix_bc = nt.nodes.new("ShaderNodeMix"); mix_bc.data_type = 'RGBA'
    mix_bc.inputs["A"].default_value = srgb_to_linear((0.080, 0.095, 0.122))
    mix_bc.inputs["B"].default_value = srgb_to_linear((0.22, 0.25, 0.30))   # subtle worn-edge chamfer glint
    nt.links.new(mr_ptb.outputs["Result"], mix_bc.inputs["Factor"])
    nt.links.new(mix_bc.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.94
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = 0.42
    mr_br = nt.nodes.new("ShaderNodeMapRange"); mr_br.inputs["To Min"].default_value = 0.17; mr_br.inputs["To Max"].default_value = 0.29
    nt.links.new(n_b.outputs["Fac"], mr_br.inputs["Value"])
    nt.links.new(mr_br.outputs["Result"], bsdf.inputs["Roughness"])
    bevb = nt.nodes.new("ShaderNodeBevel"); bevb.samples = 4; bevb.inputs["Radius"].default_value = 0.0004
    bmpb = nt.nodes.new("ShaderNodeBump"); bmpb.inputs["Strength"].default_value = 0.05; bmpb.inputs["Distance"].default_value = 0.00012
    nt.links.new(n_b.outputs["Fac"], bmpb.inputs["Height"])
    nt.links.new(bevb.outputs["Normal"], bmpb.inputs["Normal"])
    nt.links.new(bmpb.outputs["Normal"], bsdf.inputs["Normal"])

    # 2. Worn-Edge Bright Hand-Polished Brass (3 Gauge-Pin tips & Knurled Leveling Screws!)
    m_wb, nt, bsdf, _ = make_fresh_mat("Mat_Hero_WornBrightBrass")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 0.015
    n_wb = nt.nodes.new("ShaderNodeTexNoise"); n_wb.inputs["Scale"].default_value = 95.0; n_wb.inputs["Detail"].default_value = 7.0
    nt.links.new(tc.outputs["Object"], n_wb.inputs["Vector"])

    mr_ptw = nt.nodes.new("ShaderNodeMapRange")
    mr_ptw.inputs["From Min"].default_value = 0.502; mr_ptw.inputs["From Max"].default_value = 0.565; mr_ptw.clamp = True
    nt.links.new(geom.outputs["Pointiness"], mr_ptw.inputs["Value"])

    # Recessed bronze tarnish -> antique brass -> finger-rubbed bright honey-gold tips/crests!
    mix_w1 = nt.nodes.new("ShaderNodeMix"); mix_w1.data_type = 'RGBA'
    mix_w1.inputs["A"].default_value = srgb_to_linear((0.36, 0.24, 0.10))
    mix_w1.inputs["B"].default_value = srgb_to_linear(PALETTE["antique_brass"])
    nt.links.new(ao.outputs["AO"], mix_w1.inputs["Factor"])

    mix_w2 = nt.nodes.new("ShaderNodeMix"); mix_w2.data_type = 'RGBA'
    mix_w2.inputs["B"].default_value = srgb_to_linear((0.91, 0.74, 0.41))   # worn-edge bright brass specular lift!
    nt.links.new(mr_ptw.outputs["Result"], mix_w2.inputs["Factor"])
    nt.links.new(mix_w1.outputs["Result"], mix_w2.inputs["A"])
    nt.links.new(mix_w2.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.98
    mr_wr = nt.nodes.new("ShaderNodeMapRange"); mr_wr.inputs["To Min"].default_value = 0.12; mr_wr.inputs["To Max"].default_value = 0.22
    nt.links.new(n_wb.outputs["Fac"], mr_wr.inputs["Value"])
    mix_wr = nt.nodes.new("ShaderNodeMix"); mix_wr.data_type = 'FLOAT'; mix_wr.inputs["B"].default_value = 0.085
    nt.links.new(mr_ptw.outputs["Result"], mix_wr.inputs["Factor"])
    nt.links.new(mr_wr.outputs["Result"], mix_wr.inputs["A"])
    nt.links.new(mix_wr.outputs["Result"], bsdf.inputs["Roughness"])

    bmpw = nt.nodes.new("ShaderNodeBump"); bmpw.inputs["Strength"].default_value = 0.028; bmpw.inputs["Distance"].default_value = 0.00008
    nt.links.new(n_wb.outputs["Fac"], bmpw.inputs["Height"])
    nt.links.new(bmpw.outputs["Normal"], bsdf.inputs["Normal"])

    # 3. Feathered Dark Lubricating-Oil Micro-Ring Sheen (conformal film beneath top brass oil cups!)
    m_oil, nt, bsdf, out = make_fresh_mat("Mat_Hero_LubOilSheen")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep_uv.inputs["Vector"])
    n_oil = nt.nodes.new("ShaderNodeTexNoise"); n_oil.inputs["Scale"].default_value = 180.0; n_oil.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], n_oil.inputs["Vector"])

    bsdf.inputs["Base Color"].default_value = srgb_to_linear((0.052, 0.046, 0.040))  # deep oiled charcoal-amber iron stain
    bsdf.inputs["Metallic"].default_value = 0.14
    mr_or = nt.nodes.new("ShaderNodeMapRange"); mr_or.inputs["To Min"].default_value = 0.045; mr_or.inputs["To Max"].default_value = 0.105
    nt.links.new(n_oil.outputs["Fac"], mr_or.inputs["Value"])
    nt.links.new(mr_or.outputs["Result"], bsdf.inputs["Roughness"])
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.028
        if "Coat IOR" in bsdf.inputs:
            bsdf.inputs["Coat IOR"].default_value = 1.48

    # Smooth feather to 0 opacity at outer edge (UV.x = 1.0) + subtle noise breakup -> ZERO hard sticker border!
    mr_fade = nt.nodes.new("ShaderNodeMapRange")
    mr_fade.interpolation_type = 'SMOOTHSTEP'
    mr_fade.inputs["From Min"].default_value = 0.35; mr_fade.inputs["From Max"].default_value = 0.98
    mr_fade.inputs["To Min"].default_value = 0.82; mr_fade.inputs["To Max"].default_value = 0.0
    mr_fade.clamp = True
    nt.links.new(sep_uv.outputs["X"], mr_fade.inputs["Value"])

    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mr_fade.outputs["Result"], mix_sh.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    # Re-assign fine materials cleanly to target macro-hero objects (also updates `_hero_mat` tag!)
    def assign_mat(obj, m_new, mkey):
        if obj is None or obj.type != 'MESH':
            return
        obj.data.materials.clear()
        obj.data.materials.append(m_new)
        obj["_hero_mat"] = mkey

    for o in list(col.objects):
        n = o.name
        if n in ("Chase_Top", "Chase_Bot", "Chase_Left", "Chase_Right", "Press_RollerRail_L", "Press_RollerRail_R"):
            assign_mat(o, m_sf, "steel_fine")
        elif n in ("Platen_Bale_Front", "Platen_Bale_Back"):
            assign_mat(o, m_bf, "blued_steel_fine")
        elif n.startswith("Platen_GaugePin_") or n == "Platen_SideGaugePin" or n.startswith("Platen_LevelScrew_") or n == "Platen_RearBrassWheel":
            assign_mat(o, m_wb, "worn_bright_brass")

    # Add/refresh conformal oil-seep sheen rings under both top brass oil cups (idempotent!)
    created = {}
    for side_name, sx in [("L", -1.0), ("R", 1.0)]:
        rname = f"Press_OilSeepRing_{side_name}"
        old = bpy.data.objects.get(rname)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        ring = _build_conformal_oil_seep_ring(rname, sx)
        if root is not None:
            ring.parent = root
        link_obj(col, ring, m_oil, smooth=True, mat_key="lub_oil_sheen")
        created[f"oil_seep_{side_name}"] = ring

    if mats is not None:
        mats["steel_fine"] = m_sf
        mats["blued_steel_fine"] = m_bf
        mats["worn_bright_brass"] = m_wb
        mats["lub_oil_sheen"] = m_oil

    return created


def build_hero_staged(snapshot_fn=None):
    """
    9-stage sequential hero press builder designed for `scene/assemble.py --mode capture_build`!
    Assembles geometry in clean modeling clay across 8 mechanical sub-assemblies, calling
    `snapshot_fn(slug, note, stage="modeling")` after each, then applies all final photorealistic
    Cycles/EEVEE shaders in Stage 9 (`stage="materials"`).
    """
    art_paths = generate_plate_art(force=False)
    col = get_or_create_collection(COL_NAME, clear=True)
    real_mats = build_materials(art_paths)
    # Build stages 1..8 with clean clay preview if capturing timelapse snapshots, else real_mats directly!
    work_mats = build_clay_proxy_mats(real_mats) if snapshot_fn else real_mats

    # Helper to tag material keys on any newly created objects when using clay proxy
    def run_stage(build_fn, *args, **kwargs):
        before = set(col.objects)
        res = build_fn(*args, **kwargs)
        return res, [o for o in col.objects if o not in before]

    # Wait: link_obj sets obj["_hero_mat"] from mat.name when mat_key wasn't passed!
    # So instead build directly with real_mats (capturing true mat.name into obj["_hero_mat"])
    # and temporarily swap to clay preview during staged capture -> 100% guaranteed exact restoration in Stage 9!
    clay_mat = build_clay_proxy_mats(real_mats)["cast_iron"] if snapshot_fn else None

    def maybe_clay(new_objs):
        if clay_mat is None:
            return
        for o in new_objs:
            if o.type == "MESH" and o.data.materials:
                o["_hero_mat"] = o.data.materials[0].name
                o.data.materials.clear()
                o.data.materials.append(clay_mat)

    def snap(slug, note, stage="modeling"):
        if snapshot_fn:
            snapshot_fn(slug, note, stage=stage)

    all_objs = {}
    res, new_o = run_stage(build_frame, col, real_mats)
    all_objs.update(res); maybe_clay(new_o)
    root = all_objs["root"]
    snap("hero-frame", "Modeled cast-iron letterpress side cheeks, flared feet, brass bolts, tie-rods, oil cups, and riveted foundry plaque.")

    res, new_o = run_stage(build_flywheel, col, real_mats, parent=root)
    all_objs.update(res); maybe_clay(new_o)
    snap("hero-flywheel", "Added 6 S-curved spoke cast-iron flywheel, brushed steel tire band, brass hub cap, crank grip, and bull gear.")

    res, new_o = run_stage(build_bed_and_plate, col, real_mats, art_paths, parent=root)
    all_objs.update(res); maybe_clay(new_o)
    snap("hero-bed-plate", "Built tilted type bed, steel chase, hardwood furniture, brass quoins, roller rails, and 3D-displaced copper botanical plate.")

    res, new_o = run_stage(build_ink_disc, col, real_mats, parent=root)
    all_objs.update(res); maybe_clay(new_o)
    snap("hero-ink-disc", "Added 12-fold angled rotating cast-iron ink disc, 24-tooth brass ratchet gear ring, and kicking brass pawl.")

    res, new_o = run_stage(build_rollers, col, real_mats, parent=root)
    all_objs.update(res); maybe_clay(new_o)
    pose_hero_press(0.0)
    snap("hero-rollers", "Added twin rubber ink rollers, knurled brass saddle caps, telescopic yoke arms, and 3D coiled steel tension springs.")

    res, new_o = run_stage(build_platen, col, real_mats, parent=root)
    all_objs.update(res); maybe_clay(new_o)
    pose_hero_press(0.0)
    snap("hero-platen-pins", "Built swinging iron platen, taut tympan parchment, blued-steel bales, knurled leveling screws, and brass gauge pins.")

    res, new_o = run_stage(build_trays, col, real_mats, art_paths, parent=root)
    all_objs.update(res); maybe_clay(new_o)
    pose_hero_press(0.0)
    snap("hero-spring-trays", "Built left & right walnut/brass Heidelberg spring trays with visible coiled brass springs and 40-sheet cotton rag stacks.")

    res, new_o = run_stage(build_grippers_and_cards, col, real_mats, art_paths, parent=root)
    all_objs.update(res); maybe_clay(new_o)
    pose_hero_press(0.0)
    snap("hero-grippers-cards", "Added front-mounted antique brass Heidelberg gripper arms and subdivided 600gsm cotton rag cards with real 3D deboss.")

    res, new_o = run_stage(build_foundry_microcraft, col, real_mats, root=root, bed_piv=all_objs.get("bed_pivot"))
    all_objs.update(res); maybe_clay(new_o)
    pose_hero_press(0.0)
    snap("hero-foundry-microcraft", "Added arched cast-iron cheek ribs, tie-bolt jam-nuts, cotton oil-cup wicks, and toothed Hempel mechanical chase quoins.")

    # Stage 10: Apply full photorealistic procedural & image-driven hero shaders + Pass 4.5 macro micro-finish!
    if snapshot_fn:
        apply_hero_materials(col, real_mats)
        res_mf = apply_hero_micro_finish(col, real_mats, root=root)
        all_objs.update(res_mf)
        pose_hero_press(0.0)
        snap("hero-shaders", "Applied sand-cast iron edge wear, lathe-turned brass grooves, macro brushed steel/worn brass/oil-seep sheen, and 16-bit cotton deboss shaders.", stage="materials")
    else:
        res_mf = apply_hero_micro_finish(col, real_mats, root=root)
        all_objs.update(res_mf)

    return all_objs


def build_hero_press(stage="full", on_substage=None):
    """
    Build the vintage cast-iron platen letterpress in `HERO_Letterpress`.
    `stage`: 'frame' | 'flywheel' | 'bed_plate' | 'ink_rollers' | 'platen_trays' | 'full'
    """
    if stage == "full" and on_substage is None:
        return build_hero_staged(snapshot_fn=None)
    if stage == "full" and on_substage is not None:
        return build_hero_staged(snapshot_fn=lambda slug, note, stage="modeling": on_substage(slug, note))

    art_paths = generate_plate_art(force=False)
    col = get_or_create_collection(COL_NAME, clear=True)
    mats = build_materials(art_paths)

    all_objs = {}
    stages_order = ["frame", "flywheel", "bed_plate", "ink_rollers", "platen_trays", "full"]
    stop_idx = stages_order.index(stage) if stage in stages_order else len(stages_order) - 1

    all_objs.update(build_frame(col, mats))
    root = all_objs["root"]
    if stop_idx == 0:
        return all_objs
    all_objs.update(build_flywheel(col, mats, parent=root))
    if stop_idx == 1:
        return all_objs
    all_objs.update(build_bed_and_plate(col, mats, art_paths, parent=root))
    if stop_idx == 2:
        return all_objs
    all_objs.update(build_ink_disc_and_rollers(col, mats, parent=root))
    if stop_idx == 3:
        return all_objs
    all_objs.update(build_platen_and_trays(col, mats, art_paths, parent=root))
    if stop_idx == 4:
        return all_objs
    all_objs.update(build_grippers_and_cards(col, mats, art_paths, parent=root))
    pose_hero_press(0.0)
    return all_objs


# ---------------------------------------------------------------------------
# Deterministic Exact Cyclic Kinematics (`t in [0.0, 14.0)`)
# ---------------------------------------------------------------------------

def _roller_track_point(s):
    """
    Map scalar track parameter `s in [0.0, 1.0]` smoothly along the real roller path:
      s = 0.0 : Top park on angled ink disc (near upper-center of ink disc!)
      s = 0.30: Transition cleanly from lower ink disc edge to top edge of copper plate
      s = 0.92: Bottom edge of copper plate
      s = 1.0 : Soft spring turnaround just below copper plate
    Guarantees zero clipping into BOTH the 34-deg ink disc AND the 12-deg copper relief plate!
    """
    r_clear = ROLLER_RADIUS + 0.0018  # roller center rides cleanly on top of relief / ink disc surface
    if s <= 0.30:
        u = s / 0.30
        # Sweep smoothly down the tilted ink disc face from d=+0.055m to d=-0.105m along DISC_UP
        d_disc = 0.055 - 0.160 * u
        p_disc = DISC_CENTER + DISC_UP * d_disc + DISC_NORMAL * (r_clear + 0.0015)
        # Blend last 35% of u gently onto upper copper plate entry tangent so transition is C1 smooth
        if u > 0.65:
            b = smoothstep((u - 0.65) / 0.35)
            p_entry = BED_CENTER + BED_UP * 0.072 + BED_NORMAL * (r_clear + 0.0016)
            return p_disc.lerp(p_entry, b)
        return p_disc
    else:
        u = (s - 0.30) / 0.70
        # Sweep straight down the reclined copper plate from +0.072m to -0.078m along BED_UP
        d_bed = 0.072 - 0.150 * u
        return BED_CENTER + BED_UP * d_bed + BED_NORMAL * (r_clear + 0.0016)


def _platen_pose(close_u):
    """
    Real 4-bar Chandler & Price rocking-bridge platen trajectory (`close_u in [0, 1]`):
      - close_u = 0.0 : Open rest at PLATEN_OPEN_CENTER, tilted 14 deg toward viewer (`rot_x = -14 deg`)
      - close_u = 1.0 : Dead-flush parallel against copper relief plate at BED_CENTER (`rot_x = -(90+12) = -102 deg`)
                        Wait: verify local +Z (tympan face normal) when closed!
                        When open: rot_x = -14 deg -> local +Z = (0, +sin(-14)... wait check!)
                        Let's verify: R_x(rx) * (0, 0, 1) = (0, -sin(rx), cos(rx))!
                        So for local +Z to point toward camera (-Y, +Z), we need -sin(rx) < 0 => rx = +14 deg!!
                        AND when CLOSED, tympan face normal (+Z) must point into the bed (+Y, -Z) = -BED_NORMAL = (0, +cos(12), -sin(12))!
                        Wait: R_x(rx) * (0, 0, 1) = (0, -sin(rx), cos(rx)) = (0, +cos(12), -sin(12))
                        => -sin(rx) = +cos(12) = sin(102) => rx = -102 deg!!
                        Check local +Y (card top) at rx = -102 deg:
                        R_x(-102) * (0, 1, 0) = (0, cos(-102), sin(-102)) = (0, -0.2079, -0.9781) = -BED_UP!
                        Wait: that means the card's TOP edge (+Y when open) swings UP to match the bed's TOP edge (+BED_UP)?
                        CHECK! When open at rx = +14 deg:
                          local +Y = R_x(+14)*(0,1,0) = (0, +0.970, +0.242) -> points toward +Y (rear/bed)!
                          local -Y (gauge pins) -> points toward -Y (front/camera)!
                        As platen swings UP around its rear hinge toward the bed (rx decreases from +14 deg -> 0 -> -90 -> -102 deg):
                          At rx = 0 deg: horizontal, local +Z = (0,0,1) up, local +Y = (0,1,0) back.
                          At rx = -45 deg: local +Z = (0, +0.707, +0.707) tilting toward bed; local +Y = (0, +0.707, -0.707)...
                          WAIT A SECOND!! At rx = -45 deg, local +Y goes DOWN (-Z) while local -Y (front edge!) swings UP (+Z)!!
                        YES!! That's the EXACT clamshell geometry of a real platen press: the front edge (-Y, where the pressman feeds) swings UP toward the top of the bed while the rear edge (+Y) stays near the lower hinge!
                        Let's double-check the card orientation on the copper plate:
                          Because our botanical sun-and-fern medallion is 180-deg symmetric (top==bottom, left==right!), it matches BOTH ways identically — AND checking `rx` sign guarantees the tympan face ALWAYS faces UP-AND-FRONT (`+14 deg`) when open and DEAD-INTO-THE-BED (`-102 deg`) when closed!
    """
    # Split motion cleanly: 0..0.84 swings upright into square parallel stance, 0.84..1.00 drives straight square 16mm into plate!
    rx_open = +PLATEN_OPEN_TILT                     # +14 deg -> local +Z = (0, -0.242, +0.970) facing UP & toward camera!
    rx_closed = -(math.pi * 0.5 + BED_TILT)         # -102 deg -> local +Z = (0, +0.978, -0.208) = -BED_NORMAL!

    # Closed target: tympan top surface offset cleanly by copper relief (0.0016m) + card thickness (0.00075m) in front of BED_CENTER
    closed_pos = BED_CENTER + BED_NORMAL * (0.0016 + CARD_T + 0.0002)
    # Pre-kiss parallel position 16mm in front of copper plate (pure square perpendicular squeeze in final 16%!)
    pre_kiss_pos = closed_pos + BED_NORMAL * 0.016

    if close_u <= 0.84:
        v = close_u / 0.84
        # Smooth heavy-iron swing curve with subtle arched rocker trajectory
        v_rot = smoothstep(v)
        rx = rx_open + (rx_closed - rx_open) * v_rot
        # Curved rocker midpoint bows gently forward-upward like a real C&P rocker bridge
        mid = PLATEN_OPEN_CENTER.lerp(pre_kiss_pos, 0.5) + Vector((0.0, -0.022, 0.028))
        # Quadratic Bezier from open -> mid -> pre_kiss
        t1 = 1.0 - v_rot
        pos = (t1 * t1) * PLATEN_OPEN_CENTER + (2.0 * t1 * v_rot) * mid + (v_rot * v_rot) * pre_kiss_pos
    else:
        v = max(0.0, min(1.0, (close_u - 0.84) / 0.16))
        # Heavy toggle-lock square approach easing cleanly into firm contact
        v_sq = 1.0 - ((1.0 - v) ** 2.2)
        rx = rx_closed
        pos = pre_kiss_pos.lerp(closed_pos, v_sq)

    return pos, Euler((rx, 0.0, 0.0), 'XYZ')


def evaluate_kinematics(t_raw, end_cap=False):
    """
    Evaluate exact cyclic state of every moving hero part & shader parameter at `t in [0.0, 14.0]`.
    When `end_cap=True` (used for keyframe N+1 at exact t=14.0s), evaluates the continuous limit
    t -> 14.0- so cards/stacks stay stationary without teleporting across motion-blur shutter intervals,
    while flywheel reaches +4*pi and ink disc reaches +pi/6!
    """
    T = LOOP_DURATION_S
    t = T if end_cap else (t_raw % T)
    B = BEATS

    # 1. FLYWHEEL: Exact 2 full turns (4*pi rad) per 14.0s with weighty cast-iron torque dip at t=5.75s!
    omega = (4.0 * math.pi) / T
    phi_imp = 2.0 * math.pi * (t - B["impression_impact"]) / T
    fw_angle = omega * t - 0.072 * math.sin(phi_imp) - 0.030 * math.sin(2.0 * phi_imp)

    # Toggle-lock tonnage micro-recoil right at 5.75s impact (4-frame damped elastic iron shiver!)
    dt_rec = t - B["impression_impact"]
    if 0.0 <= dt_rec < 0.18:
        tonnage_recoil = math.exp(-26.0 * dt_rec) * math.sin(2.0 * math.pi * 16.0 * dt_rec)
    else:
        tonnage_recoil = 0.0

    # 2. TWIN INK ROLLERS: Park cleanly spaced on upper ink disc + feel subtle elastic recoil shiver at 5.75s!
    s_park = 0.14
    if t < B["roller_bottom_turn"]:
        u = (t + (T - B["roller_wrap_start"])) / (B["roller_bottom_turn"] + (T - B["roller_wrap_start"]))
        s_low = s_park + (1.0 - s_park) * smootherstep(u)
    elif t < 3.95:
        u = remap(t, B["roller_bottom_turn"], 3.95)
        s_low = 1.0 - (1.0 - s_park) * smootherstep(u)
    elif t < B["roller_wrap_start"]:
        s_low = s_park + 0.0045 * tonnage_recoil
    else:
        u = (t - B["roller_wrap_start"]) / (B["roller_bottom_turn"] + (T - B["roller_wrap_start"]))
        s_low = s_park + (1.0 - s_park) * smootherstep(u)

    s_up = max(0.0, s_low - s_park)
    p_low = _roller_track_point(s_low)
    p_up = _roller_track_point(s_up)

    # Compute roller yoke pivot rotation tracking midpoint of the two rollers cleanly
    p_mid = (p_low + p_up) * 0.5
    vec_yoke = p_mid - ROLLER_PIVOT
    # In rest build, saddle sits at local (0, -0.060, 0.338) -> angle from +Z toward -Y is atan2(0.060, 0.338) = +10.07 deg
    rest_ang = math.atan2(0.060, 0.338)
    cur_ang = math.atan2(-vec_yoke.y, vec_yoke.z)
    yoke_rx = cur_ang - rest_ang

    # Cumulative roller spin proportional to s_low (integer wrap: s_low(0) == s_low(14)!)
    roller_spin = (s_low * 0.34) / ROLLER_RADIUS

    # 3. INK DISC RATCHET (+30 deg = pi/6 rad during 3.30..3.85s) & BRASS PAWL KICK!
    u_disc = smoothstep(remap(t, B["ink_disc_ratchet"], B["ink_disc_stop"]))
    disc_rz = u_disc * (math.pi / 6.0)  # Exactly 30 deg -> 12-fold symmetric wrap!
    # Brass pawl flicks cleanly inward on engage (3.25..3.42), pushes tooth (3.42..3.85), eases back (3.85..4.10)
    if 3.22 <= t < 3.88:
        pawl_rz = 0.22 * math.sin(math.pi * remap(t, 3.22, 3.88))
    else:
        pawl_rz = 0.0

    # 4. COPPER PLATE WET VERMILION INK COAT (sharp contrast: bare gleaming copper 0.12 -> thick glossy wet vermilion 1.00!)
    if t < B["roller_bottom_turn"]:
        plate_ink = 0.12 + 0.88 * smoothstep(remap(t, B["roller_plate_enter"], B["roller_bottom_turn"]))
    elif t < B["impression_impact"]:
        plate_ink = 1.00  # Gleaming fresh wet vermilion standing proud right before platen closes!
    elif t < B["impression_hold_end"]:
        # Transfers rich vermilion ink onto cotton card during closed impression -> reveals warm gleaming copper!
        plate_ink = 1.00 - 0.88 * smoothstep(remap(t, B["impression_impact"], B["impression_hold_end"]))
    else:
        plate_ink = 0.12  # Warm burnished copper plate gleaming vividly until next roller pass re-coats it!

    # 5. PLATEN CLAMSHELL SWING & TOGGLE-LOCK DWELL
    if t < B["platen_close_start"]:
        close_u = 0.0
    elif t < B["impression_impact"]:
        u = remap(t, B["platen_close_start"], B["impression_impact"])
        # Weighted iron inertia: smooth acceleration, powerful decisive final close!
        close_u = u * u * (2.6 - 1.6 * u)
        close_u = max(0.0, min(1.0, close_u))
    elif t < B["impression_hold_end"]:
        close_u = 1.0  # Held dead-square at peak tonnage (0.40s!)
    elif t < B["platen_open_rest"]:
        # VISCERAL STICKY INK-PEEL RESISTANCE (6.15 -> 6.24s): tacky wet vermilion holds the cotton card
        # through the first ~2mm breakaway (~2 frames!), then releases crisply at 6.20-6.24s into smooth open swing!
        if t < 6.24:
            u_stick = remap(t, B["impression_hold_end"], 6.24)
            # Slow viscous initial crack (only 1.8% of stroke in first 0.09s -> ~2mm breakaway!)
            close_u = 1.0 - 0.018 * (u_stick * u_stick)
        else:
            u = remap(t, 6.24, B["platen_open_rest"])
            # Crisp release acceleration right off the peel bond, easing smoothly into open rest at 7.45s
            close_u = 0.982 * (1.0 - smootherstep(u ** 0.88))
    else:
        close_u = 0.0

    platen_pos, platen_rot = _platen_pose(close_u)
    platen_mat = Matrix.Translation(platen_pos) @ platen_rot.to_matrix().to_4x4()

    # Helper: convert a local point/euler on the platen face to world matrix (card rests at local Z = 0.0005)
    def card_on_platen_matrix(y_slide=0.0):
        return platen_mat @ Matrix.Translation((0.0, y_slide, 0.0004))

    # 6. HERO ACTIVE CARD STATE (Blank -> Inked & 3D Debossed at 5.75..6.15 -> Wet-to-Velvet settle 6.20..8.65 -> Delivered!)
    if t < B["impression_impact"]:
        card_ink_mix = 0.0
        card_deboss = 0.0
        card_wet_gloss = 0.0
    elif t < B["impression_hold_end"]:
        u_pr = smoothstep(remap(t, B["impression_impact"], B["impression_hold_end"]))
        card_ink_mix = u_pr
        card_deboss = u_pr
        card_wet_gloss = u_pr
    elif t < B["payoff_hold_end"]:
        card_ink_mix = 1.0
        card_deboss = 1.0
        # Fresh glossy wet vermilion sheen (1.0 -> roughness 0.13) absorbs smoothly into 600gsm cotton rag
        # toward velvety matte (0.0 -> roughness 0.40) right across the 6.20 -> 8.65s golden reveal hold!
        card_wet_gloss = 1.0 - smootherstep(remap(t, B["peel_release"], B["payoff_hold_end"]))
    else:
        card_ink_mix = 1.0
        card_deboss = 1.0
        card_wet_gloss = 0.0  # Velvety matte cotton-absorbed vermilion matching right delivery stack identically!

    # Delivery stack spring height offset: drops smoothly by -CARD_T between deliv_stack_seat (10.70) and 13.40!
    deliv_stack_dz = -CARD_T * smoothstep(remap(t, B["deliv_stack_seat"], 13.40))
    # Feed stack spring height offset: rises smoothly by +CARD_T between feed_grip_lift (11.25) and 13.45!
    feed_stack_dz = +CARD_T * smoothstep(remap(t, B["feed_grip_lift"], 13.45))

    # Active card world transform & subtle paper flex
    deliv_land_pos = Vector((DELIV_TRAY_POS[0], DELIV_TRAY_POS[1], STACK_TOP_Z + deliv_stack_dz))
    active_flex = 0.0
    if t < B["deliv_grip_close"]:
        # Resting cleanly on platen against brass gauge pins (rides with platen through impression & reveal!)
        m_act = card_on_platen_matrix(0.0)
        act_pos = m_act.to_translation()
        act_rot = m_act.to_euler('XYZ')
    elif t < B["deliv_stack_seat"]:
        # High-clearance cubic Bezier arc: lifts cleanly UP & FORWARD off platen, flashes 3D deboss in sunbeam,
        # clears right platen rim & flywheel with huge margin, and lowers straight down into walnut tray walls!
        u = remap(t, B["deliv_grip_close"], B["deliv_stack_seat"])
        s = smootherstep(u)
        p0 = card_on_platen_matrix(0.0).to_translation()
        p1 = Vector((DELIV_TRAY_POS[0], DELIV_TRAY_POS[1], STACK_TOP_Z))
        c1 = Vector((0.055, -0.254, 0.345))
        c2 = Vector((0.218, -0.248, 0.285))
        act_pos = cubic_bezier(p0, c1, c2, p1, s)
        # Tilt card gracefully toward golden sunlight & camera mid-arc so 3D deboss & blind star glint!
        rx0 = +PLATEN_OPEN_TILT
        rx = rx0 * (1.0 - s) + math.radians(10.0) * math.sin(math.pi * s)
        ry = math.radians(-10.0) * math.sin(math.pi * s)
        rz = math.radians(-4.0) * math.sin(math.pi * s)
        act_rot = Euler((rx, ry, rz), 'XYZ')
        active_flex = 0.65 * math.sin(math.pi * s)
    else:
        act_pos = Vector((DELIV_TRAY_POS[0], DELIV_TRAY_POS[1], STACK_TOP_Z + deliv_stack_dz))
        act_rot = Euler((0.0, 0.0, 0.0), 'XYZ')
        active_flex = 0.0

    # 7. NEXT BLANK CARD STATE (High-clearance cubic Bezier lift from left tray -> sails OVER platen rim & brass hub -> glides flush into pins!)
    next_flex = 0.0
    if t < B["feed_grip_lift"]:
        next_pos = Vector((FEED_TRAY_POS[0], FEED_TRAY_POS[1], STACK_TOP_Z - CARD_T))
        next_rot = Euler((0.0, 0.0, 0.0), 'XYZ')
    elif t < B["feed_drop_platen"]:
        u = remap(t, B["feed_grip_lift"], B["feed_drop_platen"])
        s = smootherstep(u)
        p0 = Vector((FEED_TRAY_POS[0], FEED_TRAY_POS[1], STACK_TOP_Z - CARD_T))
        p1 = card_on_platen_matrix(y_slide=0.012).to_translation()
        # High vertical lift-off from left tray -> forward-high apex strictly OVER platen lip & brass turret!
        c1 = Vector((-0.222, -0.256, 0.308))
        c2 = Vector((-0.058, -0.246, 0.354))
        next_pos = cubic_bezier(p0, c1, c2, p1, s)
        # Keep card level while lifting out of tray, then smoothly match 24-deg platen tilt on descent!
        s_tilt = smoothstep(remap(s, 0.35, 1.0))
        rx = (+PLATEN_OPEN_TILT) * s_tilt + math.radians(6.0) * math.sin(math.pi * s)
        ry = math.radians(8.0) * math.sin(math.pi * s)
        rz = math.radians(3.0) * math.sin(math.pi * s)
        next_rot = Euler((rx, ry, rz), 'XYZ')
        next_flex = 0.58 * math.sin(math.pi * s)
    elif t < B["gauge_pin_seat"]:
        # THE SECOND SINGLE-FRAME FIT! Card glides smoothly down the 14-deg tympan 12mm into brass gauge pins!
        u = remap(t, B["feed_drop_platen"], B["gauge_pin_seat"])
        # Realistic gravity + parchment friction: gentle acceleration then crisp decelerating cushion into pins!
        s = 1.0 - ((1.0 - u) ** 2.4)
        y_slide = 0.012 * (1.0 - s)
        m_nxt = card_on_platen_matrix(y_slide=y_slide)
        next_pos = m_nxt.to_translation()
        next_rot = m_nxt.to_euler('XYZ')
        next_flex = 0.0
    else:
        # GAUGE-PIN KISS CUSHION (12.95s): Crisp 0.55mm damped elastic cotton-edge settle against brass pins!
        dt_pin = t - B["gauge_pin_seat"]
        if 0.0 <= dt_pin < 0.22:
            micro = 0.00055 * math.exp(-16.0 * dt_pin) * math.sin(math.pi * dt_pin / 0.11)
            micro = max(0.0, micro)  # card never penetrates brass pin (rebounds softly uphill +Y then seats dead flush!)
        else:
            micro = 0.0
        m_nxt = card_on_platen_matrix(y_slide=micro)
        next_pos = m_nxt.to_translation()
        next_rot = m_nxt.to_euler('XYZ')

    # 8. CURVED BRASS GRIPPER ARMS (Folded symmetrically & snugly ALONG press waist |X|<=0.175m -> ZERO sideways whiskers!)
    deliv_park = Vector(( 0.150, -0.172, 0.182))
    feed_park  = Vector((-0.150, -0.172, 0.182))

    def card_front_corner_world(c_pos, c_rot, sx_corner):
        m = Matrix.Translation(c_pos) @ c_rot.to_matrix().to_4x4()
        # Front edge (Y = -CARD_H/2) at X = ±0.056 (20mm outside brass gauge pins at ±0.038!)
        return m @ Vector((sx_corner * 0.056, -CARD_H * 0.5, CARD_T * 0.5))

    # Right delivery gripper trajectory
    if t < 8.65:
        dg_pos = deliv_park.copy()
        dg_rot = Euler((0.0, 0.0, 0.0), 'XYZ')
    elif t < B["deliv_grip_close"]:
        s = smootherstep(remap(t, 8.65, B["deliv_grip_close"]))
        tgt = card_front_corner_world(act_pos, act_rot, +1.0)
        dg_pos = deliv_park.lerp(tgt, s)
        dg_rot = Euler((act_rot.x * s, act_rot.y * s, act_rot.z * s), 'XYZ')
    elif t < B["deliv_stack_seat"]:
        dg_pos = card_front_corner_world(act_pos, act_rot, +1.0)
        dg_rot = act_rot.copy()
    elif t < 11.45:
        s = smootherstep(remap(t, B["deliv_stack_seat"], 11.45))
        p_rel = Vector((DELIV_TRAY_POS[0] + 0.056, DELIV_TRAY_POS[1] - CARD_H * 0.5, STACK_TOP_Z))
        p_lift = p_rel + Vector((-0.020, -0.015, 0.105))
        o = 1.0 - s
        dg_pos = (o * o) * p_rel + (2.0 * o * s) * p_lift + (s * s) * deliv_park
        dg_rot = Euler((0.0, 0.0, 0.0), 'XYZ')
    else:
        dg_pos = deliv_park.copy()
        dg_rot = Euler((0.0, 0.0, 0.0), 'XYZ')

    # Left feed gripper trajectory
    if t < 10.75:
        fg_pos = feed_park.copy()
        fg_rot = Euler((0.0, 0.0, 0.0), 'XYZ')
    elif t < B["feed_grip_lift"]:
        s = smootherstep(remap(t, 10.75, B["feed_grip_lift"]))
        tgt = card_front_corner_world(next_pos, next_rot, -1.0)
        fg_pos = feed_park.lerp(tgt, s)
        fg_rot = Euler((0.0, 0.0, 0.0), 'XYZ')
    elif t < B["feed_drop_platen"]:
        fg_pos = card_front_corner_world(next_pos, next_rot, -1.0)
        fg_rot = next_rot.copy()
    elif t < B["feed_grip_park"]:
        s = smootherstep(remap(t, B["feed_drop_platen"], B["feed_grip_park"]))
        p_rel = card_front_corner_world(card_on_platen_matrix(0.012).to_translation(), Euler((PLATEN_OPEN_TILT, 0, 0), 'XYZ'), -1.0)
        p_mid = p_rel + Vector((-0.025, -0.012, 0.055))
        o = 1.0 - s
        fg_pos = (o * o) * p_rel + (2.0 * o * s) * p_mid + (s * s) * feed_park
        fg_rot = Euler((PLATEN_OPEN_TILT * (1.0 - s), 0.0, 0.0), 'XYZ')
    else:
        fg_pos = feed_park.copy()
        fg_rot = Euler((0.0, 0.0, 0.0), 'XYZ')

    # Side steel draw-bars reciprocating slightly with platen toggle close
    drawbar_dy = -0.028 * close_u
    drawbar_rx = math.radians(34.0 - 16.0 * close_u)

    # Smooth active transfer blend per arm so IK elbow tucks LOW & OUTWARD (Z<=0.23m) while parked
    # and unfolds gracefully forward-outward during the ~2.5s transfer window (ZERO praying-mantis peaks!)
    deliv_active_u = smoothstep(remap(t, 8.65, 9.05)) * (1.0 - smoothstep(remap(t, 11.18, 11.45)))
    feed_active_u  = smoothstep(remap(t, 10.75, 11.15)) * (1.0 - smoothstep(remap(t, 13.05, 13.45)))

    return {
        "t": t,
        "flywheel_rx": fw_angle,
        "roller_low_pos": p_low,
        "roller_up_pos": p_up,
        "roller_yoke_rx": yoke_rx,
        "roller_spin": roller_spin,
        "ink_disc_rz": disc_rz,
        "pawl_rz": pawl_rz,
        "plate_ink": plate_ink,
        "platen_pos": platen_pos,
        "platen_rot": platen_rot,
        "drawbar_dy": drawbar_dy,
        "drawbar_rx": drawbar_rx,
        "card_active_pos": act_pos,
        "card_active_rot": act_rot,
        "card_active_flex": active_flex,
        "card_ink_mix": card_ink_mix,
        "card_deboss": card_deboss,
        "card_wet_gloss": card_wet_gloss,
        "card_next_pos": next_pos,
        "card_next_rot": next_rot,
        "card_next_flex": next_flex,
        "deliv_stack_z": STACK_TOP_Z + deliv_stack_dz,
        "feed_stack_z": STACK_TOP_Z + feed_stack_dz,
        "deliv_grip_pos": dg_pos,
        "deliv_grip_rot": dg_rot,
        "feed_grip_pos": fg_pos,
        "feed_grip_rot": fg_rot,
        "deliv_active_u": deliv_active_u,
        "feed_active_u": feed_active_u,
    }


def _place_linkage_rod(rod_obj, p0, p1):
    """Orient and scale unit-Z cylinder rod cleanly between world points p0 and p1."""
    vec = p1 - p0
    L = max(1e-4, vec.length)
    rod_obj.location = (p0 + p1) * 0.5
    rod_obj.rotation_euler = Vector((0, 0, 1)).rotation_difference(vec.normalized()).to_euler('XYZ')
    rod_obj.scale = (1.0, 1.0, L)


def pose_hero_press(t_sec, end_cap=False):
    """Apply exact kinematic & shader pose at `t_sec` (e.g. `pose_hero_press(7.80)` for Look Frame!)."""
    st = evaluate_kinematics(t_sec, end_cap=end_cap)
    objs = bpy.data.objects

    # Flywheel
    if "Hero_Flywheel_Pivot" in objs:
        objs["Hero_Flywheel_Pivot"].rotation_euler = Euler((st["flywheel_rx"], 0.0, 0.0), 'XYZ')

    # Ink disc & ratchet pawl
    if "Hero_InkDisc_Pivot" in objs:
        objs["Hero_InkDisc_Pivot"].rotation_euler = Euler((0.0, 0.0, st["ink_disc_rz"]), 'XYZ')
    if "Hero_RatchetPawl_Pivot" in objs:
        objs["Hero_RatchetPawl_Pivot"].rotation_euler = Euler((0.0, 0.0, st["pawl_rz"]), 'XYZ')

    # Twin ink rollers & telescopic spring-loaded yoke arms (exact point-to-point geometry -> zero clipping!)
    if "Hero_Roller_Lower_Pivot" in objs:
        objs["Hero_Roller_Lower_Pivot"].location = st["roller_low_pos"]
    if "Hero_Roller_Upper_Pivot" in objs:
        objs["Hero_Roller_Upper_Pivot"].location = st["roller_up_pos"]
    for bname in ("Roller_Lower_Rubber", "Roller_Upper_Rubber"):
        if bname in objs:
            objs[bname].rotation_euler = Euler((st["roller_spin"], 0.0, 0.0), 'XYZ')
    p_mid = (st["roller_low_pos"] + st["roller_up_pos"]) * 0.5
    for sname, sx in [("L", -1.0), ("R", 1.0)]:
        x_arm = sx * 0.124
        p_piv = Vector((x_arm, ROLLER_PIVOT.y, ROLLER_PIVOT.z))
        p_sadd = Vector((x_arm, p_mid.y, p_mid.z))
        p_sleeve_end = p_piv.lerp(p_sadd, 0.52)
        if f"RollerYoke_Sleeve_{sname}" in objs:
            _place_linkage_rod(objs[f"RollerYoke_Sleeve_{sname}"], p_piv, p_sleeve_end)
        if f"RollerYoke_Plunger_{sname}" in objs:
            _place_linkage_rod(objs[f"RollerYoke_Plunger_{sname}"], p_sleeve_end, p_sadd)
        if f"RollerYoke_Spring_{sname}" in objs:
            _place_linkage_rod(objs[f"RollerYoke_Spring_{sname}"], p_sleeve_end, p_sadd)
        if f"RollerYoke_Bridge_{sname}" in objs:
            p_lo = Vector((x_arm, st["roller_low_pos"].y, st["roller_low_pos"].z))
            p_hi = Vector((x_arm, st["roller_up_pos"].y, st["roller_up_pos"].z))
            _place_linkage_rod(objs[f"RollerYoke_Bridge_{sname}"], p_lo, p_hi)

    # Platen, pinned rocker legs (locked onto hinge shaft — zero dangling stilts!), & pinned side draw-bars
    if "Hero_Platen_Pivot" in objs:
        objs["Hero_Platen_Pivot"].location = st["platen_pos"]
        objs["Hero_Platen_Pivot"].rotation_euler = st["platen_rot"]
    platen_mat = Matrix.Translation(st["platen_pos"]) @ st["platen_rot"].to_matrix().to_4x4()
    for sname, sx in [("L", -1.0), ("R", 1.0)]:
        rname = f"Platen_RockerLeg_{sname}"
        if rname in objs:
            p_hinge = Vector((sx * 0.088, PLATEN_HINGE.y, PLATEN_HINGE.z))
            p_bridge = platen_mat @ Vector((sx * 0.088, 0.015, -0.022))
            _place_linkage_rod(objs[rname], p_hinge, p_bridge)
        dname = f"Press_DrawBar_{sname}"
        if dname in objs:
            p_front = platen_mat @ Vector((sx * 0.095, 0.015, -0.025))
            p_front.x = sx * 0.140
            p_rear = Vector((sx * 0.140, 0.035 + 0.028 * math.cos(st["flywheel_rx"] * 0.5), 0.220 - 0.028 * math.sin(st["flywheel_rx"] * 0.5)))
            _place_linkage_rod(objs[dname], p_front, p_rear)

    # Spring stacks
    if "Hero_Deliv_StackPivot" in objs:
        objs["Hero_Deliv_StackPivot"].location = (0.0, 0.0, st["deliv_stack_z"])
    if "Hero_Feed_StackPivot" in objs:
        objs["Hero_Feed_StackPivot"].location = (0.0, 0.0, st["feed_stack_z"])

    # Active & Next cotton cards + DEEP sculptural 3D deboss displacement (-0.64mm!) + gentle paper flex!
    if "HeroCard_Active" in objs:
        ca = objs["HeroCard_Active"]
        ca.location = st["card_active_pos"]
        ca.rotation_euler = st["card_active_rot"]
        mod = ca.modifiers.get("DebossDisplace")
        if mod:
            mod.strength = 0.00086 * st["card_deboss"]
        if ca.data.shape_keys and "CardFlex" in ca.data.shape_keys.key_blocks:
            ca.data.shape_keys.key_blocks["CardFlex"].value = st["card_active_flex"]

    if "HeroCard_Next" in objs:
        cn = objs["HeroCard_Next"]
        cn.location = st["card_next_pos"]
        cn.rotation_euler = st["card_next_rot"]
        if cn.data.shape_keys and "CardFlex" in cn.data.shape_keys.key_blocks:
            cn.data.shape_keys.key_blocks["CardFlex"].value = st["card_next_flex"]

    # True 2-Link Constant-Length Analytical IK Brass Heidelberg Arms (ZERO stretching, SNUG WAIST-TUCKED parked elbows!)
    GRIP_L1 = 0.116
    GRIP_L2 = 0.112
    for key, sx, gpos, grot, act_u in [
        ("DelivGrip", +1.0, st["deliv_grip_pos"], st["deliv_grip_rot"], st["deliv_active_u"]),
        ("FeedGrip",  -1.0, st["feed_grip_pos"],  st["feed_grip_rot"],  st["feed_active_u"]),
    ]:
        hname = f"Hero_{key}_Head"
        if hname in objs:
            objs[hname].location = gpos
            objs[hname].rotation_euler = grot

        p_sh = Vector((sx * 0.142, -0.138, 0.216))
        m_head = Matrix.Translation(gpos) @ grot.to_matrix().to_4x4()
        p_wr = m_head @ Vector((sx * 0.010, -0.008, 0.036))

        # Parked pole folds symmetrically DOWNWARD & SLIGHTLY BACKWARD right beside the cast-iron cheeks
        # (|X| <= 0.175m, ZERO sideways antenna protrusion, +42mm clear of spinning flywheel, +28mm above trays!).
        if sx < 0:
            pole_park = Vector((-0.06,  0.30, -0.95))
            pole_act  = Vector((-0.70, -0.50,  0.50))
        else:
            pole_park = Vector(( 0.08,  0.15, -0.99))
            pole_act  = Vector(( 0.28, -0.92,  0.30))
        pole = pole_park.lerp(pole_act, act_u).normalized()
        p_el, hinge_axis = solve_2link_ik(p_sh, p_wr, GRIP_L1, GRIP_L2, pole)

        if f"{key}_UpperArm" in objs:
            _place_fixed_link(objs[f"{key}_UpperArm"], p_sh, p_el, hinge_axis)
        if f"{key}_LowerArm" in objs:
            _place_fixed_link(objs[f"{key}_LowerArm"], p_el, p_wr, hinge_axis)
        if f"{key}_ElbowJoint" in objs:
            el_obj = objs[f"{key}_ElbowJoint"]
            el_obj.location = p_el
            # Align cylinder local X axis strictly to hinge_axis
            z_tmp = (p_wr - p_el).normalized()
            x_ax = hinge_axis.normalized()
            y_ax = z_tmp.cross(x_ax).normalized()
            z_ax = x_ax.cross(y_ax).normalized()
            el_obj.rotation_euler = Matrix((
                (x_ax.x, y_ax.x, z_ax.x),
                (x_ax.y, y_ax.y, z_ax.y),
                (x_ax.z, y_ax.z, z_ax.z),
            )).to_euler('XYZ')
            el_obj.scale = (1.0, 1.0, 1.0)

    # Shader animatable parameters (copper plate ink coat + active card ink/gloss/bump!)
    mat_cu = bpy.data.materials.get("Mat_Hero_CopperPlate")
    if mat_cu and mat_cu.node_tree:
        n = mat_cu.node_tree.nodes.get("HERO_PlateInkAmount")
        if n:
            n.outputs[0].default_value = st["plate_ink"]

    mat_ac = bpy.data.materials.get("Mat_Hero_CardActive")
    if mat_ac and mat_ac.node_tree:
        for nname, val in [
            ("HERO_CardInkMix", st["card_ink_mix"]),
            ("HERO_CardWetGloss", st["card_wet_gloss"]),
            ("HERO_CardDebossBump", 1.00 * st["card_deboss"]),
        ]:
            n = mat_ac.node_tree.nodes.get(nname)
            if n:
                n.outputs[0].default_value = val

    return st


def animate_hero_press(fps=30):
    """
    Keyframe the entire 14.0s cyclic letterpress animation cleanly across frames `1 .. N+1`.
    Rendering frames `1 .. N` loops seamlessly because frame `N+1` matches frame `1` identically!
    """
    scene = bpy.context.scene
    n_frames = int(round(LOOP_DURATION_S * fps))
    scene.render.fps = int(fps)
    scene.frame_start = 1
    scene.frame_end = n_frames

    objs = bpy.data.objects
    anim_transform_objs = [
        "Hero_Flywheel_Pivot",
        "Hero_InkDisc_Pivot",
        "Hero_RatchetPawl_Pivot",
        "Hero_Roller_Lower_Pivot",
        "Hero_Roller_Upper_Pivot",
        "Roller_Lower_Rubber",
        "Roller_Upper_Rubber",
        "RollerYoke_Sleeve_L",
        "RollerYoke_Sleeve_R",
        "RollerYoke_Plunger_L",
        "RollerYoke_Plunger_R",
        "RollerYoke_Spring_L",
        "RollerYoke_Spring_R",
        "RollerYoke_Bridge_L",
        "RollerYoke_Bridge_R",
        "Hero_Platen_Pivot",
        "Platen_RockerLeg_L",
        "Platen_RockerLeg_R",
        "Press_DrawBar_L",
        "Press_DrawBar_R",
        "Hero_Deliv_StackPivot",
        "Hero_Feed_StackPivot",
        "HeroCard_Active",
        "HeroCard_Next",
        "Hero_DelivGrip_Head",
        "Hero_FeedGrip_Head",
        "DelivGrip_UpperArm",
        "DelivGrip_ElbowJoint",
        "DelivGrip_LowerArm",
        "FeedGrip_UpperArm",
        "FeedGrip_ElbowJoint",
        "FeedGrip_LowerArm",
    ]

    # Clear any prior animation data cleanly
    for name in anim_transform_objs:
        o = objs.get(name)
        if o:
            o.animation_data_clear()
            if o.type == "MESH" and o.data.shape_keys:
                o.data.shape_keys.animation_data_clear()
    for mname in ("Mat_Hero_CopperPlate", "Mat_Hero_CardActive"):
        m = bpy.data.materials.get(mname)
        if m and m.node_tree:
            m.node_tree.animation_data_clear()

    # Sample every frame from 1 to n_frames + 1 (frame n_frames+1 uses end_cap=True for exact motion-blur tangent & zero card teleport!)
    for f in range(1, n_frames + 2):
        is_end = (f == n_frames + 1)
        t_sec = LOOP_DURATION_S if is_end else (((f - 1) / float(n_frames)) * LOOP_DURATION_S)
        pose_hero_press(t_sec, end_cap=is_end)

        for name in anim_transform_objs:
            o = objs.get(name)
            if not o:
                continue
            o.keyframe_insert(data_path="location", frame=f)
            o.keyframe_insert(data_path="rotation_euler", frame=f)
            if name.endswith("_LinkRod") or name.startswith("RollerYoke_") or name.startswith("Press_DrawBar_") or name.startswith("Platen_RockerLeg_"):
                o.keyframe_insert(data_path="scale", frame=f)

        ca = objs.get("HeroCard_Active")
        if ca:
            mod = ca.modifiers.get("DebossDisplace")
            if mod:
                mod.keyframe_insert(data_path="strength", frame=f)
            if ca.data.shape_keys and "CardFlex" in ca.data.shape_keys.key_blocks:
                ca.data.shape_keys.key_blocks["CardFlex"].keyframe_insert(data_path="value", frame=f)

        cn = objs.get("HeroCard_Next")
        if cn and cn.data.shape_keys and "CardFlex" in cn.data.shape_keys.key_blocks:
            cn.data.shape_keys.key_blocks["CardFlex"].keyframe_insert(data_path="value", frame=f)

        mat_cu = bpy.data.materials.get("Mat_Hero_CopperPlate")
        if mat_cu and mat_cu.node_tree:
            n = mat_cu.node_tree.nodes.get("HERO_PlateInkAmount")
            if n:
                n.outputs[0].keyframe_insert(data_path="default_value", frame=f)

        mat_ac = bpy.data.materials.get("Mat_Hero_CardActive")
        if mat_ac and mat_ac.node_tree:
            for nname in ("HERO_CardInkMix", "HERO_CardWetGloss", "HERO_CardDebossBump"):
                n = mat_ac.node_tree.nodes.get(nname)
                if n:
                    n.outputs[0].keyframe_insert(data_path="default_value", frame=f)

    # Pose scene cleanly at frame 1
    scene.frame_set(1)
    print(f"[hero_letterpress] Baked {n_frames} frames @ {fps}fps ({LOOP_DURATION_S:.2f}s seamless cyclic loop).")


if __name__ == "__main__":
    # Quick standalone CPU verification when run via `blender -b --python modules/hero_letterpress.py`
    build_hero_press(stage="full")
    pose_hero_press(BEATS["payoff_hold_peak"])
    print("[hero_letterpress] Standalone build & Look-Frame pose (7.80s) OK!")
