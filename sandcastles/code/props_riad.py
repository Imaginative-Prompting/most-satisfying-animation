"""World 2 — THE RIAD: six ordered Moroccan courtyard object groups.

OWNER: loop5-neon.
SPEC:  NEON-RIAD.md (from loop5-fable, Sun 29 Nov 2026).

External CC0 assets used:
  - None required for the 6 Riad groups (all geometry & mipmapped PNG textures
    are procedurally authored by loop5-neon in this file; zero writing, zero people).
  - Mipmapped anti-flicker textures generated deterministically into assets/riad/:
      * assets/riad/riad_kilim_rug.png   (broad cobalt/cream/madder kilim bands >= 0.015)
      * assets/riad/riad_door_star.png   (bold 8-point cobalt/emerald/cream geometric star >= 0.012)

Public API:
  make_riad_objects(seed=0) -> dict of root Empties (front facing -Y, max H <= 0.85):
      {
          "lanterns":     root,  # 3 pierced brass lanterns (0.07/0.09/0.11) on chains from 0.40 beam (root = beam middle)
          "orange_trees": root,  # 3 clipped orange trees (0.42/0.50/0.58) in cobalt/emerald/cobalt glazed pots (~0.90 W)
          "tea_tray":     root,  # low round table (0.15 H x 0.24 D), hammered brass tray, teapot & 6 amber glasses in a row
          "poufs":        root,  # 3 stitched Moroccan leather poufs stacked in size order (0.20/0.17/0.14 dia)
          "rug_standing": root,  # rolled kilim rug (0.70 H x 0.11 dia) standing on end on z=0
          "rug_lying":    root,  # rolled kilim rug (0.70 L x 0.11 dia) lying along X on z=0
          "door":         root,  # freestanding horseshoe-arch painted cedar door (0.36 W x 0.62 H x 0.04 D)
      }

Constraints:
  - Deterministic (seeded), static, does not touch world/lights/cameras/render settings.
  - All materials named RD_*, EEVEE (Blender 5.2).
  - Palette capped in warm golden sun: L* <= 75, C* <= 35; ZERO turquoise/teal
    (no Lab hue 165-210 deg above C* 12; emerald strictly <= 150 deg; cobalt true blue 235-262 deg).
  - Flicker-safe: no detail finer than ~0.01 units; patterns are mipmapped PNG textures with soft edges.
  - Total triangles <= 150,000.

CLI:
  blender --factory-startup -b -P props_riad.py -- --verify
  tools/q.sh "rd-lineup" stills "blender --factory-startup -b -P props_riad.py -- --preview"
  tools/q.sh "rd-turn"   stills "blender --factory-startup -b -P props_riad.py -- --turntable"
"""

import math
import os
import random
import subprocess
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

ROOT = _THIS_DIR
ASSETS_RIAD = os.path.join(ROOT, "assets", "riad")


# ==============================================================================
# Color & Geometry Helpers
# ==============================================================================

