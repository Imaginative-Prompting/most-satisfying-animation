"""Courtyard dressing & potted Mediterranean olive tree with seamless 240-frame (8.0s) breeze sway.

OWNER: loop5-neon.
Public API (from REVISION-PLAN.md / loop5-fable brief):
  props.make_tree(seed=0, compact=False) -> Empty at origin (pot base on z=0, level units):
      - Weathered terracotta pot (h ~ 0.34, r ~ 0.27, rolled rim, #B5654A) + dark soil & pebbles
      - Slender leaning grey-brown olive trunk + airy sub-branches (sway +/-1 deg)
      - Airy leaf clusters (sway +/-4 deg, ~2,000 real-geometry 2-sided olive leaves when compact=False)
      - Seamless loop every common.SEG_FRAMES (240 frames = 8.0 s @ 30 fps): baked keyframes
        frames 0..240 with frame 240 == frame 0 (zero Python handlers at render time)

  props.make_dressing(seed=0) -> Empty at origin with children in a station's OWN frame
      (level units, floor at z = common.Z_FLOOR), composed for common.py v3 straight nesting
      (THETA = 0, back-wall mold wait at (0, 2.3293), flip along -Y to (0, 1.4143),
      fixed front-right 16:9 camera (+2.3, -3.3, 2.4) & front 9:16 Short (+0.9, -3.9, 2.6)):
      - Back-left group  (x in [-2.64, -1.00], y in [1.68, 2.86], h <= 0.79 <= WALL_H):
          compact olive tree, fluted pale biscuit-clay amphora, ribbed terracotta lavender
          planter, low thyme herb pot, coiled seagrass basket with rolled linen
      - Left-wall group  (x in [-2.64, -1.52], y in [-1.10, 1.54], h <= 1.45):
          travertine plinth + hero full potted olive tree, hexagonal aged-brass evening lantern,
          handcrafted olivewood stool with folded linen cloth & cream stoneware water pitcher,
          wide trailing rosemary herb bowl, low weathered clay pebble pot
      - Back-right group (x in [1.08, 2.62], y in [1.86, 2.84], h <= 0.78 <= WALL_H):
          olivewood-and-travertine garden bench with terracotta water basin & rosemary pot,
          tall terracotta twin-handle oil jar, low companion terracotta pebble pot
      - Zero turquoise, zero loose sand, <= 250k tris, EEVEE Object-space procedural shaders,
        exact 240-frame sway closure, strict clearance from lens lines, brush area (>= 1.42),
        mold waiting spot / flip path (>= 0.95), and pocket rim overhang.

CLI:
  blender --factory-startup -b -P props.py -- --verify [--save-step]
  blender --factory-startup -b -P props.py -- --verify-dressing [--save-step]
  blender --factory-startup -b -P props.py -- --preview            (run via tools/q.sh!)
  blender --factory-startup -b -P props.py -- --preview-dressing   (run via tools/q.sh!)
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import common


# ==============================================================================
# Utilities
# ==============================================================================

def _srgb_to_linear(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
    return (*lin, 1.0)


def _fcurves_of(idb):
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


def _set_interp_linear(idb):
    for fc in _fcurves_of(idb):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def _frame_basis(tangent):
    """Return orthonormal right-handed basis (u, v, t) with t = normalized tangent."""
    t = tangent.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(t).normalized()
    v = t.cross(u).normalized()
    return u, v, t


def _add_tube_to_bmesh(bm, points, radii, segs=10, cap_start=True, cap_end=True,
                       flute_amp=0.0, flute_n=3, flute_twist=0.0):
    """Add an organic tapered tube along 3D polyline `points` with `radii` into `bm`."""
    n_pts = len(points)
    if n_pts < 2:
        return
    rings = []
    prev_u = None
    for i, (pt, rad) in enumerate(zip(points, radii)):
        if i == 0:
            tang = (points[1] - points[0]).normalized()
        elif i == n_pts - 1:
            tang = (points[-1] - points[-2]).normalized()
        else:
            tang = (points[i + 1] - points[i - 1]).normalized()

        if prev_u is None:
            u, v, _ = _frame_basis(tang)
        else:
            # Parallel transport to avoid sudden twist jumps
            u = prev_u - tang * prev_u.dot(tang)
            if u.length < 1e-5:
                u, v, _ = _frame_basis(tang)
            else:
                u.normalize()
                v = tang.cross(u).normalized()
        prev_u = u

        t_frac = i / max(n_pts - 1, 1)
        ring = []
        for j in range(segs):
            ang = 2.0 * math.pi * j / segs
            # Subtle organic olive-bark fluting stronger near base
            fl = 1.0 + flute_amp * (1.0 - t_frac) * math.sin(flute_n * ang + flute_twist * t_frac)
            r_loc = max(rad * fl, 0.0008)
            pos = pt + (u * math.cos(ang) + v * math.sin(ang)) * r_loc
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    for i in range(n_pts - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = True
            except ValueError:
                pass

    if cap_start:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.smooth = False
        except ValueError:
            pass
    if cap_end:
        try:
            f = bm.faces.new(rings[-1])
            f.smooth = True
        except ValueError:
            pass


# ==============================================================================
# Procedural Materials (EEVEE, Blender 5.2, Object-space coordinates)
# ==============================================================================

def terracotta_material():
    """Weathered Mediterranean terracotta pot (#B5654A) with subtle chalky mineral patina & matte grog bump."""
    mat = bpy.data.materials.get("OlivePotTerracotta")
    if mat is not None:
        return mat

    mat = bpy.data.materials.new("OlivePotTerracotta")
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (920, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (580, 0)
    bsdf.inputs["Diffuse Roughness"].default_value = 0.86
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Specular IOR Level"].default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1080, 0)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-860, 260)
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    # Soft weathered patina mottling
    noise_pat = nt.nodes.new("ShaderNodeTexNoise")
    noise_pat.location = (-860, 0)
    noise_pat.inputs["Scale"].default_value = 6.5
    noise_pat.inputs["Detail"].default_value = 6.0
    noise_pat.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], noise_pat.inputs["Vector"])

    # Fine clay grog pores
    noise_grog = nt.nodes.new("ShaderNodeTexNoise")
    noise_grog.location = (-860, -260)
    noise_grog.inputs["Scale"].default_value = 180.0
    noise_grog.inputs["Detail"].default_value = 7.0
    noise_grog.inputs["Roughness"].default_value = 0.72
    nt.links.new(tc.outputs["Object"], noise_grog.inputs["Vector"])

    # Subtle potter's wheel horizontal striations
    map_wheel = nt.nodes.new("ShaderNodeMapping")
    map_wheel.location = (-860, -480)
    map_wheel.inputs["Scale"].default_value = (1.0, 1.0, 26.0)
    nt.links.new(tc.outputs["Object"], map_wheel.inputs["Vector"])

    noise_wheel = nt.nodes.new("ShaderNodeTexNoise")
    noise_wheel.location = (-620, -480)
    noise_wheel.inputs["Scale"].default_value = 3.5
    noise_wheel.inputs["Detail"].default_value = 3.0
    nt.links.new(map_wheel.outputs["Vector"], noise_wheel.inputs["Vector"])

    # Base terracotta tone variation around #B5654A (AgX-compensated warm sun-baked clay, stays warm in shade)
    ramp_base = nt.nodes.new("ShaderNodeValToRGB")
    ramp_base.location = (-440, 120)
    cr = ramp_base.color_ramp
    cr.elements[0].position = 0.18
    cr.elements[0].color = _srgb_to_linear("#B46449")
    cr.elements[1].position = 0.85
    cr.elements[1].color = _srgb_to_linear("#DC8E6E")
    cr.elements.new(0.52).color = _srgb_to_linear("#C87758")
    nt.links.new(noise_pat.outputs["Fac"], ramp_base.inputs["Fac"])

    # Chalky mineral efflorescence band near lower-mid pot & under rim (z ~ 0.08..0.24)
    z_band = nt.nodes.new("ShaderNodeMapRange")
    z_band.location = (-580, 340)
    z_band.clamp = True
    z_band.inputs["From Min"].default_value = 0.03
    z_band.inputs["From Max"].default_value = 0.25
    nt.links.new(sep.outputs["Z"], z_band.inputs["Value"])

    # Combine noise_pat > 0.56 with height band for gentle pale sun-baked patina
    pat_mask = nt.nodes.new("ShaderNodeMapRange")
    pat_mask.location = (-440, -60)
    pat_mask.clamp = True
    pat_mask.inputs["From Min"].default_value = 0.54
    pat_mask.inputs["From Max"].default_value = 0.84
    pat_mask.inputs["To Min"].default_value = 0.0
    pat_mask.inputs["To Max"].default_value = 0.30
    nt.links.new(noise_pat.outputs["Fac"], pat_mask.inputs["Value"])

    mix_pat = nt.nodes.new("ShaderNodeMix")
    mix_pat.data_type = "RGBA"
    mix_pat.location = (-80, 180)
    mix_pat.inputs["B"].default_value = _srgb_to_linear("#D9C7B7")
    nt.links.new(pat_mask.outputs["Result"], mix_pat.inputs["Factor"])
    nt.links.new(ramp_base.outputs["Color"], mix_pat.inputs["A"])

    # Subtle darkened damp base ring (z < 0.08)
    base_dark = nt.nodes.new("ShaderNodeMapRange")
    base_dark.location = (-260, 420)
    base_dark.clamp = True
    base_dark.inputs["From Min"].default_value = 0.00
    base_dark.inputs["From Max"].default_value = 0.09
    base_dark.inputs["To Min"].default_value = 0.24
    base_dark.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], base_dark.inputs["Value"])

    mix_base = nt.nodes.new("ShaderNodeMix")
    mix_base.data_type = "RGBA"
    mix_base.location = (220, 220)
    mix_base.inputs["B"].default_value = _srgb_to_linear("#7E4230")
    nt.links.new(base_dark.outputs["Result"], mix_base.inputs["Factor"])
    nt.links.new(mix_pat.outputs["Result"], mix_base.inputs["A"])
    nt.links.new(mix_base.outputs["Result"], bsdf.inputs["Base Color"])

    # Matte porous terracotta roughness 0.78..0.92
    rough_map = nt.nodes.new("ShaderNodeMapRange")
    rough_map.location = (200, -40)
    rough_map.clamp = True
    rough_map.inputs["From Min"].default_value = 0.25
    rough_map.inputs["From Max"].default_value = 0.80
    rough_map.inputs["To Min"].default_value = 0.78
    rough_map.inputs["To Max"].default_value = 0.92
    nt.links.new(noise_pat.outputs["Fac"], rough_map.inputs["Value"])
    nt.links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])

    # Wheel rings + fine clay grog micro-bump
    bump_w = nt.nodes.new("ShaderNodeBump")
    bump_w.location = (40, -340)
    bump_w.inputs["Strength"].default_value = 0.09
    bump_w.inputs["Distance"].default_value = 0.0018
    nt.links.new(noise_wheel.outputs["Fac"], bump_w.inputs["Height"])

    bump_g = nt.nodes.new("ShaderNodeBump")
    bump_g.location = (280, -300)
    bump_g.inputs["Strength"].default_value = 0.22
    bump_g.inputs["Distance"].default_value = 0.0010
    nt.links.new(noise_grog.outputs["Fac"], bump_g.inputs["Height"])
    nt.links.new(bump_w.outputs["Normal"], bump_g.inputs["Normal"])
    nt.links.new(bump_g.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def soil_material():
    """Rich crumbly Mediterranean potting soil."""
    mat = bpy.data.materials.get("OlivePotSoil")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("OlivePotSoil")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.94
    bsdf.inputs["Diffuse Roughness"].default_value = 0.90
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 85.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = _srgb_to_linear("#2E231A")
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = _srgb_to_linear("#594635")
    nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.006
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def pebble_material():
    """Pale sun-bleached Mediterranean limestone & river pebbles."""
    mat = bpy.data.materials.get("OlivePotPebble")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("OlivePotPebble")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.74
    bsdf.inputs["Specular IOR Level"].default_value = 0.32
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = _srgb_to_linear("#B3A899")
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = _srgb_to_linear("#DDD5C8")
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def bark_material():
    """Silvery grey-brown weathered olive bark."""
    mat = bpy.data.materials.get("OliveBark")
    if mat is not None:
        return mat

    mat = bpy.data.materials.new("OliveBark")
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (440, 0)
    bsdf.inputs["Roughness"].default_value = 0.88
    bsdf.inputs["Diffuse Roughness"].default_value = 0.82
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-860, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-640, 0)
    mp.inputs["Scale"].default_value = (18.0, 18.0, 3.8)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-400, 80)
    noise.inputs["Scale"].default_value = 2.6
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.68
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-100, 160)
    cr = ramp.color_ramp
    cr.elements[0].position = 0.24
    cr.elements[0].color = _srgb_to_linear("#5E554B")   # warm grey-brown fissure
    cr.elements[1].position = 0.78
    cr.elements[1].color = _srgb_to_linear("#A49C8F")   # authentic silvery Mediterranean olive bark
    cr.elements.new(0.50).color = _srgb_to_linear("#82796D")  # luminous grey-brown midtone
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (160, -160)
    bump.inputs["Strength"].default_value = 0.42
    bump.inputs["Distance"].default_value = 0.0045
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def olive_leaf_material():
    """Two-sided olive leaf shader: olive-sage #7C8B5A waxy top, pale silvery-sage underside."""
    mat = bpy.data.materials.get("OliveLeaf")
    if mat is not None:
        return mat

    mat = bpy.data.materials.new("OliveLeaf")
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (560, 0)
    bsdf.inputs["IOR"].default_value = 1.44
    bsdf.inputs["Specular IOR Level"].default_value = 0.44
    bsdf.inputs["Coat Roughness"].default_value = 0.24
    bsdf.inputs["Subsurface Weight"].default_value = 0.16
    bsdf.inputs["Subsurface Scale"].default_value = 0.008
    bsdf.inputs["Subsurface Radius"].default_value = (0.85, 1.0, 0.35)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-560, 260)

    # Per-leaf subtle botanical variation stored as POINT float attribute `leaf_var`
    attr_var = nt.nodes.new("ShaderNodeAttribute")
    attr_var.location = (-560, 40)
    attr_var.attribute_name = "leaf_var"

    # Top-side warm olive-sage variation around #7C8B5A (stays warmly olive even in cool sky fill)
    ramp_top = nt.nodes.new("ShaderNodeValToRGB")
    ramp_top.location = (-260, 120)
    ct = ramp_top.color_ramp
    ct.elements[0].position = 0.0
    ct.elements[0].color = _srgb_to_linear("#738252")
    ct.elements[1].position = 1.0
    ct.elements[1].color = _srgb_to_linear("#9AA772")
    ct.elements.new(0.50).color = _srgb_to_linear("#84935F")
    nt.links.new(attr_var.outputs["Fac"], ramp_top.inputs["Fac"])

    # Underside pale silvery-sage variation around #C2CCB2
    ramp_bot = nt.nodes.new("ShaderNodeValToRGB")
    ramp_bot.location = (-260, -140)
    cb = ramp_bot.color_ramp
    cb.elements[0].position = 0.0
    cb.elements[0].color = _srgb_to_linear("#B3BFA2")
    cb.elements[1].position = 1.0
    cb.elements[1].color = _srgb_to_linear("#D2DBC3")
    nt.links.new(attr_var.outputs["Fac"], ramp_bot.inputs["Fac"])

    # Mix top vs silver underside via Backfacing!
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.location = (180, 180)
    nt.links.new(geom.outputs["Backfacing"], mix_col.inputs["Factor"])
    nt.links.new(ramp_top.outputs["Color"], mix_col.inputs["A"])
    nt.links.new(ramp_bot.outputs["Color"], mix_col.inputs["B"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Waxy top roughness ~0.40 vs matte velvety silvery underside ~0.72
    mix_rough = nt.nodes.new("ShaderNodeMix")
    mix_rough.data_type = "FLOAT"
    mix_rough.location = (180, -40)
    mix_rough.inputs["A"].default_value = 0.40
    mix_rough.inputs["B"].default_value = 0.72
    nt.links.new(geom.outputs["Backfacing"], mix_rough.inputs["Factor"])
    nt.links.new(mix_rough.outputs["Result"], bsdf.inputs["Roughness"])

    # Subtle waxy clearcoat only on top side
    mix_coat = nt.nodes.new("ShaderNodeMix")
    mix_coat.data_type = "FLOAT"
    mix_coat.location = (180, -200)
    mix_coat.inputs["A"].default_value = 0.16
    mix_coat.inputs["B"].default_value = 0.0
    nt.links.new(geom.outputs["Backfacing"], mix_coat.inputs["Factor"])
    nt.links.new(mix_coat.outputs["Result"], bsdf.inputs["Coat Weight"])

    # Soft velvety sheen on silvery underside
    mix_sheen = nt.nodes.new("ShaderNodeMix")
    mix_sheen.data_type = "FLOAT"
    mix_sheen.location = (180, -340)
    mix_sheen.inputs["A"].default_value = 0.04
    mix_sheen.inputs["B"].default_value = 0.28
    nt.links.new(geom.outputs["Backfacing"], mix_sheen.inputs["Factor"])
    nt.links.new(mix_sheen.outputs["Result"], bsdf.inputs["Sheen Weight"])

    return mat


# ==============================================================================
# Geometry Builders (Pot, Soil, Trunk, Branches, Real-Geometry Olive Leaves)
# ==============================================================================

def _build_terracotta_pot(prefix, parent, rng):
    """Classic tapered Mediterranean terracotta pot (base z=0, h=0.34, rolled rim r=0.27) + soil + pebbles."""
    # Lathe profile (r, z) traced continuously: bottom outer -> wall -> rolled rim -> inner wall -> inner floor
    prof = [
        (0.004, 0.000), (0.184, 0.000), (0.189, 0.004), (0.191, 0.012),
        (0.205, 0.070), (0.222, 0.140), (0.237, 0.205), (0.246, 0.252),
        # Subtle decorative potter's ring groove right below collar
        (0.244, 0.262), (0.249, 0.272), (0.252, 0.278),
        # Rolled terracotta rim collar (out to r = 0.270, h = 0.340!)
        (0.263, 0.281), (0.269, 0.289), (0.271, 0.305), (0.270, 0.324),
        (0.266, 0.335), (0.258, 0.340), (0.246, 0.340), (0.237, 0.335),
        # Inner cavity wall down past soil level
        (0.232, 0.324), (0.224, 0.270), (0.180, 0.260),
    ]
    n_t = 64
    theta = np.linspace(0.0, 2.0 * math.pi, n_t, endpoint=False)
    bm = bmesh.new()
    rings = []
    for r, z in prof:
        ring = [bm.verts.new((r * math.cos(a), r * math.sin(a), z)) for a in theta]
        rings.append(ring)

    # Bottom cap center & inner floor center
    v_bot = bm.verts.new((0.0, 0.0, 0.0))
    v_in = bm.verts.new((0.0, 0.0, 0.260))

    for j in range(n_t):
        jn = (j + 1) % n_t
        bm.faces.new((v_bot, rings[0][jn], rings[0][j])).smooth = False

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        is_flat = (i == 0)
        for j in range(n_t):
            jn = (j + 1) % n_t
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = not is_flat

    for j in range(n_t):
        jn = (j + 1) % n_t
        bm.faces.new((v_in, rings[-1][j], rings[-1][jn])).smooth = False

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{prefix}_Pot")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(terracotta_material())
    pot = bpy.data.objects.new(f"{prefix}_Pot", mesh)
    bpy.context.scene.collection.objects.link(pot)
    pot.parent = parent

    # Organic lumpy dark soil mound sitting inside pot rim (z ~ 0.296..0.320)
    bm_s = bmesh.new()
    n_rs, n_ts = 8, 36
    s_rings = []
    for ir in range(1, n_rs + 1):
        rf = (ir / n_rs) * 0.233
        ring = []
        for it in range(n_ts):
            a = 2.0 * math.pi * it / n_ts
            x, y = rf * math.cos(a), rf * math.sin(a)
            # Gentle mound around trunk + organic clod bump
            z_base = 0.298 + 0.022 * (1.0 - (ir / n_rs) ** 1.4)
            z_bump = 0.006 * math.sin(x * 38.0 + 1.2) * math.cos(y * 34.0 - 0.7) * (1.0 - 0.5 * (ir / n_rs))
            ring.append(bm_s.verts.new((x, y, z_base + z_bump)))
        s_rings.append(ring)
    v_sc = bm_s.verts.new((0.0, 0.0, 0.320))
    for it in range(n_ts):
        itn = (it + 1) % n_ts
        bm_s.faces.new((v_sc, s_rings[0][it], s_rings[0][itn])).smooth = True
    for ir in range(n_rs - 1):
        for it in range(n_ts):
            itn = (it + 1) % n_ts
            bm_s.faces.new((s_rings[ir][it], s_rings[ir + 1][it], s_rings[ir + 1][itn], s_rings[ir][itn])).smooth = True

    ms = bpy.data.meshes.new(f"{prefix}_Soil")
    bm_s.to_mesh(ms)
    bm_s.free()
    ms.materials.append(soil_material())
    soil = bpy.data.objects.new(f"{prefix}_Soil", ms)
    bpy.context.scene.collection.objects.link(soil)
    soil.parent = parent

    # 9 small sun-bleached Mediterranean limestone pebbles resting on soil
    bm_p = bmesh.new()
    for _ in range(9):
        rad_pos = rng.uniform(0.08, 0.185)
        ang_pos = rng.uniform(0.0, 2.0 * math.pi)
        px, py = rad_pos * math.cos(ang_pos), rad_pos * math.sin(ang_pos)
        pz = 0.299 + 0.018 * (1.0 - (rad_pos / 0.23) ** 1.4)
        sx = rng.uniform(0.014, 0.026)
        sy = rng.uniform(0.011, 0.021)
        sz = rng.uniform(0.006, 0.011)
        rot = Euler((rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 6.28))).to_matrix().to_4x4()
        mat_p = Matrix.Translation((px, py, pz)) @ rot @ Matrix.Diagonal((sx, sy, sz, 1.0))
        bmesh.ops.create_icosphere(bm_p, subdivisions=1, radius=1.0, matrix=mat_p)
    for f in bm_p.faces:
        f.smooth = True
    mp = bpy.data.meshes.new(f"{prefix}_Pebbles")
    bm_p.to_mesh(mp)
    bm_p.free()
    mp.materials.append(pebble_material())
    peb = bpy.data.objects.new(f"{prefix}_Pebbles", mp)
    bpy.context.scene.collection.objects.link(peb)
    peb.parent = parent

    return pot


def _add_olive_leaf_to_bmesh(bm, var_layer, base_pos, direction, up_hint, length, width, var_val):
    """Add one sculpted 3D lanceolate olive leaf (7 verts, 6 tris, subtle V-trough + gentle arch).

    Face normal points toward +up_hint (top = olive-sage #7C8B5A; underside Backfacing = silver).
    """
    fwd = direction.normalized()
    # Orthogonalize up_hint
    side = fwd.cross(up_hint)
    if side.length < 1e-5:
        side = fwd.cross(Vector((1.0, 0.0, 0.0)))
        if side.length < 1e-5:
            side = fwd.cross(Vector((0.0, 1.0, 0.0)))
    side.normalize()
    up = side.cross(fwd).normalized()

    hw_mid = 0.50 * width
    hw_hi = 0.34 * width
    v_fold = 0.14 * width    # crisp natural botanical V-fold along midrib
    arch_mid = 0.08 * length
    arch_hi = 0.07 * length
    tip_drop = -0.02 * length

    p0 = base_pos
    p1_l = base_pos + fwd * (0.36 * length) - side * hw_mid + up * (arch_mid + v_fold)
    p1_c = base_pos + fwd * (0.38 * length) + up * arch_mid
    p1_r = base_pos + fwd * (0.36 * length) + side * hw_mid + up * (arch_mid + v_fold)
    p2_l = base_pos + fwd * (0.72 * length) - side * hw_hi + up * (arch_hi + 0.75 * v_fold)
    p2_r = base_pos + fwd * (0.72 * length) + side * hw_hi + up * (arch_hi + 0.75 * v_fold)
    p3 = base_pos + fwd * length + up * tip_drop

    verts = [bm.verts.new(p) for p in (p0, p1_l, p1_c, p1_r, p2_l, p2_r, p3)]
    for v in verts:
        v[var_layer] = var_val

    # Winding so normal points along +up (side x fwd = +up, so (p0, p1_r, p1_c) -> (p1_r-p0)x(p1_c-p0) = +side x +fwd = +up?
    # Check: side = fwd x up => side x fwd = (fwd x up) x fwd = +up!
    # Wait: (p1_r - p0) is +fwd + side, (p1_c - p0) is +fwd => (+fwd + side) x (+fwd) = side x fwd = +up! YES!
    tris = [
        (verts[0], verts[3], verts[2]),
        (verts[0], verts[2], verts[1]),
        (verts[2], verts[3], verts[5]),
        (verts[2], verts[5], verts[4]),
        (verts[2], verts[4], verts[1]),
        (verts[4], verts[5], verts[6]),
    ]
    for tri in tris:
        try:
            f = bm.faces.new(tri)
            f.smooth = True
        except ValueError:
            pass


def _build_leaf_cluster(name, parent, local_pivot, grow_dir, rng, n_sprigs=5,
                        sprig_len_range=(0.17, 0.28), leaf_len_range=(0.072, 0.100)):
    """Build one airy olive foliage cluster (woody sprigs + ~105-125 sculpted 2-sided olive leaves)
    in its own local coordinates centered at `local_pivot`, ready for +/-4 deg sway animation.

    Returns (cluster_obj, leaf_count).
    """
    bm_wood = bmesh.new()
    bm_leaf = bmesh.new()
    var_layer = bm_leaf.verts.layers.float.new("leaf_var")

    g_u, g_v, g_t = _frame_basis(grow_dir)
    leaf_count = 0

    for si in range(n_sprigs):
        # Fan sprigs gracefully outward & upward with generous air pockets!
        az = 2.0 * math.pi * (si + rng.uniform(-0.22, 0.22)) / n_sprigs
        spread = rng.uniform(0.32, 0.78) if si > 0 else rng.uniform(0.08, 0.28)
        s_dir = (g_t * math.cos(spread) + (g_u * math.cos(az) + g_v * math.sin(az)) * math.sin(spread)).normalized()
        # Gently lift sprigs slightly toward sunlight
        s_dir = (s_dir + Vector((0.0, 0.0, 0.22))).normalized()
        s_len = rng.uniform(*sprig_len_range)

        # Build graceful slightly-curving olive twig (5 control pts)
        curve_side = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.1, 0.5))).normalized()
        pts = []
        rads = []
        n_seg_p = 5
        for k in range(n_seg_p):
            u = k / (n_seg_p - 1)
            arch = curve_side * (0.025 * math.sin(u * math.pi)) + Vector((0.0, 0.0, -0.018 * u * u))
            pts.append(s_dir * (s_len * u) + arch)
            rads.append(0.0042 * (1.0 - 0.58 * u))
        _add_tube_to_bmesh(bm_wood, pts, rads, segs=5, cap_start=(si == 0), cap_end=True)

        # Populate opposite decussate olive leaf pairs along the shoot (authentic Olea europaea phyllotaxis!)
        # 9-12 opposite pairs per twig + 1 terminal leaf => ~2,050 leaves across 18 airy clusters
        n_nodes = rng.integers(10, 13)
        su, sv, _ = _frame_basis(s_dir)
        for ni in range(1, n_nodes + 1):
            u = 0.14 + 0.84 * (ni / n_nodes)
            # Interpolate twig centerline position
            idx_f = u * (n_seg_p - 1)
            i0 = min(int(idx_f), n_seg_p - 2)
            frac = idx_f - i0
            node_pos = pts[i0].lerp(pts[i0 + 1], frac)
            twig_t = (pts[i0 + 1] - pts[i0]).normalized()

            # Decussate 90 deg rotation per node + subtle organic twist
            rot_ang = (ni * 0.5 * math.pi) + rng.uniform(-0.28, 0.28)
            pair_axis = (su * math.cos(rot_ang) + sv * math.sin(rot_ang)).normalized()

            for sign in (-1.0, 1.0):
                # Leaf sprays forward at ~48-68 deg from stem
                lat = pair_axis * sign
                l_dir = (twig_t * rng.uniform(0.42, 0.72) + lat * rng.uniform(0.75, 1.0)
                         + Vector((0.0, 0.0, rng.uniform(-0.18, 0.25)))).normalized()
                # Tilt leaf face mostly upward with organic sun-seeking flutter so BOTH olive-sage tops
                # and silvery-sage undersides catch the 35 deg camera & golden sun!
                up_h = (Vector((0.0, 0.0, 1.0)) + lat * rng.uniform(-0.45, 0.55)
                        + Vector((rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), 0.0))).normalized()
                l_len = rng.uniform(*leaf_len_range) * (0.88 + 0.22 * math.sin(u * math.pi))
                l_wid = l_len * rng.uniform(0.22, 0.28)
                v_val = float(rng.uniform(0.0, 1.0))
                _add_olive_leaf_to_bmesh(bm_leaf, var_layer, node_pos, l_dir, up_h, l_len, l_wid, v_val)
                leaf_count += 1

        # Graceful terminal pair + tip leaf at end of sprig
        tip_pos = pts[-1]
        tip_dir = (pts[-1] - pts[-2]).normalized()
        _add_olive_leaf_to_bmesh(
            bm_leaf, var_layer, tip_pos, tip_dir,
            Vector((rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), 1.0)).normalized(),
            rng.uniform(*leaf_len_range) * 0.92,
            rng.uniform(*leaf_len_range) * 0.23,
            float(rng.uniform(0.2, 0.9)),
        )
        leaf_count += 1

    # Merge twigs (slot 0 = bark) and leaves (slot 1 = olive leaf) into ONE lightweight mesh per cluster!
    for f in bm_wood.faces:
        f.material_index = 0
    for f in bm_leaf.faces:
        f.material_index = 1

    # Transfer wood geometry into bm_leaf cleanly via mesh join (preserving leaf_var attribute!)
    m_leaf = bpy.data.meshes.new(f"{name}_Ltmp")
    bm_leaf.to_mesh(m_leaf)
    bm_leaf.free()

    m_wood = bpy.data.meshes.new(f"{name}_Wtmp")
    bm_wood.to_mesh(m_wood)
    bm_wood.free()

    # Combine both into one final mesh preserving materials & leaf_var
    bm_all = bmesh.new()
    bm_all.from_mesh(m_wood)
    for f in bm_all.faces:
        f.material_index = 0
    bm_all.from_mesh(m_leaf)
    # Fix material index for newly appended leaf faces (material_index 1)
    n_wood_faces = len(m_wood.polygons)
    bm_all.faces.ensure_lookup_table()
    for fi in range(n_wood_faces, len(bm_all.faces)):
        bm_all.faces[fi].material_index = 1

    mesh = bpy.data.meshes.new(name)
    bm_all.to_mesh(mesh)
    bm_all.free()
    bpy.data.meshes.remove(m_leaf)
    bpy.data.meshes.remove(m_wood)

    mesh.materials.append(bark_material())
    mesh.materials.append(olive_leaf_material())
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = local_pivot
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    return obj, leaf_count


