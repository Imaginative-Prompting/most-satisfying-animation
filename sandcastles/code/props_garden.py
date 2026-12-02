"""World 5 — THE GARDEN: seven serene, ordered Japanese garden object groups.

OWNER: loop5-neon.
SPEC:  NEON-GARDEN.md (from loop5-fable, Sun 29 Nov 2026).

External CC0 assets used:
  - None required (all 7 Japanese garden groups are procedurally modeled by loop5-neon
    with real geometry, no alpha cards, zero writing, zero people, and flicker-safe bold clumps).

Public API:
  make_garden_objects(seed=0) -> dict of 7 root Empties at (0, 0, 0), on z=0, facing -Y, max H <= 0.85:
      {
          "lantern":         root,  # Kasuga-doro weathered granite stone lantern (0.44 H) + moss at base
          "basin":           root,  # Tsukubai stone basin (0.17 dia x 0.08 H, square well) + bamboo spout/ladle + EMPTY water_anchor
          "maple":           root,  # Japanese red maple (0.60 H, layered airy crimson crown) on moss mound (0.55 dia x 0.07 H)
          "bonsai":          root,  # windswept pine (0.20 H, foliage pads) in unglazed pot on dark wood stand (0.12 H)
          "fence":           root,  # Yotsume-gaki tied bamboo fence (1.0 L x 0.30 H, posts every 0.25, 3 rails, black cord crosses)
          "stepping_stones": root,  # 5 flat irregular stones (0.10-0.13 across, <=0.015 H) in moss rings along 0.75 curve
          "rocks":           root,  # triad of 3 weathered dark granite rocks in size order (0.12 / 0.09 / 0.06 H)
      }

Constraints:
  - Deterministic (seeded), static, does not touch world/lights/cameras/render settings.
  - All materials named GD_*, EEVEE (Blender 5.2).
  - Palette capped in warm golden sun: L* <= 75, C* <= 35; ZERO turquoise (no Lab 165-210 above C* 12).
  - Flicker-safe: bold leaf clumps & cloud pads (>= 0.012), no sub-pixel needle strands.
  - Total triangles <= 150,000.

CLI:
  blender --factory-startup -b -P props_garden.py -- --verify
  tools/q.sh "gd-lineup" stills "blender --factory-startup -b -P props_garden.py -- --preview"
  tools/q.sh "gd-turn"   stills "blender --factory-startup -b -P props_garden.py -- --turntable"
"""

import math
import os
import random
import subprocess
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

ROOT = _THIS_DIR


# ==============================================================================
# Color & Geometry Helpers
# ==============================================================================