def _srgb(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
    return (*lin, 1.0)


def _hex_rgb(hex_str):
    h = hex_str.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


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

    new_faces = []
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = smooth
                f.material_index = mat_idx
                new_faces.append(f)
            except ValueError:
                pass
    if cap_bottom and profile_rz[0][0] > 1e-5:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.smooth = False
            f.material_index = mat_idx
            new_faces.append(f)
        except ValueError:
            pass
    if cap_top and profile_rz[-1][0] > 1e-5:
        try:
            f = bm.faces.new(rings[-1])
            f.smooth = False
            f.material_index = mat_idx
            new_faces.append(f)
        except ValueError:
            pass
    return rings, new_faces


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
# Cobalt Lab h ~ 240-262 deg, Emerald Lab h <= 148 deg, ZERO 165-210 turquoise!)
# ==============================================================================

PAL = {
    "cobalt":        "#29487E",   # Moroccan glazed cobalt (true blue Lab h ~ 240-258 in warm sun, C* <= 30)
    "cobalt_dark":   "#1E3661",
    "emerald":       "#355738",   # Moroccan glazed emerald (G > B -> strictly Lab h <= 145 even in blue sky shade!)
    "emerald_dark":  "#243F27",
    "emerald_leath": "#345137",   # emerald-dyed Moroccan leather pouf (h <= 142, muted C*)
    "cream":         "#82807B",   # sun-bleached cream (reads soft cream <= L* 71 in warm sun)
    "cream_warm":    "#78746E",
    "madder":        "#5E4A49",   # muted Moroccan madder red (kilim rug, C* <= 30 in warm sun)
    "cognac":        "#4C3C35",   # dark cognac saddle leather pouf (richer/darker than sand, C* <= 26)
    "cedar_dark":    "#3E352F",   # Atlas cedar wood dark grain (tempered against orange sun push)
    "cedar_mid":     "#50463E",   # Atlas cedar mid tone
    "cedar_light":   "#61574E",   # Atlas cedar highlight
    "brass_dark":    "#4A4439",   # antique darkened hammered brass
    "brass_mid":     "#5F5749",   # aged brass edge sheen (low chroma in warm sun)
    "iron":          "#2E3033",   # hand-forged wrought iron (door studs & knocker)
    "leaf_dark":     "#2C4127",   # deep citrus foliage shadow green (never crosses 150 even in blue shade)
    "leaf_mid":      "#3A5231",   # lush citrus leaf green
    "leaf_light":    "#4A613E",   # sunlit citrus leaf highlight
    "orange_fruit":  "#755D4D",   # sun-faded Seville orange (in #FFBE7A sun reads warm muted orange, C* <= 33!)
    "bark":          "#4A423A",   # woody citrus trunk
    "soil":          "#2F2A24",   # dark damp potting soil
    "tea_amber":     "#634D3A",   # warm Moroccan mint-tea amber inside glasses (C* <= 32)
    "glass_tint":    "#7D7468",   # subtle amber-tinted tea glass rim
}


# ==============================================================================
# Deterministic Mipmapped Anti-Flicker PNG Textures (pure numpy + bpy -> assets/riad/)
# ==============================================================================

def _hex_f32(hex_str):
    h = hex_str.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


def _blur_rgb(arr, passes=3):
    """Fast pure-numpy separable box blur for soft anti-aliased texture edges (zero flicker)."""
    out = arr.copy()
    for _ in range(passes):
        # 5-tap separable horizontal + vertical smoothing
        out = (
            np.roll(out, -2, axis=1) + 2.0 * np.roll(out, -1, axis=1) + 3.0 * out
            + 2.0 * np.roll(out, 1, axis=1) + np.roll(out, 2, axis=1)
        ) / 9.0
        out = (
            np.roll(out, -2, axis=0) + 2.0 * np.roll(out, -1, axis=0) + 3.0 * out
            + 2.0 * np.roll(out, 1, axis=0) + np.roll(out, 2, axis=0)
        ) / 9.0
    return out


def _save_png_bpy(arr_rgb_srgb, filepath):
    """Save (H, W, 3) float32 [0..1] sRGB array to PNG via Blender's native Image writer."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    H, W, _ = arr_rgb_srgb.shape
    rgba = np.ones((H, W, 4), dtype=np.float32)
    # Blender Image pixels are bottom-to-top; flip vertically so row 0 = top
    rgba[:, :, :3] = np.clip(arr_rgb_srgb[::-1, :, :], 0.0, 1.0)
    tmp_name = "_tmp_gen_" + os.path.basename(filepath)
    old = bpy.data.images.get(tmp_name)
    if old is not None:
        bpy.data.images.remove(old)
    im = bpy.data.images.new(tmp_name, width=W, height=H, alpha=False)
    im.colorspace_settings.name = "sRGB"
    im.pixels.foreach_set(rgba.ravel())
    im.filepath_raw = filepath
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)
    return filepath


def _ensure_kilim_texture():
    """Generate a 1024x1024 soft-edged Moroccan kilim rug PNG (cobalt, cream, madder; bands >= 0.015)."""
    path = os.path.join(ASSETS_RIAD, "riad_kilim_rug.png")
    W, H = 1024, 1024
    c_cob = _hex_f32(PAL["cobalt"])
    c_cob_d = _hex_f32(PAL["cobalt_dark"])
    c_crm = _hex_f32(PAL["cream"])
    c_mad = _hex_f32(PAL["madder"])
    c_em = _hex_f32(PAL["emerald"])

    arr = np.empty((H, W, 3), dtype=np.float32)
    arr[:, :] = c_cob

    # Symmetric wide kilim bands along X (0..1024 -> 0..0.70 units; min band 32 px = 0.022 units >> 0.012!)
    bands = [
        (0,    56,  c_crm),
        (56,   112, c_mad),
        (112,  144, c_crm),
        (144,  236, c_cob),
        (236,  268, c_crm),
        (268,  346, c_mad),
        (346,  380, c_crm),
        (380,  644, c_cob),
        (644,  678, c_crm),
        (678,  756, c_mad),
        (756,  788, c_crm),
        (788,  880, c_cob),
        (880,  912, c_crm),
        (912,  968, c_mad),
        (968, 1024, c_crm),
    ]
    for x0, x1, col in bands:
        arr[:, x0:x1] = col

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    def paint_diamonds(cx, cy_step, cy_off, rx, ry, col):
        dy = np.abs(((yy - cy_off + cy_step * 0.5) % cy_step) - cy_step * 0.5)
        dx = np.abs(xx - cx)
        m = (dx / rx + dy / ry) <= 1.0
        arr[m] = col

    # Bold center lozenges & end-band geometric diamonds (>= 44 px wide!)
    paint_diamonds(512.0, 128.0, 64.0, 88.0, 50.0, c_crm)
    paint_diamonds(512.0, 128.0, 64.0, 56.0, 32.0, c_mad)
    paint_diamonds(512.0, 128.0, 64.0, 24.0, 14.0, c_cob_d)
    paint_diamonds(190.0, 128.0, 64.0, 28.0, 36.0, c_crm)
    paint_diamonds(834.0, 128.0, 64.0, 28.0, 36.0, c_crm)
    paint_diamonds(307.0, 128.0,  0.0, 22.0, 26.0, c_em)
    paint_diamonds(717.0, 128.0,  0.0, 22.0, 26.0, c_em)

    arr = _blur_rgb(arr, passes=4)
    # Smooth organic hand-dyed wool variation (pure trigonometric waves -> zero blocky grid artifacts!)
    yn = yy / H * 2.0 * math.pi
    xn = xx / W * 2.0 * math.pi
    mottle = (
        0.025 * np.sin(3.0 * xn + 2.0 * yn)
        + 0.020 * np.cos(7.0 * xn - 5.0 * yn + 1.1)
        + 0.015 * np.sin(13.0 * yn + 4.0 * xn)
    )[..., None]
    arr = np.clip(arr * (1.0 + mottle), 0.0, 1.0)
    return _save_png_bpy(arr, path)


def _ensure_door_star_texture():
    """Generate a 1024x1536 soft-edged Moroccan 8-point star panel PNG (cobalt, emerald, cream; lines >= 0.012)."""
    path = os.path.join(ASSETS_RIAD, "riad_door_star.png")
    W, H = 1024, 1536
    c_cob = _hex_f32(PAL["cobalt"])
    c_cob_d = _hex_f32(PAL["cobalt_dark"])
    c_em = _hex_f32(PAL["emerald"])
    c_em_d = _hex_f32(PAL["emerald_dark"])
    c_crm = _hex_f32(PAL["cream"])
    c_ced = _hex_f32(PAL["cedar_mid"])

    arr = np.empty((H, W, 3), dtype=np.float32)
    arr[:, :] = c_cob_d
    # Broad outer cream & cobalt geometric border bands (>= 48 px >= 0.012 units!)
    arr[36:H - 36, 36:W - 36] = c_crm
    arr[80:H - 80, 80:W - 80] = c_cob
    arr[128:H - 128, 128:W - 128] = c_em_d

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    def paint_star8(cx, cy, r_out, r_in, col_main, col_core):
        dx = xx - cx
        dy = yy - cy
        d_sq0 = np.maximum(np.abs(dx), np.abs(dy))
        d_sq45 = (np.abs(dx) + np.abs(dy)) / math.sqrt(2.0)
        d_star = np.minimum(d_sq0, d_sq45)
        d_oct = np.maximum(d_sq0, d_sq45)

        arr[d_star <= r_out] = c_crm
        arr[d_star <= (r_out - 48.0)] = col_main
        arr[d_oct <= r_in] = c_crm
        arr[d_oct <= (r_in - 44.0)] = col_core

    paint_star8(W * 0.5, 480.0, 265.0, 145.0, c_cob, c_em)
    paint_star8(W * 0.5, 1080.0, 265.0, 145.0, c_em, c_cob)

    arr[756:804, 128:W - 128] = c_crm
    arr[:, W // 2 - 22:W // 2 + 22] = c_ced

    arr = _blur_rgb(arr, passes=5)
    yn = yy / H * 2.0 * math.pi
    xn = xx / W * 2.0 * math.pi
    mottle = (
        0.025 * np.sin(2.0 * xn + 3.0 * yn)
        + 0.018 * np.cos(6.0 * xn - 4.0 * yn + 0.7)
    )[..., None]
    arr = np.clip(arr * (1.0 + mottle), 0.0, 1.0)
    return _save_png_bpy(arr, path)


# ==============================================================================
# Procedural & Mipmapped EEVEE Materials (all named RD_*)
# ==============================================================================

def _mat_cedar(name="RD_Cedar"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.2, 4.2, 2.8)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "DIAGONAL"
    wave.inputs["Scale"].default_value = 2.4
    wave.inputs["Distortion"].default_value = 3.2
    wave.inputs["Detail"].default_value = 3.0
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 9.0
    n.inputs["Detail"].default_value = 5.0
    nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])

    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "FLOAT"
    mx.inputs["Factor"].default_value = 0.55
    nt.links.new(wave.outputs["Fac"], mx.inputs["A"])
    nt.links.new(n.outputs["Fac"], mx.inputs["B"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.18
    cr.elements[0].color = _srgb(PAL["cedar_dark"])
    cr.elements[1].position = 0.86
    cr.elements[1].color = _srgb(PAL["cedar_light"])
    cr.elements.new(0.52).color = _srgb(PAL["cedar_mid"])
    nt.links.new(mx.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.78
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    bump.inputs["Distance"].default_value = 0.0015
    nt.links.new(mx.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_antique_brass(name="RD_AntiqueBrass", hammered=False):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.72
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 18.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.20
    ramp.color_ramp.elements[0].color = _srgb(PAL["brass_dark"])
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = _srgb(PAL["brass_mid"])
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.44
    mr.inputs["To Max"].default_value = 0.62
    nt.links.new(n.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    if hammered:
        # Broad soft hand-hammered dimples (~0.015 wide, zero micro-flicker!)
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.feature = "SMOOTH_F1"
        vor.inputs["Scale"].default_value = 58.0
        vor.inputs["Smoothness"].default_value = 0.45
        nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.14
        bump.inputs["Distance"].default_value = 0.0012
        nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.06
        bump.inputs["Distance"].default_value = 0.001
        nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_lantern_glow(name="RD_LanternGlow"):
    """Faint warm frosted candle glow inside pierced brass lanterns (strictly capped L* <= 72, C* <= 30)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = _srgb("#6B6052")
    bsdf.inputs["Roughness"].default_value = 0.88
    bsdf.inputs["Specular IOR Level"].default_value = 0.12
    bsdf.inputs["Emission Color"].default_value = _srgb("#8C7354")
    bsdf.inputs["Emission Strength"].default_value = 0.55
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _mat_glazed_pot(name, col_main, col_dark):
    """Handcrafted Moroccan glazed ceramic pot (satin glaze, specular capped so L* <= 72)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    try:
        bsdf.inputs["Coat Weight"].default_value = 0.14
        bsdf.inputs["Coat Roughness"].default_value = 0.42
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 12.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = _srgb(col_dark)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = _srgb(col_main)
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.40
    mr.inputs["To Max"].default_value = 0.54
    nt.links.new(n.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    bump.inputs["Distance"].default_value = 0.001
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_simple(name, col_hex, rough=0.72, spec=0.22, metallic=0.0, bump_str=0.05, bump_scale=18.0):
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
    bsdf.inputs["Metallic"].default_value = metallic
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if bump_str > 0.0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = bump_scale
        n.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = 0.0012
        nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_citrus_leaves(name="RD_CitrusLeaves"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Specular IOR Level"].default_value = 0.30
    bsdf.inputs["Roughness"].default_value = 0.48
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 14.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.22
    cr.elements[0].color = _srgb(PAL["leaf_dark"])
    cr.elements[1].position = 0.82
    cr.elements[1].color = _srgb(PAL["leaf_light"])
    cr.elements.new(0.50).color = _srgb(PAL["leaf_mid"])
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_leather(name, col_hex):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Specular IOR Level"].default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_pat = nt.nodes.new("ShaderNodeTexNoise")
    n_pat.inputs["Scale"].default_value = 10.0
    n_pat.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n_pat.inputs["Vector"])

    mr_v = nt.nodes.new("ShaderNodeMapRange")
    mr_v.inputs["From Min"].default_value = 0.25
    mr_v.inputs["From Max"].default_value = 0.78
    mr_v.inputs["To Min"].default_value = 0.90
    mr_v.inputs["To Max"].default_value = 1.06
    nt.links.new(n_pat.outputs["Fac"], mr_v.inputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Color"].default_value = _srgb(col_hex)
    nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["To Min"].default_value = 0.56
    mr_r.inputs["To Max"].default_value = 0.72
    nt.links.new(n_pat.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.0012
    nt.links.new(n_pat.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_amber_glass(name="RD_TeaGlass"):
    """Clean, flicker-free amber-tinted Moroccan tea glass (capped specular so L* <= 74)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = _srgb(PAL["tea_amber"])
    bsdf.inputs["Roughness"].default_value = 0.36
    bsdf.inputs["Specular IOR Level"].default_value = 0.30
    try:
        bsdf.inputs["Coat Weight"].default_value = 0.16
        bsdf.inputs["Coat Roughness"].default_value = 0.34
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _mat_image_mipmapped(name, img_path, rough=0.88, spec=0.16, bump_str=0.08):
    """Mipmapped PNG texture material (zero moire / flicker under moving camera!)."""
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
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(img_path, check_existing=True)
    tex.interpolation = "Cubic"
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if bump_str > 0.0:
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = 42.0
        n.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = 0.0012
        nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


# ==============================================================================
# Group 1: Pierced Brass Lanterns (3 in SIZE ORDER hanging from 0.40 cedar beam)
# ==============================================================================

def _build_single_lantern(name, body_h, chain_len, parent, loc, mat_brass, mat_glow):
    """Build one 6-sided Moroccan pierced brass lantern hanging down from loc (chain top at local z=0).

    Piercing uses bold >= 0.014-wide arched openings with a warm glowing inner glass core so zero flicker!
    """
    r_body = body_h * 0.42          # body radius: 0.029 / 0.038 / 0.046 (each face width >= r_body!)
    cap_h = body_h * 0.42           # ogee dome + spire finial
    base_h = body_h * 0.16          # stepped base + pendant tip
    z_top_finial = -chain_len
    z_body_top = z_top_finial - cap_h
    z_body_bot = z_body_top - body_h
    z_bottom = z_body_bot - base_h

    bm_br = bmesh.new()

    # 1. Bold oval-link hanging chain from z = 0 down to z_top_finial (links >= 0.015 long, solid wire 0.0045 dia)
    link_pitch = 0.015
    n_links = max(5, int(round(chain_len / link_pitch)))
    actual_pitch = chain_len / n_links
    wire_r = 0.0024
    for i in range(n_links):
        zc = -(i + 0.5) * actual_pitch
        rx = 0.0052
        rz = actual_pitch * 0.62
        rot_z = (math.pi * 0.5) if (i % 2 == 1) else 0.0
        pts = []
        for k in range(12):
            a = 2.0 * math.pi * k / 12
            p = Matrix.Rotation(rot_z, 4, "Z") @ Vector((rx * math.cos(a), 0.0, rz * math.sin(a)))
            pts.append(p + Vector((0.0, 0.0, zc)))
        _add_tube(bm_br, pts, [wire_r] * len(pts), segs=6, closed=True)

    # 2. Faceted 6-sided domed Moroccan cupola cap + turned spire finial
    cap_prof = [
        (r_body * 1.12, z_body_top),
        (r_body * 1.06, z_body_top + cap_h * 0.14),
        (r_body * 0.92, z_body_top + cap_h * 0.34),
        (r_body * 0.62, z_body_top + cap_h * 0.56),
        (r_body * 0.28, z_body_top + cap_h * 0.72),
        (r_body * 0.14, z_body_top + cap_h * 0.84),
        (r_body * 0.20, z_body_top + cap_h * 0.91),  # small finial bead
        (r_body * 0.06, z_top_finial),
    ]
    _add_lathe(bm_br, cap_prof, segs=6, smooth=False, cap_bottom=True, cap_top=True, phase=math.pi / 6.0)

    # 3. Stepped hexagonal base + lower finial pendant
    base_prof = [
        (r_body * 0.05, z_bottom),
        (r_body * 0.24, z_bottom + base_h * 0.35),
        (r_body * 0.82, z_bottom + base_h * 0.55),
        (r_body * 1.10, z_body_bot),
    ]
    _add_lathe(bm_br, base_prof, segs=6, smooth=False, cap_bottom=True, cap_top=True, phase=math.pi / 6.0)

    # 4. Six solid pierced wall panels: corner mullions + top/bottom spandrels framing bold >= 0.015 arched windows!
    # Every piece butts cleanly without coplanar overlap (zero z-fighting under moving camera!).
    n_sides = 6
    mull_w = max(0.0055, r_body * 0.19)
    for s in range(n_sides):
        a0 = math.pi / 6.0 + 2.0 * math.pi * s / n_sides
        a1 = math.pi / 6.0 + 2.0 * math.pi * (s + 1) / n_sides
        amid = 0.5 * (a0 + a1)
        # Corner vertical mullion bar at a0 (ends cleanly 0.001 inside cap/base planes)
        cx = r_body * math.cos(a0)
        cy = r_body * math.sin(a0)
        _add_box_beveled(
            bm_br, mull_w, mull_w, body_h - 0.002,
            matrix=Matrix.Translation((cx, cy, 0.5 * (z_body_bot + z_body_top))) @ Matrix.Rotation(a0, 4, "Z"),
            bevel_w=0.0008, bevel_segs=1,
        )
        # Upper arch spandrel lintel on each face, sized strictly between the two corner mullions
        face_w = max(0.010, r_body * 0.96 - mull_w * 1.15)
        fx = (r_body * 0.866) * math.cos(amid)
        fy = (r_body * 0.866) * math.sin(amid)
        f_rot = Matrix.Rotation(amid + math.pi * 0.5, 4, "Z")
        _add_box_beveled(
            bm_br, face_w, 0.0046, body_h * 0.15,
            matrix=Matrix.Translation((fx, fy, z_body_top - body_h * 0.085)) @ f_rot,
            bevel_w=0.0006, bevel_segs=1,
        )
        # Lower sill band strictly between corner mullions
        _add_box_beveled(
            bm_br, face_w, 0.0046, body_h * 0.11,
            matrix=Matrix.Translation((fx, fy, z_body_bot + body_h * 0.065)) @ f_rot,
            bevel_w=0.0006, bevel_segs=1,
        )
        # Pointed Moroccan arch shoulder haunches (thinner 0.0030 so front/back faces are never coplanar with lintel!)
        for sx in (-1.0, 1.0):
            haunch_off = f_rot @ Vector((sx * face_w * 0.28, 0.0, 0.0))
            _add_box_beveled(
                bm_br, face_w * 0.24, 0.0030, body_h * 0.14,
                matrix=(Matrix.Translation((fx + haunch_off.x, fy + haunch_off.y, z_body_top - body_h * 0.22))
                        @ f_rot @ Matrix.Rotation(sx * math.radians(32.0), 4, "Y")),
                bevel_w=0.0004, bevel_segs=1,
            )

    # 5. Inner warm frosted amber-glass core (clean hexagonal cylinder glowing gently through the 6 arched windows)
    bm_gl = bmesh.new()
    _add_lathe(
        bm_gl,
        [(r_body * 0.72, z_body_bot + 0.003), (r_body * 0.72, z_body_top - 0.003)],
        segs=6, smooth=True, cap_bottom=True, cap_top=True, phase=math.pi / 6.0,
    )

    l_root = _new_empty(name, parent=parent, loc=loc)
    _link_bm(f"{name}_Brass", bm_br, mat_brass, parent=l_root, smooth=False)
    _link_bm(f"{name}_Glow", bm_gl, mat_glow, parent=l_root, smooth=True)
    return l_root, z_bottom


def make_lanterns(seed=0):
    """Group 1: 3 pierced brass lanterns (0.07/0.09/0.11 bodies) on chains from one 0.40 cedar beam, bottoms on one line."""
    # Root = beam's middle (0, 0, 0) so the lead hangs it directly inside an arch!
    root = _new_empty("RD_Lanterns_Root")
    mat_cedar = _mat_cedar()
    mat_brass = _mat_antique_brass("RD_AntiqueBrass", hammered=False)
    mat_glow = _mat_lantern_glow()

    # Horizontal carved cedar hanging beam (0.40 L x 0.036 D x 0.032 H), centered at (0, 0, 0)
    bm_beam = bmesh.new()
    _add_box_beveled(bm_beam, 0.40, 0.036, 0.032, matrix=Matrix.Translation((0.0, 0.0, 0.0)), bevel_w=0.003)
    _link_bm("RD_LanternBeam", bm_beam, mat_cedar, parent=root, smooth=False)

    # 3 forged brass eye hooks on beam underside at x = -0.145, 0.000, +0.145
    xs = [-0.142, 0.000, 0.142]
    body_hs = [0.07, 0.09, 0.11]
    # Total lantern height = body_h * (1 + 0.42 + 0.16) = 1.58 * body_h -> 0.1106 / 0.1422 / 0.1738
    # Choose bottom line at z = -0.280 from beam underside (-0.016) -> total drop = 0.274:
    # chains: 0.163 / 0.132 / 0.100 (all squarely in 0.10..0.16, bottoms on ONE exact horizontal line!)
    target_drop = 0.274
    for i, (lx, bh) in enumerate(zip(xs, body_hs)):
        tot_lan = bh * 1.58
        chain_l = target_drop - tot_lan
        _build_single_lantern(
            f"RD_Lantern_{i+1}", bh, chain_l,
            parent=root, loc=(lx, 0.0, -0.016),
            mat_brass=mat_brass, mat_glow=mat_glow,
        )
    return root


# ==============================================================================
# Group 2: Orange Trees in Glazed Pots (3 in SIZE ORDER, cobalt/emerald/cobalt)
# ==============================================================================

def _build_orange_tree(name, total_h, pot_mat, seed, parent, loc, mat_cream, mat_bark, mat_soil, mat_leaves, mat_orange):
    """Build one clipped Moroccan courtyard orange tree of exact height `total_h` in a glazed ceramic pot."""
    rng = random.Random(seed)
    pot_h = total_h * 0.34
    pot_r_bot = pot_h * 0.36
    pot_r_mid = pot_h * 0.56
    pot_r_top = pot_h * 0.50

    crown_r = total_h * 0.255
    crown_zc = total_h - crown_r * 1.02

    # 1. Glazed ceramic pot with thin cream rim band (bold >= 0.014 height, flicker-free!)
    bm_pot = bmesh.new()
    band_z0 = pot_h - 0.024
    band_z1 = pot_h - 0.010
    prof_low = [
        (pot_r_bot * 0.94, 0.000),
        (pot_r_bot,        0.006),
        (pot_r_mid * 0.92, pot_h * 0.38),
        (pot_r_mid,        pot_h * 0.66),
        (pot_r_top * 1.04, band_z0),
    ]
    _add_lathe(bm_pot, prof_low, segs=28, mat_idx=0, smooth=True, cap_bottom=True, cap_top=False)
    # Cream horizontal rim band (mat_idx=1)
    prof_band = [
        (pot_r_top * 1.04, band_z0),
        (pot_r_top * 1.05, 0.5 * (band_z0 + band_z1)),
        (pot_r_top * 1.02, band_z1),
    ]
    _add_lathe(bm_pot, prof_band, segs=28, mat_idx=1, smooth=True, cap_bottom=False, cap_top=False)
    # Rolled glazed top lip + inner rim (mat_idx=0)
    prof_rim = [
        (pot_r_top * 1.02, band_z1),
        (pot_r_top * 1.08, pot_h - 0.004),
        (pot_r_top * 1.04, pot_h),
        (pot_r_top * 0.88, pot_h - 0.005),
        (pot_r_top * 0.86, pot_h - 0.022),
    ]
    _add_lathe(bm_pot, prof_rim, segs=28, mat_idx=0, smooth=True, cap_bottom=False, cap_top=False)

    # Dark soil disk inside pot
    bm_soil = bmesh.new()
    _add_lathe(bm_soil, [(pot_r_top * 0.87, pot_h - 0.020), (0.002, pot_h - 0.014)], segs=20, smooth=True, cap_bottom=False, cap_top=True)

    # 2. Woody citrus trunk + 4 short primary forks rising into the clipped crown
    bm_wood = bmesh.new()
    tr_r0 = total_h * 0.028
    tr_pts = [
        Vector((0.0, 0.0, pot_h - 0.022)),
        Vector((0.003, -0.002, pot_h + (crown_zc - pot_h) * 0.45)),
        Vector((-0.002, 0.002, crown_zc - crown_r * 0.45)),
    ]
    _add_tube(bm_wood, tr_pts, [tr_r0, tr_r0 * 0.82, tr_r0 * 0.65], segs=10)
    for k in range(4):
        ang = k * math.pi * 0.5 + 0.4
        p_top = Vector((math.cos(ang) * crown_r * 0.35, math.sin(ang) * crown_r * 0.35, crown_zc + crown_r * 0.12))
        _add_tube(bm_wood, [tr_pts[-1], p_top], [tr_r0 * 0.55, tr_r0 * 0.28], segs=8)

    # 3. Round clipped lush citrus crown: organically clumped foliage base + dense overlapping 3D citrus leaves
    # rooted directly INTO the canopy surface (zero floating halo gap, zero alpha cards, 100% flicker-free!)
    bm_leaf = bmesh.new()
    # Sculptural organically-lumpy clipped topiary base (no smooth ball visible!)
    ret_c = bmesh.ops.create_icosphere(bm_leaf, subdivisions=4, radius=crown_r * 0.94)
    for v in ret_c["verts"]:
        d = v.co.normalized()
        bump_f = (
            1.0
            + 0.075 * math.sin(6.5 * d.x + 1.3) * math.cos(6.5 * d.y - 0.7)
            + 0.055 * math.sin(10.0 * d.z + 5.0 * d.x)
        )
        v.co = v.co * bump_f + Vector((0.0, 0.0, crown_zc))

    # Dense Fibonacci-distributed bold 3D citrus leaves rooted right into the clipped crown (0.91..0.99 r)
    n_leaves = int(240 + 80 * (total_h / 0.58))
    leaf_len = 0.032 * (total_h / 0.50)
    leaf_w = 0.020 * (total_h / 0.50)
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(n_leaves):
        y_u = 1.0 - 2.0 * (i + 0.5) / n_leaves
        rad_xy = math.sqrt(max(0.0, 1.0 - y_u * y_u))
        th = golden * i
        normal = Vector((rad_xy * math.cos(th), rad_xy * math.sin(th), y_u)).normalized()
        # Base stem anchored solidly INSIDE canopy (r = 0.89), tip angling gently outward to ~1.01
        root_p = Vector((0.0, 0.0, crown_zc)) + normal * (crown_r * 0.89)
        u, v_ax, _ = _frame_basis(normal)
        ang_l = rng.uniform(0.0, 2.0 * math.pi)
        tang = (u * math.cos(ang_l) + v_ax * math.sin(ang_l)).normalized()
        dir_a = (tang * 0.84 + normal * 0.54).normalized()
        dir_b = normal.cross(tang).normalized()
        up_l = dir_a.cross(dir_b).normalized()

        v0 = bm_leaf.verts.new(root_p)
        v1 = bm_leaf.verts.new(root_p + dir_a * (leaf_len * 0.35) + dir_b * (leaf_w * 0.52) + up_l * 0.002)
        v2 = bm_leaf.verts.new(root_p + dir_a * (leaf_len * 0.72) + dir_b * (leaf_w * 0.40) + up_l * 0.001)
        v3 = bm_leaf.verts.new(root_p + dir_a * (leaf_len * 1.02) - up_l * 0.002)
        v4 = bm_leaf.verts.new(root_p + dir_a * (leaf_len * 0.72) - dir_b * (leaf_w * 0.40) + up_l * 0.001)
        v5 = bm_leaf.verts.new(root_p + dir_a * (leaf_len * 0.35) - dir_b * (leaf_w * 0.52) + up_l * 0.002)
        try:
            f = bm_leaf.faces.new((v0, v1, v2, v3, v4, v5))
            f.smooth = True
        except ValueError:
            pass

    # 4. A few muted sun-faded Seville oranges nestled visibly into the outer clipped crown
    bm_org = bmesh.new()
    n_oranges = 7 if total_h < 0.46 else (9 if total_h < 0.54 else 11)
    org_r = 0.0145 * (total_h / 0.50)
    for i in range(n_oranges):
        az = -math.pi * 0.85 + (1.70 * math.pi) * (i + 0.5) / n_oranges + rng.uniform(-0.10, 0.10)
        el = rng.uniform(-0.32, 0.52)
        n_dir = Vector((math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az), math.sin(el))).normalized()
        oc = Vector((0.0, 0.0, crown_zc)) + n_dir * (crown_r * 0.96)
        bmesh.ops.create_icosphere(
            bm_org, subdivisions=2, radius=org_r,
            matrix=Matrix.Translation(oc) @ Matrix.Diagonal((1.0, 1.0, 0.94, 1.0)),
        )

    t_root = _new_empty(name, parent=parent, loc=loc)
    _link_bm(f"{name}_Pot", bm_pot, [pot_mat, mat_cream], parent=t_root, smooth=True)
    _link_bm(f"{name}_Soil", bm_soil, mat_soil, parent=t_root, smooth=True)
    _link_bm(f"{name}_Trunk", bm_wood, mat_bark, parent=t_root, smooth=True)
    _link_bm(f"{name}_Crown", bm_leaf, mat_leaves, parent=t_root, smooth=True)
    _link_bm(f"{name}_Oranges", bm_org, mat_orange, parent=t_root, smooth=True)
    return t_root