def _bake_loop_sway(obj, amp_deg, rng, n_frames=None):
    """Bake seamless periodic breeze sway keyframes over frames 0..N (frame N == frame 0 exactly).

    Combines 1x and 2x harmonics of the station period (common.SEG_FRAMES = 240) with unique per-object phase.
    """
    if n_frames is None:
        n_frames = common.SEG_FRAMES  # 240

    obj.rotation_mode = "XYZ"
    base_rx, base_ry, base_rz = obj.rotation_euler
    amp = math.radians(amp_deg)

    # Unique per-node phases across 1x (primary breeze swell) and 2x (gentle secondary gust)
    ph1 = float(rng.uniform(0.0, 2.0 * math.pi))
    ph2 = float(rng.uniform(0.0, 2.0 * math.pi))
    ph3 = float(rng.uniform(0.0, 2.0 * math.pi))
    ph4 = float(rng.uniform(0.0, 2.0 * math.pi))

    # Dominant gentle breeze direction + subtle secondary cross-axis sway
    ax_w, ay_w, az_w = 0.92, 0.72, 0.35

    for f in range(0, n_frames + 1):
        # Enforce bit-exact equality at frame N == frame 0!
        fe = 0 if f == n_frames else f
        a1 = 2.0 * math.pi * fe / n_frames
        a2 = 4.0 * math.pi * fe / n_frames

        drx = amp * ax_w * (0.70 * math.sin(a1 + ph1) + 0.30 * math.sin(a2 + ph2))
        dry = amp * ay_w * (0.68 * math.sin(a1 + ph1 + 1.05) + 0.32 * math.sin(a2 + ph3))
        drz = amp * az_w * (0.65 * math.sin(a1 + ph1 + 2.25) + 0.35 * math.sin(a2 + ph4))

        obj.rotation_euler = (base_rx + drx, base_ry + dry, base_rz + drz)
        obj.keyframe_insert("rotation_euler", frame=f)

    _set_interp_linear(obj)


# ==============================================================================
# Public API: props.make_tree(seed=0, compact=False)
# ==============================================================================

