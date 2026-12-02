"""World 3 — THE TEMPLE COURT: six ordered Ancient Egyptian courtyard object groups (8 roots).

OWNER: loop5-neon.
SPEC:  NEON-TEMPLE.md (from loop5-worlds-b, Sun 29 Nov 2026).

External CC0 assets used:
  - None required for the 6 Temple Court groups (all geometry & the mipmapped Senet
    board texture are authored procedurally by loop5-neon in this file; zero writing,
    zero hieroglyphs, zero people).
  - Mipmapped anti-flicker texture generated deterministically into assets/temple/:
      * assets/temple/temple_senet_board.png (3x10 alternating soft pale-wood squares, no lines/signs)

Public API:
  make_temple_objects(seed=0) -> dict of 8 root Empties at (0, 0, 0), on z=0, facing -Y, max H <= 0.78:
      {
          "obelisk_a": root,  # red granite obelisk + dull-gold pyramidion on 2-step black granite plinth (0.59 H)
          "obelisk_b": root,  # matching pair obelisk (shared geometry, own root)
          "jars":      root,  # 5 cool milky alabaster lidded jars (0.06..0.14 H) in size order on black-wood stand
          "cat":       root,  # Late Period seated black basalt cat statue with gold collar on red granite plinth (0.28 H)
          "palm_a":    root,  # date palm in dark wood + ochre-banded tub, broad olive fronds & date clusters (<=0.74 H)
          "palm_b":    root,  # companion date palm (crown turned differently, own root)
          "senet":     root,  # low dark-wood table, 3x10 Senet board, 10 alternating pieces & 4 parallel throwing sticks
          "chest":     root,  # gilded shrine chest with cavetto cornice, curved lid, ochre/lapis framing & carrying poles (0.15 H)
      }

Constraints:
  - Deterministic (seeded), static, does not touch world/lights/cameras/render settings.
  - All materials named TC_*, EEVEE (Blender 5.2).
  - Palette capped in warm golden sun (#FFBE7A @ 13.0): L* <= 75, C* <= 35; ZERO turquoise/teal
    (no Lab hue 170-210 above C* 12; lapis blue in Lab 240-270; olive greens <= 140; alabaster cool milky gray-white L* 64-68).
  - Anti-flicker: no feature finer than 0.008 units unless mipmapped image texture or soft relief.
  - Total triangles <= 150,000.

CLI:
  blender --factory-startup -b -P props_temple.py -- --verify
  tools/q.sh "tc-lineup" stills "blender --factory-startup -b -P props_temple.py -- --preview"
"""

import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

ROOT = _THIS_DIR
ASSETS_TEMPLE = os.path.join(ROOT, "assets", "temple")


# ==============================================================================
# Color & Geometry Helpers
# ==============================================================================