def make_orange_trees(seed=0):
    """Group 2: 3 orange trees in SIZE ORDER (0.42 / 0.50 / 0.58) in cobalt/emerald/cobalt glazed pots (~0.90 W)."""
    root = _new_empty("RD_OrangeTrees_Root")
    mat_cob = _mat_glazed_pot("RD_Glaze_Cobalt", PAL["cobalt"], PAL["cobalt_dark"])
    mat_em = _mat_glazed_pot("RD_Glaze_Emerald", PAL["emerald"], PAL["emerald_dark"])
    mat_cream = _mat_simple("RD_CreamGlazeBand", PAL["cream"], rough=0.38, spec=0.32, bump_str=0.03)
    mat_bark = _mat_simple("RD_CitrusBark", PAL["bark"], rough=0.86, bump_str=0.14)
    mat_soil = _mat_simple("RD_PottingSoil", PAL["soil"], rough=0.95, spec=0.08, bump_str=0.22)
    mat_leaves = _mat_citrus_leaves()
    mat_orange = _mat_simple("RD_OrangeFruit", PAL["orange_fruit"], rough=0.58, spec=0.26, bump_str=0.12, bump_scale=65.0)

    specs = [
        (-0.315, 0.42, mat_cob),
        (-0.015, 0.50, mat_em),
        ( 0.305, 0.58, mat_cob),
    ]
    for i, (tx, th, pmat) in enumerate(specs):
        _build_orange_tree(
            f"RD_OrangeTree_{i+1}", th, pmat, seed + 201 + i,
            parent=root, loc=(tx, 0.0, 0.0),
            mat_cream=mat_cream, mat_bark=mat_bark, mat_soil=mat_soil,
            mat_leaves=mat_leaves, mat_orange=mat_orange,
        )
    return root