def make_tree(seed=0, compact=False):
    """Build and return a potted Mediterranean olive tree Empty (pot base on z=0, level units).

    Dimensions (compact=False): pot h~0.34, r~0.27; canopy center ~z=1.25, radius ~0.65; total height ~1.90.
    ~2,000 real-geometry 2-sided olive leaves (or ~950 when compact=True for smaller background saplings).
    Seamless common.SEG_FRAMES (240f = 8.0 s @ 30 fps) breeze sway: sub-branches +/-1 deg, leaf clusters +/-4 deg.
    """
    rng = np.random.default_rng(7001 + int(seed) * 3571)
    prefix = f"OliveTree_{seed}" if not compact else f"OliveSapling_{seed}"

    root = bpy.data.objects.new(prefix, None)
    root.empty_display_size = 0.25
    bpy.context.scene.collection.objects.link(root)

    # 1. Weathered terracotta pot + soil + Mediterranean pebbles
    _build_terracotta_pot(prefix, root, rng)

    # 2. Slender leaning grey-brown olive trunk (z = 0.28 -> fork crown z = 0.84)
    lean_az = float(rng.uniform(0.0, 2.0 * math.pi))
    lean_vec = Vector((math.cos(lean_az), math.sin(lean_az), 0.0))
    perp_vec = Vector((-math.sin(lean_az), math.cos(lean_az), 0.0))

    trunk_pts = []
    trunk_rads = []
    n_tr = 11
    lean_scale = 0.068 if compact else 0.090
    for i in range(n_tr):
        u = i / (n_tr - 1)
        z = 0.28 + (0.50 if compact else 0.56) * u
        off = (lean_vec * (lean_scale * math.sin(u * 0.62 * math.pi))
               + perp_vec * (0.018 * math.sin(u * 1.35 * math.pi)))
        trunk_pts.append(Vector((off.x, off.y, z)))
        flare = 0.017 * ((1.0 - min(1.0, u / 0.22)) ** 2)
        trunk_rads.append(0.044 - 0.022 * u + flare)

    bm_tr = bmesh.new()
    _add_tube_to_bmesh(bm_tr, trunk_pts, trunk_rads, segs=12 if compact else 14,
                       cap_start=True, cap_end=True, flute_amp=0.14, flute_n=3, flute_twist=1.4)
    knot_base = trunk_pts[5]
    knot_dir = (perp_vec * 0.85 + Vector((0, 0, 0.52))).normalized()
    _add_tube_to_bmesh(bm_tr, [knot_base, knot_base + knot_dir * 0.042], [0.016, 0.010], segs=7)

    m_tr = bpy.data.meshes.new(f"{prefix}_Trunk")
    bm_tr.to_mesh(m_tr)
    bm_tr.free()
    m_tr.materials.append(bark_material())
    trunk_obj = bpy.data.objects.new(f"{prefix}_Trunk", m_tr)
    bpy.context.scene.collection.objects.link(trunk_obj)
    trunk_obj.parent = root

    # 3. Airy structural sub-branches (sway +/-1 deg) + open-spaced leaf clusters (sway +/-4 deg)
    if compact:
        branch_specs = [
            (10,  20.0, 62.0, 0.48, 0.019, [
                (0.45, ( 0.12,  0.05, 0.07), ( 0.38,  0.22, 0.89), 4),
                (0.76, (-0.12,  0.08, 0.08), (-0.36,  0.28, 0.88), 4),
                (1.00, ( 0.02, -0.05, 0.06), ( 0.08, -0.15, 0.98), 4),
            ]),
            ( 8, 130.0, 44.0, 0.44, 0.018, [
                (0.48, (-0.06,  0.10, 0.09), (-0.45,  0.50, 0.74), 4),
                (0.92, (-0.08, -0.06, 0.07), (-0.65, -0.20, 0.72), 4),
            ]),
            ( 9, -45.0, 46.0, 0.44, 0.018, [
                (0.50, ( 0.09, -0.09, 0.10), ( 0.48, -0.42, 0.76), 4),
                (0.95, ( 0.08,  0.06, 0.07), ( 0.65,  0.25, 0.71), 4),
            ]),
            ( 7, -145.0, 38.0, 0.42, 0.017, [
                (0.52, (-0.08, -0.09, 0.09), (-0.54, -0.46, 0.70), 4),
                (0.96, ( 0.02, -0.09, 0.07), (-0.24, -0.68, 0.69), 4),
            ]),
        ]
    else:
        branch_specs = [
            # (trunk_idx, azimuth_deg, elev_from_horiz_deg, length, base_r, cluster_defs)
            # Bough 0: Graceful cohesive upper crown leader
            (10,  18.0, 62.0, 0.58, 0.021, [
                (0.42, ( 0.14,  0.06, 0.08), ( 0.42,  0.22, 0.88), 5),
                (0.68, (-0.16,  0.10, 0.10), (-0.42,  0.30, 0.86), 5),
                (0.86, ( 0.10, -0.14, 0.09), ( 0.30, -0.40, 0.86), 5),
                (1.00, (-0.04,  0.02, 0.06), (-0.12,  0.10, 0.98), 5),
            ]),
            # Bough 1: Sweeping front-left airy arm
            ( 8, 138.0, 42.0, 0.53, 0.020, [
                (0.45, (-0.05,  0.12, 0.10), (-0.45,  0.55, 0.70), 4),
                (0.75, (-0.11, -0.09, 0.07), (-0.70, -0.35, 0.62), 5),
                (0.98, (-0.06,  0.05, 0.07), (-0.70,  0.25, 0.66), 5),
                (0.66, ( 0.06, -0.11, 0.15), ( 0.12, -0.52, 0.84), 4),
            ]),
            # Bough 2: Sweeping back-right airy arm
            ( 9, -48.0, 46.0, 0.52, 0.020, [
                (0.48, ( 0.10, -0.10, 0.12), ( 0.52, -0.45, 0.72), 5),
                (0.80, ( 0.12,  0.09, 0.09), ( 0.70,  0.30, 0.65), 5),
                (1.00, ( 0.05, -0.07, 0.08), ( 0.58, -0.42, 0.69), 5),
                (0.64, (-0.07, -0.11, 0.15), (-0.22, -0.52, 0.82), 4),
            ]),
            # Bough 3: Graceful lower-mid back-left arm
            ( 6, -142.0, 34.0, 0.50, 0.019, [
                (0.50, (-0.10, -0.10, 0.11), (-0.58, -0.50, 0.64), 4),
                (0.84, (-0.09, -0.11, 0.06), (-0.70, -0.52, 0.49), 5),
                (1.00, ( 0.04, -0.09, 0.08), (-0.25, -0.72, 0.64), 5),
            ]),
            # Bough 4: Airy mid-high north-east counter-arm
            ( 8,  76.0, 50.0, 0.50, 0.019, [
                (0.46, ( 0.09,  0.10, 0.10), ( 0.38,  0.58, 0.72), 4),
                (0.76, (-0.08,  0.13, 0.10), (-0.28,  0.66, 0.69), 5),
                (0.98, ( 0.06,  0.10, 0.08), ( 0.32,  0.64, 0.70), 5),
                (0.64, ( 0.11, -0.05, 0.14), ( 0.58, -0.15, 0.80), 4),
            ]),
        ]

    az_rot_seed = float(rng.uniform(0.0, 2.0 * math.pi))
    total_leaves = 0
    cluster_idx = 0

    for bi, (t_idx, az_deg, el_deg, b_len, b_rad, c_defs) in enumerate(branch_specs):
        fork_pt = trunk_pts[t_idx].copy()
        az = math.radians(az_deg) + az_rot_seed + float(rng.uniform(-0.14, 0.14))
        el = math.radians(el_deg) + float(rng.uniform(-0.07, 0.07))
        b_dir = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))).normalized()

        # Build organic curving primary bough in local coordinates relative to fork_pt
        # Nest base slightly (-0.025) into trunk so junction is 100% seamless in close-up!
        b_pts = [-b_dir * 0.025]
        b_rads = [b_rad * 1.06]
        n_bp = 7
        bend_side = Vector((-math.sin(az), math.cos(az), 0.0)) * float(rng.uniform(-0.055, 0.055))
        for k in range(n_bp):
            u = k / (n_bp - 1)
            # Olive limbs arc outward first, then lift gracefully upward toward sun!
            p = b_dir * (b_len * u) + bend_side * math.sin(u * math.pi) + Vector((0, 0, 0.055 * (u ** 1.8)))
            b_pts.append(p)
            b_rads.append(b_rad * (1.0 - 0.62 * u))

        bm_b = bmesh.new()
        _add_tube_to_bmesh(bm_b, b_pts, b_rads, segs=8, cap_start=True, cap_end=True, flute_amp=0.06)

        # Build slender secondary twigs from bough out to each leaf cluster pivot!
        # Use b_pts[1:] for t_u indexing (index 0 is the nested trunk socket)
        b_body_pts = b_pts[1:]
        b_body_rads = b_rads[1:]
        cluster_pivots = []
        for t_u, off_raw, g_raw, n_spr in c_defs:
            idx_f = t_u * (n_bp - 1)
            i0 = min(int(idx_f), n_bp - 2)
            p_start = b_body_pts[i0].lerp(b_body_pts[i0 + 1], idx_f - i0)

            # Rotate raw local offset & growth direction by seed yaw so tree seeds vary naturally
            c_rot, s_rot = math.cos(az_rot_seed), math.sin(az_rot_seed)
            ox = off_raw[0] * c_rot - off_raw[1] * s_rot + float(rng.uniform(-0.03, 0.03))
            oy = off_raw[0] * s_rot + off_raw[1] * c_rot + float(rng.uniform(-0.03, 0.03))
            oz = off_raw[2] + float(rng.uniform(-0.02, 0.03))
            p_end = p_start + Vector((ox, oy, oz))

            # Slight midpoint arch on secondary twig
            p_mid = p_start.lerp(p_end, 0.5) + Vector((0.0, 0.0, 0.018))
            r_s = max(b_body_rads[i0] * 0.68, 0.006)
            _add_tube_to_bmesh(bm_b, [p_start, p_mid, p_end], [r_s, r_s * 0.72, 0.0048], segs=6)

            gx = g_raw[0] * c_rot - g_raw[1] * s_rot
            gy = g_raw[0] * s_rot + g_raw[1] * c_rot
            g_dir = Vector((gx, gy, g_raw[2])).normalized()
            cluster_pivots.append((p_end, g_dir, n_spr))

        m_b = bpy.data.meshes.new(f"{prefix}_Branch_{bi}")
        bm_b.to_mesh(m_b)
        bm_b.free()
        m_b.materials.append(bark_material())
        b_obj = bpy.data.objects.new(f"{prefix}_Branch_{bi}", m_b)
        b_obj.location = fork_pt
        bpy.context.scene.collection.objects.link(b_obj)
        b_obj.parent = trunk_obj

        # Bake seamless +/-1.0 deg sub-branch breeze sway over frames 0..210!
        _bake_loop_sway(b_obj, amp_deg=float(rng.uniform(0.85, 1.05)), rng=rng)

        # Attach airy swaying leaf clusters (+/-4.0 deg) to this sub-branch!
        for p_piv, g_dir, n_spr in cluster_pivots:
            c_obj, n_lf = _build_leaf_cluster(
                f"{prefix}_Cluster_{cluster_idx:02d}",
                parent=b_obj,
                local_pivot=p_piv,
                grow_dir=g_dir,
                rng=rng,
                n_sprigs=n_spr,
                sprig_len_range=(0.15, 0.24),
                leaf_len_range=(0.072, 0.098),
            )
            _bake_loop_sway(c_obj, amp_deg=float(rng.uniform(3.4, 4.2)), rng=rng)
            total_leaves += n_lf
            cluster_idx += 1

    root["leaf_count"] = total_leaves
    root["cluster_count"] = cluster_idx
    return root


# ==============================================================================
# Courtyard Dressing Procedural Materials (EEVEE, Object-space, zero turquoise)
# ==============================================================================

def _mix_rgba(nt, fac, a, b):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    for idx, val in ((0, fac), (6, a), (7, b)):
        if isinstance(val, bpy.types.NodeSocket):
            nt.links.new(val, m.inputs[idx])
        else:
            m.inputs[idx].default_value = val
    return m.outputs[2]


def _make_ramp(nt, fac, stops):
    r = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(fac, r.inputs["Fac"])
    cr = r.color_ramp
    while len(cr.elements) < len(stops):
        cr.elements.new(0.5)
    for el, (pos, col) in zip(cr.elements, stops):
        el.position = pos
        el.color = _srgb_to_linear(col) if isinstance(col, str) else col
    return r.outputs["Color"]