def _srgb(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
    return (*lin, 1.0)


def _new_empty(name, parent=None, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0)):
    ob = bpy.data.objects.new(name, None)
    ob.location = loc
    ob.rotation_euler = rot
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def _link_bm(name, bm, mat, parent=None, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = smooth
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for m in mat:
                me.materials.append(m)
        else:
            me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.rotation_euler = rot
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def _add_box_beveled(bm, sx, sy, sz, mat_idx=0, matrix=None, bevel_w=0.0016, bevel_segs=2):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    edges = list({e for v in verts for e in v.link_edges})
    faces = list({f for v in verts for f in v.link_faces})
    if bevel_w > 0.0:
        w = min(bevel_w, sx * 0.22, sy * 0.22, sz * 0.22)
        if w > 1e-5:
            res = bmesh.ops.bevel(
                bm, geom=edges, offset=w, offset_type="OFFSET",
                segments=bevel_segs, profile=0.5, affect="EDGES", clamp_overlap=True,
            )
            verts = [v for v in (set(verts) | set(res.get("verts", []))) if v.is_valid]
            faces = [f for f in (set(faces) | set(res.get("faces", []))) if f.is_valid]
    if matrix is not None:
        bmesh.ops.transform(bm, matrix=matrix, verts=verts)
    for f in faces:
        if f.is_valid:
            f.material_index = mat_idx
            f.smooth = False
    return verts


def _add_lathe(bm, profile_rz, segs=24, mat_idx=0, matrix=None, smooth=True,
               cap_bottom=True, cap_top=True, phase=0.0):
    rings = []
    for r, z in profile_rz:
        ring = []
        for j in range(segs):
            a = phase + 2.0 * math.pi * j / segs
            p = Vector((r * math.cos(a), r * math.sin(a), z))
            if matrix is not None:
                p = matrix @ p
            ring.append(bm.verts.new(p))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = smooth
                f.material_index = mat_idx
            except ValueError:
                pass
    if cap_bottom and profile_rz[0][0] > 1e-5:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.smooth = False
            f.material_index = mat_idx
        except ValueError:
            pass
    if cap_top and profile_rz[-1][0] > 1e-5:
        try:
            f = bm.faces.new(rings[-1])
            f.smooth = False
            f.material_index = mat_idx
        except ValueError:
            pass
    return rings


def _frame_basis(tangent):
    t = tangent.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(t).normalized()
    v = t.cross(u).normalized()
    return u, v, t


def _add_tube(bm, points, radii, segs=10, mat_idx=0, cap_start=True, cap_end=True, closed=False):
    n = len(points)
    if n < 2:
        return
    rings = []
    prev_u = None
    for i, (pt, rad) in enumerate(zip(points, radii)):
        if closed:
            tang = (points[(i + 1) % n] - points[(i - 1) % n]).normalized()
        elif i == 0:
            tang = (points[1] - points[0]).normalized()
        elif i == n - 1:
            tang = (points[-1] - points[-2]).normalized()
        else:
            tang = (points[i + 1] - points[i - 1]).normalized()
        if prev_u is None:
            u, v, _ = _frame_basis(tang)
        else:
            u = prev_u - tang * prev_u.dot(tang)
            if u.length < 1e-5:
                u, v, _ = _frame_basis(tang)
            else:
                u.normalize()
                v = tang.cross(u).normalized()
        prev_u = u
        ring = []
        for j in range(segs):
            a = 2.0 * math.pi * j / segs
            ring.append(bm.verts.new(pt + (u * math.cos(a) + v * math.sin(a)) * rad))
        rings.append(ring)

    span = n if closed else n - 1
    for i in range(span):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = True
                f.material_index = mat_idx
            except ValueError:
                pass
    if not closed and cap_start:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.smooth = False
            f.material_index = mat_idx
        except ValueError:
            pass
    if not closed and cap_end:
        try:
            f = bm.faces.new(rings[-1])
            f.smooth = False
            f.material_index = mat_idx
        except ValueError:
            pass


# ==============================================================================
# Palette (calibrated for #FFBE7A warm sun + AgX Med-High: L* <= 75, C* <= 35,
# ZERO turquoise 165-210; deep crimson maple red NEVER orange; moss <= 140)
# ==============================================================================

PAL = {
    "stone_light":   "#6A6B69",   # weathered cool-gray Kasuga granite (stays soft gray in warm sun)
    "stone_mid":     "#565756",
    "stone_dark":    "#3C3D3D",   # settled dark garden granite (triad rocks & stepping stones)
    "stone_deep":    "#2A2B2C",
    "moss_dark":     "#283524",   # deep velvety damp garden moss (Lab h ~ 105-120, C* <= 33, strictly < 150)
    "moss_mid":      "#35452F",
    "moss_light":    "#44533C",
    # Deep Japanese maple crimson — sun-faded burgundy-crimson counters warm #FFBE7A sun
    # so it reads authentic deep maple RED (never orange), individually C* p95 <= 35!
    "maple_dark":    "#442C2F",
    "maple_mid":     "#54363A",
    "maple_light":   "#634145",
    "pine_dark":     "#233221",   # deep Japanese black-pine cloud pads (never teal!)
    "pine_mid":      "#2F412C",
    "pine_light":    "#3C5037",
    "bark_dark":     "#2C2724",   # slim dark maple & bonsai pine bark
    "bark_mid":      "#3D3733",
    "stand_wood":    "#28221F",   # dark lacquered/ebonized cedar bonsai stand
    "stand_wood_l":  "#372F2A",
    "bonsai_pot":    "#3E3834",   # unglazed Tokoname dark brown-gray stoneware
    "bamboo_light":  "#787569",   # pale weathered straw bamboo (pre-compensated for warm sun -> C* <= 29)
    "bamboo_mid":    "#666358",
    "bamboo_node":   "#504D43",
    "cord_black":    "#222121",   # black palm-fiber shuro-nawa cord
}


# ==============================================================================
# Procedural EEVEE Materials (all named GD_*)
# ==============================================================================

def _mat_granite(name, col_dark, col_mid, col_light, rough=0.80):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 22.0
    n1.inputs["Detail"].default_value = 5.0
    n1.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.22
    cr.elements[0].color = _srgb(col_dark)
    cr.elements[1].position = 0.84
    cr.elements[1].color = _srgb(col_light)
    cr.elements.new(0.52).color = _srgb(col_mid)
    nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_foliage(name, col_d, col_m, col_l, rough=0.78, spec=0.14, sheen=0.0):
    """Matte velvety foliage/moss shader (ZERO white Sheen so warm sun never washes colors pale!)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    try:
        bsdf.inputs["Sheen Weight"].default_value = 0.0
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 14.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.22
    cr.elements[0].color = _srgb(col_d)
    cr.elements[1].position = 0.82
    cr.elements[1].color = _srgb(col_l)
    cr.elements.new(0.52).color = _srgb(col_m)
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.0015
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_bamboo(name="GD_BambooStraw"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.56
    bsdf.inputs["Specular IOR Level"].default_value = 0.26
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 12.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.20
    cr.elements[0].color = _srgb(PAL["bamboo_node"])
    cr.elements[1].position = 0.82
    cr.elements[1].color = _srgb(PAL["bamboo_light"])
    cr.elements.new(0.50).color = _srgb(PAL["bamboo_mid"])
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_simple(name, col_hex, rough=0.72, spec=0.22, bump_str=0.06, emit=0.0, emit_col=None):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = _srgb(col_hex)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    if emit > 0.0:
        bsdf.inputs["Emission Color"].default_value = _srgb(emit_col or col_hex)
        bsdf.inputs["Emission Strength"].default_value = emit
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if bump_str > 0.0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = 18.0
        n.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = 0.0012
        nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


# ==============================================================================
# Group 1: Kasuga Stone Lantern (0.44 tall, weathered granite + base moss)
# ==============================================================================

def make_lantern(seed=0):
    """Group 1: Kasuga-doro weathered granite stone lantern (0.44 H) with curled roof corners & base moss."""
    root = _new_empty("GD_Lantern_Root")
    mat_stone = _mat_granite("GD_Granite_Kasuga", PAL["stone_dark"], PAL["stone_mid"], PAL["stone_light"], rough=0.82)
    mat_moss = _mat_foliage("GD_Moss", PAL["moss_dark"], PAL["moss_mid"], PAL["moss_light"], rough=0.92, spec=0.10, sheen=0.35)
    mat_core = _mat_simple("GD_LanternCore", "#6E6556", rough=0.88, spec=0.10, bump_str=0.0, emit=0.38, emit_col="#8C7454")

    bm = bmesh.new()

    # 1. Kiso: hexagonal stepped base (z = 0 .. 0.062)
    _add_lathe(bm, [
        (0.068, 0.000), (0.068, 0.024), (0.056, 0.032),
        (0.056, 0.050), (0.042, 0.062),
    ], segs=6, smooth=False, phase=math.pi / 6.0)

    # 2. Sao: cylindrical granite shaft with central fushi node ring (z = 0.060 .. 0.218)
    _add_lathe(bm, [
        (0.030, 0.060), (0.027, 0.125), (0.031, 0.136), (0.031, 0.146),
        (0.027, 0.156), (0.028, 0.218),
    ], segs=18, smooth=True, cap_bottom=False, cap_top=False)

    # 3. Chudai: flared hexagonal lotus platform (z = 0.216 .. 0.262)
    _add_lathe(bm, [
        (0.032, 0.216), (0.048, 0.232), (0.064, 0.248), (0.064, 0.260), (0.054, 0.262),
    ], segs=6, smooth=False, phase=math.pi / 6.0)

    # 4. Hibukuro: hexagonal firebox (z = 0.262 .. 0.336) with 6 solid corner pillars & bold open windows (>= 0.018!)
    # Corner pillars sit strictly between lower & upper rings (zero coplanar cap overlap!)
    z_fb0, z_fb1 = 0.262, 0.336
    r_fb = 0.044
    _add_lathe(bm, [(r_fb * 1.04, z_fb0), (r_fb * 1.04, z_fb0 + 0.012)], segs=6, smooth=False, cap_bottom=False, cap_top=True, phase=math.pi / 6.0)
    _add_lathe(bm, [(r_fb * 1.04, z_fb1 - 0.012), (r_fb * 1.04, z_fb1)], segs=6, smooth=False, cap_bottom=True, cap_top=False, phase=math.pi / 6.0)
    for k in range(6):
        a = math.pi / 6.0 + 2.0 * math.pi * k / 6.0
        _add_box_beveled(
            bm, 0.012, 0.012, (z_fb1 - z_fb0) - 0.024,
            matrix=Matrix.Translation((r_fb * math.cos(a), r_fb * math.sin(a), 0.5 * (z_fb0 + z_fb1)))
                   @ Matrix.Rotation(a, 4, "Z"),
            bevel_w=0.0012, bevel_segs=1,
        )

    # 5. Kasa: sweeping hexagonal pagoda roof (z = 0.336 .. 0.402) + 6 curled upturned corner tips (warabite!)
    _add_lathe(bm, [
        (0.056, 0.334), (0.096, 0.344), (0.098, 0.354),
        (0.072, 0.376), (0.044, 0.394), (0.026, 0.402),
    ], segs=6, smooth=False, phase=math.pi / 6.0)
    # 6 upturned curled scroll corners at the eaves
    for k in range(6):
        a = math.pi / 6.0 + 2.0 * math.pi * k / 6.0
        pts = [
            Vector((0.088 * math.cos(a), 0.088 * math.sin(a), 0.349)),
            Vector((0.104 * math.cos(a), 0.104 * math.sin(a), 0.356)),
            Vector((0.100 * math.cos(a), 0.100 * math.sin(a), 0.368)),
        ]
        _add_tube(bm, pts, [0.009, 0.0075, 0.0055], segs=8)

    # 6. Hoju: sculpted lotus-bud stone finial reaching exact z = 0.440
    _add_lathe(bm, [
        (0.026, 0.400), (0.022, 0.410), (0.016, 0.416),
        (0.019, 0.425), (0.012, 0.434), (0.002, 0.440),
    ], segs=16, smooth=True)
    _link_bm("GD_Lantern_Stone", bm, mat_stone, parent=root, smooth=False)

    # Soft recessed warm paper/candle core inside firebox
    bm_c = bmesh.new()
    _add_lathe(bm_c, [(0.026, z_fb0 + 0.010), (0.026, z_fb1 - 0.010)], segs=12, smooth=True)
    _link_bm("GD_Lantern_Core", bm_c, mat_core, parent=root, smooth=True)

    # Continuous organic velvety moss collar hugging the hexagonal stone base seamlessly on z = 0
    bm_m = bmesh.new()
    n_mu = 28
    r_in_m, r_top_m, r_out_m = [], [], []
    for k in range(n_mu):
        a = 2.0 * math.pi * k / n_mu
        wob = 1.0 + 0.14 * math.sin(3.0 * a + 0.6) + 0.08 * math.cos(5.0 * a - 0.4)
        ca, sa = math.cos(a), math.sin(a)
        r_in_m.append(bm_m.verts.new((0.056 * ca, 0.056 * sa, 0.016)))
        r_top_m.append(bm_m.verts.new((0.072 * wob * ca, 0.072 * wob * sa, 0.014 * (0.75 + 0.25 * math.sin(4.0 * a)))))
        r_out_m.append(bm_m.verts.new((0.092 * wob * ca, 0.092 * wob * sa, 0.000)))
    for k in range(n_mu):
        kn = (k + 1) % n_mu
        bm_m.faces.new((r_in_m[k], r_in_m[kn], r_top_m[kn], r_top_m[k])).smooth = True
        bm_m.faces.new((r_top_m[k], r_top_m[kn], r_out_m[kn], r_out_m[k])).smooth = True
    _link_bm("GD_Lantern_BaseMoss", bm_m, mat_moss, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 2: Tsukubai Stone Water Basin + Bamboo Spout & Ladle + water_anchor EMPTY
# ==============================================================================

def make_basin(seed=0):
    """Group 2: Low round stone basin (0.17 dia x 0.08 H) with square well, bamboo spout, ladle & EMPTY water_anchor."""
    root = _new_empty("GD_Basin_Root")
    mat_stone = _mat_granite("GD_Granite_Kasuga", PAL["stone_dark"], PAL["stone_mid"], PAL["stone_light"], rough=0.82)
    mat_bam = _mat_bamboo()
    mat_cord = _mat_simple("GD_BlackCord", PAL["cord_black"], rough=0.90, spec=0.10, bump_str=0.08)

    # 1. Low round hammered stone basin (r = 0.085, H = 0.080) with SQUARE water well (0.084 x 0.084, depth 0.044)!
    bm_st = bmesh.new()
    r_out = 0.085
    H = 0.080
    hw = 0.042  # half-width of carved square well (0.084 across!)
    z_well_bot = 0.036
    # Build annular top + outer rounded boulder shell + recessed square well walls & floor cleanly
    n_ring = 32
    # Map angle to square well perimeter point for clean quad topology between round rim & square well!
    def sq_pt(a, half_s):
        ca, sa = math.cos(a), math.sin(a)
        m = max(abs(ca), abs(sa), 1e-6)
        return (half_s * ca / m, half_s * sa / m)

    ring_bot, ring_mid, ring_top_out, ring_top_in, ring_well_bot = [], [], [], [], []
    for i in range(n_ring):
        a = 2.0 * math.pi * i / n_ring
        wob = 1.0 + 0.03 * math.sin(3.0 * a + 0.5) + 0.02 * math.cos(5.0 * a)
        ca, sa = math.cos(a), math.sin(a)
        ring_bot.append(bm_st.verts.new((r_out * 0.84 * wob * ca, r_out * 0.84 * wob * sa, 0.000)))
        ring_mid.append(bm_st.verts.new((r_out * 1.01 * wob * ca, r_out * 1.01 * wob * sa, H * 0.52)))
        ring_top_out.append(bm_st.verts.new((r_out * 0.94 * wob * ca, r_out * 0.94 * wob * sa, H)))
        sx, sy = sq_pt(a, hw)
        ring_top_in.append(bm_st.verts.new((sx, sy, H - 0.003)))
        ring_well_bot.append(bm_st.verts.new((sx * 0.96, sy * 0.96, z_well_bot)))

    for i in range(n_ring):
        inext = (i + 1) % n_ring
        bm_st.faces.new((ring_bot[i], ring_bot[inext], ring_mid[inext], ring_mid[i])).smooth = True
        bm_st.faces.new((ring_mid[i], ring_mid[inext], ring_top_out[inext], ring_top_out[i])).smooth = True
        bm_st.faces.new((ring_top_out[i], ring_top_out[inext], ring_top_in[inext], ring_top_in[i])).smooth = True
        bm_st.faces.new((ring_top_in[i], ring_top_in[inext], ring_well_bot[inext], ring_well_bot[i])).smooth = False
    bm_st.faces.new(list(reversed(ring_bot))).smooth = False
    bm_st.faces.new(ring_well_bot).smooth = False
    _link_bm("GD_Basin_Stone", bm_st, mat_stone, parent=root, smooth=True)

    # REQUIRED: EMPTY named `water_anchor` at center of square well's water surface!
    _new_empty("water_anchor", parent=root, loc=(0.0, 0.0, 0.068))

    # 2. Bamboo kakehi spout carried on two vertical bamboo stakes behind the basin (+Y side) + bamboo ladle!
    bm_bam = bmesh.new()
    bm_cd = bmesh.new()

    def add_bamboo_culm(p0, p1, rad, n_nodes=3):
        dv = p1 - p0
        L = dv.length
        pts, rads = [], []
        n_s = max(12, n_nodes * 6)
        for k in range(n_s + 1):
            t = k / n_s
            pts.append(p0 + dv * t)
            # Subtle raised bamboo node rings
            nd = 0.0
            for j in range(1, n_nodes):
                nd += math.exp(-((t - j / n_nodes) / 0.025) ** 2)
            rads.append(rad * (1.0 + 0.14 * nd))
        _add_tube(bm_bam, pts, rads, segs=12)

    # Two upright bamboo stakes behind the basin (y = +0.115, x = +-0.036, h = 0.155)
    for sx in (-1.0, 1.0):
        add_bamboo_culm(Vector((sx * 0.036, 0.115, 0.0)), Vector((sx * 0.036, 0.115, 0.155)), 0.0085, n_nodes=3)
    # Crossbar linking the two stakes at z = 0.125
    add_bamboo_culm(Vector((-0.052, 0.104, 0.125)), Vector((0.052, 0.104, 0.125)), 0.0072, n_nodes=2)
    # Angled bamboo water spout extending forward over the square well lip (y = +0.135 -> +0.022, z = 0.142 -> 0.114)
    add_bamboo_culm(Vector((0.0, 0.138, 0.144)), Vector((0.0, 0.022, 0.114)), 0.0095, n_nodes=2)

    # Black cord X-ties at the two stake-crossbar joints & spout seat
    for sx in (-1.0, 1.0):
        bmesh.ops.create_icosphere(bm_cd, subdivisions=2, radius=0.0115,
                                   matrix=Matrix.Translation((sx * 0.036, 0.110, 0.125)))
    bmesh.ops.create_icosphere(bm_cd, subdivisions=2, radius=0.0120,
                               matrix=Matrix.Translation((0.0, 0.104, 0.132)))

    # Bamboo hishaku ladle set off the well, leaning cleanly against the right bamboo stake (+X, +Y)
    # so the entire square well opening and circling maple leaf stay unobstructed from the front!
    cup_c = Vector((0.078, 0.086, 0.000))
    _add_lathe(bm_bam, [
        (0.014, 0.000), (0.015, 0.022), (0.012, 0.022), (0.012, 0.003),
    ], segs=16, matrix=Matrix.Translation(cup_c), smooth=True)
    # Ladle handle leaning up from the cup onto the right stake/crossbar joint (clear of spout & well)
    add_bamboo_culm(cup_c + Vector((-0.008, 0.006, 0.014)), Vector((0.044, 0.105, 0.126)), 0.0038, n_nodes=2)

    _link_bm("GD_Basin_Bamboo", bm_bam, mat_bam, parent=root, smooth=True)
    _link_bm("GD_Basin_Cord", bm_cd, mat_cord, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 3: Japanese Red Maple on a Moss Mound (mound 0.55x0.07 + maple 0.60 H)
# ==============================================================================

def make_maple(seed=0):
    """Group 3: Layered airy Japanese red maple (0.60 H, crimson-red) on velvety moss mound (0.55 dia x 0.07 H)."""
    rng = random.Random(seed + 303)
    root = _new_empty("GD_Maple_Root")
    mat_moss = _mat_foliage("GD_Moss", PAL["moss_dark"], PAL["moss_mid"], PAL["moss_light"], rough=0.92, spec=0.10, sheen=0.35)
    mat_bark = _mat_simple("GD_DarkBark", PAL["bark_dark"], rough=0.86, spec=0.14, bump_str=0.14)
    mat_maple = _mat_foliage("GD_MapleRed", PAL["maple_dark"], PAL["maple_mid"], PAL["maple_light"], rough=0.68, spec=0.18, sheen=0.25)

    # 1. Velvety undulating moss mound (diameter 0.55 -> r = 0.275, height 0.070)
    bm_md = bmesh.new()
    n_u, n_v = 36, 12
    r_m = 0.275
    h_m = 0.070
    rings = []
    for iv in range(n_v + 1):
        v = iv / n_v
        rad = r_m * (1.0 - v)
        z_base = h_m * math.cos(v * math.pi * 0.5) if False else h_m * (math.sin(v * math.pi * 0.5) ** 1.15)
        ring = []
        for iu in range(n_u):
            a = 2.0 * math.pi * iu / n_u
            wob = 1.0 + 0.05 * math.sin(3.0 * a + 0.8) + 0.03 * math.cos(5.0 * a)
            z_w = z_base * (1.0 + 0.08 * math.sin(2.0 * a) * (1.0 - v))
            ring.append(bm_md.verts.new((rad * wob * math.cos(a), rad * wob * math.sin(a), max(0.0, z_w))))
        rings.append(ring)
    for iv in range(n_v):
        r0, r1 = rings[iv], rings[iv + 1]
        for iu in range(n_u):
            iun = (iu + 1) % n_u
            bm_md.faces.new((r0[iu], r0[iun], r1[iun], r1[iu])).smooth = True
    bm_md.faces.new(list(reversed(rings[0]))).smooth = False
    _link_bm("GD_Maple_MossMound", bm_md, mat_moss, parent=root, smooth=True)

    # 2. Slim sinuous dark maple trunk + 6 graceful tiered branches (maple H ~ 0.60 above mound -> total ~ 0.66 <= 0.85)
    bm_tr = bmesh.new()
    z0 = 0.058
    trunk_pts = [
        Vector(( 0.000,  0.000, z0)),
        Vector((-0.018,  0.006, z0 + 0.11)),
        Vector((-0.026, -0.006, z0 + 0.22)),
        Vector(( 0.006, -0.010, z0 + 0.34)),
        Vector(( 0.024,  0.004, z0 + 0.45)),
        Vector(( 0.012,  0.008, z0 + 0.53)),
    ]
    _add_tube(bm_tr, trunk_pts, [0.017, 0.014, 0.0115, 0.0095, 0.0072, 0.0045], segs=10)

    # 6 layered sweeping branches carrying distinct horizontal maple cloud tiers (open airy gaps between layers!)
    branch_defs = [
        # (trunk_idx, tip_offset, tier_rx, tier_ry, tier_rz)
        (2, Vector((-0.175, -0.045,  0.045)), 0.115, 0.092, 0.032),
        (3, Vector(( 0.168, -0.055,  0.050)), 0.112, 0.088, 0.032),
        (3, Vector((-0.095,  0.140,  0.070)), 0.105, 0.090, 0.032),
        (4, Vector(( 0.125,  0.110,  0.065)), 0.105, 0.088, 0.032),
        (4, Vector((-0.115, -0.075,  0.095)), 0.102, 0.085, 0.030),
        (5, Vector(( 0.015, -0.015,  0.055)), 0.120, 0.100, 0.034),
    ]
    bm_lf = bmesh.new()
    for t_i, d_tip, rx, ry, rz in branch_defs:
        p_s = trunk_pts[t_i]
        p_m = p_s + d_tip * 0.55 + Vector((0.0, 0.0, 0.022))
        p_e = p_s + d_tip
        _add_tube(bm_tr, [p_s, p_m, p_e], [0.0078, 0.0052, 0.0032], segs=8)

        # Layered airy Japanese maple foliage tier: 72 overlapping 5-lobed palmate maple leaves
        # across 3 airy horizontal strata (NO solid saucer dome inside -> genuinely airy & zero flicker!)
        for k in range(72):
            ang = 2.0 * math.pi * k / 72.0 + rng.uniform(-0.28, 0.28)
            rf = math.sqrt(rng.uniform(0.02, 1.0))
            px = p_e.x + rx * 1.12 * rf * math.cos(ang)
            py = p_e.y + ry * 1.12 * rf * math.sin(ang)
            stratum = (k % 3 - 1) * (rz * 0.42)
            pz = p_e.z + stratum + rz * rng.uniform(-0.18, 0.45) * (1.0 - 0.35 * rf)
            rad_l = rng.uniform(0.020, 0.032)
            rot_m = (Matrix.Translation((px, py, pz))
                     @ Matrix.Rotation(rng.uniform(0.0, 6.28), 4, "Z")
                     @ Matrix.Rotation(rng.uniform(-0.32, 0.32), 4, "X")
                     @ Matrix.Rotation(rng.uniform(-0.32, 0.32), 4, "Y"))
            v_ctr = bm_lf.verts.new(rot_m @ Vector((0.0, 0.0, 0.0028)))
            ring_l = []
            for j in range(10):
                a_j = 2.0 * math.pi * j / 10.0
                r_j = rad_l * (1.0 if (j % 2 == 0) else 0.48)
                ring_l.append(bm_lf.verts.new(rot_m @ Vector((r_j * math.cos(a_j), r_j * math.sin(a_j), 0.0))))
            for j in range(10):
                jn = (j + 1) % 10
                try:
                    f = bm_lf.faces.new((v_ctr, ring_l[j], ring_l[jn]))
                    f.smooth = True
                except ValueError:
                    pass

    _link_bm("GD_Maple_TrunkBranches", bm_tr, mat_bark, parent=root, smooth=True)
    _link_bm("GD_Maple_Crown", bm_lf, mat_maple, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 3b: Small Japanese Red Maple for 9:16 Lens (0.32 H, 0.24 crown, 0.22x0.04 moss)
# ==============================================================================

def make_maple_small(seed=0):
    """Group 3b: Compact Japanese red maple (0.32 H, 0.24 layered broad-cluster crown, 0.22x0.04 moss mound, <4k tris)."""
    rng = random.Random(seed + 313)
    root = _new_empty("GD_MapleSmall_Root")
    mat_moss = _mat_foliage("GD_Moss", PAL["moss_dark"], PAL["moss_mid"], PAL["moss_light"], rough=0.92, spec=0.10, sheen=0.0)
    mat_bark = _mat_simple("GD_DarkBark", PAL["bark_dark"], rough=0.86, spec=0.14, bump_str=0.14)
    mat_maple = _mat_foliage("GD_MapleRed", PAL["maple_dark"], PAL["maple_mid"], PAL["maple_light"], rough=0.68, spec=0.18, sheen=0.0)

    # 1. Velvety moss mound: 0.22 across (r = 0.110) and 0.040 high, resting cleanly on z = 0
    bm_md = bmesh.new()
    n_u, n_v = 28, 8
    r_m, h_m = 0.110, 0.040
    rings = []
    for iv in range(n_v):
        v = iv / n_v
        rad = r_m * (1.0 - v)
        z_base = h_m * (math.sin(v * math.pi * 0.5) ** 1.15)
        ring = []
        for iu in range(n_u):
            a = 2.0 * math.pi * iu / n_u
            wob = 1.0 + 0.045 * math.sin(3.0 * a + 0.7) + 0.025 * math.cos(5.0 * a - 0.3)
            z_w = z_base * (1.0 + 0.07 * math.sin(2.0 * a + 0.4) * (1.0 - v))
            ring.append(bm_md.verts.new((rad * wob * math.cos(a), rad * wob * math.sin(a), max(0.0, z_w))))
        rings.append(ring)
    v_apex = bm_md.verts.new((0.0, 0.0, h_m))
    for iv in range(n_v - 1):
        r0, r1 = rings[iv], rings[iv + 1]
        for iu in range(n_u):
            iun = (iu + 1) % n_u
            bm_md.faces.new((r0[iu], r0[iun], r1[iun], r1[iu])).smooth = True
    for iu in range(n_u):
        iun = (iu + 1) % n_u
        bm_md.faces.new((rings[-1][iu], rings[-1][iun], v_apex)).smooth = True
    bm_md.faces.new(list(reversed(rings[0]))).smooth = False
    _link_bm("GD_MapleSmall_MossMound", bm_md, mat_moss, parent=root, smooth=True)

    # 2. Slim sinuous dark maple trunk + 3 clearly visible spreading branches (every segment dia >= 0.0084!)
    bm_tr = bmesh.new()
    trunk_pts = [
        Vector(( 0.000,  0.000, 0.028)),
        Vector((-0.009,  0.004, 0.082)),
        Vector((-0.012, -0.003, 0.138)),
        Vector(( 0.005, -0.005, 0.192)),
        Vector(( 0.010,  0.004, 0.240)),
        Vector(( 0.004, -0.002, 0.280)),
    ]
    _add_tube(bm_tr, trunk_pts, [0.0115, 0.0094, 0.0078, 0.0066, 0.0054, 0.0044], segs=8)

    # 3 visible spreading branches + crown leader carrying 4 layered broad crimson maple tiers (crown ~0.24 across!)
    branches = [
        (trunk_pts[2], Vector((-0.048, -0.014, 0.152)), Vector((-0.076, -0.020, 0.165))),
        (trunk_pts[3], Vector(( 0.044, -0.012, 0.204)), Vector(( 0.074, -0.016, 0.216))),
        (trunk_pts[4], Vector((-0.014,  0.032, 0.248)), Vector((-0.032,  0.056, 0.256))),
    ]
    for p0, p1, p2 in branches:
        _add_tube(bm_tr, [p0, p1, p2], [0.0064, 0.0052, 0.0042], segs=8)
    _link_bm("GD_MapleSmall_TrunkBranches", bm_tr, mat_bark, parent=root, smooth=True)

    # 3. Layered broad crimson maple foliage clusters (crown 0.24 across, H 0.32, nothing finer than 0.008, <4k tris!)
    # Each tier combines a flattened scalloped core spray + 28 broad overlapping 5-lobed palmate leaf-clusters
    # (diameter 0.044..0.064, lobe width >= 0.014 >> 0.008) so it reads unmistakably as Japanese maple with zero shimmer!
    tiers = [
        # (center, rx, ry, rz)
        (Vector((-0.068, -0.018, 0.172)), 0.056, 0.048, 0.016),  # lower-left tier
        (Vector(( 0.066, -0.016, 0.222)), 0.058, 0.048, 0.016),  # mid-right tier
        (Vector((-0.026,  0.052, 0.262)), 0.056, 0.048, 0.016),  # upper-back tier
        (Vector(( 0.004, -0.008, 0.298)), 0.066, 0.056, 0.018),  # top crown (reaches exact z = 0.320)
    ]
    bm_cr = bmesh.new()
    for t_idx, (tc, rx, ry, rz) in enumerate(tiers):
        # Soft flattened inner foliage-spray core (fills center solidly so zero thin airy gaps shimmer in motion)
        ret_c = bmesh.ops.create_icosphere(bm_cr, subdivisions=2, radius=1.0)
        ph_c = t_idx * 1.37
        for v in ret_c["verts"]:
            p = v.co
            ang = math.atan2(p.y, p.x)
            w = 1.0 + 0.14 * math.sin(5.0 * ang + ph_c) * (1.0 - abs(p.z))
            pz = p.z * (0.28 if p.z < 0.0 else 0.72)
            v.co = tc + Vector((p.x * rx * 0.76 * w, p.y * ry * 0.76 * w, pz * rz))

        # 28 broad overlapping 5-lobed palmate maple leaf clusters fanning out across 2 tight strata per tier!
        n_cl = 28
        for k in range(n_cl):
            ang = 2.0 * math.pi * k / n_cl + rng.uniform(-0.22, 0.22)
            rf = 0.22 + 0.78 * math.sqrt((k + 0.5) / n_cl)
            px = tc.x + rx * 0.94 * rf * math.cos(ang)
            py = tc.y + ry * 0.94 * rf * math.sin(ang)
            stratum = (-0.30 if (k % 2 == 0) else 0.35) * rz
            pz = tc.z + stratum + rz * rng.uniform(-0.15, 0.42) * (1.0 - 0.30 * rf)
            rad_l = rng.uniform(0.021, 0.030)  # full cluster width 0.042..0.060, every lobe >= 0.014 wide!
            rot_m = (Matrix.Translation((px, py, pz))
                     @ Matrix.Rotation(ang + rng.uniform(-0.45, 0.45), 4, "Z")
                     @ Matrix.Rotation(rng.uniform(-0.22, 0.22), 4, "X")
                     @ Matrix.Rotation(rng.uniform(-0.22, 0.22), 4, "Y"))
            v_ctr = bm_cr.verts.new(rot_m @ Vector((0.0, 0.0, 0.0032)))
            ring_l = []
            for j in range(10):
                a_j = 2.0 * math.pi * j / 10.0
                # Broad palmate maple silhouette (notch 0.58 keeps every lobe sturdy >= 0.014 wide!)
                r_j = rad_l * (1.0 if (j % 2 == 0) else 0.58)
                ring_l.append(bm_cr.verts.new(rot_m @ Vector((r_j * math.cos(a_j), r_j * math.sin(a_j), 0.0))))
            for j in range(10):
                jn = (j + 1) % 10
                try:
                    f = bm_cr.faces.new((v_ctr, ring_l[j], ring_l[jn]))
                    f.smooth = True
                except ValueError:
                    pass

    # Clamp crown cleanly to exact height 0.320 and crown width ~ 0.24
    z_top = max(v.co.z for v in bm_cr.verts)
    if z_top > 0.320:
        dz = 0.320 - z_top
        for v in bm_cr.verts:
            if v.co.z > 0.250:
                v.co.z += dz * ((v.co.z - 0.250) / max(z_top - 0.250, 1e-5))
    xs = [v.co.x for v in bm_cr.verts]
    cx_w = max(xs) - min(xs)
    if cx_w > 0.246:
        sc_xy = 0.240 / cx_w
        cx_m = 0.5 * (max(xs) + min(xs))
        for v in bm_cr.verts:
            v.co.x = cx_m + (v.co.x - cx_m) * sc_xy
    _link_bm("GD_MapleSmall_Crown", bm_cr, mat_maple, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 4: Bonsai Pine on a Low Dark Wooden Stand (stand 0.12 + pine 0.20)
# ==============================================================================

def make_bonsai(seed=0):
    """Group 4: Windswept bonsai pine (0.20 H, foliage pads) in shallow unglazed pot on dark wooden stand (0.12 H)."""
    rng = random.Random(seed + 404)
    root = _new_empty("GD_Bonsai_Root")
    mat_stand = _mat_granite("GD_StandWood", PAL["stand_wood"], PAL["stand_wood_l"], "#483E38", rough=0.52)
    mat_pot = _mat_simple("GD_BonsaiPot", PAL["bonsai_pot"], rough=0.82, spec=0.18, bump_str=0.10)
    mat_moss = _mat_foliage("GD_Moss", PAL["moss_dark"], PAL["moss_mid"], PAL["moss_light"], rough=0.92, spec=0.10, sheen=0.35)
    mat_bark = _mat_simple("GD_DarkBark", PAL["bark_dark"], rough=0.86, spec=0.14, bump_str=0.14)
    mat_pine = _mat_foliage("GD_PinePads", PAL["pine_dark"], PAL["pine_mid"], PAL["pine_light"], rough=0.78, spec=0.16, sheen=0.18)

    # 1. Low dark wooden Japanese bonsai stand (kadan, 0.24 W x 0.16 D x 0.12 H)
    # Every box butts cleanly against its neighbour's face (zero coplanar overlap / zero z-fighting!).
    W, D, H = 0.240, 0.160, 0.120
    bm_st = bmesh.new()
    scroll_w = 0.012
    # Center top slab ends cleanly at inner faces of left/right scroll ends!
    _add_box_beveled(bm_st, W - 2.0 * scroll_w, D, 0.012, matrix=Matrix.Translation((0.0, 0.0, H - 0.006)), bevel_w=0.0018)
    # Upturned scroll ends flanking the center slab cleanly on +-X
    for sx in (-1.0, 1.0):
        _add_box_beveled(bm_st, scroll_w, D, 0.016, matrix=Matrix.Translation((sx * (W * 0.5 - scroll_w * 0.5), 0.0, H - 0.004)), bevel_w=0.0018)
    # 4 slender square legs ending cleanly at underside of top slab (z = 0 .. H - 0.012)
    leg_w = 0.014
    leg_h = H - 0.012
    lx, ly = W * 0.5 - 0.024, D * 0.5 - 0.020
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_box_beveled(bm_st, leg_w, leg_w, leg_h,
                             matrix=Matrix.Translation((sx * lx, sy * ly, leg_h * 0.5)), bevel_w=0.0014)
    # Aprons & lower stretchers sized strictly between inner faces of the legs!
    span_x = 2.0 * lx - leg_w
    span_y = 2.0 * ly - leg_w
    for sy in (-1.0, 1.0):
        _add_box_beveled(bm_st, span_x, 0.010, 0.014, matrix=Matrix.Translation((0.0, sy * ly, H - 0.020)), bevel_w=0.001)
        _add_box_beveled(bm_st, span_x, 0.010, 0.010, matrix=Matrix.Translation((0.0, sy * ly, 0.018)), bevel_w=0.001)
    for sx in (-1.0, 1.0):
        _add_box_beveled(bm_st, 0.010, span_y, 0.010, matrix=Matrix.Translation((sx * lx, 0.0, 0.018)), bevel_w=0.001)
    _link_bm("GD_Bonsai_Stand", bm_st, mat_stand, parent=root, smooth=False)

    # 2. Shallow unglazed rectangular stoneware bonsai pot (0.155 x 0.110 x 0.036 on z = 0.120)
    z_p0 = H
    pw, pd, ph = 0.155, 0.110, 0.036
    bm_pot = bmesh.new()
    # 4 low pot corner feet (z = z_p0 .. z_p0 + 0.006)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_box_beveled(bm_pot, 0.018, 0.014, 0.006,
                             matrix=Matrix.Translation((sx * (pw * 0.5 - 0.018), sy * (pd * 0.5 - 0.016), z_p0 + 0.003)),
                             bevel_w=0.001)
    # Outer pot body strictly between feet and rolled lip (z = z_p0 + 0.006 .. z_p0 + ph - 0.007)
    body_h = ph - 0.013
    _add_box_beveled(bm_pot, pw, pd, body_h, matrix=Matrix.Translation((0.0, 0.0, z_p0 + 0.006 + body_h * 0.5)), bevel_w=0.002)
    # Rolled upper lip sitting cleanly atop pot body (z = z_p0 + ph - 0.007 .. z_p0 + ph)
    _add_box_beveled(bm_pot, pw + 0.008, pd + 0.008, 0.007, matrix=Matrix.Translation((0.0, 0.0, z_p0 + ph - 0.0035)), bevel_w=0.0015)
    _link_bm("GD_Bonsai_Pot", bm_pot, mat_pot, parent=root, smooth=False)

    # Mossy soil mound inside pot
    bm_sm = bmesh.new()
    bmesh.ops.create_icosphere(
        bm_sm, subdivisions=3, radius=1.0,
        matrix=Matrix.Translation((0.0, 0.0, z_p0 + ph - 0.004)) @ Matrix.Diagonal((pw * 0.44, pd * 0.42, 0.011, 1.0)),
    )
    _link_bm("GD_Bonsai_SoilMoss", bm_sm, mat_moss, parent=root, smooth=True)

    # 3. Windswept bonsai pine trunk & 5 cantilevered foliage cloud pads (0.20 tall above pot -> z_top ~ 0.356!)
    z_t0 = z_p0 + ph
    bm_tr = bmesh.new()
    tr_pts = [
        Vector((-0.022,  0.000, z_t0 - 0.004)),
        Vector((-0.036, -0.006, z_t0 + 0.045)),
        Vector((-0.012,  0.006, z_t0 + 0.095)),
        Vector(( 0.026, -0.004, z_t0 + 0.135)),
        Vector(( 0.056,  0.002, z_t0 + 0.162)),
    ]
    _add_tube(bm_tr, tr_pts, [0.014, 0.0115, 0.0092, 0.0070, 0.0042], segs=10)

    # 5 windswept horizontal branches + dense sculpted flat-bottomed pine cloud pads (zero thin flickering needles!)
    pad_defs = [
        (tr_pts[1], Vector((-0.072, -0.015, z_t0 + 0.068)), (0.046, 0.034, 0.017)),
        (tr_pts[2], Vector(( 0.052, -0.022, z_t0 + 0.102)), (0.052, 0.038, 0.018)),
        (tr_pts[3], Vector((-0.024,  0.026, z_t0 + 0.145)), (0.048, 0.036, 0.017)),
        (tr_pts[4], Vector(( 0.092, -0.006, z_t0 + 0.168)), (0.054, 0.038, 0.018)),
        (tr_pts[4], Vector(( 0.028,  0.004, z_t0 + 0.188)), (0.058, 0.042, 0.020)),
    ]
    bm_pd = bmesh.new()
    for p_s, p_c, (rx, ry, rz) in pad_defs:
        _add_tube(bm_tr, [p_s, p_c - Vector((0.0, 0.0, rz * 0.4))], [0.0062, 0.0032], segs=8)
        # Sculptural flat-bottomed cloud cushion + 10 overlapping pine-tuft lobes
        ret = bmesh.ops.create_icosphere(bm_pd, subdivisions=3, radius=1.0)
        for v in ret["verts"]:
            if v.co.z < 0.0:
                v.co.z *= 0.35  # crisp classic flat-trimmed bonsai pad underside!
            w = 1.0 + 0.12 * math.sin(4.5 * v.co.x + 1.1) * math.cos(4.5 * v.co.y)
            v.co = Vector((v.co.x * rx * w, v.co.y * ry * w, v.co.z * rz * w)) + p_c
        for k in range(8):
            a = 2.0 * math.pi * k / 8.0 + rng.uniform(-0.2, 0.2)
            off = Vector((rx * 0.65 * math.cos(a), ry * 0.65 * math.sin(a), rz * 0.12))
            bmesh.ops.create_icosphere(
                bm_pd, subdivisions=2, radius=1.0,
                matrix=Matrix.Translation(p_c + off) @ Matrix.Diagonal((rx * 0.34, ry * 0.34, rz * 0.42, 1.0)),
            )

    _link_bm("GD_Bonsai_Trunk", bm_tr, mat_bark, parent=root, smooth=True)
    _link_bm("GD_Bonsai_PinePads", bm_pd, mat_pine, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 5: Tied Bamboo Fence (yotsume-gaki, 1.0 L x 0.30 H, posts every 0.25)
# ==============================================================================

def make_fence(seed=0):
    """Group 5: Yotsume-gaki tied bamboo fence (1.0 L x 0.30 H, 5 posts every 0.25, 3 rails, neat black cord X-ties)."""
    root = _new_empty("GD_Fence_Root")
    mat_bam = _mat_bamboo()
    mat_cord = _mat_simple("GD_BlackCord", PAL["cord_black"], rough=0.90, spec=0.10, bump_str=0.08)

    bm_bam = bmesh.new()
    bm_cd = bmesh.new()

    def add_bamboo(p0, p1, rad, n_nodes=3):
        dv = p1 - p0
        n_s = max(12, n_nodes * 6)
        pts, rads = [], []
        for k in range(n_s + 1):
            t = k / n_s
            pts.append(p0 + dv * t)
            nd = sum(math.exp(-((t - j / n_nodes) / 0.022) ** 2) for j in range(1, n_nodes))
            rads.append(rad * (1.0 + 0.13 * nd))
        _add_tube(bm_bam, pts, rads, segs=12)

    # 5 vertical bamboo posts spaced strictly every 0.25 along X in [-0.50, +0.50], H = 0.30
    post_xs = [-0.50, -0.25, 0.00, 0.25, 0.50]
    post_r = 0.012
    rail_r = 0.0085
    rail_zs = [0.072, 0.162, 0.252]

    for px in post_xs:
        add_bamboo(Vector((px, 0.0, 0.0)), Vector((px, 0.0, 0.300)), post_r, n_nodes=3)

    # 3 horizontal weathered bamboo rails spanning x in [-0.52, +0.52] on front -Y side of posts
    rail_y = -(post_r + rail_r - 0.002)
    for rz in rail_zs:
        add_bamboo(Vector((-0.52, rail_y, rz)), Vector((0.52, rail_y, rz)), rail_r, n_nodes=5)

    # 15 neat black cord X-cross ties at every post-rail joint (bold 0.006 cord -> flicker-free!)
    cord_r = 0.0038
    for px in post_xs:
        for rz in rail_zs:
            # Two crisp diagonal crossing loops wrapping front of rail around back of post!
            for sgn in (-1.0, 1.0):
                pts = [
                    Vector((px - 0.014, rail_y - rail_r - 0.001, rz - sgn * 0.012)),
                    Vector((px,         rail_y - rail_r - 0.003, rz)),
                    Vector((px + 0.014, rail_y - rail_r - 0.001, rz + sgn * 0.012)),
                    Vector((px + 0.013, post_r + 0.002,          rz + sgn * 0.009)),
                    Vector((px - 0.013, post_r + 0.002,          rz - sgn * 0.009)),
                ]
                _add_tube(bm_cd, pts, [cord_r] * len(pts), segs=6, closed=True)

    _link_bm("GD_Fence_Bamboo", bm_bam, mat_bam, parent=root, smooth=True)
    _link_bm("GD_Fence_CordTies", bm_cd, mat_cord, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 6: Stepping Stones in Moss (5 flat stones <= 0.015 H along 0.75 curve)
# ==============================================================================

def make_stepping_stones(seed=0):
    """Group 6: Five flat irregular stepping stones (0.10-0.13 across, <=0.015 H) in moss rings along 0.75 curve."""
    rng = random.Random(seed + 606)
    root = _new_empty("GD_SteppingStones_Root")
    mat_stone = _mat_granite("GD_DarkGranite", PAL["stone_deep"], PAL["stone_dark"], PAL["stone_mid"], rough=0.76)
    mat_moss = _mat_foliage("GD_Moss", PAL["moss_dark"], PAL["moss_mid"], PAL["moss_light"], rough=0.92, spec=0.10, sheen=0.35)

    bm_st = bmesh.new()
    bm_ms = bmesh.new()

    # 5 stepping stones along a gentle S-curve spanning ~0.75 total length (x centers -0.31 .. +0.31)
    stone_specs = [
        (-0.310, -0.025, 0.115, 0.098,  12.0),
        (-0.155,  0.032, 0.126, 0.104,  -8.0),
        ( 0.000,  0.044, 0.112, 0.096,  15.0),
        ( 0.155,  0.012, 0.128, 0.106, -14.0),
        ( 0.310, -0.032, 0.114, 0.100,   6.0),
    ]
    for idx, (sx, sy, w_s, d_s, yaw_d) in enumerate(stone_specs):
        rm = Matrix.Translation((sx, sy, 0.0)) @ Matrix.Rotation(math.radians(yaw_d), 4, "Z")
        h_s = 0.0145  # strictly <= 0.015!
        n_seg = 20
        # Flat-topped irregular river-slate stepping stone
        r_bot, r_top, r_m_out, r_m_in = [], [], [], []
        ph1, ph2 = rng.uniform(0, 6.28), rng.uniform(0, 6.28)
        for j in range(n_seg):
            a = 2.0 * math.pi * j / n_seg
            irr = 1.0 + 0.09 * math.sin(3.0 * a + ph1) + 0.06 * math.cos(5.0 * a + ph2)
            px = 0.5 * w_s * irr * math.cos(a)
            py = 0.5 * d_s * irr * math.sin(a)
            r_bot.append(bm_st.verts.new(rm @ Vector((px * 1.04, py * 1.04, 0.000))))
            r_top.append(bm_st.verts.new(rm @ Vector((px * 0.96, py * 0.96, h_s))))
            # Soft moss collar hugging each stone's perimeter (0.016 wide, 0.0085 tall)
            r_m_in.append(bm_ms.verts.new(rm @ Vector((px * 0.96, py * 0.96, 0.0075))))
            r_m_out.append(bm_ms.verts.new(rm @ Vector((px * 1.24, py * 1.24, 0.000))))
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            bm_st.faces.new((r_bot[j], r_bot[jn], r_top[jn], r_top[j])).smooth = True
            bm_ms.faces.new((r_m_out[j], r_m_out[jn], r_m_in[jn], r_m_in[j])).smooth = True
        bm_st.faces.new(list(reversed(r_bot))).smooth = False
        bm_st.faces.new(r_top).smooth = False

    _link_bm("GD_SteppingStones_Granite", bm_st, mat_stone, parent=root, smooth=True)
    _link_bm("GD_SteppingStones_Moss", bm_ms, mat_moss, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 7: Triad of 3 Weathered Dark Granite Rocks in SIZE ORDER (0.12/0.09/0.06)
# ==============================================================================

def _add_zen_rock(bm, h_target, rx, ry, center, seed):
    """Sculpt one low, settled angular weathered Zen garden granite rock sitting flat on z = 0."""
    rng = random.Random(seed)
    ret = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    verts = ret["verts"]
    # Crisp chiseled mountain-granite cleavage planes (authentic Zen Sanzon-seki crag, not a smooth potato!)
    planes = [(Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.05, 0.95))).normalized(),
               rng.uniform(0.54, 0.80)) for _ in range(9)]
    for v in verts:
        p = v.co.copy()
        for n_dir, d_cut in planes:
            proj = p.dot(n_dir)
            if proj > d_cut:
                p -= n_dir * (proj - d_cut) * 0.88
        z_norm = max(0.0, (p.z + 0.40) / 1.40)
        v.co = Vector((p.x * rx, p.y * ry, z_norm))
    z_max = max(v.co.z for v in verts)
    scale_z = h_target / max(z_max, 1e-5)
    for v in verts:
        v.co.z *= scale_z
        v.co += center


def make_rocks(seed=0):
    """Group 7: Zen triad of 3 settled weathered dark granite rocks in SIZE ORDER (0.12 / 0.09 / 0.06 tall)."""
    root = _new_empty("GD_Rocks_Root")
    mat_rock = _mat_granite("GD_DarkGranite", PAL["stone_deep"], PAL["stone_dark"], PAL["stone_mid"], rough=0.80)

    bm = bmesh.new()
    _add_zen_rock(bm, 0.120, 0.092, 0.072, Vector((-0.115,  0.015, 0.0)), seed + 701)
    _add_zen_rock(bm, 0.090, 0.076, 0.062, Vector(( 0.045,  0.025, 0.0)), seed + 702)
    _add_zen_rock(bm, 0.060, 0.064, 0.052, Vector(( 0.155, -0.028, 0.0)), seed + 703)
    _link_bm("GD_Rocks_Triad", bm, mat_rock, parent=root, smooth=True)
    return root


# ==============================================================================
# Top-Level Public API
# ==============================================================================

def make_garden_objects(seed=0):
    """Build all 8 World 5 (The Garden) object groups at (0,0,0), z=0, facing -Y."""
    return {
        "lantern":         make_lantern(seed=seed + 1),
        "basin":           make_basin(seed=seed + 2),
        "maple":           make_maple(seed=seed + 3),
        "maple_small":     make_maple_small(seed=seed + 8),
        "bonsai":          make_bonsai(seed=seed + 4),
        "fence":           make_fence(seed=seed + 5),
        "stepping_stones": make_stepping_stones(seed=seed + 6),
        "rocks":           make_rocks(seed=seed + 7),
    }


# ==============================================================================
# Verification, Lineup Preview & 2-Second Turntable Harness (CLI only)
# ==============================================================================

def _group_stats(root):
    bpy.context.view_layer.update()
    tris = 0
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    mats = set()
    for o in [root] + list(root.children_recursive):
        if o.type != "MESH":
            continue
        me = o.data
        me.calc_loop_triangles()
        tris += len(me.loop_triangles)
        for m in me.materials:
            if m is not None:
                mats.add(m.name)
        mw = o.matrix_world
        for v in me.vertices:
            p = mw @ v.co
            mn.x = min(mn.x, p.x); mn.y = min(mn.y, p.y); mn.z = min(mn.z, p.z)
            mx.x = max(mx.x, p.x); mx.y = max(mx.y, p.y); mx.z = max(mx.z, p.z)
    return tris, mn, mx, sorted(mats)


def _verify_all():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    w0, c0 = sc.world, sc.camera

    groups = make_garden_objects(seed=0)

    assert sc.world is w0 and sc.camera is c0, "API touched world or camera!"
    assert not any(o.type in ("LIGHT", "CAMERA") for o in bpy.data.objects), "API added light/camera!"

    expected = ("lantern", "basin", "maple", "maple_small", "bonsai", "fence", "stepping_stones", "rocks")
    assert tuple(groups.keys()) == expected, f"Keys mismatch: {groups.keys()}"

    # Check required `water_anchor` EMPTY inside `basin`!
    anchors = [o for o in groups["basin"].children_recursive if o.name == "water_anchor" and o.type == "EMPTY"]
    assert len(anchors) == 1, f"Missing water_anchor EMPTY in basin: {anchors}"

    total_tris = 0
    all_mats = set()
    print("=== GARDEN PROPS VERIFICATION ===")
    for k, root in groups.items():
        tris, mn, mx, mats = _group_stats(root)
        sz = mx - mn
        total_tris += tris
        all_mats.update(mats)
        print(f"  {k:16s} tris={tris:6d}  size=({sz.x:.3f}, {sz.y:.3f}, {sz.z:.3f})  "
              f"z=[{mn.z:.4f}, {mx.z:.4f}]  mats={len(mats)}")
        assert -0.003 <= mn.z <= 0.003, f"{k} not resting on z=0: min_z={mn.z}"
        assert mx.z <= 0.851, f"{k} exceeds 0.85 cap: max_z={mx.z}"
        if k == "stepping_stones":
            assert mx.z <= 0.0155, f"stepping_stones too tall: {mx.z}"
        if k == "maple_small":
            assert tris <= 4000, f"maple_small exceeds 4k tris: {tris}"
            assert mx.z <= 0.325, f"maple_small exceeds 0.32 height: {mx.z}"
        for m in mats:
            assert m.startswith("GD_"), f"Material not named GD_*: {m}"

    print(f"  water_anchor     local_pos={tuple(round(x,4) for x in anchors[0].location)}")
    print(f"TOTAL TRIS (8 groups): {total_tris}  (budget <= 150000)")
    print(f"MATERIALS ({len(all_mats)}): {', '.join(sorted(all_mats))}")
    assert total_tris <= 150000, f"Exceeded 150k triangle budget: {total_tris}"
    print("GARDEN VERIFICATION PASSED!")


def _setup_preview_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 48
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    sc.view_settings.exposure = 0.0

    world = bpy.data.worlds.new("GD_PreviewWorld")
    sc.world = world
    wt = world.node_tree
    wt.nodes.clear()
    wo = wt.nodes.new("ShaderNodeOutputWorld")
    wb = wt.nodes.new("ShaderNodeBackground")
    wb.inputs["Color"].default_value = _srgb("#7A98B5")
    wb.inputs["Strength"].default_value = 0.55
    wt.links.new(wb.outputs["Background"], wo.inputs["Surface"])

    sun_d = bpy.data.lights.new("Sun", type="SUN")
    sun_d.energy = 13.0
    sun_d.color = _srgb("#FFBE7A")[:3]
    sun_d.angle = math.radians(2.2)
    try:
        sun_d.shadow_maximum_resolution = 0.0005
    except Exception:
        pass
    sun_o = bpy.data.objects.new("Sun", sun_d)
    sun_o.rotation_euler = (math.radians(90.0 - 26.0), 0.0, math.radians(-54.0))
    sc.collection.objects.link(sun_o)

    # Honed dark slate floor matching World 5 Garden!
    bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 0.2, 0.0))
    fl = bpy.context.active_object
    fl.name = "PreviewSlateFloor"
    fl.data.materials.append(_mat_granite("Preview_HonedDarkSlate", "#202225", "#272A2E", "#31353A", rough=0.46))

    groups = make_garden_objects(seed=0)
    # Clean two-tier Zen Garden showcase:
    # Back tier (y = 0.28): maple on moss mound (left), tied bamboo fence (center-right), Kasuga lantern (far right)
    # Front tier (y = -0.34): stepping stones (left), stone water basin (center-left), bonsai on stand (center-right), Zen rock triad (right)
    groups["maple"].location           = (-0.72,  0.26, 0.0)
    groups["maple_small"].location     = (-0.30,  0.00, 0.0)
    groups["fence"].location           = ( 0.16,  0.34, 0.0)
    groups["lantern"].location         = ( 0.88,  0.24, 0.0)

    groups["stepping_stones"].location = (-0.64, -0.34, 0.0)
    groups["basin"].location           = (-0.02, -0.34, 0.0)
    groups["bonsai"].location          = ( 0.36, -0.34, 0.0)
    groups["rocks"].location           = ( 0.78, -0.34, 0.0)

    import sculpt
    smat = sculpt.sand_material()
    bm_ref = bmesh.new()
    bmesh.ops.create_cone(bm_ref, cap_ends=True, cap_tris=False, segments=32,
                          radius1=0.095, radius2=0.072, depth=0.22,
                          matrix=Matrix.Translation((1.12, -0.32, 0.11)))
    _link_bm("Preview_SandRef", bm_ref, smat, smooth=True)
    return sc, groups


def _add_cam(sc, name, loc, tgt, lens=42.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.01
    cd.clip_end = 100.0
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    co.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(co)
    return co


def _run_preview():
    sc, _ = _setup_preview_scene()
    out_prog = os.path.join(ROOT, "progress")
    out_scr = os.path.join(ROOT, "scratch", "neon")
    os.makedirs(out_prog, exist_ok=True)
    os.makedirs(out_scr, exist_ok=True)

    shots = [
        (os.path.join(out_prog, "neon-garden-lineup.png"), 1920, 1080,
         (0.06, -2.60, 1.44), (0.06, -0.02, 0.22), 39.0),
        (os.path.join(out_scr, "gd_close_maple_stones.png"), 1280, 720,
         (-0.68, -1.45, 0.68), (-0.68, -0.02, 0.24), 42.0),
        (os.path.join(out_scr, "gd_close_basin_bonsai.png"), 1280, 720,
         (0.18, -1.12, 0.52), (0.18, -0.34, 0.12), 48.0),
        (os.path.join(out_scr, "gd_close_fence_lantern.png"), 1280, 720,
         (0.60, -1.35, 0.62), (0.60, 0.06, 0.18), 44.0),
    ]
    for path, rx, ry, loc, tgt, lens in shots:
        sc.render.resolution_x = rx
        sc.render.resolution_y = ry
        sc.camera = _add_cam(sc, os.path.basename(path), loc, tgt, lens=lens)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print("[garden preview] saved:", path)


def _run_turntable():
    """Render a 2.0-second (60-frame @ 30 fps) moving-camera flicker-test clip of all 7 Garden groups."""
    sc, _ = _setup_preview_scene()
    sc.eevee.taa_render_samples = 32
    sc.render.resolution_x = 1280
    sc.render.resolution_y = 720
    sc.render.fps = 30

    tmp_dir = os.path.join(ROOT, "scratch", "neon", "gd_turn_frames")
    os.makedirs(tmp_dir, exist_ok=True)
    out_mp4 = os.path.join(ROOT, "progress", "neon-garden-turntable.mp4")

    cam = _add_cam(sc, "TurntableCam", (0.06, -2.5, 1.35), (0.06, -0.02, 0.22), lens=40.0)
    sc.camera = cam

    n_frames = 60
    tgt = Vector((0.06, -0.02, 0.22))
    for f in range(n_frames):
        t = f / n_frames
        az = math.radians(-22.0 + 44.0 * t)
        rad = 2.52 - 0.34 * t
        loc = Vector((tgt.x + rad * math.sin(az), tgt.y - rad * math.cos(az), 1.38 - 0.14 * t))
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(tmp_dir, f"f_{f:04d}.png")
        bpy.ops.render.render(write_still=True)

    subprocess.run([
        "ffmpeg", "-y", "-framerate", "30",
        "-i", os.path.join(tmp_dir, "f_%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        out_mp4,
    ], check=True)
    print("[garden turntable] encoded:", out_mp4)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        _verify_all()
    if "--preview" in sys.argv:
        _run_preview()
    if "--turntable" in sys.argv:
        _run_turntable()