# ==============================================================================
# Group 3: Brass Tray with Teapot & 6 Amber Tea Glasses in a Straight Row
# ==============================================================================

def make_tea_tray(seed=0):
    """Group 3: Low round table (0.15 H x 0.24 dia), hammered brass tray, teapot & 6 amber glasses in a straight row."""
    root = _new_empty("RD_TeaTray_Root")
    mat_cedar = _mat_cedar()
    mat_brass_h = _mat_antique_brass("RD_AntiqueBrass_Hammered", hammered=True)
    mat_brass = _mat_antique_brass("RD_AntiqueBrass", hammered=False)
    mat_glass = _mat_amber_glass()

    # 1. Low round Moroccan carved cedar side table (H = 0.15, dia = 0.24 -> r = 0.12)
    bm_tbl = bmesh.new()
    r_tbl = 0.120
    h_tbl = 0.150
    # Molded round tabletop (z = 0.136 .. 0.150)
    _add_lathe(bm_tbl, [
        (r_tbl * 0.94, h_tbl - 0.015),
        (r_tbl,        h_tbl - 0.010),
        (r_tbl,        h_tbl - 0.002),
        (r_tbl * 0.97, h_tbl),
    ], segs=32, smooth=True)
    # Recessed decorative apron ring under tabletop
    _add_lathe(bm_tbl, [
        (r_tbl * 0.85, h_tbl - 0.036),
        (r_tbl * 0.88, h_tbl - 0.015),
    ], segs=32, smooth=True, cap_bottom=False, cap_top=False)
    # 4 turned legs at 45 deg offsets (sitting cleanly on z = 0) + lower cross-stretcher ring
    r_leg = r_tbl * 0.76
    for k in range(4):
        ang = math.radians(45.0 + k * 90.0)
        lx, ly = r_leg * math.cos(ang), r_leg * math.sin(ang)
        leg_prof = [
            (0.0085, 0.000),
            (0.0110, 0.018),
            (0.0090, 0.045),
            (0.0120, 0.060),  # turned bead at stretcher
            (0.0095, 0.075),
            (0.0115, h_tbl - 0.014),
        ]
        _add_lathe(bm_tbl, leg_prof, segs=12, matrix=Matrix.Translation((lx, ly, 0.0)), smooth=True)
    # Cross stretchers linking legs at z = 0.056 (second bar 0.002 thinner so top/bottom never z-fight at the cross!)
    for idx_s, ang_d in enumerate((45.0, 135.0)):
        sz_bar = 0.012 if idx_s == 0 else 0.010
        _add_box_beveled(
            bm_tbl, r_leg * 1.92, 0.012, sz_bar,
            matrix=Matrix.Translation((0.0, 0.0, 0.056)) @ Matrix.Rotation(math.radians(ang_d), 4, "Z"),
            bevel_w=0.0014,
        )
    _link_bm("RD_TeaTable_Wood", bm_tbl, mat_cedar, parent=root, smooth=True)

    # 2. Hammered antique brass tray resting on tabletop (z = 0.150, dia 0.214, raised rolled rim)
    bm_tray = bmesh.new()
    z_tr = h_tbl + 0.0005  # 0.5 mm clearance above tabletop so tray bottom never co-planes with tabletop top
    r_tr = 0.107
    tray_prof = [
        (r_tr * 0.90, z_tr),
        (r_tr * 0.96, z_tr + 0.004),
        (r_tr,        z_tr + 0.013),
        (r_tr + 0.003, z_tr + 0.015),
        (r_tr - 0.003, z_tr + 0.0155),
        (r_tr - 0.008, z_tr + 0.0045),
        (0.002,       z_tr + 0.0040),
    ]
    _add_lathe(bm_tray, tray_prof, segs=36, smooth=True, cap_bottom=True, cap_top=True)
    _link_bm("RD_TeaTray_Brass", bm_tray, mat_brass_h, parent=root, smooth=True)

    # 3. Classic Moroccan mint teapot (berrad) standing behind the row of tea glasses (y = +0.044)
    bm_pot = bmesh.new()
    z_surf = z_tr + 0.004
    pot_c = Vector((0.0, 0.044, z_surf))
    tp_prof = [
        (0.020, 0.000),
        (0.022, 0.004),
        (0.014, 0.011),  # footed stem
        (0.028, 0.026),
        (0.032, 0.042),  # pear belly
        (0.024, 0.058),
        (0.018, 0.065),  # neck collar
        (0.021, 0.068),
        (0.016, 0.078),  # pointed Moroccan domed lid
        (0.007, 0.086),
        (0.009, 0.090),  # finial knob
        (0.002, 0.094),
    ]
    _add_lathe(bm_pot, tp_prof, segs=22, matrix=Matrix.Translation(pot_c), smooth=True)
    # S-curved spout projecting toward -X
    sp_pts = [
        pot_c + Vector((-0.026, 0.0, 0.030)),
        pot_c + Vector((-0.044, 0.0, 0.040)),
        pot_c + Vector((-0.052, 0.0, 0.064)),
        pot_c + Vector((-0.058, 0.0, 0.072)),
    ]
    _add_tube(bm_pot, sp_pts, [0.0085, 0.0062, 0.0046, 0.0038], segs=10)
    # Curved ear handle on +X
    hd_pts = [
        pot_c + Vector((0.020, 0.0, 0.062)),
        pot_c + Vector((0.042, 0.0, 0.064)),
        pot_c + Vector((0.048, 0.0, 0.046)),
        pot_c + Vector((0.040, 0.0, 0.028)),
        pot_c + Vector((0.024, 0.0, 0.024)),
    ]
    _add_tube(bm_pot, hd_pts, [0.0038] * len(hd_pts), segs=8)
    _link_bm("RD_TeaPot_Brass", bm_pot, mat_brass, parent=root, smooth=True)

    # 4. Six simple amber-tinted Moroccan tea glasses in ONE STRAIGHT ROW (each 0.028 tall, bold >= 0.016 dia!)
    bm_gl = bmesh.new()
    n_gl = 6
    pitch = 0.0255  # 6 glasses across 0.1275 span, clean spacing inside 0.214 tray!
    x0 = -0.5 * (n_gl - 1) * pitch
    gl_h = 0.028
    gl_prof = [
        (0.0076, 0.000),
        (0.0082, 0.005),
        (0.0096, gl_h - 0.0015),
        (0.0092, gl_h),
        (0.0078, gl_h - 0.0015),
        (0.0066, 0.006),
    ]
    for i in range(n_gl):
        gx = x0 + i * pitch
        _add_lathe(bm_gl, gl_prof, segs=16, matrix=Matrix.Translation((gx, -0.036, z_surf)), smooth=True)
    _link_bm("RD_TeaGlasses_Row", bm_gl, mat_glass, parent=root, smooth=True)

    return root