def _srgb(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
    return (*lin, 1.0)


def _hex_f32(hex_str):
    h = hex_str.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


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


def _add_lathe(bm, profile_rz, segs=24, mat_idx=0, matrix=None, smooth=True, cap_bottom=True, cap_top=True):
    rings = []
    for r, z in profile_rz:
        ring = []
        for j in range(segs):
            a = 2.0 * math.pi * j / segs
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


def _add_tube(bm, points, radii, segs=10, mat_idx=0, cap_start=True, cap_end=True):
    n = len(points)
    if n < 2:
        return
    rings = []
    prev_u = None
    for i, (pt, rad) in enumerate(zip(points, radii)):
        if i == 0:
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

    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = True
                f.material_index = mat_idx
            except ValueError:
                pass
    if cap_start:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.smooth = False
            f.material_index = mat_idx
        except ValueError:
            pass
    if cap_end:
        try:
            f = bm.faces.new(rings[-1])
            f.smooth = False
            f.material_index = mat_idx
        except ValueError:
            pass


# ==============================================================================
# Palette (pre-compensated for #FFBE7A warm sun @ 13.0 + AgX Med-High:
# L* <= 75, C* <= 35, ZERO 170-210 turquoise; lapis Lab 240-270; olive <= 140;
# cool milky gray-white alabaster L* 64-68 with ZERO tan/honey read!)
# ==============================================================================

PAL = {
    "red_gran_a":   "#554240",   # dark polished Aswan red granite base (C* <= 30 in warm sun)
    "red_gran_b":   "#644F4C",   # feldspar fleck highlight
    "red_gran_d":   "#3D2F2E",   # biotite dark mineral speckle
    "black_gran":   "#282727",   # polished black granite plinth
    "black_basalt": "#242425",   # polished Late-Period black basalt cat (zero green patina!)
    "ochre_red":    "#51494D",   # temple ochre red (pre-compensated for 16:9 warm sun -> C* ~ 28-30)
    "gold_paint":   "#6A665E",   # dull painted temple gold (C* <= 30 in warm sun)
    "gold_metal":   "#6C6453",   # dull rough gilded metal (pyramidion, collar; rough >= 0.48)
    "lapis":        "#274A88",   # deep lapis blue (B >> G > R -> Lab h ~ 245-262 true blue, ZERO turquoise!)
    "dark_wood":    "#323033",   # dark Egyptian ebony/cedar stand & senet table (cooled -> C* <= 29 in sun!)
    "dark_wood_l":  "#403D40",
    # Cool milky gray-white alabaster: subtle blue-gray stone cast counters warm #FFBE7A sun
    # so it reads cool milky stone (L* ~ 64-68, C* <= 12) with faint soft banding, NEVER honey/tan!
    "alab_light":   "#747B86",
    "alab_mid":     "#6A717C",
    "alab_band":    "#606772",
    # Senet pale wood squares & spools (cool-neutral pale sycamore/ivory wood, distinct from sand!)
    "senet_a":      "#797774",
    "senet_b":      "#5E5B58",
    "senet_spool":  "#7C7A76",
    # Date palm: dusty olive green (Lab h ~ 95-125, strictly < 140, zero teal!)
    "palm_olive_d": "#344426",
    "palm_olive":   "#495934",
    "palm_olive_l": "#586840",
    "palm_trunk":   "#4A4036",
    "palm_trunk_d": "#362E26",
    "date_amber":   "#6B513D",   # muted sun-faded amber date clusters (C* <= 32)
    "soil":         "#2E2924",
}


# ==============================================================================
# Mipmapped Anti-Flicker Senet Board PNG (pure numpy + bpy -> assets/temple/)
# ==============================================================================

def _ensure_senet_texture():
    """Generate a 1024x384 mipmapped 3x10 alternating soft pale-wood Senet board (NO lines, NO signs)."""
    os.makedirs(ASSETS_TEMPLE, exist_ok=True)
    path = os.path.join(ASSETS_TEMPLE, "temple_senet_board.png")
    W, H = 1024, 384
    c_a = _hex_f32(PAL["senet_a"])
    c_b = _hex_f32(PAL["senet_b"])
    c_br = _hex_f32(PAL["dark_wood"])

    arr = np.empty((H, W, 3), dtype=np.float32)
    arr[:, :] = c_br
    # Inner playfield inset by 28 px dark wood margin
    mx, my = 32, 24
    pw, ph = W - 2 * mx, H - 2 * my
    for r in range(3):
        y0 = my + int(round(r * ph / 3.0))
        y1 = my + int(round((r + 1) * ph / 3.0))
        for c in range(10):
            x0 = mx + int(round(c * pw / 10.0))
            x1 = mx + int(round((c + 1) * pw / 10.0))
            arr[y0:y1, x0:x1] = c_a if ((r + c) % 2 == 0) else c_b

    # Soften square transitions slightly so mipmapping never aliases (zero hard lines!)
    for _ in range(3):
        arr = (np.roll(arr, -1, axis=1) + 2.0 * arr + np.roll(arr, 1, axis=1)) / 4.0
        arr = (np.roll(arr, -1, axis=0) + 2.0 * arr + np.roll(arr, 1, axis=0)) / 4.0

    # Save via Blender native Image
    rgba = np.ones((H, W, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(arr[::-1, :, :], 0.0, 1.0)
    tmp_name = "_tmp_senet_gen"
    old = bpy.data.images.get(tmp_name)
    if old is not None:
        bpy.data.images.remove(old)
    im = bpy.data.images.new(tmp_name, width=W, height=H, alpha=False)
    im.colorspace_settings.name = "sRGB"
    im.pixels.foreach_set(rgba.ravel())
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)
    return path


# ==============================================================================
# Procedural EEVEE Materials (all named TC_*)
# ==============================================================================

def _mat_red_granite(name="TC_RedGranite"):
    """Polished Aswan red granite matching world_temple.floor_material (assets/worlds-b/temple/red_granite.png),
    desaturated and cooled so vertical sunlit obelisk shafts sit at ~C* 26-28 in warm sun."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.42
    bsdf.inputs["Specular IOR Level"].default_value = 0.45
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    gran_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "assets", "worlds-b", "temple", "red_granite.png",
    )
    if os.path.isfile(gran_path):
        im = bpy.data.images.get("TC_red_granite.png")
        if im is None:
            im = bpy.data.images.load(gran_path, check_existing=False)
            im.name = "TC_red_granite.png"
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1.0 / 0.42, 1.0 / 0.42, 1.0 / 0.42)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

        tx = nt.nodes.new("ShaderNodeTexImage")
        tx.image = im
        tx.interpolation = "Linear"
        tx.projection = "BOX"
        tx.projection_blend = 0.22
        tx.extension = "REPEAT"
        nt.links.new(mp.outputs["Vector"], tx.inputs["Vector"])

        # Match world_temple.floor_material grade, with slightly lower saturation for sunlit vertical faces (~C* 27)
        hs = nt.nodes.new("ShaderNodeHueSaturation")
        hs.inputs["Hue"].default_value = 0.472
        hs.inputs["Saturation"].default_value = 0.46
        hs.inputs["Value"].default_value = 1.0
        nt.links.new(tx.outputs["Color"], hs.inputs["Color"])

        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MULTIPLY"
        mx.inputs["Factor"].default_value = 1.0
        mx.inputs["B"].default_value = (0.84 * 0.95, 0.84 * 0.97, 0.84 * 1.14, 1.0)
        nt.links.new(hs.outputs["Color"], mx.inputs["A"])
        nt.links.new(mx.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        n1 = nt.nodes.new("ShaderNodeTexNoise")
        n1.inputs["Scale"].default_value = 24.0
        n1.inputs["Detail"].default_value = 4.0
        n1.inputs["Roughness"].default_value = 0.55
        nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        cr = ramp.color_ramp
        cr.elements[0].position = 0.24
        cr.elements[0].color = _srgb("#3B3436")
        cr.elements[1].position = 0.80
        cr.elements[1].color = _srgb("#5B5053")
        cr.elements.new(0.52).color = _srgb("#4D4346")
        nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_dark_stone(name, col_hex, rough=0.32, coat=0.16):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.32
    try:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.32
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 18.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.88
    mr.inputs["To Max"].default_value = 1.12
    nt.links.new(n.outputs["Fac"], mr.inputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Color"].default_value = _srgb(col_hex)
    nt.links.new(mr.outputs["Result"], hsv.inputs["Value"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_alabaster(name="TC_Alabaster"):
    """Cool milky gray-white Egyptian alabaster with soft horizontal stone banding (L* ~ 64-68 in sun, ZERO tan!)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.36
    bsdf.inputs["Specular IOR Level"].default_value = 0.28
    try:
        bsdf.inputs["Coat Weight"].default_value = 0.14
        bsdf.inputs["Coat Roughness"].default_value = 0.36
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    # Faint, broad, cloud-soft horizontal mineral veining (never zebra stripes!)
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 1.35
    wave.inputs["Distortion"].default_value = 4.2
    wave.inputs["Detail"].default_value = 3.0
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.20
    cr.elements[0].color = _srgb(PAL["alab_band"])
    cr.elements[1].position = 0.82
    cr.elements[1].color = _srgb(PAL["alab_light"])
    cr.elements.new(0.50).color = _srgb(PAL["alab_mid"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_dull_gold_metal(name="TC_DullGoldMetal"):
    """Dull rough Egyptian gilding (roughness >= 0.48, C* <= 35 in warm sun)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = _srgb(PAL["gold_metal"])
    bsdf.inputs["Metallic"].default_value = 0.72
    bsdf.inputs["Roughness"].default_value = 0.50
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 16.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.46
    mr.inputs["To Max"].default_value = 0.58
    nt.links.new(n.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    return mat


def _mat_wood(name, col_dark, col_light, rough=0.72):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.5, 4.5, 2.8)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 10.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = _srgb(col_dark)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = _srgb(col_light)
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.05
    bump.inputs["Distance"].default_value = 0.0012
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_matte_paint(name, col_hex, rough=0.68, spec=0.22):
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
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 14.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.94
    mr.inputs["To Max"].default_value = 1.05
    nt.links.new(n.outputs["Fac"], mr.inputs["Value"])
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Color"].default_value = _srgb(col_hex)
    nt.links.new(mr.outputs["Result"], hsv.inputs["Value"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_palm_frond(name="TC_PalmOlive"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.62
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 8.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.20
    cr.elements[0].color = _srgb(PAL["palm_olive_d"])
    cr.elements[1].position = 0.82
    cr.elements[1].color = _srgb(PAL["palm_olive_l"])
    cr.elements.new(0.50).color = _srgb(PAL["palm_olive"])
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_senet_board(tex_path, name="TC_SenetBoard"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.60
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(tex_path, check_existing=True)
    tex.interpolation = "Cubic"
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


# ==============================================================================
# Group 1: Two Small Obelisks (obelisk_a, obelisk_b — 0.59 H, plain faces!)
# ==============================================================================

def _build_obelisk_meshes():
    mat_red = _mat_red_granite()
    mat_blk = _mat_dark_stone("TC_BlackGranite", PAL["black_gran"], rough=0.34, coat=0.16)
    mat_gld = _mat_dull_gold_metal()

    # 1. Two-step black granite plinth (0.12 sq x 0.05 H)
    bm_pl = bmesh.new()
    _add_box_beveled(bm_pl, 0.120, 0.120, 0.026, matrix=Matrix.Translation((0.0, 0.0, 0.013)), bevel_w=0.002)
    _add_box_beveled(bm_pl, 0.090, 0.090, 0.024, matrix=Matrix.Translation((0.0, 0.0, 0.038)), bevel_w=0.002)
    bmesh.ops.recalc_face_normals(bm_pl, faces=bm_pl.faces)
    me_pl = bpy.data.meshes.new("TC_Obelisk_Plinth_Mesh")
    bm_pl.to_mesh(me_pl); bm_pl.free()
    me_pl.materials.append(mat_blk)

    # 2. Tapering plain red granite shaft (base 0.055 sq, top 0.038 sq, H = 0.50: z = 0.05 .. 0.55)
    bm_sh = bmesh.new()
    hb, ht = 0.055 * 0.5, 0.038 * 0.5
    z0, z1 = 0.050, 0.550
    vb = [bm_sh.verts.new((sx * hb, sy * hb, z0)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    vt = [bm_sh.verts.new((sx * ht, sy * ht, z1)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for i in range(4):
        inext = (i + 1) % 4
        bm_sh.faces.new((vb[i], vb[inext], vt[inext], vt[i]))
    bm_sh.faces.new(list(reversed(vb)))
    bm_sh.faces.new(vt)
    bmesh.ops.bevel(bm_sh, geom=list(bm_sh.edges), offset=0.0014, segments=2, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm_sh, faces=bm_sh.faces)
    me_sh = bpy.data.meshes.new("TC_Obelisk_Shaft_Mesh")
    bm_sh.to_mesh(me_sh); bm_sh.free()
    me_sh.materials.append(mat_red)

    # 3. Dull-gold sheathed pyramidion (0.04 H: z = 0.55 .. 0.59)
    bm_py = bmesh.new()
    hp = ht + 0.0004
    vp = [bm_py.verts.new((sx * hp, sy * hp, z1)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    va = bm_py.verts.new((0.0, 0.0, z1 + 0.040))
    for i in range(4):
        inext = (i + 1) % 4
        bm_py.faces.new((vp[i], vp[inext], va))
    bm_py.faces.new(list(reversed(vp)))
    bmesh.ops.recalc_face_normals(bm_py, faces=bm_py.faces)
    me_py = bpy.data.meshes.new("TC_Obelisk_Pyramidion_Mesh")
    bm_py.to_mesh(me_py); bm_py.free()
    me_py.materials.append(mat_gld)

    return me_pl, me_sh, me_py


def make_obelisks(seed=0):
    me_pl, me_sh, me_py = _build_obelisk_meshes()
    roots = []
    for tag in ("A", "B"):
        r = _new_empty(f"TC_Obelisk_{tag}_Root")
        for nm, me in (("Plinth", me_pl), ("Shaft", me_sh), ("Pyramidion", me_py)):
            ob = bpy.data.objects.new(f"TC_Obelisk_{tag}_{nm}", me)
            bpy.context.scene.collection.objects.link(ob)
            ob.parent = r
        roots.append(r)
    return roots[0], roots[1]


# ==============================================================================
# Group 2: Alabaster Jars in Size Order (5 jars on low black-wood stand)
# ==============================================================================

def _build_alabaster_jar_mesh(name, mat_alab):
    """Unit-height (H = 1.0) classic Egyptian shouldered lidded alabaster jar with flared foot & rolled lip."""
    bm = bmesh.new()
    prof = [
        (0.24, 0.000),  # flared foot base
        (0.26, 0.025),
        (0.20, 0.075),  # slender ankle above foot
        (0.26, 0.240),
        (0.35, 0.500),  # full shouldered belly
        (0.36, 0.640),  # high Egyptian shoulder
        (0.28, 0.740),
        (0.19, 0.790),  # neck throat
        (0.26, 0.835),  # broad rolled alabaster lip
        (0.26, 0.865),
        (0.20, 0.875),  # lid seat
        (0.22, 0.895),  # fitted domed lid
        (0.16, 0.945),
        (0.06, 0.975),
        (0.08, 0.992),  # small finial knob
        (0.02, 1.000),
    ]
    _add_lathe(bm, prof, segs=28, smooth=True, cap_bottom=True, cap_top=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    me.materials.append(mat_alab)
    return me


def make_jars(seed=0):
    """Group 2: 5 cool milky alabaster jars (0.06/0.08/0.10/0.12/0.14 H) in size order on black-wood stand (0.62 x 0.10 x 0.03)."""
    root = _new_empty("TC_Jars_Root")
    mat_wood = _mat_wood("TC_BlackWood", "#242120", "#332F2D", rough=0.66)
    mat_alab = _mat_alabaster()

    # Low black-wood display stand (0.62 W x 0.10 D x 0.03 H)
    W, D, H = 0.62, 0.10, 0.030
    bm_st = bmesh.new()
    # Top display slab (z = 0.014 .. 0.030)
    _add_box_beveled(bm_st, W, D, 0.016, matrix=Matrix.Translation((0.0, 0.0, H - 0.008)), bevel_w=0.002)
    # Two clean transverse block feet resting on z = 0
    for sx in (-1.0, 1.0):
        _add_box_beveled(bm_st, 0.048, D - 0.010, 0.014,
                         matrix=Matrix.Translation((sx * (W * 0.5 - 0.045), 0.0, 0.007)), bevel_w=0.0015)
    _link_bm("TC_Jars_Stand", bm_st, mat_wood, parent=root, smooth=False)

    # 5 jars of ONE shape scaled strictly 0.06 / 0.08 / 0.10 / 0.12 / 0.14, evenly spaced with clear gaps!
    me_jar = _build_alabaster_jar_mesh("TC_AlabasterJar_Unit", mat_alab)
    hs = [0.06, 0.08, 0.10, 0.12, 0.14]
    rs = [0.36 * h for h in hs]
    # Compute exact equal edge-to-edge gap spanning inside 0.56 usable width
    total_diam = sum(2.0 * r for r in rs)
    gap = (0.55 - total_diam) / 4.0
    xs = [0.0]
    for i in range(1, 5):
        xs.append(xs[-1] + rs[i - 1] + gap + rs[i])
    x_mid = 0.5 * (xs[0] - rs[0] + xs[-1] + rs[-1])
    xs = [x - x_mid for x in xs]

    for i, (jx, jh) in enumerate(zip(xs, hs)):
        ob = bpy.data.objects.new(f"TC_AlabasterJar_{i+1}", me_jar)
        ob.location = (jx, 0.0, H)
        ob.scale = (jh, jh, jh)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = root
    return root


# ==============================================================================
# Group 3: Seated Late-Period Egyptian Cat Statue (0.28 H on red granite plinth)
# ==============================================================================

def _add_loft_ellipses(bm, stations, segs=22, mat_idx=0, cap_start=True, cap_end=True):
    """Loft smooth elliptical cross-sections: stations = [(center_Vec, rx, ry, pitch_rad), ...]."""
    rings = []
    for c, rx, ry, pitch in stations:
        rm = Matrix.Rotation(pitch, 4, "X")
        ring = []
        for j in range(segs):
            a = 2.0 * math.pi * j / segs
            p = rm @ Vector((rx * math.cos(a), ry * math.sin(a), 0.0)) + c
            ring.append(bm.verts.new(p))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = True; f.material_index = mat_idx
    if cap_start:
        bm.faces.new(list(reversed(rings[0]))).material_index = mat_idx
    if cap_end:
        bm.faces.new(rings[-1]).material_index = mat_idx


def make_cat(seed=0):
    """Group 3: Upright slender Late Period seated black basalt cat + dull-gold collar on red granite plinth (0.28 H)."""
    root = _new_empty("TC_Cat_Root")
    mat_gran = _mat_red_granite()
    mat_bas = _mat_dark_stone("TC_BlackBasalt", PAL["black_basalt"], rough=0.28, coat=0.22)
    mat_gld = _mat_dull_gold_metal()

    # 1. Rectangular red granite plinth (0.10 W x 0.15 D x 0.05 H)
    bm_pl = bmesh.new()
    _add_box_beveled(bm_pl, 0.100, 0.150, 0.050, matrix=Matrix.Translation((0.0, 0.0, 0.025)), bevel_w=0.0025)
    _link_bm("TC_Cat_Plinth", bm_pl, mat_gran, parent=root, smooth=False)

    # 2. Sculpted Late Period Bastet seated cat sitting on z_b = 0.050, reaching exact total H = 0.280!
    z_b = 0.050
    bm_cat = bmesh.new()

    # Sleek upright torso & haunches lofted smoothly from base (z_b) up to top of head (z_b + 0.198)
    # Cat faces -Y; haunches sit back around y = +0.024, chest curves forward to y = -0.018!
    torso_stations = [
        (Vector((0.0,  0.026, z_b + 0.000)), 0.032, 0.038, 0.0),
        (Vector((0.0,  0.024, z_b + 0.026)), 0.035, 0.040, 0.0),   # seated haunches
        (Vector((0.0,  0.018, z_b + 0.058)), 0.031, 0.035, 0.08),
        (Vector((0.0,  0.008, z_b + 0.095)), 0.025, 0.029, 0.12),  # slender waist
        (Vector((0.0, -0.005, z_b + 0.128)), 0.024, 0.027, 0.10),  # proud chest
        (Vector((0.0, -0.011, z_b + 0.152)), 0.017, 0.019, 0.05),  # graceful neck base
        (Vector((0.0, -0.012, z_b + 0.172)), 0.014, 0.015, 0.0),   # slim upper neck
        (Vector((0.0, -0.016, z_b + 0.184)), 0.021, 0.023, -0.05), # jaw / cheekbones
        (Vector((0.0, -0.016, z_b + 0.198)), 0.020, 0.022, 0.0),   # cranium
        (Vector((0.0, -0.014, z_b + 0.207)), 0.014, 0.015, 0.0),
        (Vector((0.0, -0.013, z_b + 0.211)), 0.005, 0.006, 0.0),   # crown top
    ]
    _add_loft_ellipses(bm_cat, torso_stations, segs=24)

    # Clean tapered feline muzzle projecting gently toward -Y
    muzzle_st = [
        (Vector((0.0, -0.030, z_b + 0.186)), 0.012, 0.009, math.pi * 0.5),
        (Vector((0.0, -0.042, z_b + 0.183)), 0.008, 0.006, math.pi * 0.5),
        (Vector((0.0, -0.047, z_b + 0.182)), 0.004, 0.003, math.pi * 0.5),
    ]
    _add_loft_ellipses(bm_cat, muzzle_st, segs=16)

    # Tall pointed upright Late Period Egyptian ears reaching exact z = 0.280 (z_b + 0.230)!
    for sx in (-1.0, 1.0):
        ear_st = [
            (Vector((sx * 0.013, -0.013, z_b + 0.200)), 0.0080, 0.0065, 0.0),
            (Vector((sx * 0.015, -0.014, z_b + 0.214)), 0.0058, 0.0048, 0.0),
            (Vector((sx * 0.016, -0.015, z_b + 0.225)), 0.0030, 0.0024, 0.0),
            (Vector((sx * 0.016, -0.015, z_b + 0.230)), 0.0010, 0.0010, 0.0),
        ]
        _add_loft_ellipses(bm_cat, ear_st, segs=12)

    # Folded muscular hind thighs hugging the sides of the haunches
    for sx in (-1.0, 1.0):
        bmesh.ops.create_icosphere(
            bm_cat, subdivisions=3, radius=1.0,
            matrix=(Matrix.Translation((sx * 0.025, 0.018, z_b + 0.034))
                    @ Matrix.Rotation(math.radians(-16.0), 4, "X")
                    @ Matrix.Diagonal((0.015, 0.032, 0.032, 1.0))),
        )

    # Two straight slender front legs set neatly together + rounded front paws resting on plinth
    for sx in (-1.0, 1.0):
        leg_pts = [
            Vector((sx * 0.0125, -0.014, z_b + 0.126)),
            Vector((sx * 0.0115, -0.024, z_b + 0.070)),
            Vector((sx * 0.0110, -0.030, z_b + 0.012)),
        ]
        _add_tube(bm_cat, leg_pts, [0.0115, 0.0092, 0.0085], segs=14)
        # Rounded front paw resting cleanly on plinth (z = z_b)
        bmesh.ops.create_icosphere(
            bm_cat, subdivisions=2, radius=1.0,
            matrix=(Matrix.Translation((sx * 0.0115, -0.038, z_b + 0.008))
                    @ Matrix.Diagonal((0.010, 0.015, 0.008, 1.0))),
        )

    # Tail curling gracefully from base of spine around the cat's RIGHT forefoot (-X side when facing -Y!)
    tail_pts = [
        Vector(( 0.000,  0.056, z_b + 0.012)),
        Vector((-0.028,  0.050, z_b + 0.010)),
        Vector((-0.038,  0.022, z_b + 0.009)),
        Vector((-0.036, -0.012, z_b + 0.008)),
        Vector((-0.026, -0.038, z_b + 0.007)),
        Vector((-0.014, -0.048, z_b + 0.006)),
    ]
    _add_tube(bm_cat, tail_pts, [0.0090, 0.0080, 0.0072, 0.0064, 0.0056, 0.0044], segs=10)
    _link_bm("TC_Cat_Basalt", bm_cat, mat_bas, parent=root, smooth=True)

    # 3. Thin dull-gold Egyptian broad collar (usekh) encircling neck & upper chest
    bm_col = bmesh.new()
    col_pts = []
    for i in range(25):
        a = 2.0 * math.pi * i / 24
        cx = 0.0195 * math.cos(a)
        cy = -0.011 + 0.0215 * math.sin(a)
        # Dips slightly in front (-Y, sin(a) < 0) like a royal Egyptian collar!
        cz = z_b + 0.156 + 0.007 * math.sin(a)
        col_pts.append(Vector((cx, cy, cz)))
    _add_tube(bm_col, col_pts, [0.0034] * len(col_pts), segs=8)
    _link_bm("TC_Cat_GoldCollar", bm_col, mat_gld, parent=root, smooth=True)

    return root


# ==============================================================================
# Group 4: Two Date Palms in Square Tubs (palm_a, palm_b — <= 0.74 H, broad fronds!)
# ==============================================================================

def _build_palm_prototype(seed=0):
    """Build reusable date-palm tub, ringed trunk, broad olive fronds (anti-flicker!), and date clusters."""
    rng = random.Random(seed)
    mat_wood = _mat_wood("TC_DarkWood", PAL["dark_wood"], PAL["dark_wood_l"], rough=0.72)
    mat_ochre = _mat_matte_paint("TC_OchreRed", PAL["ochre_red"], rough=0.72)
    mat_soil = _mat_matte_paint("TC_PalmSoil", PAL["soil"], rough=0.95, spec=0.08)
    mat_trunk = _mat_wood("TC_PalmTrunk", PAL["palm_trunk_d"], PAL["palm_trunk"], rough=0.86)
    mat_frond = _mat_palm_frond()
    mat_dates = _mat_matte_paint("TC_DateAmber", PAL["date_amber"], rough=0.58, spec=0.24)

    # 1. Square dark-wood planter tub (0.15 x 0.15 x 0.11 H) with two bold ochre-red bands (>= 0.014 H!)
    # Non-overlapping stacked boxes (zero coplanar z-fighting!).
    bm_tub = bmesh.new()
    W, H = 0.150, 0.110
    _add_box_beveled(bm_tub, W, W, 0.014, mat_idx=0, matrix=Matrix.Translation((0.0, 0.0, 0.007)), bevel_w=0.002)
    _add_box_beveled(bm_tub, W - 0.006, W - 0.006, H - 0.028, mat_idx=0,
                     matrix=Matrix.Translation((0.0, 0.0, H * 0.5)), bevel_w=0.002)
    _add_box_beveled(bm_tub, W, W, 0.014, mat_idx=0, matrix=Matrix.Translation((0.0, 0.0, H - 0.007)), bevel_w=0.002)
    # Two bold ochre-red horizontal bands wrapping all 4 sides cleanly proud by 0.0025
    for zb in (0.033, 0.077):
        _add_box_beveled(bm_tub, W - 0.001, W - 0.001, 0.016, mat_idx=1,
                         matrix=Matrix.Translation((0.0, 0.0, zb)), bevel_w=0.0015)
    # Recessed dark soil cap (clear of both rim top H and rim bottom H - 0.014)
    _add_box_beveled(bm_tub, W - 0.022, W - 0.022, 0.006, mat_idx=2,
                     matrix=Matrix.Translation((0.0, 0.0, H - 0.007)), bevel_w=0.001)
    bmesh.ops.recalc_face_normals(bm_tub, faces=bm_tub.faces)
    me_tub = bpy.data.meshes.new("TC_Palm_Tub_Mesh")
    bm_tub.to_mesh(me_tub); bm_tub.free()
    for m in (mat_wood, mat_ochre, mat_soil):
        me_tub.materials.append(m)

    # 2. Palm trunk (dia ~0.035, H from 0.10 to 0.54) with soft ringed leaf-base relief (pitch ~0.024 >> 0.008!)
    bm_tr = bmesh.new()
    z0, z1 = 0.098, 0.540
    n_rings = 36
    prof_tr = []
    for i in range(n_rings + 1):
        t = i / n_rings
        z = z0 + t * (z1 - z0)
        r_base = 0.0195 - 0.0030 * t + 0.0055 * (t ** 4)  # slight swell at crown heart
        # Soft smooth leaf-base collars (~18 rings over 0.44 -> 0.024 pitch, completely flicker-free!)
        collar = 0.0022 * math.sin(18.0 * math.pi * t)
        prof_tr.append((r_base + collar, z))
    _add_lathe(bm_tr, prof_tr, segs=16, smooth=True, cap_bottom=True, cap_top=True)
    bmesh.ops.recalc_face_normals(bm_tr, faces=bm_tr.faces)
    me_tr = bpy.data.meshes.new("TC_Palm_Trunk_Mesh")
    bm_tr.to_mesh(me_tr); bm_tr.free()
    me_tr.materials.append(mat_trunk)

    # 3. Crown of 13 gracefully arching broad date-palm fronds (total height strictly <= 0.73 <= 0.74!)
    # ANTI-FLICKER: Each frond is a solid curved V-folded blade with bold soft scalloped leaflet lobes (>= 0.014 wide)!
    bm_fr = bmesh.new()
    z_crown = 0.535
    # Two whorls: 7 lower spreading fronds + 6 upper arching fronds
    frond_specs = []
    for k in range(7):
        az = 2.0 * math.pi * k / 7.0
        frond_specs.append((az, 0.30, 0.11, -0.05))  # (az, reach, rise, tip_drop)
    for k in range(6):
        az = 2.0 * math.pi * (k + 0.5) / 6.0
        frond_specs.append((az, 0.25, 0.18, 0.05))   # upper crown peaks ~ 0.535 + 0.18 = 0.715 <= 0.74!

    for az, reach, rise, tip_z in frond_specs:
        # Curved parabolic rachis spine in local (r, z) then rotated by az
        n_s = 14
        spine = []
        for i in range(n_s + 1):
            u = i / n_s
            r_l = 0.012 + u * reach
            # Smooth arch peaking near u = 0.48 then drooping gracefully
            z_l = z_crown + 4.0 * rise * u * (1.0 - 0.55 * u) + tip_z * (u ** 2)
            # Clamp strict height ceiling 0.732
            z_l = min(z_l, 0.730)
            spine.append(Vector((r_l * math.cos(az), r_l * math.sin(az), z_l)))

        # Central midrib spine tube
        _add_tube(bm_fr, spine, [0.0055 * (1.0 - 0.75 * (i / n_s)) + 0.0012 for i in range(n_s + 1)], segs=6)

        # Solid V-trough sculpted broad frond blade (left & right wings with 8 broad scalloped leaflet lobes >= 0.016!)
        side_dir = Vector((-math.sin(az), math.cos(az), 0.0))
        prev_l, prev_c, prev_r = None, None, None
        for i in range(1, n_s + 1):
            u = i / n_s
            p_c = spine[i]
            # Envelope: narrow petiole base -> full broad blade mid-frond -> tapered tip
            env = math.sin(math.pi * min(1.0, max(0.0, (u - 0.08) / 0.92))) ** 0.72
            # Soft broad scalloped leaflet relief (6 broad scallops along blade -> each >= 0.035 long!)
            scallop = 0.80 + 0.20 * abs(math.sin(6.0 * math.pi * u))
            hw = 0.052 * env * scallop
            droop_v = -0.014 * env  # V-dihedral drape down from midrib!
            vl = bm_fr.verts.new(p_c - side_dir * hw + Vector((0.0, 0.0, droop_v)))
            vc = bm_fr.verts.new(p_c + Vector((0.0, 0.0, 0.002)))
            vr = bm_fr.verts.new(p_c + side_dir * hw + Vector((0.0, 0.0, droop_v)))
            if prev_c is not None:
                f1 = bm_fr.faces.new((prev_l, prev_c, vc, vl)); f1.smooth = True
                f2 = bm_fr.faces.new((prev_c, prev_r, vr, vc)); f2.smooth = True
            prev_l, prev_c, prev_r = vl, vc, vr

    bmesh.ops.recalc_face_normals(bm_fr, faces=bm_fr.faces)
    me_fr = bpy.data.meshes.new("TC_Palm_Crown_Mesh")
    bm_fr.to_mesh(me_fr); bm_fr.free()
    me_fr.materials.append(mat_frond)

    # 4. Two hanging clusters of dates in muted amber beneath the lower fronds
    bm_dt = bmesh.new()
    for az_d in (math.radians(-42.0), math.radians(138.0)):
        c_stem = [
            Vector((0.018 * math.cos(az_d), 0.018 * math.sin(az_d), z_crown - 0.015)),
            Vector((0.048 * math.cos(az_d), 0.048 * math.sin(az_d), z_crown - 0.040)),
            Vector((0.058 * math.cos(az_d), 0.058 * math.sin(az_d), z_crown - 0.085)),
        ]
        _add_tube(bm_dt, c_stem, [0.004, 0.003, 0.0025], segs=6)
        # Cluster of 14 plump ovoid dates hanging neatly along the lower stalk
        for k in range(14):
            ang_k = 2.0 * math.pi * k / 5.0 + 0.4 * k
            z_k = z_crown - 0.056 - 0.0042 * k
            r_k = 0.012 + 0.005 * (k % 3)
            dp = Vector((0.056 * math.cos(az_d) + r_k * math.cos(ang_k),
                         0.056 * math.sin(az_d) + r_k * math.sin(ang_k),
                         z_k))
            bmesh.ops.create_icosphere(
                bm_dt, subdivisions=1, radius=0.0072,
                matrix=Matrix.Translation(dp) @ Matrix.Diagonal((0.85, 0.85, 1.35, 1.0)),
            )
    bmesh.ops.recalc_face_normals(bm_dt, faces=bm_dt.faces)
    me_dt = bpy.data.meshes.new("TC_Palm_Dates_Mesh")
    bm_dt.to_mesh(me_dt); bm_dt.free()
    me_dt.materials.append(mat_dates)

    return me_tub, me_tr, me_fr, me_dt


def make_palms(seed=0):
    me_tub, me_tr, me_fr, me_dt = _build_palm_prototype(seed=seed)
    roots = []
    for tag, crown_yaw in (("A", 0.0), ("B", 118.0)):
        r = _new_empty(f"TC_Palm_{tag}_Root")
        for nm, me in (("Tub", me_tub), ("Trunk", me_tr)):
            ob = bpy.data.objects.new(f"TC_Palm_{tag}_{nm}", me)
            bpy.context.scene.collection.objects.link(ob)
            ob.parent = r
        # Crown & dates turned differently between palm_a and palm_b!
        for nm, me in (("Crown", me_fr), ("Dates", me_dt)):
            ob = bpy.data.objects.new(f"TC_Palm_{tag}_{nm}", me)
            ob.rotation_euler = (0.0, 0.0, math.radians(crown_yaw))
            bpy.context.scene.collection.objects.link(ob)
            ob.parent = r
        roots.append(r)
    return roots[0], roots[1]


# ==============================================================================
# Group 5: Senet Board Game Set Out (table + 3x10 box + 10 pieces + 4 sticks)
# ==============================================================================

def make_senet(seed=0):
    """Group 5: Low dark-wood table (0.24x0.11x0.07), Senet box (0.17x0.06x0.014), 10 pieces, 4 parallel sticks."""
    root = _new_empty("TC_Senet_Root")
    mat_wood = _mat_wood("TC_DarkWood", PAL["dark_wood"], PAL["dark_wood_l"], rough=0.70)
    mat_blk = _mat_dark_stone("TC_BlackBasalt", PAL["black_basalt"], rough=0.30, coat=0.18)
    mat_pale = _mat_matte_paint("TC_SenetPaleWood", PAL["senet_spool"], rough=0.58)
    tex_path = _ensure_senet_texture()
    mat_board = _mat_senet_board(tex_path)

    # 1. Low dark-wood Egyptian game table (0.24 W x 0.11 D x 0.07 H)
    # Every leg and stretcher ends cleanly at its neighbour's face (zero coplanar z-fighting!).
    W, D, H = 0.240, 0.110, 0.070
    bm_tbl = bmesh.new()
    top_t = 0.012
    _add_box_beveled(bm_tbl, W, D, top_t, matrix=Matrix.Translation((0.0, 0.0, H - top_t * 0.5)), bevel_w=0.0018)
    # 4 legs ending cleanly at underside of tabletop (z = 0 .. H - top_t)
    leg_w = 0.013
    leg_h = H - top_t
    lx, ly = W * 0.5 - 0.018, D * 0.5 - 0.015
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_box_beveled(bm_tbl, leg_w, leg_w, leg_h,
                             matrix=Matrix.Translation((sx * lx, sy * ly, leg_h * 0.5)), bevel_w=0.0015)
    # Stretchers sized strictly between the inner faces of the legs!
    span_x = 2.0 * lx - leg_w
    span_y = 2.0 * ly - leg_w
    for sy in (-1.0, 1.0):
        _add_box_beveled(bm_tbl, span_x, 0.009, 0.009,
                         matrix=Matrix.Translation((0.0, sy * ly, 0.022)), bevel_w=0.001)
    for sx in (-1.0, 1.0):
        _add_box_beveled(bm_tbl, 0.009, span_y, 0.009,
                         matrix=Matrix.Translation((sx * lx, 0.0, 0.022)), bevel_w=0.001)
    _link_bm("TC_Senet_Table", bm_tbl, mat_wood, parent=root, smooth=False)

    # 2. Senet game box (0.17 W x 0.06 D x 0.014 H) slightly left of table center so 4 sticks lie neatly on right!
    bx_c = -0.022
    bw, bd, bh = 0.170, 0.060, 0.014
    bm_box = bmesh.new()
    _add_box_beveled(bm_box, bw, bd, bh, matrix=Matrix.Translation((bx_c, 0.0, H + bh * 0.5)), bevel_w=0.0012)
    _link_bm("TC_Senet_Box", bm_box, mat_wood, parent=root, smooth=False)

    # Top UV-mapped 3x10 playfield face sitting 0.0005 proud of box top
    bm_pf = bmesh.new()
    uv_l = bm_pf.loops.layers.uv.new("UVMap")
    z_pf = H + bh + 0.0004
    v0 = bm_pf.verts.new((bx_c - bw * 0.48, -bd * 0.48, z_pf))
    v1 = bm_pf.verts.new((bx_c + bw * 0.48, -bd * 0.48, z_pf))
    v2 = bm_pf.verts.new((bx_c + bw * 0.48,  bd * 0.48, z_pf))
    v3 = bm_pf.verts.new((bx_c - bw * 0.48,  bd * 0.48, z_pf))
    f = bm_pf.faces.new((v0, v1, v2, v3))
    for loop, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        loop[uv_l].uv = uv
    _link_bm("TC_Senet_BoardTop", bm_pf, mat_board, parent=root, smooth=False)

    # 3. 10 starting playing pieces along the FIRST row (front row facing -Y), alternating 5 black cones & 5 pale spools!
    bm_cones = bmesh.new()
    bm_spools = bmesh.new()
    # Playfield inner spans x in [bx_c - 0.075, bx_c + 0.075], y_row0 = -0.018
    cone_prof = [(0.0056, 0.0), (0.0050, 0.004), (0.0030, 0.014), (0.0012, 0.019)]
    spool_prof = [(0.0055, 0.0), (0.0055, 0.003), (0.0032, 0.008), (0.0052, 0.013), (0.0052, 0.015), (0.0020, 0.016)]
    for c in range(10):
        px = (bx_c - 0.075) + (c + 0.5) * (0.150 / 10.0)
        py = -0.0175
        m = Matrix.Translation((px, py, z_pf))
        if c % 2 == 0:
            _add_lathe(bm_cones, cone_prof, segs=14, matrix=m, smooth=True)
        else:
            _add_lathe(bm_spools, spool_prof, segs=14, matrix=m, smooth=True)
    _link_bm("TC_Senet_Cones", bm_cones, mat_blk, parent=root, smooth=True)
    _link_bm("TC_Senet_Spools", bm_spools, mat_pale, parent=root, smooth=True)

    # 4. Four pale-wood throwing sticks lying neatly parallel beside the box on the right (+X side of table)
    bm_stk = bmesh.new()
    for i in range(4):
        sx = 0.078 + i * 0.0115
        _add_box_beveled(bm_stk, 0.0068, 0.068, 0.0042,
                         matrix=Matrix.Translation((sx, 0.0, H + 0.0021)), bevel_w=0.0014)
    _link_bm("TC_Senet_ThrowingSticks", bm_stk, mat_pale, parent=root, smooth=True)

    return root


# ==============================================================================
# Group 6: Gilded Shrine Chest (0.20 x 0.12 x 0.15 H total + carrying poles)
# ==============================================================================

def make_chest(seed=0):
    """Group 6: Wooden chest (0.20x0.12x0.11 body, 0.15 H total) on 4 legs, cavetto cornice, curved lid, dull gold/ochre/lapis & poles."""
    root = _new_empty("TC_Chest_Root")
    mat_wood = _mat_wood("TC_DarkWood", PAL["dark_wood"], PAL["dark_wood_l"], rough=0.72)
    mat_gold = _mat_matte_paint("TC_DullGoldPaint", PAL["gold_paint"], rough=0.52, spec=0.28)
    mat_ochre = _mat_matte_paint("TC_OchreRed", PAL["ochre_red"], rough=0.68)
    mat_lapis = _mat_matte_paint("TC_LapisBlue", PAL["lapis"], rough=0.62)

    W, D = 0.200, 0.120
    leg_h = 0.022
    z_body0 = leg_h
    z_body1 = 0.112  # body top before cavetto cornice (cornice + curved lid reach 0.150!)

    bm = bmesh.new()
    # Material indices: 0=dark_wood, 1=dull_gold_paint, 2=ochre_red, 3=lapis_blue

    # 1. Four sturdy short corner legs resting on z = 0, ending cleanly at z_body0 (zero overlap!)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_box_beveled(
                bm, 0.020, 0.020, leg_h, mat_idx=0,
                matrix=Matrix.Translation((sx * (W * 0.5 - 0.012), sy * (D * 0.5 - 0.012), leg_h * 0.5)),
                bevel_w=0.0018,
            )

    # 2. Main chest body with recessed dull-gold panels framed by bold ochre-red & deep lapis-blue bands!
    # Every rail, stile, band and cornice tier ends cleanly at its neighbour's plane (zero coplanar overlap!).
    body_h = z_body1 - z_body0
    zc_body = 0.5 * (z_body0 + z_body1)
    rail_h = 0.013
    mid_h = body_h - 2.0 * rail_h
    # Bottom & top ochre-red rail moldings
    _add_box_beveled(bm, W + 0.002, D + 0.002, rail_h, mat_idx=2,
                     matrix=Matrix.Translation((0.0, 0.0, z_body0 + rail_h * 0.5)), bevel_w=0.0015)
    _add_box_beveled(bm, W + 0.002, D + 0.002, rail_h, mat_idx=2,
                     matrix=Matrix.Translation((0.0, 0.0, z_body1 - rail_h * 0.5)), bevel_w=0.0015)
    # Inner dull-gold paneled core strictly between top & bottom rails (inset 0.002 in Z from stiles/rails)
    _add_box_beveled(bm, W - 0.006, D - 0.006, mid_h - 0.002, mat_idx=1,
                     matrix=Matrix.Translation((0.0, 0.0, zc_body)), bevel_w=0.0015)
    # Four corner vertical ochre-red stiles strictly between top & bottom rails
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_box_beveled(
                bm, 0.014, 0.014, mid_h, mat_idx=2,
                matrix=Matrix.Translation((sx * (W * 0.5 - 0.005), sy * (D * 0.5 - 0.005), zc_body)),
                bevel_w=0.0015,
            )
    # Deep lapis-blue inset framing stripes (between corner stiles & stepped 0.0015 clear of rail planes!)
    band_h = 0.012
    _add_box_beveled(bm, W - 0.001, D - 0.001, band_h, mat_idx=3,
                     matrix=Matrix.Translation((0.0, 0.0, z_body0 + rail_h + 0.0015 + band_h * 0.5)), bevel_w=0.0012)
    _add_box_beveled(bm, W - 0.001, D - 0.001, band_h, mat_idx=3,
                     matrix=Matrix.Translation((0.0, 0.0, z_body1 - rail_h - 0.0015 - band_h * 0.5)), bevel_w=0.0012)
    _add_box_beveled(bm, 0.018, D + 0.001, mid_h - 2.0 * (band_h + 0.0015), mat_idx=3,
                     matrix=Matrix.Translation((0.0, 0.0, zc_body)), bevel_w=0.0012)

    # 3. Classic Egyptian flaring cavetto cornice around top (z = 0.112 .. 0.130, exact non-overlapping tiers)
    cav_steps = [
        (0.000, 0.000, 3),  # lapis torus roll at base of cornice
        (0.006, 0.004, 1),
        (0.012, 0.010, 1),
        (0.018, 0.016, 2),  # ochre-red top lip
    ]
    for i in range(len(cav_steps) - 1):
        dz0, fl0, mi = cav_steps[i]
        dz1, fl1, _ = cav_steps[i + 1]
        z_m = z_body1 + 0.5 * (dz0 + dz1)
        fl = 0.5 * (fl0 + fl1)
        _add_box_beveled(bm, W + 2.0 * fl, D + 2.0 * fl, dz1 - dz0, mat_idx=mi,
                         matrix=Matrix.Translation((0.0, 0.0, z_m)), bevel_w=0.0012)

    # 4. Gently curved barrel-vaulted lid crowning at exact z = 0.150 (gold center + ochre/lapis end caps)
    z_lid0 = z_body1 + 0.018
    lid_rise = 0.150 - z_lid0
    n_arc = 16
    lid_w = W + 0.018
    lid_d = D + 0.016
    ring_l, ring_r = [], []
    for i in range(n_arc + 1):
        u = -1.0 + 2.0 * i / n_arc
        y = u * (lid_d * 0.5)
        z = z_lid0 + lid_rise * math.cos(u * math.pi * 0.5)
        ring_l.append(bm.verts.new((-lid_w * 0.5, y, z)))
        ring_r.append(bm.verts.new(( lid_w * 0.5, y, z)))
    for i in range(n_arc):
        f = bm.faces.new((ring_l[i], ring_r[i], ring_r[i + 1], ring_l[i + 1]))
        f.smooth = True; f.material_index = 1
    # Close curved lid left/right gable ends
    f_le = bm.faces.new(list(reversed(ring_l))); f_le.material_index = 2
    f_re = bm.faces.new(ring_r); f_re.material_index = 2

    # 5. Two round dark-wood carrying poles running underneath along X (extending 0.03 past each side -> 0.26 total!)
    pole_half = W * 0.5 + 0.028
    for sy in (-1.0, 1.0):
        py = sy * (D * 0.5 - 0.022)
        m_p = Matrix.Translation((0.0, py, leg_h + 0.005)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
        _add_lathe(bm, [(0.0058, -pole_half), (0.0058, pole_half)], segs=12, mat_idx=0, matrix=m_p, smooth=True)
        # Gold pole end ferrules extending 0.002 proud past wooden pole end (never coplanar!)
        for sx in (-1.0, 1.0):
            m_f = Matrix.Translation((sx * (pole_half - 0.004), py, leg_h + 0.005)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
            _add_lathe(bm, [(0.0064, -0.006), (0.0064, 0.006)], segs=12, mat_idx=1, matrix=m_f, smooth=True)

    _link_bm("TC_Chest_Mesh", bm, [mat_wood, mat_gold, mat_ochre, mat_lapis], parent=root, smooth=False)
    return root


# ==============================================================================
# Top-Level Public API
# ==============================================================================

def make_temple_objects(seed=0):
    """Build all 6 World 3 (Temple Court) object groups as 8 root Empties at (0,0,0), z=0, facing -Y."""
    ob_a, ob_b = make_obelisks(seed=seed + 1)
    palm_a, palm_b = make_palms(seed=seed + 4)
    return {
        "obelisk_a": ob_a,
        "obelisk_b": ob_b,
        "jars":      make_jars(seed=seed + 2),
        "cat":       make_cat(seed=seed + 3),
        "palm_a":    palm_a,
        "palm_b":    palm_b,
        "senet":     make_senet(seed=seed + 5),
        "chest":     make_chest(seed=seed + 6),
    }


# ==============================================================================
# Verification & Queue Preview Harness (CLI only)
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

    groups = make_temple_objects(seed=0)

    assert sc.world is w0 and sc.camera is c0, "API touched world or camera!"
    assert not any(o.type in ("LIGHT", "CAMERA") for o in bpy.data.objects), "API added light/camera!"

    expected = ("obelisk_a", "obelisk_b", "jars", "cat", "palm_a", "palm_b", "senet", "chest")
    assert tuple(groups.keys()) == expected, f"Keys mismatch: {groups.keys()}"

    total_tris = 0
    all_mats = set()
    print("=== TEMPLE COURT PROPS VERIFICATION ===")
    for k, root in groups.items():
        tris, mn, mx, mats = _group_stats(root)
        sz = mx - mn
        total_tris += tris
        all_mats.update(mats)
        print(f"  {k:12s} tris={tris:6d}  size=({sz.x:.3f}, {sz.y:.3f}, {sz.z:.3f})  "
              f"z=[{mn.z:.4f}, {mx.z:.4f}]  mats={len(mats)}")
        assert -0.003 <= mn.z <= 0.003, f"{k} not resting on z=0: min_z={mn.z}"
        assert mx.z <= 0.781, f"{k} exceeds 0.78 height cap: max_z={mx.z}"
        if k.startswith("palm"):
            assert mx.z <= 0.741, f"{k} exceeds 0.74 palm height cap: max_z={mx.z}"
        for m in mats:
            assert m.startswith("TC_"), f"Material not named TC_*: {m}"

    print(f"TOTAL TRIS (8 roots): {total_tris}  (budget <= 150000)")
    print(f"MATERIALS ({len(all_mats)}): {', '.join(sorted(all_mats))}")
    assert total_tris <= 150000, f"Exceeded 150k triangle budget: {total_tris}"
    print("TEMPLE VERIFICATION PASSED!")


def _run_preview():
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

    world = bpy.data.worlds.new("TC_PreviewWorld")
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

    # Dark polished red granite temple floor for authentic World 3 contrast check
    bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 0.2, 0.0))
    fl = bpy.context.active_object
    fl.name = "PreviewGraniteFloor"
    fl.data.materials.append(_mat_red_granite("Preview_DarkRedGraniteFloor"))

    groups = make_temple_objects(seed=0)
    # Clean two-tier Temple Court showcase:
    # Back tier (y = 0.26): palm_a (left), obelisk_a, obelisk_b (center flanking), palm_b (right)
    # Front tier (y = -0.34): jars row (left), seated cat (center-left), senet game (center-right), gilded chest (right)
    groups["palm_a"].location    = (-0.72,  0.24, 0.0)
    groups["obelisk_a"].location = (-0.22,  0.26, 0.0)
    groups["obelisk_b"].location = ( 0.22,  0.26, 0.0)
    groups["palm_b"].location    = ( 0.72,  0.24, 0.0)

    groups["jars"].location      = (-0.72, -0.34, 0.0)
    groups["cat"].location       = (-0.18, -0.34, 0.0)
    groups["senet"].location     = ( 0.16, -0.34, 0.0)
    groups["chest"].location     = ( 0.56, -0.34, 0.0)

    # SandDamp calibration cone on far right
    import sculpt
    smat = sculpt.sand_material()
    bm_ref = bmesh.new()
    bmesh.ops.create_cone(bm_ref, cap_ends=True, cap_tris=False, segments=32,
                          radius1=0.095, radius2=0.072, depth=0.22,
                          matrix=Matrix.Translation((0.96, -0.32, 0.11)))
    _link_bm("Preview_SandRef", bm_ref, smat, smooth=True)

    def add_cam(name, loc, tgt, lens=42.0):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_start = 0.01
        cd.clip_end = 100.0
        co = bpy.data.objects.new(name, cd)
        co.location = loc
        co.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(co)
        return co

    out_prog = os.path.join(ROOT, "progress")
    out_scr = os.path.join(ROOT, "scratch", "neon")
    os.makedirs(out_prog, exist_ok=True)
    os.makedirs(out_scr, exist_ok=True)

    shots = [
        (os.path.join(out_prog, "neon-temple-lineup.png"), 1920, 1080,
         (0.02, -2.42, 1.32), (0.02, -0.02, 0.24), 40.0),
        (os.path.join(out_scr, "tc_close_jars_cat.png"), 1280, 720,
         (-0.46, -1.12, 0.44), (-0.46, -0.34, 0.10), 48.0),
        (os.path.join(out_scr, "tc_close_senet_chest.png"), 1280, 720,
         (0.36, -1.06, 0.46), (0.36, -0.34, 0.08), 50.0),
        (os.path.join(out_scr, "tc_close_palms_obelisks.png"), 1280, 720,
         (0.00, -1.45, 0.72), (0.00, 0.24, 0.36), 44.0),
    ]
    for path, rx, ry, loc, tgt, lens in shots:
        sc.render.resolution_x = rx
        sc.render.resolution_y = ry
        sc.camera = add_cam(os.path.basename(path), loc, tgt, lens=lens)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print("[temple preview] saved:", path)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        _verify_all()
    if "--preview" in sys.argv:
        _run_preview()