def biscuit_clay_material():
    """Pale sun-baked Mediterranean cream-buff earthenware (#D8C4AC) with matte mineral grog."""
    mat = bpy.data.materials.get("CourtBiscuitClay")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtBiscuitClay")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Diffuse Roughness"].default_value = 0.88
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_pat = nt.nodes.new("ShaderNodeTexNoise")
    n_pat.inputs["Scale"].default_value = 7.0
    n_pat.inputs["Detail"].default_value = 5.0
    n_pat.inputs["Roughness"].default_value = 0.60
    nt.links.new(tc.outputs["Object"], n_pat.inputs["Vector"])

    n_grog = nt.nodes.new("ShaderNodeTexNoise")
    n_grog.inputs["Scale"].default_value = 190.0
    n_grog.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n_grog.inputs["Vector"])

    mp_w = nt.nodes.new("ShaderNodeMapping")
    mp_w.inputs["Scale"].default_value = (1.0, 1.0, 28.0)
    nt.links.new(tc.outputs["Object"], mp_w.inputs["Vector"])
    n_wheel = nt.nodes.new("ShaderNodeTexNoise")
    n_wheel.inputs["Scale"].default_value = 3.2
    nt.links.new(mp_w.outputs["Vector"], n_wheel.inputs["Vector"])

    col = _make_ramp(nt, n_pat.outputs["Fac"], [
        (0.20, "#C7B096"), (0.52, "#DBC9B4"), (0.86, "#E8DAC8"),
    ])
    nt.links.new(col, bsdf.inputs["Base Color"])

    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.clamp = True
    rm.inputs["From Min"].default_value = 0.25
    rm.inputs["From Max"].default_value = 0.80
    rm.inputs["To Min"].default_value = 0.80
    rm.inputs["To Max"].default_value = 0.93
    nt.links.new(n_pat.outputs["Fac"], rm.inputs["Value"])
    nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])

    bw = nt.nodes.new("ShaderNodeBump")
    bw.inputs["Strength"].default_value = 0.08
    bw.inputs["Distance"].default_value = 0.0015
    nt.links.new(n_wheel.outputs["Fac"], bw.inputs["Height"])
    bg = nt.nodes.new("ShaderNodeBump")
    bg.inputs["Strength"].default_value = 0.18
    bg.inputs["Distance"].default_value = 0.0009
    nt.links.new(n_grog.outputs["Fac"], bg.inputs["Height"])
    nt.links.new(bw.outputs["Normal"], bg.inputs["Normal"])
    nt.links.new(bg.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def travertine_material():
    """Warm honey Mediterranean travertine limestone (#DCD0BC) with sedimentary veining & subtle pores."""
    mat = bpy.data.materials.get("CourtTravertine")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtTravertine")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Diffuse Roughness"].default_value = 0.78
    bsdf.inputs["Specular IOR Level"].default_value = 0.30
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp_v = nt.nodes.new("ShaderNodeMapping")
    mp_v.inputs["Scale"].default_value = (1.6, 2.2, 11.0)
    nt.links.new(tc.outputs["Object"], mp_v.inputs["Vector"])

    n_vein = nt.nodes.new("ShaderNodeTexNoise")
    n_vein.inputs["Scale"].default_value = 3.8
    n_vein.inputs["Detail"].default_value = 8.0
    n_vein.inputs["Roughness"].default_value = 0.65
    n_vein.inputs["Distortion"].default_value = 0.45
    nt.links.new(mp_v.outputs["Vector"], n_vein.inputs["Vector"])

    n_pit = nt.nodes.new("ShaderNodeTexNoise")
    n_pit.inputs["Scale"].default_value = 65.0
    n_pit.inputs["Detail"].default_value = 6.0
    nt.links.new(mp_v.outputs["Vector"], n_pit.inputs["Vector"])

    col = _make_ramp(nt, n_vein.outputs["Fac"], [
        (0.22, "#C2B198"), (0.50, "#D8CAB4"), (0.82, "#E7DEC9"),
    ])
    nt.links.new(col, bsdf.inputs["Base Color"])

    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.clamp = True
    rm.inputs["From Min"].default_value = 0.20
    rm.inputs["From Max"].default_value = 0.80
    rm.inputs["To Min"].default_value = 0.66
    rm.inputs["To Max"].default_value = 0.84
    nt.links.new(n_vein.outputs["Fac"], rm.inputs["Value"])
    nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])

    b1 = nt.nodes.new("ShaderNodeBump")
    b1.inputs["Strength"].default_value = 0.14
    b1.inputs["Distance"].default_value = 0.0025
    nt.links.new(n_vein.outputs["Fac"], b1.inputs["Height"])
    b2 = nt.nodes.new("ShaderNodeBump")
    b2.inputs["Strength"].default_value = 0.20
    b2.inputs["Distance"].default_value = 0.0014
    nt.links.new(n_pit.outputs["Fac"], b2.inputs["Height"])
    nt.links.new(b1.outputs["Normal"], b2.inputs["Normal"])
    nt.links.new(b2.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def olivewood_material():
    """Sun-weathered Mediterranean olivewood (#8B6D50) with swirling figure & pale silvered grain."""
    mat = bpy.data.materials.get("CourtOlivewood")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtOlivewood")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Diffuse Roughness"].default_value = 0.72
    bsdf.inputs["Specular IOR Level"].default_value = 0.34
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (14.0, 2.4, 14.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    n_gr = nt.nodes.new("ShaderNodeTexNoise")
    n_gr.inputs["Scale"].default_value = 3.5
    n_gr.inputs["Detail"].default_value = 9.0
    n_gr.inputs["Roughness"].default_value = 0.62
    n_gr.inputs["Distortion"].default_value = 1.15
    nt.links.new(mp.outputs["Vector"], n_gr.inputs["Vector"])

    col = _make_ramp(nt, n_gr.outputs["Fac"], [
        (0.22, "#7D6044"), (0.50, "#A78663"), (0.76, "#C2A47E"), (0.92, "#D4C0A3"),
    ])
    nt.links.new(col, bsdf.inputs["Base Color"])

    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.clamp = True
    rm.inputs["From Min"].default_value = 0.25
    rm.inputs["From Max"].default_value = 0.80
    rm.inputs["To Min"].default_value = 0.54
    rm.inputs["To Max"].default_value = 0.74
    nt.links.new(n_gr.outputs["Fac"], rm.inputs["Value"])
    nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.20
    bp.inputs["Distance"].default_value = 0.0018
    nt.links.new(n_gr.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def linen_cloth_material():
    """Unbleached oatmeal woven linen (#DFD5C3) with crisp weave texture & twin muted rust-ochre stripes."""
    mat = bpy.data.materials.get("CourtLinenCloth")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtLinenCloth")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.88
    bsdf.inputs["Diffuse Roughness"].default_value = 0.90
    bsdf.inputs["Sheen Weight"].default_value = 0.36
    bsdf.inputs["Sheen Roughness"].default_value = 0.65
    bsdf.inputs["Specular IOR Level"].default_value = 0.18
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    # Fine warp & weft linen threads
    w_x = nt.nodes.new("ShaderNodeTexWave")
    w_x.wave_type = "BANDS"
    w_x.bands_direction = "X"
    w_x.inputs["Scale"].default_value = 115.0
    w_x.inputs["Distortion"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], w_x.inputs["Vector"])

    w_y = nt.nodes.new("ShaderNodeTexWave")
    w_y.wave_type = "BANDS"
    w_y.bands_direction = "Y"
    w_y.inputs["Scale"].default_value = 115.0
    w_y.inputs["Distortion"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], w_y.inputs["Vector"])

    weave = nt.nodes.new("ShaderNodeMath")
    weave.operation = "MULTIPLY_ADD"
    weave.inputs[1].default_value = 0.5
    nt.links.new(w_x.outputs["Fac"], weave.inputs[0])
    nt.links.new(w_y.outputs["Fac"], weave.inputs[2])

    n_slub = nt.nodes.new("ShaderNodeTexNoise")
    n_slub.inputs["Scale"].default_value = 28.0
    n_slub.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n_slub.inputs["Vector"])

    base_col = _make_ramp(nt, n_slub.outputs["Fac"], [
        (0.25, "#CFC3AE"), (0.60, "#DFD5C3"), (0.88, "#EBE3D4"),
    ])

    # Subtle Mediterranean terracotta-rust woven stripe pair near local y = +/-0.055
    abs_y = nt.nodes.new("ShaderNodeMath")
    abs_y.operation = "ABSOLUTE"
    nt.links.new(sep.outputs["Y"], abs_y.inputs[0])
    d_str = nt.nodes.new("ShaderNodeMath")
    d_str.operation = "SUBTRACT"
    d_str.inputs[1].default_value = 0.058
    nt.links.new(abs_y.outputs["Value"], d_str.inputs[0])
    abs_d = nt.nodes.new("ShaderNodeMath")
    abs_d.operation = "ABSOLUTE"
    nt.links.new(d_str.outputs["Value"], abs_d.inputs[0])

    stripe_mask = nt.nodes.new("ShaderNodeMapRange")
    stripe_mask.clamp = True
    stripe_mask.inputs["From Min"].default_value = 0.008
    stripe_mask.inputs["From Max"].default_value = 0.011
    stripe_mask.inputs["To Min"].default_value = 0.82
    stripe_mask.inputs["To Max"].default_value = 0.0
    nt.links.new(abs_d.outputs["Value"], stripe_mask.inputs["Value"])

    final_col = _mix_rgba(nt, stripe_mask.outputs["Result"], base_col, _srgb_to_linear("#A65E44"))
    nt.links.new(final_col, bsdf.inputs["Base Color"])

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.22
    bp.inputs["Distance"].default_value = 0.0008
    nt.links.new(weave.outputs["Value"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def stoneware_glaze_material():
    """Hand-thrown warm cream satin-glazed stoneware (#EAE2D5) with subtle iron-speckle mineral flecks."""
    mat = bpy.data.materials.get("CourtStonewareGlaze")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtStonewareGlaze")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Coat Weight"].default_value = 0.36
    bsdf.inputs["Coat Roughness"].default_value = 0.16
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_glaze = nt.nodes.new("ShaderNodeTexNoise")
    n_glaze.inputs["Scale"].default_value = 9.0
    n_glaze.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], n_glaze.inputs["Vector"])

    vor_sp = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_sp.inputs["Scale"].default_value = 165.0
    nt.links.new(tc.outputs["Object"], vor_sp.inputs["Vector"])

    speck = nt.nodes.new("ShaderNodeMapRange")
    speck.clamp = True
    speck.inputs["From Min"].default_value = 0.0
    speck.inputs["From Max"].default_value = 0.16
    speck.inputs["To Min"].default_value = 0.42
    speck.inputs["To Max"].default_value = 0.0
    nt.links.new(vor_sp.outputs["Distance"], speck.inputs["Value"])

    base_col = _make_ramp(nt, n_glaze.outputs["Fac"], [
        (0.20, "#D8CBB8"), (0.55, "#E8E0D2"), (0.85, "#F2ECE1"),
    ])
    col = _mix_rgba(nt, speck.outputs["Result"], base_col, _srgb_to_linear("#6E5846"))
    nt.links.new(col, bsdf.inputs["Base Color"])

    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.clamp = True
    rm.inputs["From Min"].default_value = 0.25
    rm.inputs["From Max"].default_value = 0.80
    rm.inputs["To Min"].default_value = 0.24
    rm.inputs["To Max"].default_value = 0.36
    nt.links.new(n_glaze.outputs["Fac"], rm.inputs["Value"])
    nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.06
    bp.inputs["Distance"].default_value = 0.001
    nt.links.new(n_glaze.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def aged_brass_material():
    """Brushed antique Mediterranean brass (#B69658) tying visually to the pocket's brass lip."""
    mat = bpy.data.materials.get("CourtAgedBrass")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtAgedBrass")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.94
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_pat = nt.nodes.new("ShaderNodeTexNoise")
    n_pat.inputs["Scale"].default_value = 16.0
    n_pat.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n_pat.inputs["Vector"])

    col = _make_ramp(nt, n_pat.outputs["Fac"], [
        (0.22, "#9B7B42"), (0.54, "#CAA761"), (0.85, "#E2C888"),
    ])
    nt.links.new(col, bsdf.inputs["Base Color"])

    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.clamp = True
    rm.inputs["From Min"].default_value = 0.20
    rm.inputs["From Max"].default_value = 0.82
    rm.inputs["To Min"].default_value = 0.22
    rm.inputs["To Max"].default_value = 0.36
    nt.links.new(n_pat.outputs["Fac"], rm.inputs["Value"])
    nt.links.new(rm.outputs["Result"], bsdf.inputs["Roughness"])

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.08
    bp.inputs["Distance"].default_value = 0.0008
    nt.links.new(n_pat.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def lantern_glass_material():
    """Thin warm antique glass panes for the courtyard brass lantern (EEVEE alpha-blended glint)."""
    mat = bpy.data.materials.get("CourtLanternGlass")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtLanternGlass")
    try:
        mat.surface_render_method = "BLENDED"
    except Exception:
        pass
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = _srgb_to_linear("#F4ECE0")
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["IOR"].default_value = 1.50
    bsdf.inputs["Specular IOR Level"].default_value = 0.72
    bsdf.inputs["Coat Weight"].default_value = 0.50
    bsdf.inputs["Coat Roughness"].default_value = 0.05
    bsdf.inputs["Alpha"].default_value = 0.24
    return mat


def beeswax_material():
    """Natural warm ivory-gold unlit beeswax pillar candle."""
    mat = bpy.data.materials.get("CourtBeeswax")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtBeeswax")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = _srgb_to_linear("#E4CEA0")
    bsdf.inputs["Roughness"].default_value = 0.42
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    bsdf.inputs["Subsurface Scale"].default_value = 0.015
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.78, 0.38)
    return mat


def wick_material():
    """Dark charred cotton wick tip for unlit lantern candle."""
    mat = bpy.data.materials.get("CourtCandleWick")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtCandleWick")
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = _srgb_to_linear("#26211D")
    bsdf.inputs["Roughness"].default_value = 0.94
    return mat


def woven_reed_material():
    """Sun-dried coiled Mediterranean seagrass/reed basketry (#C8AE7D)."""
    mat = bpy.data.materials.get("CourtWovenReed")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtWovenReed")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.84
    bsdf.inputs["Diffuse Roughness"].default_value = 0.86
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (18.0, 18.0, 46.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    n_fib = nt.nodes.new("ShaderNodeTexNoise")
    n_fib.inputs["Scale"].default_value = 3.6
    n_fib.inputs["Detail"].default_value = 8.0
    n_fib.inputs["Roughness"].default_value = 0.68
    nt.links.new(mp.outputs["Vector"], n_fib.inputs["Vector"])

    col = _make_ramp(nt, n_fib.outputs["Fac"], [
        (0.22, "#AB8D5A"), (0.52, "#D1B580"), (0.84, "#E7D0A2"),
    ])
    nt.links.new(col, bsdf.inputs["Base Color"])

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.36
    bp.inputs["Distance"].default_value = 0.0022
    nt.links.new(n_fib.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def herb_leaf_material():
    """Silvery-sage Mediterranean rosemary & lavender foliage (zero turquoise)."""
    mat = bpy.data.materials.get("CourtHerbSage")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtHerbSage")
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.52
    bsdf.inputs["Subsurface Weight"].default_value = 0.14
    bsdf.inputs["Subsurface Scale"].default_value = 0.006
    bsdf.inputs["Subsurface Radius"].default_value = (0.82, 1.0, 0.38)
    bsdf.inputs["Sheen Weight"].default_value = 0.22
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "leaf_var"
    col = _make_ramp(nt, attr.outputs["Fac"], [
        (0.0, "#6E7F57"), (0.5, "#87966F"), (1.0, "#AAB494"),
    ])
    nt.links.new(col, bsdf.inputs["Base Color"])
    return mat


def lavender_blossom_material():
    """Sun-warmed dusty Mediterranean lavender spikes (#7E6E8B, muted violet, zero blue/cyan)."""
    mat = bpy.data.materials.get("CourtLavenderBlossom")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtLavenderBlossom")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.78
    bsdf.inputs["Sheen Weight"].default_value = 0.30
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_fl = nt.nodes.new("ShaderNodeTexNoise")
    n_fl.inputs["Scale"].default_value = 42.0
    n_fl.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], n_fl.inputs["Vector"])

    col = _make_ramp(nt, n_fl.outputs["Fac"], [
        (0.22, "#635470"), (0.55, "#816F90"), (0.86, "#A292AE"),
    ])
    nt.links.new(col, bsdf.inputs["Base Color"])
    return mat


def water_basin_material():
    """Calm dark reflective courtyard rainwater inside stone/terracotta basin (no cyan)."""
    mat = bpy.data.materials.get("CourtBasinWater")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("CourtBasinWater")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = _srgb_to_linear("#2B322C")
    bsdf.inputs["Roughness"].default_value = 0.03
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Specular IOR Level"].default_value = 0.60
    bsdf.inputs["Coat Weight"].default_value = 0.65
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n_rip = nt.nodes.new("ShaderNodeTexNoise")
    n_rip.inputs["Scale"].default_value = 18.0
    n_rip.inputs["Detail"].default_value = 2.0
    nt.links.new(tc.outputs["Object"], n_rip.inputs["Vector"])

    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.015
    bp.inputs["Distance"].default_value = 0.0005
    nt.links.new(n_rip.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


# ==============================================================================
# Courtyard Dressing Geometry Builders
# ==============================================================================

def _link_mesh(name, bm, mat, parent, loc=(0.0, 0.0, 0.0), rot_z=0.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if isinstance(mat, (list, tuple)):
        for m in mat:
            mesh.materials.append(m)
    else:
        mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    return obj


def _add_lathe_to_bmesh(bm, prof, n_t=40, cap_bottom=True, cap_inner=True,
                        flute_amp=0.0, flute_n=0, spout_strength=0.0, mat_split_z=None):
    """Build a smooth lathed vessel profile [(r, z), ...] in bm (base at z=0)."""
    theta = [2.0 * math.pi * j / n_t for j in range(n_t)]
    rings = []
    z_min = prof[0][1]
    z_max = max(z for _, z in prof)
    for idx, (r, z) in enumerate(prof):
        z_frac = (z - z_min) / max(z_max - z_min, 1e-6)
        ring = []
        for a in theta:
            rl = r
            if flute_amp > 0.0 and flute_n > 0 and 0.14 < z_frac < 0.72 and idx < len(prof) - 4:
                env = math.sin(math.pi * (z_frac - 0.14) / 0.58)
                rl = r * (1.0 + flute_amp * env * math.cos(flute_n * a))
            # Optional pinched pouring spout at angle a = 0 near the rim
            zl = z
            if spout_strength > 0.0 and z_frac > 0.80:
                sp_u = (z_frac - 0.80) / 0.20
                ca = max(0.0, math.cos(a)) ** 6
                rl += spout_strength * sp_u * ca
                zl += 0.35 * spout_strength * sp_u * ca
            ring.append(bm.verts.new((rl * math.cos(a), rl * math.sin(a), zl)))
        rings.append(ring)

    if cap_bottom:
        v_bot = bm.verts.new((0.0, 0.0, prof[0][1]))
        for j in range(n_t):
            jn = (j + 1) % n_t
            f = bm.faces.new((v_bot, rings[0][jn], rings[0][j]))
            f.smooth = False
            f.material_index = 0

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        z_mid = 0.5 * (prof[i][1] + prof[i + 1][1])
        m_idx = 0
        if mat_split_z is not None and z_mid >= mat_split_z:
            m_idx = 1
        is_flat = (i == 0 and abs(prof[0][1] - prof[1][1]) < 1e-4)
        for j in range(n_t):
            jn = (j + 1) % n_t
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = not is_flat
            f.material_index = m_idx

    if cap_inner:
        v_in = bm.verts.new((0.0, 0.0, prof[-1][1]))
        m_idx = 1 if (mat_split_z is not None and prof[-1][1] >= mat_split_z) else 0
        for j in range(n_t):
            jn = (j + 1) % n_t
            f = bm.faces.new((v_in, rings[-1][j], rings[-1][jn]))
            f.smooth = False
            f.material_index = m_idx


def _add_strap_handle(bm, p0, p1, p_ctrl, width, thick, segs=14, mat_index=0):
    """Add a smooth hand-pulled flattened oval clay strap handle along quadratic Bezier p0->p_ctrl->p1."""
    pts = []
    for i in range(segs + 1):
        t = i / segs
        p = ((1 - t) ** 2) * p0 + 2 * (1 - t) * t * p_ctrl + (t ** 2) * p1
        pts.append(p)

    # Cross-section: 8-point rounded strap (wider sideways, thinner radially)
    n_cs = 8
    cs_ang = [2.0 * math.pi * k / n_cs for k in range(n_cs)]
    rings = []
    side_axis = (p_ctrl - 0.5 * (p0 + p1)).cross(p1 - p0)
    if side_axis.length < 1e-5:
        side_axis = Vector((0.0, 1.0, 0.0))
    side_axis.normalize()

    for i, p in enumerate(pts):
        if i == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[i + 1] - pts[i - 1]).normalized()
        nrm = side_axis.cross(tang).normalized()
        # Slightly wider where handle joins vessel body (pulled clay thumb-press!)
        t_frac = i / segs
        flare = 1.0 + 0.28 * (1.0 - math.sin(math.pi * t_frac))
        hw = 0.5 * width * flare
        ht = 0.5 * thick
        ring = [bm.verts.new(p + side_axis * (hw * math.cos(a)) + nrm * (ht * math.sin(a))) for a in cs_ang]
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(n_cs):
            kn = (k + 1) % n_cs
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.smooth = True
            f.material_index = mat_index


def _add_beveled_box(bm, center, size_xyz, bevel_w=0.008, segments=2):
    """Create a beveled box centered at `center` with dimensions `size_xyz` in bm."""
    sx, sy, sz = size_xyz
    ret = bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation(center) @ Matrix.Diagonal((sx, sy, sz, 1.0)),
    )
    verts = ret["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_w > 0.0:
        bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=segments,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
    return verts


def _build_chamfered_stone_slab(name, size_xyz, bevel_w, mat, parent, loc, rot_z=0.0):
    """Hand-dressed travertine stone slab resting flat on z=0 in its local frame."""
    bm = bmesh.new()
    sx, sy, sz = size_xyz
    _add_beveled_box(bm, Vector((0.0, 0.0, 0.5 * sz)), size_xyz, bevel_w=bevel_w, segments=2)
    # Subtle organic stone-chisel irregularity on top/sides (keeps base z == 0!)
    for v in bm.verts:
        if v.co.z > 0.005:
            v.co.x += 0.0014 * math.sin(v.co.y * 19.0 + v.co.z * 31.0)
            v.co.y += 0.0014 * math.cos(v.co.x * 17.0 - v.co.z * 23.0)
    for f in bm.faces:
        f.smooth = False
    return _link_mesh(name, bm, mat, parent, loc=loc, rot_z=rot_z)


def _build_amphora(name, parent, loc, rot_z, scale_r, scale_h, mat,
                   twin_handles=True, fluted=False):
    """Mediterranean earthenware amphora / olive-oil jar (base at z=0, height ~scale_h)."""
    # Normalized profile (r/scale_r, z/scale_h)
    norm_prof = [
        (0.02, 0.000), (0.48, 0.000), (0.50, 0.020), (0.47, 0.045),
        (0.62, 0.140), (0.84, 0.280), (0.98, 0.440), (1.00, 0.560),
        (0.92, 0.680), (0.72, 0.775), (0.50, 0.835), (0.44, 0.880),
        (0.46, 0.935), (0.56, 0.970), (0.58, 0.990), (0.54, 1.000),
        (0.45, 0.998), (0.40, 0.960), (0.38, 0.860), (0.34, 0.800),
    ]
    prof = [(r * scale_r, z * scale_h) for r, z in norm_prof]
    bm = bmesh.new()
    _add_lathe_to_bmesh(
        bm, prof, n_t=40,
        flute_amp=0.028 if fluted else 0.0,
        flute_n=18 if fluted else 0,
    )

    # Hand-pulled strap handles from shoulder to upper neck
    handle_angles = (0.0, math.pi) if twin_handles else (0.0,)
    for ang in handle_angles:
        ca, sa = math.cos(ang), math.sin(ang)
        p0 = Vector((0.80 * scale_r * ca, 0.80 * scale_r * sa, 0.72 * scale_h))
        p1 = Vector((0.44 * scale_r * ca, 0.44 * scale_r * sa, 0.935 * scale_h))
        pc = Vector((1.06 * scale_r * ca, 1.06 * scale_r * sa, 0.895 * scale_h))
        _add_strap_handle(bm, p0, p1, pc, width=0.22 * scale_r, thick=0.10 * scale_r, segs=12)

    return _link_mesh(name, bm, mat, parent, loc=loc, rot_z=rot_z)


def _build_small_pot(name, parent, loc, rot_z, rad, height, mat, rng, with_pebbles=True):
    """Compact weathered clay pot (base z=0) with optional soil + pale limestone pebbles."""
    norm_prof = [
        (0.03, 0.00), (0.64, 0.00), (0.68, 0.04), (0.86, 0.30),
        (0.98, 0.56), (0.94, 0.78), (0.88, 0.84), (0.98, 0.88),
        (1.00, 0.95), (0.95, 1.00), (0.86, 1.00), (0.82, 0.92), (0.76, 0.74),
    ]
    prof = [(r * rad, z * height) for r, z in norm_prof]
    bm = bmesh.new()
    _add_lathe_to_bmesh(bm, prof, n_t=36)
    pot = _link_mesh(name, bm, mat, parent, loc=loc, rot_z=rot_z)

    if with_pebbles:
        # Soil cap inside pot
        bm_s = bmesh.new()
        bmesh.ops.create_cone(
            bm_s, cap_ends=True, cap_tris=False, segments=24,
            radius1=rad * 0.82, radius2=rad * 0.78, depth=height * 0.08,
            matrix=Matrix.Translation((0.0, 0.0, height * 0.84)),
        )
        for f in bm_s.faces:
            f.smooth = True
        _link_mesh(f"{name}_Soil", bm_s, soil_material(), pot)

        bm_p = bmesh.new()
        for _ in range(5):
            rp = float(rng.uniform(0.0, rad * 0.54))
            ap = float(rng.uniform(0.0, 2.0 * math.pi))
            sx = float(rng.uniform(0.015, 0.025))
            sy = float(rng.uniform(0.012, 0.021))
            sz = float(rng.uniform(0.007, 0.012))
            rot = Euler((rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 6.28))).to_matrix().to_4x4()
            mp = Matrix.Translation((rp * math.cos(ap), rp * math.sin(ap), height * 0.885)) @ rot @ Matrix.Diagonal((sx, sy, sz, 1.0))
            bmesh.ops.create_icosphere(bm_p, subdivisions=1, radius=1.0, matrix=mp)
        for f in bm_p.faces:
            f.smooth = True
        _link_mesh(f"{name}_Pebbles", bm_p, pebble_material(), pot)
    return pot