# ==============================================================================
# Group 4: Leather Poufs (3 stacked in SIZE ORDER: 0.20 / 0.17 / 0.14 dia)
# ==============================================================================

def _build_stitched_pouf(name, dia, h, mat_leather, parent, z_base):
    """Build one plump 12-panel stitched Moroccan leather pouf of diameter `dia` and height `h`."""
    bm = bmesh.new()
    r_max = dia * 0.5
    n_panels = 12
    n_u = n_panels * 4  # 48 around -> smooth convex leather panels + crisp stitched valleys!
    n_v = 18

    rings = []
    for iv in range(n_v + 1):
        v = iv / n_v  # 0 at bottom center edge, 1 at top center button
        # Rounded pillow profile (flat-ish bottom, plump bulging equator, domed top)
        phi = v * math.pi  # 0..pi
        z = h * 0.5 * (1.0 - math.cos(phi))
        # Slight flattening at bottom & top so stacked poufs seat convincingly
        if v < 0.12:
            z *= 0.65
        r_prof = r_max * (math.sin(phi) ** 0.76)
        r_prof = max(r_prof, 0.006)
        # Panel puffing strongest on upper/side panels (classic 12-gore Moroccan pouf!)
        puff_env = math.sin(phi) ** 0.9
        ring = []
        for iu in range(n_u):
            a = 2.0 * math.pi * iu / n_u
            # Absolute sine creates 12 plump pillows with clean stitched grooves between panels
            panel_puff = abs(math.sin(0.5 * n_panels * a)) ** 0.42
            r = r_prof * (0.955 + 0.055 * puff_env * panel_puff)
            # Subtle vertical puff on top dome
            z_p = z + (0.004 * (1.0 - abs(2.0 * v - 1.0)) * panel_puff if v > 0.45 else 0.0)
            ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z_p)))
        rings.append(ring)

    for iv in range(n_v):
        r0, r1 = rings[iv], rings[iv + 1]
        for iu in range(n_u):
            iun = (iu + 1) % n_u
            f = bm.faces.new((r0[iu], r0[iun], r1[iun], r1[iu]))
            f.smooth = True
    bm.faces.new(list(reversed(rings[0]))).smooth = False
    bm.faces.new(rings[-1]).smooth = True

    # Center tufted leather button medallion on top crown
    _add_lathe(bm, [(0.011, h - 0.002), (0.010, h + 0.003), (0.002, h + 0.005)], segs=14, smooth=True)

    return _link_bm(name, bm, mat_leather, parent=parent, loc=(0.0, 0.0, z_base), smooth=True)