def _build_lavender_planter(name, parent, loc, rng, n_frames):
    """Ribbed terracotta planter + swaying woody lavender bush (~230 sage leaves + 22 dusty-violet spikes)."""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.12
    root.location = loc
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent

    rad, h = 0.175, 0.22
    prof = [
        (0.005, 0.000), (0.122, 0.000), (0.127, 0.008), (0.142, 0.065),
        (0.156, 0.125), (0.163, 0.168), (0.160, 0.178), (0.168, 0.186),
        (0.175, 0.196), (0.176, 0.212), (0.168, 0.220), (0.156, 0.220),
        (0.148, 0.208), (0.140, 0.170),
    ]
    bm = bmesh.new()
    _add_lathe_to_bmesh(bm, prof, n_t=40, flute_amp=0.018, flute_n=24)
    _link_mesh(f"{name}_Pot", bm, terracotta_material(), root)

    # Soil + pebbles
    bm_s = bmesh.new()
    bmesh.ops.create_cone(
        bm_s, cap_ends=True, cap_tris=False, segments=28,
        radius1=0.146, radius2=0.140, depth=0.022,
        matrix=Matrix.Translation((0.0, 0.0, 0.194)),
    )
    for f in bm_s.faces:
        f.smooth = True
    _link_mesh(f"{name}_Soil", bm_s, soil_material(), root)

    bm_p = bmesh.new()
    for _ in range(6):
        rp = float(rng.uniform(0.05, 0.118))
        ap = float(rng.uniform(0.0, 2.0 * math.pi))
        rot = Euler((0.0, 0.0, float(rng.uniform(0, 6.28)))).to_matrix().to_4x4()
        mp = Matrix.Translation((rp * math.cos(ap), rp * math.sin(ap), 0.206)) @ rot @ Matrix.Diagonal((0.017, 0.013, 0.007, 1.0))
        bmesh.ops.create_icosphere(bm_p, subdivisions=1, radius=1.0, matrix=mp)
    for f in bm_p.faces:
        f.smooth = True
    _link_mesh(f"{name}_Pebbles", bm_p, pebble_material(), root)

    # Swaying lavender canopy pivot at soil crown (0, 0, 0.20)
    piv = bpy.data.objects.new(f"{name}_FoliagePivot", None)
    piv.empty_display_size = 0.06
    piv.location = (0.0, 0.0, 0.20)
    bpy.context.scene.collection.objects.link(piv)
    piv.parent = root
    _bake_loop_sway(piv, amp_deg=2.4, rng=rng, n_frames=n_frames)

    bm_stems = bmesh.new()
    bm_leaves = bmesh.new()
    var_layer = bm_leaves.verts.layers.float.new("leaf_var")
    bm_bloom = bmesh.new()

    # 22 graceful arching lavender shoots + silvery narrow leaves + tiered dusty-violet flower spikes
    n_shoots = 22
    for si in range(n_shoots):
        ring_f = 0.28 + 0.72 * ((si % 3) / 2.0)
        az = 2.0 * math.pi * (si + float(rng.uniform(-0.22, 0.22))) / n_shoots
        base_r = float(rng.uniform(0.015, 0.080)) * ring_f
        p0 = Vector((base_r * math.cos(az), base_r * math.sin(az), 0.0))
        radial = Vector((math.cos(az), math.sin(az), 0.0))
        spread = float(rng.uniform(0.055, 0.135)) * ring_f
        h_tip = float(rng.uniform(0.24, 0.34)) * (1.06 - 0.18 * ring_f)

        pts = []
        rads = []
        for k in range(5):
            u = k / 4.0
            p = p0 + radial * (spread * (u ** 1.15)) + Vector((0.0, 0.0, h_tip * (u - 0.08 * u * u)))
            pts.append(p)
            rads.append(0.0030 * (1.0 - 0.55 * u))
        _add_tube_to_bmesh(bm_stems, pts, rads, segs=5, cap_start=True, cap_end=True)

        # Narrow lanceolate silvery-sage lavender leaves clustered along lower 62% of shoot
        su, sv, _ = _frame_basis((pts[2] - pts[0]).normalized())
        for li in range(10):
            u = 0.10 + 0.52 * (li / 9.0)
            idx_f = u * 4.0
            i0 = min(int(idx_f), 3)
            pos = pts[i0].lerp(pts[i0 + 1], idx_f - i0)
            ang_l = li * 1.6 + az
            lat = (su * math.cos(ang_l) + sv * math.sin(ang_l)).normalized()
            ldir = (lat * 0.78 + Vector((0.0, 0.0, 0.62))).normalized()
            _add_olive_leaf_to_bmesh(
                bm_leaves, var_layer, pos, ldir, Vector((0.0, 0.0, 1.0)),
                length=float(rng.uniform(0.042, 0.062)),
                width=float(rng.uniform(0.009, 0.013)),
                var_val=float(rng.uniform(0.15, 0.95)),
            )

        # Tiered lavender flower spike at top of stem (4 stacked oval blossom whorls)
        tip_dir = (pts[-1] - pts[-2]).normalized()
        rot_q = Vector((0.0, 0.0, 1.0)).rotation_difference(tip_dir).to_matrix().to_4x4()
        for wi in range(4):
            wf = wi / 3.0
            w_pos = pts[-2].lerp(pts[-1], 0.35 + 0.65 * wf) + tip_dir * (0.012 * wf)
            rw = 0.0105 * (1.0 - 0.36 * wf)
            rz = 0.0135 * (1.0 - 0.22 * wf)
            mw = Matrix.Translation(w_pos) @ rot_q @ Matrix.Diagonal((rw, rw, rz, 1.0))
            bmesh.ops.create_icosphere(bm_bloom, subdivisions=1, radius=1.0, matrix=mw)

    for f in bm_bloom.faces:
        f.smooth = True
    _link_mesh(f"{name}_Stems", bm_stems, bark_material(), piv)
    _link_mesh(f"{name}_Leaves", bm_leaves, herb_leaf_material(), piv)
    _link_mesh(f"{name}_Blossoms", bm_bloom, lavender_blossom_material(), piv)
    return root


def _build_herb_bowl(name, parent, loc, rng, n_frames, bowl_r=0.195, bowl_h=0.155,
                     mat=None, trailing=True):
    """Shallow Mediterranean terracotta/biscuit herb planter with swaying rosemary/thyme sprigs."""
    if mat is None:
        mat = terracotta_material()
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.12
    root.location = loc
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent

    norm_prof = [
        (0.03, 0.00), (0.58, 0.00), (0.62, 0.05), (0.82, 0.28),
        (0.95, 0.62), (0.98, 0.84), (1.00, 0.94), (0.95, 1.00),
        (0.87, 1.00), (0.84, 0.88), (0.76, 0.68),
    ]
    prof = [(r * bowl_r, z * bowl_h) for r, z in norm_prof]
    bm = bmesh.new()
    _add_lathe_to_bmesh(bm, prof, n_t=36)
    _link_mesh(f"{name}_Bowl", bm, mat, root)

    bm_s = bmesh.new()
    bmesh.ops.create_cone(
        bm_s, cap_ends=True, cap_tris=False, segments=24,
        radius1=bowl_r * 0.84, radius2=bowl_r * 0.78, depth=0.020,
        matrix=Matrix.Translation((0.0, 0.0, bowl_h * 0.83)),
    )
    for f in bm_s.faces:
        f.smooth = True
    _link_mesh(f"{name}_Soil", bm_s, soil_material(), root)

    # Pale limestone mulch pebbles over the soil so the bowl interior never looks like a dark pit
    bm_p = bmesh.new()
    for _ in range(7 if trailing else 5):
        rp = float(rng.uniform(0.02, bowl_r * 0.64))
        ap = float(rng.uniform(0.0, 2.0 * math.pi))
        rot = Euler((0.0, 0.0, float(rng.uniform(0, 6.28)))).to_matrix().to_4x4()
        mp = Matrix.Translation((rp * math.cos(ap), rp * math.sin(ap), bowl_h * 0.89)) @ rot @ Matrix.Diagonal((0.017, 0.013, 0.007, 1.0))
        bmesh.ops.create_icosphere(bm_p, subdivisions=1, radius=1.0, matrix=mp)
    for f in bm_p.faces:
        f.smooth = True
    _link_mesh(f"{name}_Pebbles", bm_p, pebble_material(), root)

    piv = bpy.data.objects.new(f"{name}_HerbPivot", None)
    piv.empty_display_size = 0.05
    piv.location = (0.0, 0.0, bowl_h * 0.86)
    bpy.context.scene.collection.objects.link(piv)
    piv.parent = root
    _bake_loop_sway(piv, amp_deg=2.6 if trailing else 1.8, rng=rng, n_frames=n_frames)

    bm_stems = bmesh.new()
    bm_leaves = bmesh.new()
    var_layer = bm_leaves.verts.layers.float.new("leaf_var")

    n_sprigs = 26 if trailing else 16
    for si in range(n_sprigs):
        az = 2.0 * math.pi * (si + float(rng.uniform(-0.22, 0.22))) / n_sprigs
        radial = Vector((math.cos(az), math.sin(az), 0.0))
        tang_az = Vector((-math.sin(az), math.cos(az), 0.0))
        is_trail = trailing and (si % 3 == 0) and (math.cos(az) > -0.35)
        r0 = bowl_r * float(rng.uniform(0.10, 0.56))
        p0 = radial * r0

        pts = []
        rads = []
        side_swirl = tang_az * float(rng.uniform(-0.024, 0.024))
        if is_trail:
            # Lush cascading rosemary sprig gracefully arching over the rim (within bowl_r + 0.065)
            reach = bowl_r * 1.24 - r0
            arch_h = float(rng.uniform(0.055, 0.090))
            drop_z = float(rng.uniform(-0.075, -0.042))
            for k in range(6):
                u = k / 5.0
                z_u = arch_h * math.sin(u * 0.85 * math.pi) + drop_z * (u ** 2.2)
                pts.append(p0 + radial * (reach * u) + side_swirl * math.sin(u * math.pi) + Vector((0.0, 0.0, z_u)))
                rads.append(0.0028 * (1.0 - 0.50 * u))
        else:
            # Organic arching rosemary/thyme shoots fanning outward in a soft dome (no straight vertical sticks!)
            h_spr = float(rng.uniform(0.105, 0.165)) if trailing else float(rng.uniform(0.095, 0.145))
            spread = min(bowl_r * 1.02 - r0, float(rng.uniform(0.055, 0.105)))
            for k in range(5):
                u = k / 4.0
                pts.append(p0 + radial * (spread * (u ** 1.35)) + side_swirl * math.sin(u * math.pi)
                           + Vector((0.0, 0.0, h_spr * math.sin(u * 0.58 * math.pi))))
                rads.append(0.0027 * (1.0 - 0.52 * u))
        _add_tube_to_bmesh(bm_stems, pts, rads, segs=5, cap_start=True, cap_end=True)

        # Dense opposite pairs of aromatic rosemary/thyme leaves along entire curved sprig
        n_nodes = 10 if is_trail else 8
        su, sv, _ = _frame_basis((pts[-1] - pts[0]).normalized())
        for ni in range(1, n_nodes + 1):
            u = 0.10 + 0.88 * (ni / n_nodes)
            idx_f = u * (len(pts) - 1)
            i0 = min(int(idx_f), len(pts) - 2)
            pos = pts[i0].lerp(pts[i0 + 1], idx_f - i0)
            tang = (pts[i0 + 1] - pts[i0]).normalized()
            ang_p = ni * 1.35 + az
            pax = (su * math.cos(ang_p) + sv * math.sin(ang_p)).normalized()
            for sgn in (-1.0, 1.0):
                ldir = (tang * 0.48 + pax * (sgn * 0.84) + Vector((0.0, 0.0, 0.24))).normalized()
                _add_olive_leaf_to_bmesh(
                    bm_leaves, var_layer, pos, ldir, Vector((0.0, 0.0, 1.0)),
                    length=float(rng.uniform(0.036, 0.054)),
                    width=float(rng.uniform(0.011, 0.016)),
                    var_val=float(rng.uniform(0.0, 1.0)),
                )

    _link_mesh(f"{name}_Stems", bm_stems, bark_material(), piv)
    _link_mesh(f"{name}_Leaves", bm_leaves, herb_leaf_material(), piv)
    return root


def _build_olivewood_stool(name, parent, loc, rot_z=0.0):
    """Handcrafted low Mediterranean olivewood bench-stool (0.33 x 0.54 x 0.36, splayed mortised legs)."""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.14
    root.location = loc
    root.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent

    bm = bmesh.new()
    seat_w, seat_l, seat_t, h = 0.33, 0.54, 0.042, 0.36
    # Thick softly beveled plank seat (top at exact z = 0.36!)
    _add_beveled_box(bm, Vector((0.0, 0.0, h - 0.5 * seat_t)), (seat_w, seat_l, seat_t),
                     bevel_w=0.009, segments=2)

    # Under-seat apron rails
    _add_beveled_box(bm, Vector((0.0, 0.0, h - seat_t - 0.022)), (seat_w - 0.085, seat_l - 0.11, 0.044),
                     bevel_w=0.004, segments=1)

    # Four gently splayed tapered square legs (base touches exact z = 0.0!)
    leg_z_top = h - seat_t + 0.004
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            top_p = Vector((sx * 0.105, sy * 0.195, leg_z_top))
            bot_p = Vector((sx * 0.138, sy * 0.232, 0.0))
            # Build tapered 4-sided chamfered leg
            r_top, r_bot = 0.021, 0.016
            ring_b = []
            ring_t = []
            for ang_d in (25, 65, 115, 155, 205, 245, 295, 335):
                a = math.radians(ang_d)
                ox, oy = math.cos(a), math.sin(a)
                ring_b.append(bm.verts.new((bot_p.x + r_bot * ox, bot_p.y + r_bot * oy, 0.0)))
                ring_t.append(bm.verts.new((top_p.x + r_top * ox, top_p.y + r_top * oy, leg_z_top)))
            for j in range(8):
                jn = (j + 1) % 8
                bm.faces.new((ring_b[j], ring_b[jn], ring_t[jn], ring_t[j])).smooth = False
            bm.faces.new(list(reversed(ring_b))).smooth = False
            bm.faces.new(ring_t).smooth = False

    # Lower stretchers connecting front/back leg pairs and side rails (at z = 0.115)
    z_st = 0.115
    u_st = z_st / leg_z_top
    x_st = 0.138 * (1 - u_st) + 0.105 * u_st
    y_st = 0.232 * (1 - u_st) + 0.195 * u_st
    for sy in (-1.0, 1.0):
        _add_beveled_box(bm, Vector((0.0, sy * y_st, z_st)), (2.0 * x_st, 0.022, 0.024), bevel_w=0.003, segments=1)
    for sx in (-1.0, 1.0):
        _add_beveled_box(bm, Vector((sx * x_st, 0.0, z_st + 0.026)), (0.020, 2.0 * y_st, 0.024), bevel_w=0.003, segments=1)

    _link_mesh(f"{name}_Wood", bm, olivewood_material(), root)
    return root


def _build_folded_linen(name, parent, loc):
    """Softly folded & draped unbleached linen cloth resting over one end of the olivewood stool."""
    bm = bmesh.new()
    # Grid cloth draped across X (seat width 0.33 -> overhangs +/-0.02 then hangs down ~0.095 on both X sides!)
    nx, ny = 30, 18
    cloth_w = 0.21  # along Y
    half_seat = 0.165
    drape_len = 0.092
    thick = 0.009

    top_grid = []
    bot_grid = []
    for ix in range(nx + 1):
        u = -1.0 + 2.0 * (ix / nx)  # -1..1 across X drape arc
        s = abs(u) * (half_seat + drape_len)
        sgn = -1.0 if u < 0.0 else 1.0
        row_t = []
        row_b = []
        for iy in range(ny + 1):
            v = -0.5 + (iy / ny)  # -0.5..0.5 along Y
            y = v * cloth_w
            # Organic gentle cloth ripple
            rip = 0.0028 * math.sin(v * 11.0 + u * 3.5) + 0.0018 * math.cos(u * 8.0 - v * 7.0)
            if s <= half_seat - 0.010:
                x = sgn * s
                z = 0.002 + thick + abs(rip) * 0.55
            elif s <= half_seat + 0.016:
                # Smooth bend over seat edge
                ang = 0.5 * math.pi * (s - (half_seat - 0.010)) / 0.026
                x = sgn * ((half_seat - 0.010) + 0.018 * math.sin(ang))
                z = 0.002 + thick - 0.018 * (1.0 - math.cos(ang))
            else:
                drop = s - (half_seat + 0.016)
                wave_out = 0.007 * math.sin(v * 9.5 + sgn * 1.1) * (drop / drape_len)
                x = sgn * (half_seat + 0.009 + 0.012 * (drop / drape_len) + wave_out)
                z = 0.002 + thick - 0.018 - drop

            # Second upper fold crest slightly offset for tactile folded-cloth look
            fold_bump = 0.006 * math.exp(-((s / 0.12) ** 2)) * (0.5 + 0.5 * math.cos(v * 3.14))
            pt_t = Vector((x, y, z + fold_bump))
            # Offset inner surface inward/downward by cloth thickness
            if s <= half_seat:
                pt_b = Vector((x, y, max(0.001, z - thick)))
            else:
                pt_b = Vector((x - sgn * thick, y, z))
            row_t.append(bm.verts.new(pt_t))
            row_b.append(bm.verts.new(pt_b))
        top_grid.append(row_t)
        bot_grid.append(row_b)

    for ix in range(nx):
        for iy in range(ny):
            bm.faces.new((top_grid[ix][iy], top_grid[ix + 1][iy], top_grid[ix + 1][iy + 1], top_grid[ix][iy + 1])).smooth = True
            bm.faces.new((bot_grid[ix][iy], bot_grid[ix][iy + 1], bot_grid[ix + 1][iy + 1], bot_grid[ix + 1][iy])).smooth = True
    # Stitch outer hem perimeter
    for ix in range(nx):
        bm.faces.new((top_grid[ix][0], bot_grid[ix][0], bot_grid[ix + 1][0], top_grid[ix + 1][0])).smooth = True
        bm.faces.new((top_grid[ix][ny], top_grid[ix + 1][ny], bot_grid[ix + 1][ny], bot_grid[ix][ny])).smooth = True
    for iy in range(ny):
        bm.faces.new((top_grid[0][iy], top_grid[0][iy + 1], bot_grid[0][iy + 1], bot_grid[0][iy])).smooth = True
        bm.faces.new((top_grid[nx][iy], bot_grid[nx][iy], bot_grid[nx][iy + 1], top_grid[nx][iy + 1])).smooth = True

    return _link_mesh(name, bm, linen_cloth_material(), parent, loc=loc)


def _build_stoneware_pitcher(name, parent, loc, rot_z=0.0):
    """Hand-thrown cream-glazed stoneware water pitcher (unglazed terracotta foot, pinched spout, strap handle)."""
    # Material slot 0 = unglazed terracotta foot (z < 0.048), slot 1 = cream stoneware glaze (z >= 0.048)
    prof = [
        (0.004, 0.000), (0.064, 0.000), (0.067, 0.012), (0.065, 0.025),
        (0.075, 0.048), (0.092, 0.095), (0.095, 0.140), (0.084, 0.182),
        (0.062, 0.215), (0.056, 0.240), (0.062, 0.262), (0.065, 0.270),
        (0.058, 0.272), (0.052, 0.264), (0.048, 0.232), (0.052, 0.195),
    ]
    bm = bmesh.new()
    _add_lathe_to_bmesh(bm, prof, n_t=36, spout_strength=0.022, mat_split_z=0.048)
    # Strap handle on opposite side of spout (-X)
    _add_strap_handle(
        bm,
        Vector((-0.088, 0.0, 0.145)),
        Vector((-0.057, 0.0, 0.252)),
        Vector((-0.142, 0.0, 0.230)),
        width=0.024, thick=0.011, segs=14, mat_index=1,
    )
    return _link_mesh(name, bm, [terracotta_material(), stoneware_glaze_material()], parent, loc=loc, rot_z=rot_z)


def _build_brass_lantern(name, parent, loc, rot_z=0.0):
    """Hexagonal aged-brass courtyard lantern with glass panes, vented pagoda cap, ring, and unlit beeswax candle."""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.12
    root.location = loc
    root.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent

    r_hex = 0.118
    h_base = 0.026
    h_body = 0.215
    h_roof = 0.295

    bm_brass = bmesh.new()
    # Stepped hexagonal base plinth (base on z = 0)
    bmesh.ops.create_cone(
        bm_brass, cap_ends=True, cap_tris=False, segments=6,
        radius1=r_hex * 1.06, radius2=r_hex * 1.02, depth=0.014,
        matrix=Matrix.Translation((0.0, 0.0, 0.007)),
    )
    bmesh.ops.create_cone(
        bm_brass, cap_ends=True, cap_tris=False, segments=6,
        radius1=r_hex * 0.96, radius2=r_hex * 0.96, depth=0.014,
        matrix=Matrix.Translation((0.0, 0.0, 0.020)),
    )
    # Six corner mullions + upper hexagonal frame collar
    angles = [2.0 * math.pi * k / 6.0 for k in range(6)]
    for a in angles:
        cx, cy = r_hex * 0.91 * math.cos(a), r_hex * 0.91 * math.sin(a)
        bmesh.ops.create_cone(
            bm_brass, cap_ends=True, cap_tris=False, segments=6,
            radius1=0.0075, radius2=0.0070, depth=h_body - h_base + 0.006,
            matrix=Matrix.Translation((cx, cy, 0.5 * (h_base + h_body))),
        )
    # Upper cornice ring + pitched hexagonal pagoda cap + vented chimney + finial
    bmesh.ops.create_cone(
        bm_brass, cap_ends=True, cap_tris=False, segments=6,
        radius1=r_hex * 1.08, radius2=r_hex * 1.02, depth=0.015,
        matrix=Matrix.Translation((0.0, 0.0, h_body + 0.006)),
    )
    bmesh.ops.create_cone(
        bm_brass, cap_ends=True, cap_tris=False, segments=6,
        radius1=r_hex * 1.00, radius2=0.036, depth=h_roof - (h_body + 0.013),
        matrix=Matrix.Translation((0.0, 0.0, 0.5 * (h_body + 0.013 + h_roof))),
    )
    bmesh.ops.create_cone(
        bm_brass, cap_ends=True, cap_tris=False, segments=12,
        radius1=0.038, radius2=0.028, depth=0.022,
        matrix=Matrix.Translation((0.0, 0.0, h_roof + 0.011)),
    )
    bmesh.ops.create_icosphere(
        bm_brass, subdivisions=2, radius=0.014,
        matrix=Matrix.Translation((0.0, 0.0, h_roof + 0.028)),
    )
    # Forged top hanging ring (tilted naturally 18 deg)
    ring_pts = []
    ring_rads = []
    for k in range(17):
        ang = 2.0 * math.pi * k / 16.0
        p = Vector((0.028 * math.cos(ang), 0.008 * math.sin(ang), h_roof + 0.052 + 0.024 * math.sin(ang)))
        ring_pts.append(p)
        ring_rads.append(0.0042)
    _add_tube_to_bmesh(bm_brass, ring_pts, ring_rads, segs=6, cap_start=False, cap_end=False)
    _link_mesh(f"{name}_Brass", bm_brass, aged_brass_material(), root)

    # Six recessed glass window panes
    bm_gl = bmesh.new()
    for k in range(6):
        a0, a1 = angles[k], angles[(k + 1) % 6]
        r_g = r_hex * 0.87
        p00 = Vector((r_g * math.cos(a0), r_g * math.sin(a0), h_base + 0.004))
        p10 = Vector((r_g * math.cos(a1), r_g * math.sin(a1), h_base + 0.004))
        p11 = Vector((r_g * math.cos(a1), r_g * math.sin(a1), h_body - 0.002))
        p01 = Vector((r_g * math.cos(a0), r_g * math.sin(a0), h_body - 0.002))
        v = [bm_gl.verts.new(p) for p in (p00, p10, p11, p01)]
        bm_gl.faces.new(v).smooth = False
    _link_mesh(f"{name}_Glass", bm_gl, lantern_glass_material(), root)

    # Thick unlit beeswax pillar candle inside + dark cotton wick
    c_prof = [
        (0.004, 0.026), (0.044, 0.026), (0.045, 0.034), (0.044, 0.132),
        (0.041, 0.142), (0.034, 0.144), (0.024, 0.135), (0.005, 0.132),
    ]
    bm_c = bmesh.new()
    _add_lathe_to_bmesh(bm_c, c_prof, n_t=24)
    _link_mesh(f"{name}_Candle", bm_c, beeswax_material(), root)

    bm_w = bmesh.new()
    _add_tube_to_bmesh(bm_w, [Vector((0.0, 0.0, 0.132)), Vector((0.003, 0.001, 0.146))], [0.0022, 0.0016], segs=5)
    _link_mesh(f"{name}_Wick", bm_w, wick_material(), root)
    return root


def _build_woven_basket(name, parent, loc, rot_z=0.0):
    """Coiled seagrass/reed courtyard basket (r=0.165, h=0.25) with twin braided handles & rolled linen inside."""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.12
    root.location = loc
    root.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent

    # Lathe with 13 real 3D sinusoidal rope coil ridges!
    prof = [(0.005, 0.000), (0.128, 0.000)]
    n_coils = 13
    h_tot = 0.245
    for i in range(n_coils * 3 + 1):
        u = i / (n_coils * 3)
        z = 0.006 + (h_tot - 0.012) * u
        base_r = 0.128 + 0.036 * math.sin(u * 0.65 * math.pi)
        coil_r = 0.0045 * math.sin(2.0 * math.pi * n_coils * u)
        prof.append((base_r + coil_r, z))
    prof.extend([(0.158, h_tot), (0.146, h_tot), (0.140, h_tot - 0.022), (0.122, 0.140)])

    bm = bmesh.new()
    _add_lathe_to_bmesh(bm, prof, n_t=36)

    # Twin braided loop handles at rim (X = +/-0.152)
    for sgn in (-1.0, 1.0):
        pts = []
        rads = []
        for k in range(11):
            t = k / 10.0
            ang = math.pi * t
            pts.append(Vector((
                sgn * (0.154 + 0.012 * math.sin(ang)),
                -0.048 + 0.096 * t,
                h_tot - 0.006 + 0.042 * math.sin(ang),
            )))
            rads.append(0.0085)
        _add_tube_to_bmesh(bm, pts, rads, segs=7)
    _link_mesh(f"{name}_Basket", bm, woven_reed_material(), root)

    # Softly rolled unbleached linen cloth tucked inside basket so top reads warmly from above
    bm_l = bmesh.new()
    for off_x, off_y, tilt, rad_r in ((-0.032, 0.015, 0.16, 0.056), (0.042, -0.022, -0.14, 0.050)):
        rot = Euler((tilt, -tilt * 0.7, 0.6)).to_matrix().to_4x4()
        bmesh.ops.create_cone(
            bm_l, cap_ends=True, cap_tris=False, segments=18,
            radius1=rad_r, radius2=rad_r * 0.94, depth=0.14,
            matrix=Matrix.Translation((off_x, off_y, 0.195)) @ rot,
        )
    for f in bm_l.faces:
        f.smooth = True
    _link_mesh(f"{name}_RolledLinen", bm_l, linen_cloth_material(), root)
    return root


def _build_limestone_bench(name, parent, loc, rot_z=0.0):
    """Quiet two-tone Mediterranean courtyard bench (warm olivewood plank seat on carved travertine blocks)."""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.16
    root.location = loc
    root.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent

    # Thick weathered olivewood top plank (top surface sits at exact z = 0.34, pops cleanly against every wall!)
    bm_top = bmesh.new()
    _add_beveled_box(bm_top, Vector((0.0, 0.0, 0.34 - 0.032)), (0.84, 0.30, 0.064), bevel_w=0.010, segments=2)
    for f in bm_top.faces:
        f.smooth = False
    _link_mesh(f"{name}_WoodSeat", bm_top, olivewood_material(), root)

    # Two carved travertine limestone block pedestals with stepped base footings
    bm_leg = bmesh.new()
    for sx in (-0.28, 0.28):
        _add_beveled_box(bm_leg, Vector((sx, 0.0, 0.140)), (0.115, 0.23, 0.278), bevel_w=0.008, segments=2)
        _add_beveled_box(bm_leg, Vector((sx, 0.0, 0.016)), (0.145, 0.26, 0.032), bevel_w=0.005, segments=1)
    for f in bm_leg.faces:
        f.smooth = False
    _link_mesh(f"{name}_StoneLegs", bm_leg, travertine_material(), root)
    return root


def _build_water_basin(name, parent, loc, rng):
    """Shallow weathered terracotta courtyard water basin with reflective rainwater & 3 river stones."""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.10
    root.location = loc
    bpy.context.scene.collection.objects.link(root)
    root.parent = parent

    prof = [
        (0.005, 0.000), (0.098, 0.000), (0.105, 0.010), (0.138, 0.044),
        (0.162, 0.082), (0.166, 0.100), (0.158, 0.106), (0.148, 0.106),
        (0.142, 0.094), (0.120, 0.052), (0.088, 0.026),
    ]
    bm = bmesh.new()
    _add_lathe_to_bmesh(bm, prof, n_t=36)
    _link_mesh(f"{name}_Basin", bm, terracotta_material(), root)

    # Calm reflective rainwater disc at z = 0.088
    bm_w = bmesh.new()
    bmesh.ops.create_circle(bm_w, cap_ends=True, cap_tris=False, segments=32, radius=0.142,
                            matrix=Matrix.Translation((0.0, 0.0, 0.088)))
    _link_mesh(f"{name}_Water", bm_w, water_basin_material(), root)

    # 3 smooth river pebbles resting partially emergent in the shallow basin
    bm_p = bmesh.new()
    peb_specs = [((-0.032, 0.018, 0.082), (0.028, 0.022, 0.013)),
                 ((0.025, -0.024, 0.081), (0.024, 0.019, 0.011)),
                 ((0.004, 0.036, 0.080), (0.018, 0.015, 0.010))]
    for pos, scl in peb_specs:
        rot = Euler((0.0, 0.0, float(rng.uniform(0, 6.28)))).to_matrix().to_4x4()
        bmesh.ops.create_icosphere(bm_p, subdivisions=2, radius=1.0,
                                   matrix=Matrix.Translation(pos) @ rot @ Matrix.Diagonal((*scl, 1.0)))
    for f in bm_p.faces:
        f.smooth = True
    _link_mesh(f"{name}_RiverStones", bm_p, pebble_material(), root)
    return root