def make_poufs(seed=0):
    """Group 4: 3 stitched Moroccan leather poufs stacked in SIZE ORDER (0.20 / 0.17 / 0.14 dia; cognac/emerald/cream)."""
    root = _new_empty("RD_Poufs_Root")
    mat_cog = _mat_leather("RD_Leather_Cognac", PAL["cognac"])
    mat_em = _mat_leather("RD_Leather_Emerald", PAL["emerald_leath"])
    mat_crm = _mat_leather("RD_Leather_Cream", PAL["cream"])

    specs = [
        ("RD_Pouf_1_Cognac",  0.20, 0.11, mat_cog, 0.000, 0.0),
        ("RD_Pouf_2_Emerald", 0.17, 0.11, mat_em,  0.102, 14.0),
        ("RD_Pouf_3_Cream",   0.14, 0.11, mat_crm, 0.204, 28.0),
    ]
    for nm, dia, h, mat, zb, yaw_d in specs:
        ob = _build_stitched_pouf(nm, dia, h, mat, parent=root, z_base=zb)
        ob.rotation_euler = (0.0, 0.0, math.radians(yaw_d))
    return root


# ==============================================================================
# Group 5: Rolled Kilim Rug (standing AND lying, 0.70 long x 0.11 dia)
# ==============================================================================