def _fit_tree_in_box(tree_obj, target_scale, x0, x1, y0, y1, default_xy, z_base, pad=0.045):
    """Scale and position `tree_obj` so every vertex stays inside [x0+pad, x1-pad] x [y0+pad, y1-pad]."""
    tree_obj.location = (0.0, 0.0, 0.0)
    tree_obj.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    # Compute local bounds relative to tree_obj origin
    inv_root = tree_obj.matrix_world.inverted()
    mn_x = mn_y = 1e9
    mx_x = mx_y = -1e9
    for o in tree_obj.children_recursive:
        if o.type != "MESH":
            continue
        m_rel = inv_root @ o.matrix_world
        for v in o.data.vertices:
            p = m_rel @ v.co
            mn_x = min(mn_x, p.x); mx_x = max(mx_x, p.x)
            mn_y = min(mn_y, p.y); mx_y = max(mx_y, p.y)

    avail_x = (x1 - x0) - 2.0 * pad
    avail_y = (y1 - y0) - 2.0 * pad
    span_x = max(mx_x - mn_x, 1e-4)
    span_y = max(mx_y - mn_y, 1e-4)
    sc = min(target_scale, avail_x / span_x, avail_y / span_y)

    lo_x = (x0 + pad) - mn_x * sc
    hi_x = (x1 - pad) - mx_x * sc
    lo_y = (y0 + pad) - mn_y * sc
    hi_y = (y1 - pad) - mx_y * sc
    tx = max(lo_x, min(hi_x, default_xy[0]))
    ty = max(lo_y, min(hi_y, default_xy[1]))

    tree_obj.scale = (sc, sc, sc)
    tree_obj.location = (tx, ty, z_base)
    return tx, ty, sc


# ==============================================================================
# Public API: props.make_dressing(seed=0)
# ==============================================================================

def make_dressing(seed=0):
    """Build cohesive golden-hour Mediterranean courtyard dressing in a station's OWN frame (v3 layout).

    Composed for common.py v3 straight nesting (THETA = 0) and ONE calm front-right fixed camera
    ((+2.3, -3.3, 2.4) for 16:9, (+0.9, -3.9, 2.6) for 9:16), where the back wall and left side
    form the sunlit architectural background. Returns an Empty at the origin whose children rest
    on z = common.Z_FLOOR across three purposeful groups, strictly clear of every keep-out zone
    (lens lines, brush working area >= 1.42 around sculpture + corridor to pocket, back-wall mold
    waiting spot & flip path >= 0.95, and nested 1/8x pocket rim overhang).
    """
    rng = np.random.default_rng(9103 + int(seed) * 4099)
    n_frames = common.SEG_FRAMES  # 240
    zf = common.Z_FLOOR
    prefix = f"CourtDressing_{seed}"

    root = bpy.data.objects.new(prefix, None)
    root.empty_display_size = 0.35
    bpy.context.scene.collection.objects.link(root)

    # ------------------------------------------------------------------
    # GROUP 1 — BACK-LEFT CORNER (x in [-2.64, -1.00], y in [1.68, 2.86], h <= 0.79 <= WALL_H)
    # Prime background anchor for BOTH 16:9 and 9:16 behind-left of the sculpture.
    # Kept strictly <= WALL_H (0.80) so its 1/8x nested pocket twin stays below Z_FLOOR
    # and never interferes with the pour stream or strike-off brush over y = POCKET_BACK.
    # ------------------------------------------------------------------
    bl_olive = make_tree(seed=int(seed) + 11, compact=True)
    bl_olive.name = f"{prefix}_BackL_OliveSapling"
    bl_olive.parent = root
    _fit_tree_in_box(
        bl_olive, target_scale=0.48,
        x0=-2.58, x1=-1.74, y0=2.00, y1=2.82,
        default_xy=(-2.18, 2.40), z_base=zf, pad=0.042,
    )

    # Fluted pale biscuit-clay amphora placed in open view between olive sapling and lavender planter
    _build_amphora(
        f"{prefix}_BackL_BiscuitAmphora", parent=root,
        loc=(-1.78, 2.62, zf), rot_z=math.radians(38.0),
        scale_r=0.125, scale_h=0.40, mat=biscuit_clay_material(),
        twin_handles=False, fluted=True,
    )

    _build_lavender_planter(
        f"{prefix}_BackL_LavenderPlanter", parent=root,
        loc=(-1.44, 2.48, zf), rng=rng, n_frames=n_frames,
    )

    _build_herb_bowl(
        f"{prefix}_BackL_ThymePot", parent=root,
        loc=(-1.12, 2.62, zf), rng=rng, n_frames=n_frames,
        bowl_r=0.115, bowl_h=0.140, mat=terracotta_material(), trailing=False,
    )

    _build_woven_basket(
        f"{prefix}_BackL_WovenBasket", parent=root,
        loc=(-2.36, 1.86, zf), rot_z=math.radians(22.0),
    )

    # ------------------------------------------------------------------
    # GROUP 2 — LEFT WALL HERO GROVE & VIGNETTE (x in [-2.64, -1.50], y in [-1.10, 1.66], h <= 1.45)
    # Full 2,000-leaf Mediterranean olive tree on travertine plinth, brass lantern, olivewood stool
    # with draped linen & stoneware pitcher in crisp 3/4 profile toward the front-right camera,
    # trailing rosemary bowl, and pebble pot. Hero tree sits at y <= 1.32 so its 1/8x pocket twin
    # stays cleanly south-left (y <= 0.165), ~0.20 clear of the pour edge and next mold.
    # ------------------------------------------------------------------
    plinth_h = 0.060
    hero_olive = make_tree(seed=int(seed), compact=False)
    hero_olive.name = f"{prefix}_Left_OliveTree"
    hero_olive.parent = root
    tx_n, ty_n, _ = _fit_tree_in_box(
        hero_olive, target_scale=0.78,
        x0=-2.60, x1=-1.52, y0=0.22, y1=1.32,
        default_xy=(-2.04, 0.78), z_base=zf + plinth_h, pad=0.048,
    )

    _build_chamfered_stone_slab(
        f"{prefix}_Left_Plinth", (0.48, 0.42, plinth_h), bevel_w=0.009,
        mat=travertine_material(), parent=root,
        loc=(tx_n, ty_n, zf), rot_z=math.radians(3.0),
    )

    # Unoccluded beside the hero olive plinth & olivewood stool (leaves BackL_WovenBasket completely clear!)
    _build_brass_lantern(
        f"{prefix}_Left_BrassLantern", parent=root,
        loc=(-1.82, 0.20, zf), rot_z=math.radians(-24.0),
    )

    stool = _build_olivewood_stool(
        f"{prefix}_Left_OlivewoodStool", parent=root,
        loc=(-2.24, -0.18, zf), rot_z=math.radians(-12.0),
    )
    _build_folded_linen(
        f"{prefix}_Left_FoldedLinen", parent=stool,
        loc=(0.0, 0.135, 0.36),
    )
    # Rotated -110 deg so the hand-pulled strap handle & pinched spout silhouette crisply from front-right!
    _build_stoneware_pitcher(
        f"{prefix}_Left_StonewarePitcher", parent=stool,
        loc=(0.0, -0.135, 0.36), rot_z=math.radians(-110.0),
    )

    _build_herb_bowl(
        f"{prefix}_Left_HerbBowl", parent=root,
        loc=(-2.24, -0.80, zf), rng=rng, n_frames=n_frames,
        bowl_r=0.190, bowl_h=0.150, mat=terracotta_material(), trailing=True,
    )

    _build_small_pot(
        f"{prefix}_Left_LowClayPot", parent=root,
        loc=(-1.76, -0.44, zf), rot_z=math.radians(26.0),
        rad=0.125, height=0.175, mat=terracotta_material(), rng=rng, with_pebbles=True,
    )

    # ------------------------------------------------------------------
    # GROUP 3 — BACK-RIGHT SUNLIT BENCH & OIL JARS (x in [1.05, 2.62], y in [1.86, 2.84], h <= 0.78)
    # Balanced sunlit architectural right backdrop for BOTH 16:9 and 9:16, strictly clear of
    # the brush working zone (d_sculpt >= 1.48), mold waiting bay (d_wait >= 1.12), and pocket rim.
    # ------------------------------------------------------------------
    bench = _build_limestone_bench(
        f"{prefix}_BackR_LimestoneBench", parent=root,
        loc=(1.56, 2.56, zf), rot_z=math.radians(-2.0),
    )
    _build_water_basin(
        f"{prefix}_BackR_WaterBasin", parent=bench,
        loc=(-0.22, 0.0, 0.34), rng=rng,
    )
    _build_herb_bowl(
        f"{prefix}_BackR_RosemaryPot", parent=bench,
        loc=(0.24, 0.0, 0.34), rng=rng, n_frames=n_frames,
        bowl_r=0.105, bowl_h=0.125, mat=terracotta_material(), trailing=False,
    )

    _build_amphora(
        f"{prefix}_BackR_TallOilJar", parent=root,
        loc=(2.20, 2.44, zf), rot_z=math.radians(-28.0),
        scale_r=0.162, scale_h=0.58, mat=terracotta_material(),
        twin_handles=True, fluted=False,
    )

    _build_small_pot(
        f"{prefix}_BackR_SmallPot", parent=root,
        loc=(2.06, 2.02, zf), rot_z=math.radians(-16.0),
        rad=0.115, height=0.170, mat=terracotta_material(), rng=rng, with_pebbles=True,
    )

    return root


# ==============================================================================
# Verification & Preview CLI
# ==============================================================================