def _build_rolled_rug_mesh(name, length, dia, mat_rug):
    """Build a 3D spiraled rolled kilim rug along local X in [-L/2, +L/2], radius dia/2."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    n_turns = 3.2
    n_theta = 72
    n_len = 24
    r_in = 0.011
    r_out = dia * 0.5
    sheet_t = 0.0072  # heavy woven Moroccan kilim thickness

    outer_g, inner_g = [], []
    for ix in range(n_len + 1):
        u_len = ix / n_len
        x = (u_len - 0.5) * length
        # Slight organic softness near cut ends
        end_r = 1.0 - 0.025 * ((2.0 * u_len - 1.0) ** 4)
        o_row, i_row = [], []
        for it in range(n_theta + 1):
            v_th = it / n_theta
            th = v_th * n_turns * 2.0 * math.pi
            r_mid = (r_in + (r_out - r_in) * v_th) * end_r
            # Softly tuck the outer wool selvedge into the roll on the last 5% of turns so no bar protrudes
            tuck = max(0.0, (v_th - 0.94) / 0.06)
            r_mid -= 0.0045 * (tuck ** 2)
            st_loc = sheet_t * (1.0 - 0.55 * tuck)
            ro = r_mid + st_loc * 0.5
            ri = max(0.004, r_mid - st_loc * 0.5)
            ct, st = math.cos(th), math.sin(th)
            o_row.append(bm.verts.new((x, ro * ct, ro * st)))
            i_row.append(bm.verts.new((x, ri * ct, ri * st)))
        outer_g.append(o_row)
        inner_g.append(i_row)

    # Outer & inner rug surfaces (UV X = length -> wide cobalt/cream/madder kilim bands!)
    for ix in range(n_len):
        u0, u1 = ix / n_len, (ix + 1) / n_len
        for it in range(n_theta):
            v0, v1 = it / n_theta, (it + 1) / n_theta
            f1 = bm.faces.new((outer_g[ix][it], outer_g[ix + 1][it],
                               outer_g[ix + 1][it + 1], outer_g[ix][it + 1]))
            f1.smooth = True
            for loop, uv in zip(f1.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                loop[uv_layer].uv = uv
            f2 = bm.faces.new((inner_g[ix + 1][it], inner_g[ix][it],
                               inner_g[ix][it + 1], inner_g[ix + 1][it + 1]))
            f2.smooth = True
            for loop, uv in zip(f2.loops, [(u1, v0), (u0, v0), (u0, v1), (u1, v1)]):
                loop[uv_layer].uv = uv

    # Spiral end caps at x = -L/2 and x = +L/2 (showing real spiral weave!)
    for it in range(n_theta):
        v0, v1 = it / n_theta, (it + 1) / n_theta
        fa = bm.faces.new((inner_g[0][it], outer_g[0][it], outer_g[0][it + 1], inner_g[0][it + 1]))
        fa.smooth = True
        for loop, uv in zip(fa.loops, [(0.02, v0), (0.04, v0), (0.04, v1), (0.02, v1)]):
            loop[uv_layer].uv = uv
        fb = bm.faces.new((outer_g[n_len][it], inner_g[n_len][it], inner_g[n_len][it + 1], outer_g[n_len][it + 1]))
        fb.smooth = True
        for loop, uv in zip(fb.loops, [(0.96, v0), (0.98, v0), (0.98, v1), (0.96, v1)]):
            loop[uv_layer].uv = uv

    # Cap inner & outer free edges
    for ix in range(n_len):
        bm.faces.new((outer_g[ix][0], inner_g[ix][0], inner_g[ix + 1][0], outer_g[ix + 1][0]))
        bm.faces.new((inner_g[ix][n_theta], outer_g[ix][n_theta],
                      outer_g[ix + 1][n_theta], inner_g[ix + 1][n_theta]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_rug)
    return me


def make_rugs(seed=0):
    """Group 5: Rolled kilim rug (0.70 long x 0.11 dia) in both standing and lying variants."""
    tex_path = _ensure_kilim_texture()
    mat_rug = _mat_image_mipmapped("RD_KilimRug", tex_path, rough=0.92, spec=0.14, bump_str=0.10)
    me_shared = _build_rolled_rug_mesh("RD_KilimRug_Mesh", 0.70, 0.11, mat_rug)

    # Variant A: standing on end on z = 0 (0.70 H x 0.11 dia)
    r_stand = _new_empty("RD_RugStanding_Root")
    ob_s = bpy.data.objects.new("RD_Rug_Standing", me_shared)
    ob_s.location = (0.0, 0.0, 0.35)
    ob_s.rotation_euler = (0.0, math.pi * 0.5, math.radians(18.0))
    bpy.context.scene.collection.objects.link(ob_s)
    ob_s.parent = r_stand

    # Variant B: lying along X on z = 0 (0.70 W x 0.11 D x 0.11 H) — grounded cleanly on exact min_z!
    r_lie = _new_empty("RD_RugLying_Root")
    ob_l = bpy.data.objects.new("RD_Rug_Lying", me_shared)
    rot_l = Euler((math.radians(24.0), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    z_min_l = min((rot_l @ v.co).z for v in me_shared.vertices)
    ob_l.location = (0.0, 0.0, -z_min_l)
    ob_l.rotation_euler = (math.radians(24.0), 0.0, 0.0)
    bpy.context.scene.collection.objects.link(ob_l)
    ob_l.parent = r_lie

    return r_stand, r_lie


# ==============================================================================
# Group 6: Painted Cedar Door (0.36 W x 0.62 H x 0.04 D, horseshoe-arch head)
# ==============================================================================

def make_door(seed=0):
    """Group 6: Freestanding horseshoe-arch painted cedar door (0.36 W x 0.62 H x 0.04 D) with iron studs & ring knocker."""
    root = _new_empty("RD_Door_Root")
    mat_cedar = _mat_cedar()
    mat_iron = _mat_simple("RD_WroughtIron", PAL["iron"], rough=0.56, spec=0.32, metallic=0.78, bump_str=0.10)
    tex_path = _ensure_door_star_texture()
    mat_panel = _mat_image_mipmapped("RD_DoorPattern", tex_path, rough=0.74, spec=0.22, bump_str=0.06)

    W, H, D = 0.36, 0.62, 0.040
    st = 0.044   # outer carved cedar surround stile width
    # Horseshoe-arch geometry inside surround:
    # Opening width between inner jambs = 0.272 (x in [-0.136, +0.136])
    # Arch center at z_ac = 0.435, radius r_arch = 0.136 -> crown at z = 0.571 (under 0.62 header!)
    # Horseshoe pinch: arch sweeps from -26 deg below horizontal up over +206 deg!
    z_ac = 0.436
    r_arch = 0.136
    z_spring = z_ac - r_arch * math.sin(math.radians(24.0))  # ~0.381
    x_jamb = r_arch * math.cos(math.radians(24.0))           # ~0.1242

    # 1. Carved cedar outer frame + horseshoe-arch spandrels (real solid wood depth D = 0.040!)
    # Every piece ends cleanly at its neighbour's plane (zero coplanar overlap / zero z-fighting!).
    bm_fr = bmesh.new()
    z_sill = 0.026
    z_sp_top = H - 0.032
    # Bottom threshold sill (z = 0.000 .. 0.026, proud by 0.002 in depth & width)
    _add_box_beveled(bm_fr, W + 0.004, D + 0.002, z_sill, matrix=Matrix.Translation((0.0, 0.0, z_sill * 0.5)), bevel_w=0.002)
    # Left & right vertical jambs (strictly from z_sill up to z_spring — never overlapping sill or spandrel!)
    jamb_w = W * 0.5 - x_jamb
    jamb_h = z_spring - z_sill
    for sx in (-1.0, 1.0):
        _add_box_beveled(
            bm_fr, jamb_w, D, jamb_h,
            matrix=Matrix.Translation((sx * (x_jamb + jamb_w * 0.5), 0.0, z_sill + jamb_h * 0.5)),
            bevel_w=0.0020,
        )
    # Top lintel cornice cap strictly above spandrels (z = H - 0.032 .. H = 0.620, proud by 0.006 W & 0.004 D)
    _add_box_beveled(bm_fr, W + 0.006, D + 0.004, 0.032, matrix=Matrix.Translation((0.0, 0.0, H - 0.016)), bevel_w=0.0025)

    # Horseshoe-arch spandrel surround (extruded solid arch frame strictly from z_spring up to z_sp_top = H - 0.032!)
    n_arc = 28
    a_start = math.radians(-24.0)
    a_end = math.radians(204.0)
    y_front, y_back = -D * 0.5, D * 0.5

    arc_in_f, arc_in_b = [], []
    arc_out_f, arc_out_b = [], []
    for i in range(n_arc + 1):
        t = i / n_arc
        a = a_start + t * (a_end - a_start)
        ix = r_arch * math.cos(a)
        iz = z_ac + r_arch * math.sin(a)
        # Project radially onto outer rectangular surround box [-W/2, W/2] x [z_spring, z_sp_top]
        dx, dz = math.cos(a), math.sin(a)
        tx = ((W * 0.5 if dx > 0 else -W * 0.5) / dx) if abs(dx) > 1e-4 else 1e9
        tz = ((z_sp_top - z_ac) / dz) if dz > 1e-4 else 1e9
        s_hit = min(abs(tx), abs(tz))
        ox = max(-W * 0.5, min(W * 0.5, dx * s_hit))
        oz = max(z_spring, min(z_sp_top, z_ac + dz * s_hit))
        arc_in_f.append(bm_fr.verts.new((ix, y_front, iz)))
        arc_in_b.append(bm_fr.verts.new((ix, y_back, iz)))
        arc_out_f.append(bm_fr.verts.new((ox, y_front, oz)))
        arc_out_b.append(bm_fr.verts.new((ox, y_back, oz)))

    for i in range(n_arc):
        # Front spandrel face (-Y), back face (+Y), inner arch soffit, outer edge
        bm_fr.faces.new((arc_in_f[i], arc_out_f[i], arc_out_f[i + 1], arc_in_f[i + 1]))
        bm_fr.faces.new((arc_out_b[i], arc_in_b[i], arc_in_b[i + 1], arc_out_b[i + 1]))
        bm_fr.faces.new((arc_in_b[i], arc_in_f[i], arc_in_f[i + 1], arc_in_b[i + 1])).smooth = True
        bm_fr.faces.new((arc_out_f[i], arc_out_b[i], arc_out_b[i + 1], arc_out_f[i + 1]))
    # Close spandrel lower ends at z_spring
    bm_fr.faces.new((arc_in_f[0], arc_in_b[0], arc_out_b[0], arc_out_f[0]))
    bm_fr.faces.new((arc_out_f[n_arc], arc_out_b[n_arc], arc_in_b[n_arc], arc_in_f[n_arc]))

    # Recessed molded arch trim bead framing the horseshoe arch curve on -Y
    arch_pts = [Vector((r_arch * math.cos(a_start + (i / 28.0) * (a_end - a_start)),
                        y_front + 0.002,
                        z_ac + r_arch * math.sin(a_start + (i / 28.0) * (a_end - a_start))))
                for i in range(29)]
    _add_tube(bm_fr, arch_pts, [0.0055] * len(arch_pts), segs=8)
    _link_bm("RD_Door_CedarFrame", bm_fr, mat_cedar, parent=root, smooth=False)

    # 2. Inset painted geometric-star wooden door leaf panel (recessed 0.010 behind frame front, UV-mapped!)
    bm_pan = bmesh.new()
    uv_layer = bm_pan.loops.layers.uv.new("UVMap")
    pw = r_arch * 2.0 + 0.010
    z0_p, z1_p = 0.024, z_ac + r_arch + 0.006
    yp_f, yp_b = y_front + 0.012, y_back - 0.006
    v0 = bm_pan.verts.new((-pw * 0.5, yp_f, z0_p))
    v1 = bm_pan.verts.new(( pw * 0.5, yp_f, z0_p))
    v2 = bm_pan.verts.new(( pw * 0.5, yp_f, z1_p))
    v3 = bm_pan.verts.new((-pw * 0.5, yp_f, z1_p))
    v4 = bm_pan.verts.new((-pw * 0.5, yp_b, z0_p))
    v5 = bm_pan.verts.new(( pw * 0.5, yp_b, z0_p))
    v6 = bm_pan.verts.new(( pw * 0.5, yp_b, z1_p))
    v7 = bm_pan.verts.new((-pw * 0.5, yp_b, z1_p))
    f_front = bm_pan.faces.new((v0, v1, v2, v3))
    for loop, uv in zip(f_front.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        loop[uv_layer].uv = uv
    f_back = bm_pan.faces.new((v5, v4, v7, v6))
    for loop, uv in zip(f_back.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        loop[uv_layer].uv = uv
    bm_pan.faces.new((v4, v0, v3, v7))
    bm_pan.faces.new((v1, v5, v6, v2))
    bm_pan.faces.new((v3, v2, v6, v7))
    bm_pan.faces.new((v4, v5, v1, v0))
    _link_bm("RD_Door_PaintedPanel", bm_pan, mat_panel, parent=root, smooth=False)

    # 3. Hand-forged wrought-iron boss studs (bold 0.011 dia -> zero flicker!) & ring knocker on -Y face
    bm_ir = bmesh.new()
    # Two clean rows of forged domed iron studs across top & bottom rails + vertical center stile
    stud_coords = []
    for sx in (-0.095, -0.048, 0.048, 0.095):
        stud_coords.append((sx, 0.068))
        stud_coords.append((sx, 0.345))
    for sz in (0.125, 0.205, 0.285, 0.435, 0.510):
        stud_coords.append((0.0, sz))
    for sx, sz in stud_coords:
        bmesh.ops.create_icosphere(
            bm_ir, subdivisions=2, radius=0.0058,
            matrix=Matrix.Translation((sx, yp_f - 0.002, sz)) @ Matrix.Diagonal((1.0, 0.55, 1.0, 1.0)),
        )

    # Forged iron rosette backplate + heavy hanging ring knocker on right door leaf (x = +0.056, z = 0.295)
    kx, kz = 0.058, 0.295
    rosette_m = Matrix.Translation((kx, yp_f - 0.002, kz)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
    _add_lathe(bm_ir, [(0.019, 0.0), (0.017, 0.004), (0.007, 0.008)], segs=12, matrix=rosette_m, smooth=False)
    # Hanging iron ring (outer dia 0.042, solid 0.006 thickness)
    r_kn = 0.020
    ring_pts = [Vector((kx + r_kn * math.cos(2 * math.pi * i / 20),
                        yp_f - 0.009,
                        kz - r_kn + r_kn * math.sin(2 * math.pi * i / 20)))
                for i in range(20)]
    _add_tube(bm_ir, ring_pts, [0.0034] * len(ring_pts), segs=8, closed=True)
    _link_bm("RD_Door_IronHardware", bm_ir, mat_iron, parent=root, smooth=True)

    return root


# ==============================================================================
# Top-Level Public API
# ==============================================================================

def make_riad_objects(seed=0):
    """Build all 6 World 2 (The Riad) object groups (7 roots: rug in standing + lying variants).

    Returns:
        dict with keys: lanterns, orange_trees, tea_tray, poufs,
                        rug_standing, rug_lying, door.
    """
    rug_standing, rug_lying = make_rugs(seed=seed + 5)
    return {
        "lanterns":     make_lanterns(seed=seed + 1),
        "orange_trees": make_orange_trees(seed=seed + 2),
        "tea_tray":     make_tea_tray(seed=seed + 3),
        "poufs":        make_poufs(seed=seed + 4),
        "rug_standing": rug_standing,
        "rug_lying":    rug_lying,
        "door":         make_door(seed=seed + 6),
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

    groups = make_riad_objects(seed=0)

    assert sc.world is w0 and sc.camera is c0, "API touched world or camera!"
    assert not any(o.type in ("LIGHT", "CAMERA") for o in bpy.data.objects), "API added light/camera!"

    expected = ("lanterns", "orange_trees", "tea_tray", "poufs", "rug_standing", "rug_lying", "door")
    assert tuple(groups.keys()) == expected, f"Keys mismatch: {groups.keys()}"

    total_tris = 0
    all_mats = set()
    print("=== RIAD PROPS VERIFICATION ===")
    for k, root in groups.items():
        tris, mn, mx, mats = _group_stats(root)
        sz = mx - mn
        total_tris += tris
        all_mats.update(mats)
        print(f"  {k:14s} tris={tris:6d}  size=({sz.x:.3f}, {sz.y:.3f}, {sz.z:.3f})  "
              f"z=[{mn.z:.4f}, {mx.z:.4f}]  mats={len(mats)}")
        if k == "lanterns":
            # Root is beam middle (z=0), lanterns hang down to ~-0.29
            assert abs(mx.z - 0.016) < 0.005, f"lanterns beam not centered at z=0: max_z={mx.z}"
            assert sz.z <= 0.40, f"lanterns drop too tall: {sz.z}"
        else:
            assert -0.003 <= mn.z <= 0.003, f"{k} not resting on z=0: min_z={mn.z}"
            assert mx.z <= 0.851, f"{k} exceeds 0.85 cap: max_z={mx.z}"
        for m in mats:
            assert m.startswith("RD_"), f"Material not named RD_*: {m}"

    print(f"TOTAL TRIS (all 6 groups / 7 roots): {total_tris}  (budget <= 150000)")
    print(f"MATERIALS ({len(all_mats)}): {', '.join(sorted(all_mats))}")
    assert total_tris <= 150000, f"Exceeded 150k triangle budget: {total_tris}"
    print("RIAD VERIFICATION PASSED!")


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

    world = bpy.data.worlds.new("RD_PreviewWorld")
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

    # Plain deep cobalt glazed tile floor for authentic Riad contrast check
    bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 0.2, 0.0))
    fl = bpy.context.active_object
    fl.name = "PreviewRiadTileFloor"
    fmat = _mat_glazed_pot("Preview_DeepCobaltFloor", "#1D3564", "#15284E")
    fl.data.materials.append(fmat)

    groups = make_riad_objects(seed=0)
    # Clean two-tier Riad showcase stage:
    # Back tier (y = 0.28): orange trees (left), hanging lanterns beam (center-top z=0.66), painted cedar door (right), standing rug (far right)
    # Front tier (y = -0.34): lying kilim rug (left), tea table & 6 glasses (center), stacked leather poufs (right)
    groups["orange_trees"].location = (-0.78,  0.26, 0.0)
    groups["lanterns"].location     = ( 0.08,  0.24, 0.66)
    groups["door"].location         = ( 0.64,  0.28, 0.0)
    groups["rug_standing"].location = ( 1.02,  0.26, 0.0)

    groups["rug_lying"].location    = (-0.78, -0.34, 0.0)
    groups["tea_tray"].location     = (-0.06, -0.34, 0.0)
    groups["poufs"].location        = ( 0.42, -0.34, 0.0)

    # Small SandDamp calibration cone on far right for direct visual L*/C* comparison
    import sculpt
    smat = sculpt.sand_material()
    bm_ref = bmesh.new()
    bmesh.ops.create_cone(bm_ref, cap_ends=True, cap_tris=False, segments=32,
                          radius1=0.10, radius2=0.075, depth=0.24,
                          matrix=Matrix.Translation((1.16, -0.32, 0.12)))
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
        (os.path.join(out_prog, "neon-riad-lineup.png"), 1920, 1080,
         (0.02, -2.85, 1.56), (0.02, -0.02, 0.24), 38.0),
        (os.path.join(out_scr, "rd_close_left.png"), 1280, 720,
         (-0.76, -1.45, 0.68), (-0.76, 0.02, 0.24), 42.0),
        (os.path.join(out_scr, "rd_close_mid.png"), 1280, 720,
         (0.08, -1.32, 0.56), (0.08, -0.05, 0.24), 46.0),
        (os.path.join(out_scr, "rd_close_right.png"), 1280, 720,
         (0.68, -1.38, 0.62), (0.68, 0.04, 0.26), 44.0),
    ]
    for path, rx, ry, loc, tgt, lens in shots:
        sc.render.resolution_x = rx
        sc.render.resolution_y = ry
        sc.camera = _add_cam(sc, os.path.basename(path), loc, tgt, lens=lens)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print("[riad preview] saved:", path)


def _run_turntable():
    """Render a 2.0-second (60-frame @ 30 fps) moving-camera flicker-test clip of all 6 Riad groups."""
    sc, _ = _setup_preview_scene()
    sc.eevee.taa_render_samples = 32
    sc.render.resolution_x = 1280
    sc.render.resolution_y = 720
    sc.render.fps = 30

    tmp_dir = os.path.join(ROOT, "scratch", "neon", "rd_turn_frames")
    os.makedirs(tmp_dir, exist_ok=True)
    out_mp4 = os.path.join(ROOT, "progress", "neon-riad-turntable.mp4")

    cam = _add_cam(sc, "TurntableCam", (0.0, -2.4, 1.25), (0.06, 0.0, 0.26), lens=42.0)
    sc.camera = cam

    n_frames = 60
    tgt = Vector((0.06, 0.0, 0.26))
    for f in range(n_frames):
        t = f / n_frames
        # Smooth lateral arc + gentle push-in matching film's camera speed so any pattern flicker triggers clearly!
        az = math.radians(-22.0 + 44.0 * t)
        rad = 2.48 - 0.35 * t
        loc = Vector((tgt.x + rad * math.sin(az), tgt.y - rad * math.cos(az), 1.32 - 0.14 * t))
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
    print("[riad turntable] encoded:", out_mp4)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        _verify_all()
    if "--preview" in sys.argv:
        _run_preview()
    if "--turntable" in sys.argv:
        _run_turntable()