def _pt_seg_dist2d(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _verify_dressing(seeds=(0, 1, 2, 3, 4)):
    """Exhaustively verify every mesh vertex of make_dressing(seed) for common.py v3 layout & cameras."""
    # Sightline segments from both v3 cameras ((+2.3,-3.3) 16:9 and (+0.9,-3.9) 9:16) to pocket & sculpture
    lens_segs = [
        ((2.3, -3.3), (0.0, 0.0)),
        ((2.3, -3.3), (common.SCULPT_POS[0], common.SCULPT_POS[1])),
        ((0.9, -3.9), (0.0, 0.0)),
        ((0.9, -3.9), (common.SCULPT_POS[0], common.SCULPT_POS[1])),
    ]
    zf = common.Z_FLOOR
    zones = [
        ("back_left",  -2.66, -0.94,  1.62,  2.86, 0.795),
        ("left_wall",  -2.66, -1.48, -1.16,  1.70, 1.48),
        ("back_right",  1.05,  2.66,  1.84,  2.86, 0.795),
    ]

    for sd in seeds:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = bpy.context.scene
        sc.frame_start, sc.frame_end = 0, common.SEG_FRAMES - 1
        sc.render.fps = common.FPS

        root = make_dressing(seed=sd)
        sc.frame_set(0)
        bpy.context.view_layer.update()

        # Check zero Python handlers
        assert len(bpy.app.handlers.frame_change_pre) == 0
        assert len(bpy.app.handlers.frame_change_post) == 0

        # Check total triangles and exact 240-frame loop closure
        total_tris = 0
        meshes = [o for o in root.children_recursive if o.type == "MESH"]
        for o in meshes:
            o.data.calc_loop_triangles()
            total_tris += len(o.data.loop_triangles)

        animated = [o for o in root.children_recursive if o.animation_data and o.animation_data.action]
        sc.frame_set(0)
        rot0 = {o.name: tuple(o.rotation_euler) for o in animated}
        sc.frame_set(common.SEG_FRAMES)
        rot_end = {o.name: tuple(o.rotation_euler) for o in animated}
        max_seam_err = max(
            (max(abs(rot0[k][i] - rot_end[k][i]) for i in range(3)) for k in rot0),
            default=0.0,
        )

        # Check every vertex across 4 sway quarter-phases
        min_sculpt = 1e9
        min_wait = 1e9
        min_flip = 1e9
        min_lens = 1e9
        max_h_zone = {"back_left": 0.0, "left_wall": 0.0, "back_right": 0.0}
        violations = []

        for f_chk in (0, 60, 120, 180):
            sc.frame_set(f_chk)
            bpy.context.view_layer.update()
            for o in meshes:
                mw = o.matrix_world
                for v in o.data.vertices:
                    wc = mw @ v.co
                    x, y, z = wc.x, wc.y, wc.z
                    h = z - zf
                    if z < zf - 0.004:
                        violations.append((o.name, f_chk, f"below floor z={z:.4f}"))
                    if not (-2.68 <= x <= 2.68 and -2.36 <= y <= 2.88):
                        violations.append((o.name, f_chk, f"wall clip ({x:.3f},{y:.3f})"))

                    d_sc = math.hypot(x - common.SCULPT_POS[0], y - common.SCULPT_POS[1])
                    d_wt = math.hypot(x - common.MOLD_WAIT_POS[0], y - common.MOLD_WAIT_POS[1])
                    d_fl = _pt_seg_dist2d(x, y, common.MOLD_WAIT_POS[0], common.MOLD_WAIT_POS[1],
                                          common.SCULPT_POS[0], common.SCULPT_POS[1])
                    d_ln = min(_pt_seg_dist2d(x, y, a[0], a[1], b[0], b[1]) for a, b in lens_segs)
                    min_sculpt = min(min_sculpt, d_sc)
                    min_wait = min(min_wait, d_wt)
                    min_flip = min(min_flip, d_fl)
                    min_lens = min(min_lens, d_ln)

                    # Strict v3 keep-outs:
                    # 1. Brush working area (within 1.4 of sculpture centre + sweep corridor to pocket)
                    if d_sc < 1.42:
                        violations.append((o.name, f_chk, f"brush/sculpt keep-out d={d_sc:.3f} < 1.42"))
                    if -1.10 < x < 1.50 and -0.60 < y < 1.70:
                        violations.append((o.name, f_chk, f"sweep corridor ({x:.3f},{y:.3f})"))
                    # 2. Pocket keep-out
                    if -0.75 < x < 0.75 and -0.70 < y < 0.75:
                        violations.append((o.name, f_chk, f"pocket keep-out ({x:.3f},{y:.3f})"))
                    # 3. Mold waiting spot & flip path along back wall
                    if d_wt < 0.95:
                        violations.append((o.name, f_chk, f"wait keep-out d={d_wt:.3f} < 0.95"))
                    if d_fl < 0.95:
                        violations.append((o.name, f_chk, f"flip path keep-out d={d_fl:.3f} < 0.95"))
                    # 4. Lens sightline & entire front-right / front-center clear
                    if d_ln < 0.90:
                        violations.append((o.name, f_chk, f"lens line keep-out d={d_ln:.3f} < 0.90"))
                    if x > -1.45 and y < 1.80:
                        violations.append((o.name, f_chk, f"front/right keep-out ({x:.3f},{y:.3f})"))
                    # 5. Nested 1/8x pocket-rim safety: props near back wall (y > 1.45) stay <= WALL_H (0.80)
                    if y > 1.45 and h > 0.795:
                        violations.append((o.name, f_chk, f"back-wall height h={h:.3f} > 0.795 (1/8x rim overhang)"))

                    in_zone = None
                    for zname, x0, x1, y0, y1, hcap in zones:
                        if x0 <= x <= x1 and y0 <= y <= y1:
                            in_zone = zname
                            max_h_zone[zname] = max(max_h_zone[zname], h)
                            if h > hcap:
                                violations.append((o.name, f_chk, f"{zname} height {h:.3f} > {hcap}"))
                            break
                    if in_zone is None:
                        violations.append((o.name, f_chk, f"outside zones ({x:.3f},{y:.3f},{h:.3f})"))
                    if len(violations) >= 12:
                        break
                if len(violations) >= 12:
                    break

        sc.frame_set(0)
        print(f"[verify-dressing seed={sd}] tris={total_tris:,} (<=250k), anim={len(animated)}, "
              f"seam_err={max_seam_err:.2e} rad")
        print(f"  clearances: sculpt={min_sculpt:.3f} (>=1.42), wait={min_wait:.3f} (>=0.95), "
              f"flip={min_flip:.3f} (>=0.95), lens={min_lens:.3f} (>=0.90)")
        print(f"  zone max heights: backL={max_h_zone['back_left']:.3f} (<=0.795), "
              f"left={max_h_zone['left_wall']:.3f} (<=1.48), "
              f"backR={max_h_zone['back_right']:.3f} (<=0.795)")
        if violations:
            for vv in violations[:12]:
                print("  VIOLATION:", vv)
            raise AssertionError(f"Dressing seed={sd} failed with {len(violations)}+ violations")
        assert total_tris <= 250000, f"Too many tris: {total_tris}"
        assert max_seam_err < 1e-6, f"Loop seam err: {max_seam_err}"

    # Rebuild seed=0 cleanly on scene so --save-step saves seed=0
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 0, common.SEG_FRAMES - 1
    sc.render.fps = common.FPS
    root0 = make_dressing(seed=0)
    sc.frame_set(0)
    print(f"props.make_dressing v3 verification PASSED across seeds {list(seeds)}!")
    return root0


def _build_preview_court_shell(parent):
    """Lightweight sunken stone court shell + pocket brass rim + mock sculpture/mold for dressing preview."""
    zf = common.Z_FLOOR
    wh = common.WALL_H
    hw, yf, yb = common.COURT_HALF_W, -common.COURT_FRONT, common.WALL_BACK
    px0, px1, py0, py1 = common.POCKET_X0, common.POCKET_X1, common.POCKET_Y0, common.POCKET_Y1

    # Floor slab with cutout for pocket
    bm = bmesh.new()
    rects = [
        (-hw, px0, yf, yb),
        (px1, hw, yf, yb),
        (px0, px1, yf, py0),
        (px0, px1, py1, yb),
    ]
    for x0, x1, y0, y1 in rects:
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        bmesh.ops.create_cube(bm, size=1.0,
                              matrix=Matrix.Translation((cx, cy, zf - 0.04)) @ Matrix.Diagonal((x1 - x0, y1 - y0, 0.08, 1.0)))
    fmat = bpy.data.materials.new("PreviewCourtFloor")
    fbsdf = fmat.node_tree.nodes.get("Principled BSDF")
    fbsdf.inputs["Base Color"].default_value = _srgb_to_linear("#E4DED4")
    fbsdf.inputs["Roughness"].default_value = 0.28
    _link_mesh("PreviewCourtFloor", bm, fmat, parent)

    # Sunken court walls (0.80 high) + upper parent deck lip
    bm_w = bmesh.new()
    t_w = 0.28
    wall_specs = [
        ((-hw - 0.5 * t_w, 0.5 * (yf + yb), zf + 0.5 * wh), (t_w, yb - yf + 2 * t_w, wh)),
        (( hw + 0.5 * t_w, 0.5 * (yf + yb), zf + 0.5 * wh), (t_w, yb - yf + 2 * t_w, wh)),
        ((0.0, yf - 0.5 * t_w, zf + 0.5 * wh), (2 * hw + 2 * t_w, t_w, wh)),
        ((0.0, yb + 0.5 * t_w, zf + 0.5 * wh), (2 * hw + 2 * t_w, t_w, wh)),
    ]
    for ctr, sz in wall_specs:
        _add_beveled_box(bm_w, Vector(ctr), sz, bevel_w=0.014, segments=1)
    _link_mesh("PreviewCourtWalls", bm_w, travertine_material(), parent)

    # Brushed brass lip framing the pocket
    bm_b = bmesh.new()
    lip_w, lip_h = 0.024, 0.012
    for ctr, sz in [
        ((0.5 * (px0 + px1), py0 - 0.5 * lip_w, zf), (px1 - px0 + 2 * lip_w, lip_w, lip_h)),
        ((0.5 * (px0 + px1), py1 + 0.5 * lip_w, zf), (px1 - px0 + 2 * lip_w, lip_w, lip_h)),
        ((px0 - 0.5 * lip_w, 0.5 * (py0 + py1), zf), (lip_w, py1 - py0, lip_h)),
        ((px1 + 0.5 * lip_w, 0.5 * (py0 + py1), zf), (lip_w, py1 - py0, lip_h)),
    ]:
        _add_beveled_box(bm_b, Vector(ctr), sz, bevel_w=0.002, segments=1)
    _link_mesh("PreviewBrassLip", bm_b, aged_brass_material(), parent)


def _run_preview_dressing():
    """Render 4 golden-hour revision-angle previews of make_dressing (1x, 1/8x pocket, 8x skyline)."""
    out_dir = os.path.join(common.ROOT, "scratch", "neon")
    os.makedirs(out_dir, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 32
    sc.render.resolution_x = 960
    sc.render.resolution_y = 540
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass

    world = bpy.data.worlds.new("DressingPreviewWorld")
    sc.world = world
    wt = world.node_tree
    wt.nodes.clear()
    wo = wt.nodes.new("ShaderNodeOutputWorld")
    wb = wt.nodes.new("ShaderNodeBackground")
    wb.inputs["Color"].default_value = _srgb_to_linear("#64829A")
    wb.inputs["Strength"].default_value = 0.72
    wt.links.new(wb.outputs["Background"], wo.inputs["Surface"])

    sun_d = bpy.data.lights.new("GoldenSun", type="SUN")
    sun_d.energy = 8.5
    sun_d.color = _srgb_to_linear("#FFD29E")[:3]
    sun_d.angle = math.radians(1.6)
    sun_o = bpy.data.objects.new("GoldenSun", sun_d)
    sun_o.rotation_euler = (math.radians(67.0), 0.0, math.radians(-118.0))
    sc.collection.objects.link(sun_o)

    # Current station (1x), nested pocket (1/8x, +90 deg), and giant parent court on skyline (8x, -90 deg)!
    lvl0 = bpy.data.objects.new("Level_0", None)
    sc.collection.objects.link(lvl0)
    _build_preview_court_shell(lvl0)
    dr0 = make_dressing(seed=0)
    dr0.parent = lvl0

    # Mock damp-sand sculpture & waiting turquoise mold silhouettes so scale & palette read immediately
    bm_sc = bmesh.new()
    bmesh.ops.create_cone(bm_sc, cap_ends=True, cap_tris=False, segments=24,
                          radius1=0.45, radius2=0.33, depth=0.76,
                          matrix=Matrix.Translation((0.0, common.SCULPT_Y, common.Z_FLOOR + 0.38)))
    smat = bpy.data.materials.new("PreviewSand")
    smat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = _srgb_to_linear("#D6B688")
    smat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.85
    _link_mesh("PreviewMockSculpture", bm_sc, smat, lvl0)

    bm_m = bmesh.new()
    bmesh.ops.create_cone(bm_m, cap_ends=True, cap_tris=False, segments=24,
                          radius1=0.38, radius2=0.48, depth=0.80,
                          matrix=Matrix.Translation((common.MOLD_WAIT_POS[0], common.MOLD_WAIT_POS[1], common.Z_FLOOR + 0.40)))
    mmat = bpy.data.materials.new("PreviewMold")
    mmat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = _srgb_to_linear("#2AA4A9")
    mmat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.25
    _link_mesh("PreviewMockMoldWait", bm_m, mmat, lvl0)

    # 1/8x nested level inside pocket (THETA = 0 straight nesting!)
    lvl_in = bpy.data.objects.new("Level_Next", None)
    lvl_in.scale = (1.0 / common.SCALE, 1.0 / common.SCALE, 1.0 / common.SCALE)
    lvl_in.rotation_euler = (0.0, 0.0, common.THETA)
    sc.collection.objects.link(lvl_in)
    _build_preview_court_shell(lvl_in)
    dr_in = make_dressing(seed=1)
    dr_in.parent = lvl_in

    # Mock next mold waiting inside the pocket (at NEXT_MOLD_POS, rim flush with Z_FLOOR)
    bm_nm = bmesh.new()
    bmesh.ops.create_cone(
        bm_nm, cap_ends=True, cap_tris=False, segments=24,
        radius1=0.38 / common.SCALE, radius2=0.48 / common.SCALE, depth=0.80 / common.SCALE,
        matrix=Matrix.Translation((common.NEXT_MOLD_POS[0], common.NEXT_MOLD_POS[1],
                                   common.Z_FLOOR - 0.40 / common.SCALE)),
    )
    _link_mesh("PreviewNextMold", bm_nm, mmat, lvl0)

    # 8x parent level on skyline (THETA = 0, with court shell so parent props rest on parent floor!)
    lvl_out = bpy.data.objects.new("Level_Parent", None)
    lvl_out.scale = (common.SCALE, common.SCALE, common.SCALE)
    lvl_out.rotation_euler = (0.0, 0.0, -common.THETA)
    sc.collection.objects.link(lvl_out)
    _build_preview_court_shell(lvl_out)
    dr_out = make_dressing(seed=4)
    dr_out.parent = lvl_out

    def add_cam(name, loc, tgt, lens=30.0):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_start = 0.01
        cd.clip_end = 500.0
        co = bpy.data.objects.new(name, cd)
        co.location = loc
        co.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(co)
        return co

    sc.frame_set(0)
    # Match common.py v3 exact front-right fixed 16:9, front 9:16 Short, mid-push pocket view, and overhead!
    shots = [
        ("r2_dressing_16x9.png",    960, 540, (2.3, -3.3, 2.4),  (0.0, 0.45, common.Z_FLOOR), 30.0),
        ("r2_dressing_9x16.png",    540, 960, (0.9, -3.9, 2.6),  (0.0, 0.45, common.Z_FLOOR), 28.0),
        ("r2_dressing_pocket.png",  960, 540, (2.3 / 3.2, -3.3 / 3.2, 2.4 / 3.2), (0.0, 0.20, common.Z_FLOOR), 30.0),
        ("r2_dressing_topdown.png", 960, 540, (0.0, -0.5, 8.2),  (0.0, 0.40, common.Z_FLOOR), 35.0),
    ]
    paths = []
    for fname, rx, ry, loc, tgt, lens in shots:
        sc.render.resolution_x = rx
        sc.render.resolution_y = ry
        sc.camera = add_cam(fname, loc, tgt, lens=lens)
        p = os.path.join(out_dir, fname)
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
    print("Courtyard dressing v3 previews saved:", paths)

def _collect_stats(root):
    total_tris = 0
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    canopy_pts = []
    pot_bounds = [1e9, -1e9, 0.0]

    for o in [root] + list(root.children_recursive):
        if o.type != "MESH":
            continue
        me = o.data
        me.calc_loop_triangles()
        total_tris += len(me.loop_triangles)
        mw = o.matrix_world
        for v in me.vertices:
            wc = mw @ v.co
            mins.x = min(mins.x, wc.x); mins.y = min(mins.y, wc.y); mins.z = min(mins.z, wc.z)
            maxs.x = max(maxs.x, wc.x); maxs.y = max(maxs.y, wc.y); maxs.z = max(maxs.z, wc.z)
            if "_Pot" in o.name:
                pot_bounds[0] = min(pot_bounds[0], wc.z)
                pot_bounds[1] = max(pot_bounds[1], wc.z)
                pot_bounds[2] = max(pot_bounds[2], math.hypot(wc.x, wc.y))
            if "_Cluster_" in o.name:
                canopy_pts.append(wc)

    c_center = sum(canopy_pts, Vector((0, 0, 0))) / max(len(canopy_pts), 1)
    c_rad = max((math.hypot(p.x - c_center.x, p.y - c_center.y) for p in canopy_pts), default=0.0)
    return total_tris, mins, maxs, pot_bounds, c_center, c_rad


def _verify_tree():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 0, common.SEG_FRAMES - 1
    sc.render.fps = common.FPS

    tree = make_tree(seed=0)
    sc.frame_set(0)
    bpy.context.view_layer.update()

    tris, mins, maxs, pot_b, c_center, c_rad = _collect_stats(tree)
    leaves = int(tree.get("leaf_count", 0))
    clusters = int(tree.get("cluster_count", 0))

    # Verify exact frame 0 == frame 210 loop closure AND check sway peak magnitudes!
    animated = [o for o in tree.children_recursive if o.animation_data and o.animation_data.action]
    sc.frame_set(0)
    rot0 = {o.name: tuple(o.rotation_euler) for o in animated}
    sc.frame_set(common.SEG_FRAMES)
    rot210 = {o.name: tuple(o.rotation_euler) for o in animated}
    max_seam_err = max(
        max(abs(rot0[k][i] - rot210[k][i]) for i in range(3))
        for k in rot0
    )

    max_branch_deg = 0.0
    max_cluster_deg = 0.0
    for f in range(0, common.SEG_FRAMES, 5):
        sc.frame_set(f)
        for o in animated:
            mag = math.degrees(max(abs(o.rotation_euler[i]) for i in range(3)))
            if "_Branch_" in o.name:
                max_branch_deg = max(max_branch_deg, mag)
            elif "_Cluster_" in o.name:
                max_cluster_deg = max(max_cluster_deg, mag)

    sc.frame_set(0)
    print(f"[verify-tree] tris={tris} (<150k), leaves={leaves} (~2000), clusters={clusters}")
    print(f"[verify-tree] pot z=[{pot_b[0]:.3f}, {pot_b[1]:.3f}] (target 0..0.34), pot r_max={pot_b[2]:.3f} (target ~0.27)")
    print(f"[verify-tree] total z=[{mins.z:.3f}, {maxs.z:.3f}] (target ~1.90), "
          f"canopy_center_z={c_center.z:.2f} (target ~1.25), canopy_rad={c_rad:.2f} (target ~0.65)")
    print(f"[verify-tree] sway peak: branches=+/-{max_branch_deg:.2f} deg (~1), clusters=+/-{max_cluster_deg:.2f} deg (~4), "
          f"loop_seam_err={max_seam_err:.2e} rad")

    assert tris < 150000, f"Too many tris: {tris}"
    assert 1500 <= leaves <= 3000, f"Leaf count out of range: {leaves}"
    assert abs(pot_b[0]) < 0.002 and 0.31 <= pot_b[1] <= 0.37, f"Pot height off: {pot_b}"
    assert 0.24 <= pot_b[2] <= 0.30, f"Pot radius off: {pot_b}"
    assert 1.65 <= maxs.z <= 2.15, f"Tree height off: {maxs.z}"
    assert max_seam_err < 1e-6, f"Loop seam mismatch: {max_seam_err}"
    print("props.make_tree verification PASSED!")
    return tree


def _run_preview():
    out_dir = os.path.join(common.ROOT, "scratch", "neon")
    os.makedirs(out_dir, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 32
    sc.render.resolution_x = 960
    sc.render.resolution_y = 540
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass

    # Cool sky + low 22 deg golden-hour sun matching build.py Look A!
    world = bpy.data.worlds.new("TreePreviewWorld")
    sc.world = world
    wt = world.node_tree
    wt.nodes.clear()
    wo = wt.nodes.new("ShaderNodeOutputWorld")
    wb = wt.nodes.new("ShaderNodeBackground")
    wb.inputs["Color"].default_value = _srgb_to_linear("#5B7890")
    wb.inputs["Strength"].default_value = 0.75
    wt.links.new(wb.outputs["Background"], wo.inputs["Surface"])

    sun_d = bpy.data.lights.new("GoldenSun", type="SUN")
    sun_d.energy = 8.5
    sun_d.color = _srgb_to_linear("#FFD3A1")[:3]
    sun_d.angle = math.radians(1.6)
    try:
        sun_d.shadow_maximum_resolution = 0.0005
    except Exception:
        pass
    sun_o = bpy.data.objects.new("GoldenSun", sun_d)
    # 22 deg elevation from back-left casting long dappled shadow across front-right marble floor!
    sun_o.rotation_euler = (math.radians(68.0), 0.0, math.radians(-115.0))
    sc.collection.objects.link(sun_o)

    # Pale marble-ish test floor to clearly inspect the dappled golden-hour leaf shadow!
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(1.2, 0.0, 0.0))
    fl = bpy.context.active_object
    fmat = bpy.data.materials.new("MarbleCheckFloor")
    fbsdf = fmat.node_tree.nodes.get("Principled BSDF")
    fbsdf.inputs["Base Color"].default_value = _srgb_to_linear("#E8E3DC")
    fbsdf.inputs["Roughness"].default_value = 0.24
    fl.data.materials.append(fmat)

    # Hero 1x tree at origin + tiny 1/8 scale tree beside it (checking 60px readability!)
    tree0 = make_tree(seed=0)
    tree0.location = (0.0, 0.0, 0.0)

    tree_mini = make_tree(seed=1)
    tree_mini.location = (1.15, -0.65, 0.0)
    tree_mini.scale = (1.0 / 8.0, 1.0 / 8.0, 1.0 / 8.0)

    def add_cam(name, loc, tgt, lens=45.0):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        co = bpy.data.objects.new(name, cd)
        co.location = loc
        co.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(co)
        return co

    # Shot 1: Wide 3/4 golden-hour shot showing full olive tree + LONG DAPPLED SHADOW + 1/8 mini-tree!
    sc.frame_set(0)
    cam1 = add_cam("CamWide", (2.6, -4.3, 2.35), (0.95, -0.25, 0.72), lens=40.0)
    sc.camera = cam1
    p1 = os.path.join(out_dir, "olive_wide_shadow.png")
    sc.render.filepath = p1
    bpy.ops.render.render(write_still=True)

    # Shot 2: Close-up of terracotta pot, weathered bark, and two-sided olive-sage / silver leaves!
    cam2 = add_cam("CamClose", (0.95, -1.65, 1.15), (0.05, 0.0, 0.95), lens=50.0)
    sc.camera = cam2
    p2 = os.path.join(out_dir, "olive_closeup.png")
    sc.render.filepath = p2
    bpy.ops.render.render(write_still=True)

    # Shot 3: Top-down shadow check at frame 70 (mid-breeze) to inspect dappled leaf-shadow pattern!
    sc.frame_set(70)
    cam3 = add_cam("CamShadow", (2.1, -1.8, 3.85), (1.35, -0.55, 0.15), lens=38.0)
    sc.camera = cam3
    p3 = os.path.join(out_dir, "olive_dappled_shadow_f70.png")
    sc.render.filepath = p3
    bpy.ops.render.render(write_still=True)

    print("Olive tree previews saved:", p1, p2, p3)


if __name__ == "__main__":
    if "--verify-dressing" in sys.argv:
        _verify_dressing()
        if "--save-step" in sys.argv:
            p = common.save_step(
                "revision courtyard dressing v5: landing-edge alignment for new 26mm 9:16/16:9 keys (ThymePot, TallOilJar, BrassLantern)",
                who="neon",
            )
            print("Saved step:", p)
    if "--verify" in sys.argv:
        _verify_tree()
        if "--save-step" in sys.argv and "--verify-dressing" not in sys.argv:
            p = common.save_step("potted olive tree: terracotta pot, leaning trunk, 5 branches, ~2000 2-sided leaves and 240f sway", who="neon")
            print("Saved step:", p)
    if "--preview-dressing" in sys.argv:
        _run_preview_dressing()
    elif "--preview" in sys.argv:
        _run_preview()
