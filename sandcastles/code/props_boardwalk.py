"""World 1 — THE BOARDWALK: seven ordered beach-prop groups + rope rail.

OWNER: loop5-neon.
SPEC:  NEON-BOARDWALK.md (from loop5-fable, Sun 29 Nov 2026).

External CC0 assets used (already downloaded from Poly Haven, CC0 1.0):
  1. lifebuoy     — Hank Kaamura    — https://polyhaven.com/a/lifebuoy
     Local path: assets/polyhaven/lifebuoy/lifebuoy_1k.gltf
  2. lambis_shell — Kuutti Siitonen — https://polyhaven.com/a/lambis_shell
     Local path: assets/polyhaven/lambis_shell/lambis_shell_1k.gltf
  (Preview floor only in --preview: weathered_planks — Poly Haven CC0,
   assets/polyhaven/weathered_planks/)

Public API:
  make_boardwalk_objects(seed=0) -> dict of 7 root Empties at (0, 0, 0),
      standing on z = 0, front facing -Y, nothing taller than 0.85:
      {
          "deck_chairs":    root,  # 4 folded striped teak deck chairs in a row
          "parasol":        root,  # 1 closed furled striped parasol in concrete base
          "surfboards":     root,  # 5 surfboards in color order in a wooden rack
          "towels":         root,  # 6 rolled spiral striped towels in a wood cubby rack
          "buckets_spades": root,  # 4 galvanized tin pails + 3 wooden spades in size order
          "life_ring":      root,  # Poly Haven lifebuoy (0.30 dia) + manila hanging loop
          "shell_tray":     root,  # weathered wood tray with lambis + scallop + cockle rows
      }

  make_rope_rail(x0, x1, y, n_posts, post_h=0.22) -> root Empty:
      Weathered round wooden posts (dia 0.03) along x0..x1 at y, with
      natural twisted manila rope (dia 0.012) sagging gently between posts.

Constraints:
  - Deterministic (seeded), static, does not touch world/lights/cameras/render settings.
  - All materials named BW_*, EEVEE (Blender 5.2).
  - Palette capped in full sun: L* <= 75, C* <= 35; zero turquoise or teal.
  - Total triangles across all 7 groups + rope rail <= 150,000.

CLI:
  blender --factory-startup -b -P props_boardwalk.py -- --verify
  tools/q.sh "bw-lineup" stills "blender --factory-startup -b -P props_boardwalk.py -- --preview"
"""

import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

ROOT = _THIS_DIR
ASSETS_POLYHAVEN = os.path.join(ROOT, "assets", "polyhaven")


# ==============================================================================
# Color & Geometry Helpers
# ==============================================================================

def _srgb(hex_str):
    """Convert #RRGGBB sRGB hex string to linear RGBA tuple."""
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


def _add_box_beveled(bm, sx, sy, sz, mat_idx=0, matrix=None, bevel_w=0.0015, bevel_segs=2):
    """Add a cleanly beveled box centered at origin (then transformed by matrix)."""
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
    """Revolve list of (r, z) points around Z axis."""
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


def _add_tube(bm, points, radii, segs=12, mat_idx=0, cap_start=True, cap_end=True, uv_layer=None, u_scale=1.0):
    """Add a smooth parallel-transported tube along `points` with per-point `radii`."""
    n = len(points)
    if n < 2:
        return
    rings = []
    arc_len = [0.0]
    for i in range(1, n):
        arc_len.append(arc_len[-1] + (points[i] - points[i - 1]).length)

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
            pos = pt + (u * math.cos(a) + v * math.sin(a)) * rad
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        u0 = arc_len[i] * u_scale
        u1 = arc_len[i + 1] * u_scale
        for j in range(segs):
            jn = (j + 1) % segs
            v0 = j / segs
            v1 = (j + 1) / segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = True
                f.material_index = mat_idx
                if uv_layer is not None:
                    uvs = [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]
                    for loop, uv in zip(f.loops, uvs):
                        loop[uv_layer].uv = uv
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
# Procedural & CC0-Backed EEVEE Materials (all named BW_*)
# Palette carefully tempered for build.py LOOK (sun=13.0 #FFBE7A, AgX Med-High)
# so sunlit surfaces stay strictly L* <= 75 and C* <= 35, zero turquoise/teal.
# ==============================================================================

# Sun-tempered sRGB palette anchors (calibrated under build.py LOOK sun=13.0 #FFBE7A
# + AgX Medium High Contrast so EVERY sunlit surface stays strictly L* <= 75 and C* <= 35,
# blues read as TRUE blue in Lab hue 230-260 deg, ZERO pixels in 170-210 deg turquoise band)
PAL = {
    "cream":      "#858380",   # neutral-warm pale linen -> reads sun-bleached cream in #FFBE7A sun (L* ~ 71)
    "cream_dark": "#706E6A",
    "red":        "#62504E",   # salt-faded brick red (signature stripe, C* <= 32)
    "red_light":  "#5C4C4B",   # surfboard #1 faded brick red (C* <= 35)
    "ochre":      "#7B7366",   # salt-bleached sand-ochre accent
    "coral":      "#786966",   # dusty sun-washed faded coral (surfboard #2 & towel #2, C* <= 34)
    # Cool half — pre-compensated for #FFBE7A warm sun so blues land squarely in Lab hue 235-258 deg
    # (true coastal sea-blue & nautical navy — zero purple, zero 170-210 turquoise/cyan!)
    "sage":       "#476759",   # cool dusty coastal dune-grass sage (h ~ 110 deg, zero cyan)
    "sea_blue":   "#2C568B",   # faded coastal sea blue (true blue Lab h ~ 245-255 deg in warm sun!)
    "navy":       "#17335D",   # faded nautical navy (chair alternating stripe & towel #5, h ~ 245-258 deg!)
    "cool_gray":  "#586576",   # sun-bleached cool sea-mist gray (counters warm sun to stay crisp dove gray)
    "teak_dark":  "#3D3732",
    "teak_mid":   "#534D47",
    "teak_silv":  "#6A6660",   # sun-silvered boardwalk teak highlight
    # Weathered silver-gray driftwood for towel rack (sits softly back at L* ~ 50 like boardwalk planks)
    "silv_dark":  "#56585B",
    "silv_mid":   "#66686C",
    "silv_light": "#76797D",
    "spade_wood": "#70695F",   # sanded beach-spade hardwood (C* <= 28)
    "spade_dark": "#575046",
    "tin_light":  "#6B6E70",
    "tin_dark":   "#4C4F51",
    "concrete":   "#666460",
    "concrete_d": "#4F4D4A",
    "brass":      "#6A5E4B",
    "rope_light": "#72706B",   # salt-bleached natural manila hemp (counters warm sun -> C* <= 31)
    "rope_dark":  "#514F4A",
    "shell_pale": "#83807A",
    "shell_warm": "#766E64",
    "shell_rose": "#7A6D67",
}


def _mat_silver_wood(name="BW_SilverWood"):
    """Weathered silver-gray driftwood wood (L* ~ 50 in sun) so the towel rack sits back cleanly with the floor."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Specular IOR Level"].default_value = 0.16
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.2, 5.0, 3.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "DIAGONAL"
    wave.inputs["Scale"].default_value = 2.4
    wave.inputs["Distortion"].default_value = 3.2
    wave.inputs["Detail"].default_value = 3.0
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    noise_w = nt.nodes.new("ShaderNodeTexNoise")
    noise_w.inputs["Scale"].default_value = 10.0
    noise_w.inputs["Detail"].default_value = 5.0
    noise_w.inputs["Roughness"].default_value = 0.60
    nt.links.new(mp.outputs["Vector"], noise_w.inputs["Vector"])

    mix_f = nt.nodes.new("ShaderNodeMix")
    mix_f.data_type = "FLOAT"
    mix_f.inputs["Factor"].default_value = 0.58
    nt.links.new(wave.outputs["Fac"], mix_f.inputs["A"])
    nt.links.new(noise_w.outputs["Fac"], mix_f.inputs["B"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.18
    cr.elements[0].color = _srgb(PAL["silv_dark"])
    cr.elements[1].position = 0.88
    cr.elements[1].color = _srgb(PAL["silv_light"])
    cr.elements.new(0.52).color = _srgb(PAL["silv_mid"])
    nt.links.new(mix_f.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.84
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    bump.inputs["Distance"].default_value = 0.001
    nt.links.new(mix_f.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_weathered_teak(name="BW_WeatheredTeak", tone_shift=0.0):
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

    # Gentle weathered boardwalk teak grain that looks clean on BOTH vertical stiles & horizontal planks
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.4, 5.5, 3.2)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "DIAGONAL"
    wave.inputs["Scale"].default_value = 2.6
    wave.inputs["Distortion"].default_value = 3.8
    wave.inputs["Detail"].default_value = 4.0
    wave.inputs["Detail Scale"].default_value = 1.6
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    noise_w = nt.nodes.new("ShaderNodeTexNoise")
    noise_w.inputs["Scale"].default_value = 12.0
    noise_w.inputs["Detail"].default_value = 6.0
    noise_w.inputs["Roughness"].default_value = 0.62
    nt.links.new(mp.outputs["Vector"], noise_w.inputs["Vector"])

    # Mix subtle grain + sun-silvered weathering patches
    mix_f = nt.nodes.new("ShaderNodeMix")
    mix_f.data_type = "FLOAT"
    mix_f.inputs["Factor"].default_value = 0.55
    nt.links.new(wave.outputs["Fac"], mix_f.inputs["A"])
    nt.links.new(noise_w.outputs["Fac"], mix_f.inputs["B"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.16
    cr.elements[0].color = _srgb(PAL["teak_dark"])
    cr.elements[1].position = 0.88
    cr.elements[1].color = _srgb(PAL["teak_silv"])
    cr.elements.new(0.52).color = _srgb(PAL["teak_mid"])
    nt.links.new(mix_f.outputs["Result"], ramp.inputs["Fac"])

    if abs(tone_shift) > 1e-4:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Value"].default_value = 1.0 + tone_shift
        nt.links.new(ramp.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.0
    mr_r.inputs["From Max"].default_value = 1.0
    mr_r.inputs["To Min"].default_value = 0.70
    mr_r.inputs["To Max"].default_value = 0.88
    nt.links.new(mix_f.outputs["Result"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.07
    bump.inputs["Distance"].default_value = 0.0015
    nt.links.new(mix_f.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_spade_wood(name="BW_SpadeWood"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (12.0, 12.0, 2.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.inputs["Scale"].default_value = 3.2
    wave.inputs["Distortion"].default_value = 3.5
    wave.inputs["Detail"].default_value = 3.0
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = _srgb(PAL["spade_dark"])
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = _srgb(PAL["spade_wood"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.68
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    bump.inputs["Distance"].default_value = 0.001
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_striped_canvas(name, col_a_hex, col_b_hex, stripe_w=0.035, use_uv=False, uv_repeats=1.0, terry=False, ratio_a=0.50):
    """Woven matte sun-faded striped canvas or terrycloth material (`ratio_a` = fraction of stripe A)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.94 if terry else 0.88
    bsdf.inputs["Specular IOR Level"].default_value = 0.14 if terry else 0.20
    try:
        bsdf.inputs["Sheen Weight"].default_value = 0.45 if terry else 0.25
        bsdf.inputs["Sheen Roughness"].default_value = 0.72
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")

    # Stripe coordinate: Object X for deck chairs (exact 0.035 width), or UV X for furled parasol / rolled towels
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    if use_uv:
        nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])
        coord_out = sep.outputs["X"]
        period = 1.0 / max(uv_repeats, 1e-4)
    else:
        nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
        coord_out = sep.outputs["X"]
        period = 2.0 * stripe_w

    # Shift slightly so center stripe aligns symmetrically
    math_add = nt.nodes.new("ShaderNodeMath")
    math_add.operation = "ADD"
    math_add.inputs[1].default_value = 0.25 * period
    nt.links.new(coord_out, math_add.inputs[0])

    math_mod = nt.nodes.new("ShaderNodeMath")
    math_mod.operation = "WRAP"
    math_mod.inputs[1].default_value = 0.0
    math_mod.inputs[2].default_value = period
    nt.links.new(math_add.outputs["Value"], math_mod.inputs[0])

    math_div = nt.nodes.new("ShaderNodeMath")
    math_div.operation = "DIVIDE"
    math_div.inputs[1].default_value = period
    nt.links.new(math_mod.outputs["Value"], math_div.inputs[0])

    # Crisp-soft woven stripe edge transition at ratio_a
    stripe_ramp = nt.nodes.new("ShaderNodeValToRGB")
    edge = max(0.06, min(0.94, ratio_a))
    stripe_ramp.color_ramp.elements[0].position = max(0.01, edge - 0.03)
    stripe_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    stripe_ramp.color_ramp.elements[1].position = min(0.99, edge + 0.03)
    stripe_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(math_div.outputs["Value"], stripe_ramp.inputs["Fac"])

    # Sun-fade variation across fabric
    fade_n = nt.nodes.new("ShaderNodeTexNoise")
    fade_n.inputs["Scale"].default_value = 12.0
    fade_n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], fade_n.inputs["Vector"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = _srgb(col_a_hex)
    mix_col.inputs["B"].default_value = _srgb(col_b_hex)
    nt.links.new(stripe_ramp.outputs["Color"], mix_col.inputs["Factor"])

    # Subtle sun-bleach mottling (+/- 5%)
    mr_v = nt.nodes.new("ShaderNodeMapRange")
    mr_v.inputs["From Min"].default_value = 0.2
    mr_v.inputs["From Max"].default_value = 0.8
    mr_v.inputs["To Min"].default_value = 0.94
    mr_v.inputs["To Max"].default_value = 1.05
    nt.links.new(fade_n.outputs["Fac"], mr_v.inputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
    nt.links.new(mix_col.outputs["Result"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    # Woven canvas or looped terrycloth micro-bump
    if terry:
        n_loop = nt.nodes.new("ShaderNodeTexNoise")
        n_loop.inputs["Scale"].default_value = 320.0
        n_loop.inputs["Detail"].default_value = 8.0
        n_loop.inputs["Roughness"].default_value = 0.75
        nt.links.new(tc.outputs["Object"], n_loop.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.35
        bump.inputs["Distance"].default_value = 0.0018
        nt.links.new(n_loop.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        wx = nt.nodes.new("ShaderNodeTexWave")
        wx.wave_type = "BANDS"
        wx.bands_direction = "X"
        wx.inputs["Scale"].default_value = 110.0
        wx.inputs["Distortion"].default_value = 0.6
        nt.links.new(tc.outputs["Object"], wx.inputs["Vector"])

        wy = nt.nodes.new("ShaderNodeTexWave")
        wy.wave_type = "BANDS"
        wy.bands_direction = "Z"
        wy.inputs["Scale"].default_value = 110.0
        wy.inputs["Distortion"].default_value = 0.6
        nt.links.new(tc.outputs["Object"], wy.inputs["Vector"])

        m_w = nt.nodes.new("ShaderNodeMix")
        m_w.data_type = "FLOAT"
        m_w.inputs["Factor"].default_value = 0.5
        nt.links.new(wx.outputs["Fac"], m_w.inputs["A"])
        nt.links.new(wy.outputs["Fac"], m_w.inputs["B"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.14
        bump.inputs["Distance"].default_value = 0.001
        nt.links.new(m_w.outputs["Result"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _mat_solid_canvas(name, col_hex):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = _srgb(col_hex)
    bsdf.inputs["Roughness"].default_value = 0.89
    bsdf.inputs["Specular IOR Level"].default_value = 0.18
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 180.0
    n.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    bump.inputs["Distance"].default_value = 0.001
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_surfboard(name, col_hex):
    """Vintage satin-waxed resin fiberglass surfboard (sun-faded, specular capped so L* <= 74)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Specular IOR Level"].default_value = 0.26
    try:
        bsdf.inputs["Coat Weight"].default_value = 0.08
        bsdf.inputs["Coat Roughness"].default_value = 0.44
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 14.0
    n.inputs["Detail"].default_value = 5.0
    n.inputs["Roughness"].default_value = 0.55
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    # Gentle sun-faded resin patina + wax sheen variation
    mr_v = nt.nodes.new("ShaderNodeMapRange")
    mr_v.inputs["From Min"].default_value = 0.25
    mr_v.inputs["From Max"].default_value = 0.80
    mr_v.inputs["To Min"].default_value = 0.94
    mr_v.inputs["To Max"].default_value = 1.03
    nt.links.new(n.outputs["Fac"], mr_v.inputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Color"].default_value = _srgb(col_hex)
    nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.25
    mr_r.inputs["From Max"].default_value = 0.80
    mr_r.inputs["To Min"].default_value = 0.48
    mr_r.inputs["To Max"].default_value = 0.66
    nt.links.new(n.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.03
    bump.inputs["Distance"].default_value = 0.0006
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_galvanized_tin(name="BW_GalvanizedTin"):
    """Dull spangled galvanized zinc tin (capped brightness, realistic matte sheen)."""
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
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = 140.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    # Convert Voronoi cell Color to greyscale spangle factor
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vor.outputs["Color"], sep.inputs["Color"])

    noise_t = nt.nodes.new("ShaderNodeTexNoise")
    noise_t.inputs["Scale"].default_value = 28.0
    noise_t.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], noise_t.inputs["Vector"])

    mix_sp = nt.nodes.new("ShaderNodeMix")
    mix_sp.data_type = "FLOAT"
    mix_sp.inputs["Factor"].default_value = 0.45
    nt.links.new(sep.outputs["Red"], mix_sp.inputs["A"])
    nt.links.new(noise_t.outputs["Fac"], mix_sp.inputs["B"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = _srgb(PAL["tin_dark"])
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = _srgb(PAL["tin_light"])
    nt.links.new(mix_sp.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["To Min"].default_value = 0.44
    mr_r.inputs["To Max"].default_value = 0.64
    nt.links.new(mix_sp.outputs["Result"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.0008
    nt.links.new(noise_t.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_aged_brass(name="BW_AgedBrass"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = _srgb(PAL["brass"])
    bsdf.inputs["Metallic"].default_value = 0.82
    bsdf.inputs["Roughness"].default_value = 0.46
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _mat_concrete_base(name="BW_ConcreteBase"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.88
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 35.0
    n1.inputs["Detail"].default_value = 8.0
    n1.inputs["Roughness"].default_value = 0.72
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = _srgb(PAL["concrete_d"])
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = _srgb(PAL["concrete"])
    nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.24
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_manila_rope(name="BW_ManilaRope"):
    """Twisted natural 3-strand manila rope using UV-aligned helical wave + fiber bump."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.92
    bsdf.inputs["Specular IOR Level"].default_value = 0.14
    try:
        bsdf.inputs["Sheen Weight"].default_value = 0.30
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    # Helical 3-strand phase = 3 * (v + u * twist_rate)
    # u is arc length in units (rope dia 0.012 -> one twist every ~0.028 units -> ~36 twists/unit)
    mul_u = nt.nodes.new("ShaderNodeMath")
    mul_u.operation = "MULTIPLY"
    mul_u.inputs[1].default_value = 34.0
    nt.links.new(sep.outputs["X"], mul_u.inputs[0])

    add_uv = nt.nodes.new("ShaderNodeMath")
    add_uv.operation = "ADD"
    nt.links.new(mul_u.outputs["Value"], add_uv.inputs[0])
    nt.links.new(sep.outputs["Y"], add_uv.inputs[1])

    mul_3 = nt.nodes.new("ShaderNodeMath")
    mul_3.operation = "MULTIPLY"
    mul_3.inputs[1].default_value = 3.0 * 2.0 * math.pi
    nt.links.new(add_uv.outputs["Value"], mul_3.inputs[0])

    sin_s = nt.nodes.new("ShaderNodeMath")
    sin_s.operation = "SINE"
    nt.links.new(mul_3.outputs["Value"], sin_s.inputs[0])

    mr_s = nt.nodes.new("ShaderNodeMapRange")
    mr_s.inputs["From Min"].default_value = -1.0
    mr_s.inputs["From Max"].default_value = 1.0
    mr_s.inputs["To Min"].default_value = 0.0
    mr_s.inputs["To Max"].default_value = 1.0
    nt.links.new(sin_s.outputs["Value"], mr_s.inputs["Value"])

    # Fine fiber noise along strand
    n_fib = nt.nodes.new("ShaderNodeTexNoise")
    n_fib.inputs["Scale"].default_value = 120.0
    n_fib.inputs["Detail"].default_value = 7.0
    n_fib.inputs["Roughness"].default_value = 0.72
    nt.links.new(tc.outputs["Object"], n_fib.inputs["Vector"])

    mix_h = nt.nodes.new("ShaderNodeMix")
    mix_h.data_type = "FLOAT"
    mix_h.inputs["Factor"].default_value = 0.28
    nt.links.new(mr_s.outputs["Result"], mix_h.inputs["A"])
    nt.links.new(n_fib.outputs["Fac"], mix_h.inputs["B"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = _srgb(PAL["rope_dark"])
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = _srgb(PAL["rope_light"])
    nt.links.new(mix_h.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.0022
    nt.links.new(mix_h.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_shell_procedural(name, col_pale, col_band, rough=0.44):
    """Pale matte-satin coastal shell with soft concentric growth bands (capped L* <= 72)."""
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
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "RINGS"
    wave.rings_direction = "Z"
    wave.inputs["Scale"].default_value = 18.0
    wave.inputs["Distortion"].default_value = 2.5
    wave.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 45.0
    n.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    mix_f = nt.nodes.new("ShaderNodeMix")
    mix_f.data_type = "FLOAT"
    mix_f.inputs["Factor"].default_value = 0.35
    nt.links.new(wave.outputs["Fac"], mix_f.inputs["A"])
    nt.links.new(n.outputs["Fac"], mix_f.inputs["B"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.20
    ramp.color_ramp.elements[0].color = _srgb(col_band)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = _srgb(col_pale)
    nt.links.new(mix_f.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.0008
    nt.links.new(mix_f.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _tune_gltf_material(mat, new_name, sat_scale=0.62, val_scale=0.72, rough_min=0.58, warm_mix=0.0):
    """Wrap an imported glTF material's Base Color with HSV capping & roughness floor."""
    existing = bpy.data.materials.get(new_name)
    if existing is not None and existing is not mat:
        return existing
    mat.name = new_name
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return mat

    bc_in = bsdf.inputs["Base Color"]
    if bc_in.is_linked:
        src_sock = bc_in.links[0].from_socket
        nt.links.remove(bc_in.links[0])

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Hue"].default_value = 0.5
        hsv.inputs["Saturation"].default_value = sat_scale
        hsv.inputs["Value"].default_value = val_scale
        nt.links.new(src_sock, hsv.inputs["Color"])

        if warm_mix > 0.0:
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.inputs["Factor"].default_value = warm_mix
            mx.inputs["B"].default_value = _srgb(PAL["cream"])
            nt.links.new(hsv.outputs["Color"], mx.inputs["A"])
            nt.links.new(mx.outputs["Result"], bc_in)
        else:
            nt.links.new(hsv.outputs["Color"], bc_in)

    # Clamp roughness upward so sun specular never blows out L* > 75
    r_in = bsdf.inputs["Roughness"]
    if r_in.is_linked:
        r_src = r_in.links[0].from_socket
        nt.links.remove(r_in.links[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = rough_min
        mr.inputs["To Max"].default_value = 0.96
        nt.links.new(r_src, mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], r_in)
    else:
        r_in.default_value = max(r_in.default_value, rough_min)
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    return mat


def _import_gltf_mesh_copy(filepath, obj_name, mat_name, sat_scale, val_scale, rough_min,
                           warm_mix=0.0, decimate_ratio=None):
    """Safely import a Poly Haven glTF without disturbing existing scene objects."""
    before_objs = set(bpy.data.objects)
    before_meshes = set(bpy.data.meshes)
    bpy.ops.import_scene.gltf(filepath=filepath)
    new_objs = [o for o in bpy.data.objects if o not in before_objs]
    mesh_objs = [o for o in new_objs if o.type == "MESH"]
    if not mesh_objs:
        raise RuntimeError(f"No mesh imported from {filepath}")

    # Pick primary mesh object, remove any helper empties
    ob = mesh_objs[0]
    for extra in new_objs:
        if extra is not ob:
            bpy.data.objects.remove(extra, do_unlink=True)

    # Bake its glTF transform directly into mesh vertices so origin/axes are clean
    bpy.context.view_layer.update()
    mw = ob.matrix_world.copy()
    ob.data.transform(mw)
    ob.matrix_world = Matrix.Identity(4)
    ob.name = obj_name
    ob.data.name = obj_name + "_Mesh"

    # Tune material
    if ob.data.materials:
        m0 = ob.data.materials[0]
        tuned = _tune_gltf_material(m0, mat_name, sat_scale=sat_scale, val_scale=val_scale,
                                    rough_min=rough_min, warm_mix=warm_mix)
        ob.data.materials[0] = tuned

    # Optional UV-preserving collapse decimate for small repeated shells
    if decimate_ratio is not None and decimate_ratio < 0.99:
        mod = ob.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        deps = bpy.context.evaluated_depsgraph_get()
        eval_ob = ob.evaluated_get(deps)
        new_me = bpy.data.meshes.new_from_object(eval_ob)
        new_me.name = obj_name + "_MeshDec"
        old_me = ob.data
        ob.modifiers.remove(mod)
        ob.data = new_me
        if old_me.users == 0:
            bpy.data.meshes.remove(old_me)

    # Clean smooth normals
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


# ==============================================================================
# Group 1: Folded Deck Chairs (row of 4)
# ==============================================================================

def _build_single_deck_chair(name, parent, loc, mat_teak, mat_canvas, mat_brass):
    """Build one classic folded wooden sling deck chair (0.24 W x 0.06 D x 0.44 H), leaning back 10 deg."""
    W = 0.24
    H = 0.44
    lean_rad = math.radians(10.0)
    # Build upright in local frame (z in 0..L_frame, y in -0.028..+0.028), then tilt back +10 deg about X
    L = H / math.cos(lean_rad)  # ~0.4468 so tilted height is 0.44

    bm_wood = bmesh.new()
    bm_brass = bmesh.new()

    st_w = 0.016   # stile width (X)
    st_d = 0.013   # stile thickness (Y)

    # Outer main frame stiles (slightly forward, y = -0.012)
    x_out = W * 0.5 - st_w * 0.5
    for sx in (-1.0, 1.0):
        _add_box_beveled(
            bm_wood, st_w, st_d, L,
            matrix=Matrix.Translation((sx * x_out, -0.012, L * 0.5)),
            bevel_w=0.002,
        )

    # Top head rail + bottom foot rail + mid seat rail (cylindrical turned dowels between outer stiles)
    inner_span = W - 2.0 * st_w + 0.004
    for rz, ry in ((L - 0.022, -0.012), (0.042, -0.012), (0.145, -0.012)):
        prof = [(0.0065, -inner_span * 0.5), (0.0065, inner_span * 0.5)]
        rot_x = Matrix.Translation((0.0, ry, rz)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
        _add_lathe(bm_wood, prof, segs=12, matrix=rot_x, smooth=True)

    # Nested inner folding frame stiles (just inside outer stiles, y = +0.005)
    x_in = x_out - st_w - 0.002
    L_in = L * 0.86
    for sx in (-1.0, 1.0):
        _add_box_beveled(
            bm_wood, st_w * 0.88, st_d * 0.90, L_in,
            matrix=Matrix.Translation((sx * x_in, 0.005, L_in * 0.5 + 0.014)),
            bevel_w=0.0018,
        )

    # Inner frame crossbars
    in_span2 = 2.0 * x_in - 0.010
    for rz in (0.045, L_in - 0.010):
        prof = [(0.0058, -in_span2 * 0.5), (0.0058, in_span2 * 0.5)]
        rot_x = Matrix.Translation((0.0, 0.005, rz)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
        _add_lathe(bm_wood, prof, segs=12, matrix=rot_x, smooth=True)

    # Rear folding prop frame (folded flat at y = +0.019) with 3 recline ratchet notches visible on back!
    L_prop = L * 0.56
    for sx in (-1.0, 1.0):
        _add_box_beveled(
            bm_wood, st_w * 0.80, st_d * 0.82, L_prop,
            matrix=Matrix.Translation((sx * (x_in - 0.014), 0.018, L_prop * 0.5 + 0.032)),
            bevel_w=0.0015,
        )
        # 3 small wooden ratchet teeth along rear rail
        for k in range(3):
            _add_box_beveled(
                bm_wood, 0.010, 0.007, 0.016,
                matrix=Matrix.Translation((sx * x_out, 0.002, 0.17 + k * 0.036)),
                bevel_w=0.001,
            )

    # Rear prop crossbar
    prop_span = 2.0 * (x_in - 0.014) - 0.008
    prof = [(0.0055, -prop_span * 0.5), (0.0055, prop_span * 0.5)]
    _add_lathe(bm_wood, prof, segs=10,
               matrix=Matrix.Translation((0.0, 0.018, 0.055)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"))

    # Brass pivot rivets on left/right frame joints
    for sx in (-1.0, 1.0):
        for pz, py in ((L * 0.52, -0.004), (0.24, 0.011)):
            prof = [(0.0038, -0.002), (0.0038, 0.002), (0.0022, 0.0032)]
            m_riv = Matrix.Translation((sx * (W * 0.5 + 0.0005), py, pz)) @ Matrix.Rotation(sx * math.pi * 0.5, 4, "Y")
            _add_lathe(bm_brass, prof, segs=10, matrix=m_riv, smooth=True)

    # Striped canvas sling stretched between top head rail (L - 0.040) and lower seat rail (0.068)
    # leaving top wooden head-dowel and bottom foot-dowel clearly framed!
    bm_can = bmesh.new()
    cw = W - 2.0 * st_w - 0.008  # ~0.200 wide (~5.7 stripes of 0.035)
    nx, nz = 18, 28
    z_bot, z_top = 0.066, L - 0.040
    thick = 0.0024

    def _sling_y(u, v):
        # u in [-1, 1], v in [0, 1]
        # Wraps forward over dowels at v=0,1 and softly billows toward -Y in the center
        sag = -0.0065 * math.sin(math.pi * v) * (0.75 + 0.25 * (1.0 - u * u))
        ripple = 0.0012 * math.sin(3.0 * math.pi * v) * (1.0 - 0.4 * u * u)
        return -0.0185 + sag + ripple

    front_grid = []
    back_grid = []
    for iz in range(nz + 1):
        v = iz / nz
        z = z_bot + v * (z_top - z_bot)
        rf, rb = [], []
        for ix in range(nx + 1):
            u = -1.0 + 2.0 * ix / nx
            x = u * (cw * 0.5)
            y = _sling_y(u, v)
            # Hem thickening along left/right edges
            hem = 0.0012 if (ix == 0 or ix == nx) else 0.0
            rf.append(bm_can.verts.new((x, y - thick * 0.5 - hem, z)))
            rb.append(bm_can.verts.new((x, y + thick * 0.5 + hem, z)))
        front_grid.append(rf)
        back_grid.append(rb)

    for iz in range(nz):
        for ix in range(nx):
            f1 = bm_can.faces.new((front_grid[iz][ix], front_grid[iz][ix + 1],
                                   front_grid[iz + 1][ix + 1], front_grid[iz + 1][ix]))
            f1.smooth = True
            f2 = bm_can.faces.new((back_grid[iz][ix + 1], back_grid[iz][ix],
                                   back_grid[iz + 1][ix], back_grid[iz + 1][ix + 1]))
            f2.smooth = True
    # Stitch outer perimeter edges so cloth has solid thickness
    for iz in range(nz):
        bm_can.faces.new((back_grid[iz][0], front_grid[iz][0], front_grid[iz + 1][0], back_grid[iz + 1][0]))
        bm_can.faces.new((front_grid[iz][nx], back_grid[iz][nx], back_grid[iz + 1][nx], front_grid[iz + 1][nx]))
    for ix in range(nx):
        bm_can.faces.new((back_grid[0][ix], back_grid[0][ix + 1], front_grid[0][ix + 1], front_grid[0][ix]))
        bm_can.faces.new((front_grid[nz][ix], front_grid[nz][ix + 1], back_grid[nz][ix + 1], back_grid[nz][ix]))

    # Assemble chair root tilted back 10 deg around X, grounded cleanly on z = 0
    # After +lean_rad rotation about X: y' = y cos - z sin, z' = y sin + z cos
    # Wait: to lean TOP back toward +Y while facing -Y, we rotate by -lean_rad about +X!
    # Check: (0, 0, L) rotated by -10 deg around +X -> y' = -z * sin(-10) = +z*sin(10) > 0 (leans back toward +Y!).
    tilt_m = Matrix.Rotation(-lean_rad, 4, "X")
    # Compute exact z_min of wooden frame after tilt and shift so chair rests squarely on z = 0
    z_min = min((tilt_m @ v.co).z for v in bm_wood.verts)
    shift_m = Matrix.Translation((0.0, 0.0, -z_min)) @ tilt_m

    bmesh.ops.transform(bm_wood, matrix=shift_m, verts=bm_wood.verts)
    bmesh.ops.transform(bm_brass, matrix=shift_m, verts=bm_brass.verts)
    bmesh.ops.transform(bm_can, matrix=shift_m, verts=bm_can.verts)

    ch_root = _new_empty(name, parent=parent, loc=loc)
    _link_bm(f"{name}_Frame", bm_wood, mat_teak, parent=ch_root, smooth=False)
    _link_bm(f"{name}_Rivets", bm_brass, mat_brass, parent=ch_root, smooth=True)
    _link_bm(f"{name}_Sling", bm_can, mat_canvas, parent=ch_root, smooth=True)
    return ch_root


def make_deck_chairs(seed=0):
    """Group 1: Row of 4 folded deck chairs alternating faded brick-red/cream and faded navy/cream."""
    root = _new_empty("BW_DeckChairs_Root")
    mat_teak = _mat_weathered_teak("BW_WeatheredTeak")
    mat_red = _mat_striped_canvas("BW_StripeCanvas_Chair", PAL["red"], PAL["cream"], stripe_w=0.035, use_uv=False)
    mat_navy = _mat_striped_canvas("BW_StripeCanvas_ChairNavy", PAL["navy"], PAL["cream"], stripe_w=0.035, use_uv=False)
    mat_brass = _mat_aged_brass()

    # 4 chairs, each 0.24 wide, crisp 0.055 gap (pitch 0.295) -> total width ~1.13
    # Alternating signature brick-red/cream and cool faded navy/cream!
    n = 4
    pitch = 0.295
    x0 = -0.5 * (n - 1) * pitch
    for i in range(n):
        mat_can = mat_red if (i % 2 == 0) else mat_navy
        _build_single_deck_chair(
            f"BW_DeckChair_{i+1}", root, (x0 + i * pitch, 0.0, 0.0),
            mat_teak, mat_can, mat_brass,
        )
    return root


# ==============================================================================
# Group 2: Closed Parasol in Weighted Base (0.85 tall)
# ==============================================================================

def make_parasol(seed=0):
    """Group 2: Closed furled striped beach parasol (0.85 H) in round concrete base (dia 0.12)."""
    root = _new_empty("BW_Parasol_Root")
    mat_base = _mat_concrete_base()
    mat_teak = _mat_weathered_teak("BW_WeatheredTeak")
    mat_brass = _mat_aged_brass()
    # 8 alternating red/cream gores around full 0..1 UV X (uv_repeats=4 -> 8 stripes!)
    mat_can = _mat_striped_canvas("BW_StripeCanvas_Parasol", PAL["red"], PAL["cream"], use_uv=True, uv_repeats=4.0)
    mat_strap = _mat_solid_canvas("BW_ParasolStrap", PAL["red"])

    # 1. Weighted concrete base (dia 0.12 -> r = 0.060, height 0.048) with stepped bevel
    bm_base = bmesh.new()
    base_prof = [
        (0.059, 0.000),
        (0.060, 0.004),
        (0.060, 0.036),
        (0.055, 0.045),
        (0.046, 0.048),
        (0.017, 0.048),
    ]
    _add_lathe(bm_base, base_prof, segs=32, smooth=True, cap_bottom=True, cap_top=False)
    _link_bm("BW_Parasol_Base", bm_base, mat_base, parent=root, smooth=True)

    # 2. Metal base socket collar + thumbscrew + mid-pole brass joint
    bm_metal = bmesh.new()
    sock_prof = [
        (0.017, 0.045), (0.017, 0.088), (0.0155, 0.092), (0.011, 0.092),
    ]
    _add_lathe(bm_metal, sock_prof, segs=24, smooth=True, cap_bottom=False, cap_top=True)
    # Tightening thumbscrew on -Y/+X side of collar
    screw_m = Matrix.Translation((0.017, -0.006, 0.074)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
    _add_lathe(bm_metal, [(0.0025, 0.0), (0.0025, 0.010), (0.0065, 0.011), (0.0065, 0.015), (0.003, 0.016)],
               segs=12, matrix=screw_m, smooth=True)
    # Mid-pole brass coupling sleeve
    _add_lathe(bm_metal, [(0.0112, 0.215), (0.0118, 0.218), (0.0118, 0.258), (0.0112, 0.261)],
               segs=20, smooth=True, cap_bottom=False, cap_top=False)
    _link_bm("BW_Parasol_Hardware", bm_metal, mat_brass, parent=root, smooth=True)

    # 3. Weathered wooden pole + turned top finial reaching EXACTLY z = 0.850 + 8 wooden rib tips
    bm_wood = bmesh.new()
    pole_prof = [
        (0.0102, 0.048),
        (0.0102, 0.806),
        (0.0155, 0.810),  # finial collar
        (0.0110, 0.817),
        (0.0145, 0.828),  # turned acorn bulb
        (0.0135, 0.836),
        (0.0080, 0.844),
        (0.0025, 0.849),
        (0.0005, 0.850),
    ]
    _add_lathe(bm_wood, pole_prof, segs=24, smooth=True, cap_bottom=False, cap_top=True)

    # 8 wooden rib tips peeking neatly beneath the furled canvas hem (z = 0.278..0.305)
    for k in range(8):
        ang = 2.0 * math.pi * (k + 0.5) / 8.0
        r_tip = 0.044
        p0 = Vector((r_tip * 0.85 * math.cos(ang), r_tip * 0.85 * math.sin(ang), 0.312))
        p1 = Vector((r_tip * 1.04 * math.cos(ang), r_tip * 1.04 * math.sin(ang), 0.278))
        _add_tube(bm_wood, [p0, p1], [0.0026, 0.0018], segs=8)
    _link_bm("BW_Parasol_PoleFinial", bm_wood, mat_teak, parent=root, smooth=True)

    # 4. Furled 8-gore pleated canvas bundle (z = 0.285 .. 0.808) with real UV stripes & cinched waist!
    bm_can = bmesh.new()
    uv_layer = bm_can.loops.layers.uv.new("UVMap")
    n_ang = 64  # 8 segments per gore -> crisp soft folds
    n_z = 30
    z_lo, z_hi = 0.285, 0.808
    z_tie = 0.495

    rings = []
    for iz in range(n_z + 1):
        v = iz / n_z  # 0 at bottom hem, 1 at top finial cap
        z_base = z_lo + v * (z_hi - z_lo)

        # Base radial profile: softly flared below tie, pinched at tie, gently swollen above, tapering to finial
        cinch = math.exp(-((z_base - z_tie) / 0.055) ** 2)
        if z_base < z_tie:
            # Below tie: flare out into drooping pleated lobes then gently tuck at very bottom
            t = (z_tie - z_base) / (z_tie - z_lo)
            r_base = 0.040 + 0.024 * math.sin(t * math.pi * 0.82)
        else:
            # Above tie: gentle belly tapering smoothly to finial collar
            t = (z_base - z_tie) / (z_hi - z_tie)
            r_base = 0.040 + 0.025 * math.sin(t * math.pi * 0.72) * (1.0 - 0.65 * t)
            r_base = r_base * (1.0 - t ** 1.45) + 0.0145 * (t ** 1.45)

        r_base = r_base * (1.0 - 0.22 * cinch) + 0.036 * (0.22 * cinch)

        # Pleat depth strongest in lower & middle belly, smooth near top cap
        pleat_amp = (0.0115 * (1.0 - v ** 1.5)) * (1.0 - 0.55 * cinch)

        ring = []
        for j in range(n_ang):
            u = j / n_ang
            ang = 2.0 * math.pi * u
            # 8 main gore lobes + subtle helical wrap twist
            twist = 0.18 * (1.0 - v)
            lobe = math.cos(8.0 * (ang + twist))
            sub_fold = 0.22 * math.cos(16.0 * (ang + twist) + 0.4)
            r = max(0.012, r_base + pleat_amp * (lobe + sub_fold))
            # Scalloped bottom hem drape
            z_scallop = -0.011 * (1.0 - v) ** 3 * (0.5 + 0.5 * lobe)
            ring.append(bm_can.verts.new((r * math.cos(ang), r * math.sin(ang), z_base + z_scallop)))
        rings.append(ring)

    for iz in range(n_z):
        r0, r1 = rings[iz], rings[iz + 1]
        v0, v1 = iz / n_z, (iz + 1) / n_z
        for j in range(n_ang):
            jn = (j + 1) % n_ang
            u0 = j / n_ang
            u1 = (j + 1) / n_ang
            f = bm_can.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = True
            for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                loop[uv_layer].uv = uv

    # Close bottom canopy mouth inwards toward pole so no hollow gap shows from low camera
    inner_bot = [bm_can.verts.new((0.011 * math.cos(2 * math.pi * j / n_ang),
                                   0.011 * math.sin(2 * math.pi * j / n_ang), z_lo + 0.018))
                 for j in range(n_ang)]
    for j in range(n_ang):
        jn = (j + 1) % n_ang
        f = bm_can.faces.new((inner_bot[j], inner_bot[jn], rings[0][jn], rings[0][j]))
        f.smooth = True
        for loop in f.loops:
            loop[uv_layer].uv = (j / n_ang, 0.0)
    _link_bm("BW_Parasol_Canopy", bm_can, mat_can, parent=root, smooth=True)

    # 5. Tied canvas cinch strap + neat flat knot & two drooping tie tails on front -Y side
    bm_tie = bmesh.new()
    strap_r = 0.039
    strap_prof = [
        (strap_r - 0.002, z_tie - 0.010),
        (strap_r + 0.0035, z_tie - 0.008),
        (strap_r + 0.0040, z_tie + 0.008),
        (strap_r - 0.002, z_tie + 0.010),
    ]
    _add_lathe(bm_tie, strap_prof, segs=32, smooth=True, cap_bottom=False, cap_top=False)
    # Knot bump facing -Y
    bmesh.ops.create_icosphere(
        bm_tie, subdivisions=2, radius=0.0085,
        matrix=Matrix.Translation((0.0, -(strap_r + 0.005), z_tie)) @ Matrix.Diagonal((1.2, 0.8, 0.9, 1.0)),
    )
    # Two soft hanging ribbon tails
    for sx, len_t in ((-1.0, 0.068), (1.0, 0.056)):
        pts = [
            Vector((sx * 0.004, -(strap_r + 0.006), z_tie - 0.004)),
            Vector((sx * 0.013, -(strap_r + 0.014), z_tie - len_t * 0.45)),
            Vector((sx * 0.019, -(strap_r + 0.018), z_tie - len_t)),
        ]
        _add_tube(bm_tie, pts, [0.0042, 0.0048, 0.0035], segs=8)
    _link_bm("BW_Parasol_TieStrap", bm_tie, mat_strap, parent=root, smooth=True)

    return root


# ==============================================================================
# Group 3: 5 Surfboards Leaning in Wooden Rack in COLOUR ORDER
# ==============================================================================

def _build_surfboard_mesh(name, mat_board, mat_stringer, mat_fin):
    """Build one single-fin surfboard (0.72 L x 0.17 W x 0.025 T) centered in X, pin tail at z=0, rounded nose at z=0.72."""
    L = 0.72
    W_max = 0.17
    T_max = 0.025
    nz = 44
    n_ring = 24

    bm = bmesh.new()

    def _plan_half_w(t):
        # t=0: sleek pin tail, t=0.52: full mid-section, t=1.0: classic smooth rounded longboard nose!
        if t <= 0.0:
            return 0.0010
        if t >= 1.0:
            return 0.0010
        if t < 0.52:
            tail_env = (t / 0.52) ** 0.74
            w = 0.5 * W_max * tail_env
        else:
            # Elliptical rounded nose (classic smooth curve all the way to t=1.0!)
            u_n = (t - 0.52) / 0.48
            nose_env = math.sqrt(max(0.0, 1.0 - (u_n ** 2.0)))
            w = 0.5 * W_max * nose_env
        return max(w, 0.0010)

    def _half_thick(t):
        # Foil taper: thicker mid-chest, sleeker nose & pin tail
        env = math.sin(math.pi * max(0.015, min(0.985, t))) ** 0.48
        return max(0.0020, 0.5 * T_max * env)

    def _rocker_y(t):
        # Subtle upward nose/tail rocker curve (deck faces -Y, bottom faces +Y)
        return -0.011 * ((2.0 * t - 1.0) ** 3) * (1.0 if t > 0.5 else -0.45)

    # Cosine-clustered t samples so the rounded nose and pin tail have super-smooth curvature!
    ts = [0.5 * (1.0 - math.cos(math.pi * iz / nz)) for iz in range(nz + 1)]

    rings = []
    for t in ts:
        z = t * L
        hw = _plan_half_w(t)
        ht = _half_thick(t)
        ry = _rocker_y(t)
        ring = []
        for j in range(n_ring):
            ang = 2.0 * math.pi * j / n_ring
            ca = math.cos(ang)
            sa = math.sin(ang)
            x = math.copysign(abs(ca) ** 0.85, ca) * hw
            dome = 1.08 if sa < 0 else 0.86
            y = ry + math.copysign(abs(sa) ** 0.82, sa) * ht * dome
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    for iz in range(nz):
        r0, r1 = rings[iz], rings[iz + 1]
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.smooth = True
            f.material_index = 0

    bm.faces.new(list(reversed(rings[0]))).material_index = 0
    bm.faces.new(rings[-1]).material_index = 0

    # Inlaid physical wooden center stringer strip (0.0055 wide, proud 0.0006 on deck & bottom)
    sw = 0.0028
    s_rings = []
    for t in ts[1:-1]:
        z = t * L
        ht = _half_thick(t) + 0.0006
        ry = _rocker_y(t)
        s_rings.append([
            bm.verts.new((-sw, ry - ht * 1.08, z)),
            bm.verts.new((sw,  ry - ht * 1.08, z)),
            bm.verts.new((sw,  ry + ht * 0.86, z)),
            bm.verts.new((-sw, ry + ht * 0.86, z)),
        ])
    for i in range(len(s_rings) - 1):
        a, b = s_rings[i], s_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            f = bm.faces.new((a[k], a[kn], b[kn], b[k]))
            f.smooth = False
            f.material_index = 1

    # Single raked dolphin fin on the underside (+Y) near the tail (z in 0.045 .. 0.145)
    # Swept airfoil profile protruding 0.068 along +Y
    fin_stations = [
        # (y_off, z_le, z_te, half_thick)
        (0.006, 0.142, 0.048, 0.0038),
        (0.022, 0.125, 0.056, 0.0030),
        (0.042, 0.100, 0.052, 0.0022),
        (0.060, 0.072, 0.042, 0.0014),
        (0.070, 0.050, 0.036, 0.0007),
    ]
    f_rings = []
    for y_off, z_le, z_te, fht in fin_stations:
        z_mid = 0.62 * z_le + 0.38 * z_te
        f_rings.append([
            bm.verts.new((0.0,  y_off, z_le)),
            bm.verts.new((fht,  y_off, z_mid)),
            bm.verts.new((0.0,  y_off, z_te)),
            bm.verts.new((-fht, y_off, z_mid)),
        ])
    for i in range(len(f_rings) - 1):
        a, b = f_rings[i], f_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            f = bm.faces.new((a[k], a[kn], b[kn], b[k]))
            f.smooth = True
            f.material_index = 2
    bm.faces.new(f_rings[-1]).material_index = 2

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_board)
    me.materials.append(mat_stringer)
    me.materials.append(mat_fin)
    return me


def make_surfboards(seed=0):
    """Group 3: 5 surfboards in spectrum COLOUR ORDER leaning 12 deg back in a short weathered-wood rack (0.95 x 0.20)."""
    root = _new_empty("BW_Surfboards_Root")
    mat_teak = _mat_weathered_teak("BW_WeatheredTeak")
    mat_fin = _mat_surfboard("BW_Surf_FinCream", PAL["cream_dark"])

    # Warm-to-cool coastal spectrum left (-X) to right (+X):
    # brick-red, coral, cream, sage, sea-blue (zero turquoise!)
    board_specs = [
        ("BrickRed", PAL["red_light"]),
        ("Coral",    PAL["coral"]),
        ("Cream",    PAL["cream"]),
        ("Sage",     PAL["sage"]),
        ("SeaBlue",  PAL["sea_blue"]),
    ]

    # 1. Short, clean weathered wooden surfboard rack (0.95 W x 0.20 D x 0.19 H) so boards read cleanly unobstructed!
    W_rack = 0.95
    D_rack = 0.20
    H_rack = 0.19
    bm_rack = bmesh.new()

    # Two sleek side end-frames (base runner + short rear upright + angled brace)
    x_side = W_rack * 0.5 - 0.011
    for sx in (-1.0, 1.0):
        _add_box_beveled(bm_rack, 0.020, D_rack, 0.020,
                         matrix=Matrix.Translation((sx * x_side, 0.0, 0.010)))
        _add_box_beveled(bm_rack, 0.020, 0.022, H_rack - 0.020,
                         matrix=Matrix.Translation((sx * x_side, D_rack * 0.5 - 0.013, 0.020 + (H_rack - 0.020) * 0.5)))
        p0 = Vector((sx * x_side, -D_rack * 0.5 + 0.022, 0.016))
        p1 = Vector((sx * x_side,  D_rack * 0.5 - 0.015, H_rack - 0.020))
        mid = (p0 + p1) * 0.5
        dv = p1 - p0
        ang = math.atan2(dv.z, dv.y)
        _add_box_beveled(
            bm_rack, 0.016, dv.length, 0.016,
            matrix=Matrix.Translation(mid) @ Matrix.Rotation(ang, 4, "X"),
        )

    # Low horizontal rails: base cradle, front lip cleat, short rear rest bar
    span_x = W_rack - 0.020
    _add_box_beveled(bm_rack, span_x, 0.052, 0.015,
                     matrix=Matrix.Translation((0.0, -0.056, 0.013)))
    _add_box_beveled(bm_rack, span_x, 0.014, 0.022,
                     matrix=Matrix.Translation((0.0, -D_rack * 0.5 + 0.009, 0.018)))
    _add_box_beveled(bm_rack, span_x, 0.020, 0.020,
                     matrix=Matrix.Translation((0.0, D_rack * 0.5 - 0.022, H_rack - 0.014)))

    # 6 compact turned wooden divider pegs separating the 5 boards neatly
    pitch = 0.184
    for i in range(6):
        xp = -2.5 * pitch + i * pitch
        peg_m = Matrix.Translation((xp, D_rack * 0.5 - 0.064, H_rack - 0.014)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
        _add_lathe(bm_rack, [(0.0068, -0.042), (0.0068, 0.038), (0.0050, 0.042)], segs=12, matrix=peg_m)

    _link_bm("BW_Surfboard_Rack", bm_rack, mat_teak, parent=root, smooth=False)

    # 2. 5 surfboards leaning back 12 deg (-12 deg about +X)
    lean_rad = math.radians(12.0)
    for idx, (label, hex_col) in enumerate(board_specs):
        bx = (-2.0 + idx) * pitch
        mat_b = _mat_surfboard(f"BW_Surf_{label}", hex_col)
        me = _build_surfboard_mesh(f"BW_Surfboard_{idx+1}_{label}", mat_b, mat_teak, mat_fin)
        ob = bpy.data.objects.new(f"BW_Surfboard_{idx+1}_{label}", me)
        ob.location = (bx, -0.022, 0.021)
        ob.rotation_euler = (-lean_rad, 0.0, 0.0)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = root

    return root


# ==============================================================================
# Group 4: Rolled Towels in a Weathered-Wood Cubby Rack (6 towels, 2 rows)
# ==============================================================================

def _build_spiral_rolled_towel(name, length, dia, mat_towel, parent, loc):
    """Build a real 3D spiraled terrycloth rolled towel (axis along Y, spiral end facing -Y)."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # Archimedean spiral strip: 3.3 turns from r_in = 0.006 out to r_out = dia/2 = 0.0275
    n_turns = 3.25
    n_theta = 72
    n_len = 8
    r_in = 0.0055
    r_out = dia * 0.5
    sheet_t = 0.0038  # plush folded terry thickness (leaves a crisp spiral shadow groove between turns!)

    # Generate inner & outer spiral surfaces along Y in [-length/2, +length/2]
    outer_grid = []
    inner_grid = []
    for iy in range(n_len + 1):
        v = iy / n_len
        y = (v - 0.5) * length
        # Slight plush barrel rounding near the cut ends (v near 0 or 1)
        end_taper = 1.0 - 0.045 * ((2.0 * v - 1.0) ** 4)
        o_row, i_row = [], []
        for it in range(n_theta + 1):
            u = it / n_theta
            th = u * n_turns * 2.0 * math.pi
            r_mid = (r_in + (r_out - r_in) * u) * end_taper
            # Subtle organic softness so it feels like rolled cotton, not rigid sheet metal
            soft = 1.0 + 0.015 * math.sin(3.0 * th + 1.2 * v)
            ro = (r_mid + sheet_t * 0.5) * soft
            ri = max(0.002, (r_mid - sheet_t * 0.5) * soft)
            ct, st = math.cos(th), math.sin(th)
            o_row.append(bm.verts.new((ro * ct, y, ro * st)))
            i_row.append(bm.verts.new((ri * ct, y, ri * st)))
        outer_grid.append(o_row)
        inner_grid.append(i_row)

    # Side cylindrical faces (UV X = length so stripes wrap cleanly around the towel roll!)
    for iy in range(n_len):
        v0, v1 = iy / n_len, (iy + 1) / n_len
        for it in range(n_theta):
            u0, u1 = it / n_theta, (it + 1) / n_theta
            f1 = bm.faces.new((outer_grid[iy][it], outer_grid[iy][it + 1],
                               outer_grid[iy + 1][it + 1], outer_grid[iy + 1][it]))
            f1.smooth = True
            for loop, uv in zip(f1.loops, [(v0, u0), (v0, u1), (v1, u1), (v1, u0)]):
                loop[uv_layer].uv = uv
            f2 = bm.faces.new((inner_grid[iy][it + 1], inner_grid[iy][it],
                               inner_grid[iy + 1][it], inner_grid[iy + 1][it + 1]))
            f2.smooth = True
            for loop, uv in zip(f2.loops, [(v0, u1), (v0, u0), (v1, u0), (v1, u1)]):
                loop[uv_layer].uv = uv

    # Front (-Y, iy=0) and Back (+Y, iy=n_len) spiral end caps!
    # Map UV X along spiral turn `u` on the end face so alternating stripes show right in the spiral!
    for it in range(n_theta):
        u0, u1 = it / n_theta, (it + 1) / n_theta
        ff = bm.faces.new((inner_grid[0][it], inner_grid[0][it + 1],
                           outer_grid[0][it + 1], outer_grid[0][it]))
        ff.smooth = True
        for loop, uv in zip(ff.loops, [(u0 * 0.6, 0.0), (u1 * 0.6, 0.0), (u1 * 0.6, 1.0), (u0 * 0.6, 1.0)]):
            loop[uv_layer].uv = uv

        fb = bm.faces.new((outer_grid[n_len][it], outer_grid[n_len][it + 1],
                           inner_grid[n_len][it + 1], inner_grid[n_len][it]))
        fb.smooth = True
        for loop, uv in zip(fb.loops, [(u0 * 0.6, 1.0), (u1 * 0.6, 1.0), (u1 * 0.6, 0.0), (u0 * 0.6, 0.0)]):
            loop[uv_layer].uv = uv

    # Cap the inner & outer spiral free ends along Y
    for iy in range(n_len):
        bm.faces.new((outer_grid[iy][0], inner_grid[iy][0], inner_grid[iy + 1][0], outer_grid[iy + 1][0]))
        bm.faces.new((inner_grid[iy][n_theta], outer_grid[iy][n_theta],
                      outer_grid[iy + 1][n_theta], inner_grid[iy + 1][n_theta]))

    return _link_bm(name, bm, mat_towel, parent=parent, loc=loc, smooth=True)


def make_towels(seed=0):
    """Group 4: Weathered silver-gray cubby rack (0.50 W x 0.14 D x 0.30 H) holding 6 rolled towels in a warm-to-cool color run."""
    root = _new_empty("BW_Towels_Root")
    # Silver-gray weathered wood (L* ~ 50) matching the boardwalk planks so the rack sits back softly behind the castle
    mat_silver = _mat_silver_wood("BW_SilverWood")

    W, D, H = 0.50, 0.14, 0.30
    board_t = 0.015
    foot_h = 0.028

    bm_rack = bmesh.new()
    # Left & right outer walls (generous soft bevel so edges don't look razor-sharp behind the castle)
    for sx in (-1.0, 1.0):
        _add_box_beveled(bm_rack, board_t, D, H,
                         matrix=Matrix.Translation((sx * (W * 0.5 - board_t * 0.5), 0.0, H * 0.5)),
                         bevel_w=0.0024)

    inner_w = W - 2.0 * board_t
    z_bot_shelf = foot_h + board_t * 0.5
    z_top_shelf = H - board_t * 0.5
    z_mid_shelf = 0.5 * (z_bot_shelf + z_top_shelf)

    for zs in (z_bot_shelf, z_mid_shelf, z_top_shelf):
        _add_box_beveled(bm_rack, inner_w + 0.002, D - 0.002, board_t,
                         matrix=Matrix.Translation((0.0, 0.0, zs)),
                         bevel_w=0.0022)

    cubby_w = (inner_w - 2.0 * board_t) / 3.0
    div_h = z_top_shelf - z_bot_shelf - board_t
    div_zc = 0.5 * (z_top_shelf + z_bot_shelf)
    for sx in (-1.0, 1.0):
        xd = sx * (cubby_w * 0.5 + board_t * 0.5)
        _add_box_beveled(bm_rack, board_t, D - 0.006, div_h,
                         matrix=Matrix.Translation((xd, 0.002, div_zc)),
                         bevel_w=0.0020)

    for zb in (z_bot_shelf + 0.055, z_mid_shelf + 0.055):
        _add_box_beveled(bm_rack, inner_w, 0.008, 0.026,
                         matrix=Matrix.Translation((0.0, D * 0.5 - 0.006, zb)),
                         bevel_w=0.0015)

    _link_bm("BW_TowelRack_Wood", bm_rack, mat_silver, parent=root, smooth=False)

    # 6-color warm-to-cool run along the rack (reading top L->R then bottom L->R):
    # 1. Cream, 2. Faded Coral, 3. Sage, 4. Faded Sea Blue, 5. Faded Navy stripe, 6. Cool Gray
    # Using dominant color body (ratio_a=0.78) + cream woven border stripe so every towel's color reads cleanly,
    # with towel #5 as crisp 50/50 faded navy & cream stripes!
    towel_mats = [
        _mat_striped_canvas("BW_Towel_1_Cream",     PAL["cream"],      PAL["cream_dark"], use_uv=True, uv_repeats=1.5, terry=True, ratio_a=0.80),
        _mat_striped_canvas("BW_Towel_2_Coral",     PAL["coral"],      PAL["cream"],      use_uv=True, uv_repeats=1.5, terry=True, ratio_a=0.78),
        _mat_striped_canvas("BW_Towel_3_Sage",      PAL["sage"],       PAL["cream"],      use_uv=True, uv_repeats=1.5, terry=True, ratio_a=0.78),
        _mat_striped_canvas("BW_Towel_4_SeaBlue",   PAL["sea_blue"],   PAL["cream"],      use_uv=True, uv_repeats=1.5, terry=True, ratio_a=0.78),
        _mat_striped_canvas("BW_Towel_5_NavyStripe",PAL["navy"],       PAL["cream"],      use_uv=True, uv_repeats=3.2, terry=True, ratio_a=0.52),
        _mat_striped_canvas("BW_Towel_6_CoolGray",  PAL["cool_gray"],  PAL["cream"],      use_uv=True, uv_repeats=1.5, terry=True, ratio_a=0.78),
    ]

    t_len = 0.13
    t_dia = 0.055
    t_rad = t_dia * 0.5
    col_xs = [-(cubby_w + board_t), 0.0, +(cubby_w + board_t)]
    # Top row first (1, 2, 3), bottom row second (4, 5, 6) -> smooth warm-to-cool run!
    row_zs = [z_mid_shelf + board_t * 0.5 + t_rad + 0.001,
              z_bot_shelf + board_t * 0.5 + t_rad + 0.001]

    idx = 0
    for r_i, rz in enumerate(row_zs):
        for c_i, cx in enumerate(col_xs):
            ob = _build_spiral_rolled_towel(
                f"BW_Towel_{idx+1}", t_len, t_dia, towel_mats[idx],
                parent=root, loc=(cx, -0.004, rz),
            )
            ob.rotation_euler = (0.0, math.radians((r_i * 45 + c_i * 30) % 360), 0.0)
            idx += 1

    return root


# ==============================================================================
# Group 5: Tin Buckets & Wooden Spades in SIZE ORDER, one row (~0.65 wide)
# ==============================================================================

def _build_tin_pail(name, h, seed, parent, loc, mat_tin, mat_wood):
    """Build one tapered galvanized tin pail of height h, rolled rim, stiffening ribs, wire handle & subtle dents."""
    rng = random.Random(seed)
    r_bot = 0.35 * h
    r_top = 0.48 * h
    wall = max(0.0016, 0.022 * h)
    rim_r = max(0.0022, 0.028 * h)

    bm_tin = bmesh.new()
    segs = 28

    # Outer + inner hollow profile with rolled top bead rim and recessed foot chime
    prof = [
        (r_bot * 0.96, 0.000),
        (r_bot,        0.002),
        (r_bot + 0.08 * (r_top - r_bot), 0.08 * h),
        # Lower embossed stiffening bead
        (r_bot + 0.25 * (r_top - r_bot), 0.24 * h),
        (r_bot + 0.27 * (r_top - r_bot) + 0.0012, 0.27 * h),
        (r_bot + 0.30 * (r_top - r_bot), 0.30 * h),
        # Mid barrel
        (r_bot + 0.56 * (r_top - r_bot), 0.56 * h),
        # Upper embossed stiffening bead
        (r_bot + 0.78 * (r_top - r_bot), 0.77 * h),
        (r_bot + 0.80 * (r_top - r_bot) + 0.0012, 0.80 * h),
        (r_bot + 0.83 * (r_top - r_bot), 0.83 * h),
        # Rolled top rim lip (curls outward & over)
        (r_top,            h - rim_r),
        (r_top + rim_r,    h - rim_r * 0.45),
        (r_top + rim_r * 0.6, h),
        (r_top - wall,     h - rim_r * 0.35),
        # Inner cavity down to bottom floor
        (r_bot - wall,     0.004),
    ]
    rings, _ = _add_lathe(bm_tin, prof, segs=segs, smooth=True, cap_bottom=True, cap_top=True)

    # Very subtle organic tin micro-dents on mid-barrel rings (keeps circular silhouette clean while catching light!)
    dent_ang = rng.uniform(0.0, 2.0 * math.pi)
    for ring_i in (3, 4, 5, 6, 7):
        for v in rings[ring_i]:
            a = math.atan2(v.co.y, v.co.x)
            d_ang = math.atan2(math.sin(a - dent_ang), math.cos(a - dent_ang))
            dent = -0.018 * h * math.exp(-(d_ang / 0.45) ** 2)
            r_xy = math.hypot(v.co.x, v.co.y)
            if r_xy > 1e-5:
                s = (r_xy + dent) / r_xy
                v.co.x *= s
                v.co.y *= s

    # Two riveted side handle ears at +-X near rim
    for sx in (-1.0, 1.0):
        _add_box_beveled(
            bm_tin, 0.003, 0.010 * (h / 0.09), 0.014 * (h / 0.09),
            matrix=Matrix.Translation((sx * (r_top + 0.001), 0.0, h * 0.90)),
            bevel_w=0.0006,
        )

    # Wire bail handle resting gracefully down over the FRONT (-Y) side of the pail
    wire_r = max(0.0010, 0.013 * h)
    bail_r = r_top + rim_r + 0.004
    drop_ang = math.radians(52.0)  # droops cleanly forward-down over front rim!
    bail_pts = []
    n_b = 22
    for i in range(n_b + 1):
        a = math.pi * i / n_b  # 0 at +X ear -> pi/2 at front center -> pi at -X ear
        x = bail_r * math.cos(a)
        arc = bail_r * math.sin(a)
        y = -arc * math.sin(drop_ang)
        z = h * 0.90 - arc * math.cos(drop_ang) * 0.42
        z = max(z, 0.004)
        bail_pts.append(Vector((x, y, z)))
    _add_tube(bm_tin, bail_pts, [wire_r] * len(bail_pts), segs=8)

    # Tiny turned wooden grip centered on the wire bail handle
    bm_grip = bmesh.new()
    g_half = 0.16 * r_top
    p_mid = bail_pts[n_b // 2]
    g_prof = [
        (wire_r * 1.4, -g_half),
        (wire_r * 2.5, -g_half * 0.72),
        (wire_r * 2.7,  0.0),
        (wire_r * 2.5,  g_half * 0.72),
        (wire_r * 1.4,  g_half),
    ]
    _add_lathe(bm_grip, g_prof, segs=12,
               matrix=Matrix.Translation(p_mid) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"))

    p_root = _new_empty(name, parent=parent, loc=loc)
    _link_bm(f"{name}_Tin", bm_tin, mat_tin, parent=p_root, smooth=True)
    _link_bm(f"{name}_Grip", bm_grip, mat_wood, parent=p_root, smooth=True)
    return p_root


def _build_wooden_spade(name, total_len, parent, loc, rot, mat_wood):
    """Build one classic carved wooden beach spade of length `total_len` (tip at z=0, D-handle at z=total_len)."""
    bm = bmesh.new()
    blade_l = total_len * 0.34
    blade_w = total_len * 0.22
    blade_t = max(0.0024, total_len * 0.016)
    shaft_r = max(0.0032, total_len * 0.022)
    grip_h = total_len * 0.15
    grip_w = total_len * 0.19

    # 1. Scooped curved wooden blade (z in 0 .. blade_l), gently concave facing -Y!
    nx, nz = 12, 12
    f_grid, b_grid = [], []
    for iz in range(nz + 1):
        v = iz / nz
        z = v * blade_l
        # Rounded spade tip at bottom (v=0), full shoulders near v=0.85, tapering to shaft collar at v=1
        if v < 0.30:
            wf = math.sqrt(max(0.04, 1.0 - ((0.30 - v) / 0.30) ** 2.0))
        elif v > 0.84:
            wf = 1.0 - 0.72 * ((v - 0.84) / 0.16)
        else:
            wf = 1.0
        hw = 0.5 * blade_w * wf
        f_row, b_row = [], []
        for ix in range(nx + 1):
            u = -1.0 + 2.0 * ix / nx
            x = u * hw
            # Scoop concavity along X and gentle curve along Z
            scoop_y = (0.010 * (total_len / 0.18)) * (1.0 - u * u) * math.sin(math.pi * v)
            f_row.append(bm.verts.new((x, scoop_y - blade_t * 0.5, z)))
            b_row.append(bm.verts.new((x, scoop_y + blade_t * 0.5, z)))
        f_grid.append(f_row)
        b_grid.append(b_row)

    for iz in range(nz):
        for ix in range(nx):
            bm.faces.new((f_grid[iz][ix], f_grid[iz][ix + 1], f_grid[iz + 1][ix + 1], f_grid[iz + 1][ix])).smooth = True
            bm.faces.new((b_grid[iz][ix + 1], b_grid[iz][ix], b_grid[iz + 1][ix], b_grid[iz + 1][ix + 1])).smooth = True
    for iz in range(nz):
        bm.faces.new((b_grid[iz][0], f_grid[iz][0], f_grid[iz + 1][0], b_grid[iz + 1][0]))
        bm.faces.new((f_grid[iz][nx], b_grid[iz][nx], b_grid[iz + 1][nx], f_grid[iz + 1][nx]))
    for ix in range(nx):
        bm.faces.new((b_grid[0][ix], b_grid[0][ix + 1], f_grid[0][ix + 1], f_grid[0][ix]))
        bm.faces.new((f_grid[nz][ix], f_grid[nz][ix + 1], b_grid[nz][ix + 1], b_grid[nz][ix]))

    # 2. Turned wooden shaft from top of blade to D-handle base
    z_grip0 = total_len - grip_h
    _add_lathe(bm, [
        (shaft_r * 1.15, blade_l * 0.90),
        (shaft_r,        blade_l * 1.05),
        (shaft_r * 0.95, z_grip0 + 0.004),
    ], segs=12, smooth=True)

    # 3. Classic D-handle loop (two side arms + round top crossbar, reaching exactly total_len)
    arm_r = shaft_r * 0.78
    for sx in (-1.0, 1.0):
        pts = [
            Vector((0.0, 0.0, z_grip0)),
            Vector((sx * grip_w * 0.44, 0.0, z_grip0 + grip_h * 0.35)),
            Vector((sx * grip_w * 0.48, 0.0, total_len - arm_r)),
        ]
        _add_tube(bm, pts, [arm_r, arm_r * 0.95, arm_r], segs=8)
    # Top grip crossbar
    _add_lathe(
        bm, [(arm_r * 1.15, -grip_w * 0.50), (arm_r * 1.15, grip_w * 0.50)], segs=12,
        matrix=Matrix.Translation((0.0, 0.0, total_len - arm_r * 1.15)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y"),
    )

    # Apply orientation & ground precisely onto z = 0
    rot_m = Euler(rot, "XYZ").to_matrix().to_4x4()
    z_min = min((rot_m @ v.co).z for v in bm.verts)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((0.0, 0.0, -z_min)) @ rot_m, verts=bm.verts)

    return _link_bm(name, bm, mat_wood, parent=parent, loc=loc, smooth=True)


def make_buckets_spades(seed=0):
    """Group 5: 4 galvanized tin pails (0.05/0.08/0.11/0.14 H) + 3 wooden spades (0.14/0.19/0.24 L), visibly stepping & evenly spaced."""
    root = _new_empty("BW_BucketsSpades_Root")
    mat_tin = _mat_galvanized_tin()
    mat_spade = _mat_spade_wood()

    # 4 pails in strict, dramatic ascending size order (0.05 / 0.08 / 0.11 / 0.14),
    # evenly spaced along X with clean empty floor between every pail (nothing touching or scattered!)
    pail_hs = [0.05, 0.08, 0.11, 0.14]
    # Center-to-center spacing adjusted so clear edge-to-edge gaps are razor-even (~0.072 between adjacent rims!)
    pail_rs = [0.48 * h for h in pail_hs]
    gap = 0.072
    raw_xs = [0.0]
    for i in range(1, len(pail_hs)):
        raw_xs.append(raw_xs[-1] + pail_rs[i - 1] + gap + pail_rs[i])
    x_mid = 0.5 * (raw_xs[0] - pail_rs[0] + raw_xs[-1] + pail_rs[-1])
    pail_xs = [x - x_mid for x in raw_xs]

    for i, (h, px) in enumerate(zip(pail_hs, pail_xs)):
        _build_tin_pail(
            f"BW_TinPail_{i+1}", h, seed + 101 + i,
            parent=root, loc=(px, 0.0, 0.0), mat_tin=mat_tin, mat_wood=mat_spade,
        )

    # 3 wooden spades (0.14 / 0.19 / 0.24) standing neatly inside pails #2, #3, #4 at identical crisp 14 deg tilt,
    # creating a clean double ascending staircase (both tin rims and wooden D-handles step up in exact parallel!)
    spade_ls = [0.14, 0.19, 0.24]
    for i, (sl, px, ph) in enumerate(zip(spade_ls, pail_xs[1:], pail_hs[1:])):
        # Place blade tip inside the pail on the inner floor (z = 0.005) slightly left of center,
        # leaning uniformly +14 deg toward +X so shaft rests cleanly against the inner right rim!
        r_bot = 0.35 * ph
        sx = px - r_bot * 0.28
        sy = 0.003
        _build_wooden_spade(
            f"BW_WoodenSpade_{i+1}", sl,
            parent=root, loc=(sx, sy, 0.005),
            rot=(-math.radians(6.0), math.radians(14.0), math.radians(-4.0)),
            mat_wood=mat_spade,
        )

    return root


# ==============================================================================
# Group 6: Life Ring (Poly Haven CC0 lifebuoy, 0.30 dia + hanging rope loop)
# ==============================================================================

def make_life_ring(seed=0):
    """Group 6: Poly Haven CC0 lifebuoy scaled to 0.30 outer diameter + short manila hanging loop."""
    root = _new_empty("BW_LifeRing_Root")
    gltf_path = os.path.join(ASSETS_POLYHAVEN, "lifebuoy", "lifebuoy_1k.gltf")
    mat_rope = _mat_manila_rope()

    # Pure HSV desaturation (-30% sat) so red bands stay strictly C* <= 33 in warm sun!
    buoy = _import_gltf_mesh_copy(
        gltf_path, "BW_LifeRing_Mesh", "BW_Lifebuoy",
        sat_scale=0.24, val_scale=0.48, rough_min=0.74, warm_mix=0.0,
    )

    # Measure raw bounds: outer ring diameter is X span (~0.7831)
    pts = [v.co for v in buoy.data.vertices]
    x_min = min(p.x for p in pts); x_max = max(p.x for p in pts)
    y_min = min(p.y for p in pts); y_max = max(p.y for p in pts)
    z_min = min(p.z for p in pts); z_max = max(p.z for p in pts)
    cx = 0.5 * (x_min + x_max)
    cy = 0.5 * (y_min + y_max)
    raw_dia = x_max - x_min
    scale_f = 0.30 / max(raw_dia, 1e-4)

    # Center X/Y, rotate 180 deg about Z so the clean weathered face (no upside-down text) faces -Y,
    # scale uniformly to 0.30 outer diameter, and sit bottom squarely on z = 0!
    m_norm = (
        Matrix.Translation((0.0, 0.0, -z_min * scale_f))
        @ Matrix.Scale(scale_f, 4)
        @ Matrix.Rotation(math.pi, 4, "Z")
        @ Matrix.Translation((-cx, -cy, 0.0))
    )
    buoy.data.transform(m_norm)
    buoy.parent = root

    # Compute top of ring after scaling so the hanging rope loop attaches snugly to the top canvas strap
    z_top = (z_max - z_min) * scale_f
    ring_top_z = z_top - 0.015

    # Compact natural twisted manila hanging rope loop rising ~0.055 above top of buoy
    bm_loop = bmesh.new()
    uv_layer = bm_loop.loops.layers.uv.new("UVMap")
    loop_pts = []
    n_l = 24
    for i in range(n_l + 1):
        t = i / n_l
        a = -math.pi * 0.20 + t * math.pi * 1.40
        x = 0.018 * math.cos(a)
        z = ring_top_z + 0.034 + 0.028 * math.sin(a)
        y = 0.008 * math.cos(t * math.pi)
        loop_pts.append(Vector((x, y, z)))
    _add_tube(bm_loop, loop_pts, [0.0050] * len(loop_pts), segs=10, uv_layer=uv_layer, u_scale=1.0)

    # Whipped collar wrap gripping the top of the buoy cleanly
    wrap_pts = [
        Vector((0.0, -0.026, ring_top_z - 0.006)),
        Vector((0.0, -0.028, ring_top_z + 0.010)),
        Vector((0.0,  0.000, ring_top_z + 0.020)),
        Vector((0.0,  0.028, ring_top_z + 0.010)),
        Vector((0.0,  0.026, ring_top_z - 0.006)),
    ]
    _add_tube(bm_loop, wrap_pts, [0.0052] * len(wrap_pts), segs=10, uv_layer=uv_layer, u_scale=1.0)
    _link_bm("BW_LifeRing_HangLoop", bm_loop, mat_rope, parent=root, smooth=True)

    return root


# ==============================================================================
# Group 7: Shells Sorted in a Weathered-Wood Tray (0.36 x 0.22 x 0.03)
# ==============================================================================

def _add_scallop_shell(bm, size, center, yaw=0.0, mat_idx=0):
    """Add one fluted fan-shaped scallop shell with hinge auricles and 13 radiating ribs."""
    n_ang = 30
    n_rad = 12
    rot_m = Matrix.Translation(center) @ Matrix.Rotation(yaw, 4, "Z")

    def _scallop_pt(u, v):
        # u in [-1, 1] across fan angle (-68..+68 deg), v in [0, 1] from hinge to outer scalloped rim
        ang = u * math.radians(68.0)
        # Auricles (wings) near hinge v < 0.22
        r_max = size * (0.52 - 0.05 * u * u)
        r = 0.002 + v * r_max
        x = r * math.sin(ang)
        y = r * math.cos(ang) - size * 0.24
        # Arched dome + 13 crisp radial corrugations
        dome = size * 0.21 * math.sin(math.pi * v * 0.92) * (1.0 - 0.45 * u * u)
        ribs = size * 0.024 * (v ** 0.7) * math.cos(13.0 * math.pi * (u * 0.5 + 0.5))
        z = max(0.0, dome + ribs)
        return Vector((x, y, z))

    top_g, bot_g = [], []
    thick = max(0.0012, size * 0.035)
    for ir in range(n_rad + 1):
        v = ir / n_rad
        tr, br = [], []
        for ia in range(n_ang + 1):
            u = -1.0 + 2.0 * ia / n_ang
            p = _scallop_pt(u, v)
            pt = rot_m @ Vector((p.x, p.y, p.z + thick))
            pb = rot_m @ Vector((p.x, p.y, max(0.0, p.z)))
            tr.append(bm.verts.new(pt))
            br.append(bm.verts.new(pb))
        top_g.append(tr)
        bot_g.append(br)

    for ir in range(n_rad):
        for ia in range(n_ang):
            f1 = bm.faces.new((top_g[ir][ia], top_g[ir][ia + 1], top_g[ir + 1][ia + 1], top_g[ir + 1][ia]))
            f1.smooth = True; f1.material_index = mat_idx
            f2 = bm.faces.new((bot_g[ir][ia + 1], bot_g[ir][ia], bot_g[ir + 1][ia], bot_g[ir + 1][ia + 1]))
            f2.smooth = True; f2.material_index = mat_idx
    # Stitch rim
    for ia in range(n_ang):
        f = bm.faces.new((bot_g[n_rad][ia], bot_g[n_rad][ia + 1], top_g[n_rad][ia + 1], top_g[n_rad][ia]))
        f.smooth = True; f.material_index = mat_idx
    # Add two little hinge ears (auricles)
    for sx in (-1.0, 1.0):
        _add_box_beveled(
            bm, size * 0.14, size * 0.07, size * 0.04, mat_idx=mat_idx,
            matrix=rot_m @ Matrix.Translation((sx * size * 0.11, -size * 0.21, size * 0.03)),
            bevel_w=size * 0.01, bevel_segs=1,
        )


def _add_cockle_shell(bm, size, center, yaw=0.0, mat_idx=0):
    """Add one plump heart-domed ribbed cockle shell with 16 crisp radiating ribs."""
    n_u = 32
    n_v = 14
    rot_m = Matrix.Translation(center) @ Matrix.Rotation(yaw, 4, "Z")

    rings = []
    for iv in range(n_v + 1):
        v = iv / n_v  # 0 at rim on floor, 1 at rounded umbo crown
        rad = (1.0 - v * v) ** 0.55
        z_base = size * 0.34 * math.sin(v * math.pi * 0.52)
        ring = []
        for iu in range(n_u):
            a = 2.0 * math.pi * iu / n_u
            # Heart-oval cockle outline + 16 crisp radial ribs strongest from mid-shell to rim
            rib_env = (1.0 - v * 0.82)
            rib = 1.0 + 0.068 * rib_env * math.cos(16.0 * a)
            rx = size * 0.46 * rad * rib
            ry = size * 0.50 * rad * rib
            x = rx * math.cos(a)
            y = ry * math.sin(a) + size * 0.10 * (v ** 1.5)
            z = z_base + size * 0.030 * rib_env * math.cos(16.0 * a)
            ring.append(bm.verts.new(rot_m @ Vector((x, y, max(0.0, z)))))
        rings.append(ring)

    for iv in range(n_v):
        r0, r1 = rings[iv], rings[iv + 1]
        for iu in range(n_u):
            iun = (iu + 1) % n_u
            f = bm.faces.new((r0[iu], r0[iun], r1[iun], r1[iu]))
            f.smooth = True; f.material_index = mat_idx
    f_bot = bm.faces.new(list(reversed(rings[0])))
    f_bot.smooth = False; f_bot.material_index = mat_idx
    f_top = bm.faces.new(rings[-1])
    f_top.smooth = True; f_top.material_index = mat_idx


def make_shell_tray(seed=0):
    """Group 7: Shallow weathered-wood tray (0.36 x 0.22 x 0.03) with sorted rows of lambis, scallops & cockles."""
    root = _new_empty("BW_ShellTray_Root")
    mat_teak = _mat_weathered_teak("BW_WeatheredTeak")
    mat_scallop = _mat_shell_procedural("BW_Shell_Scallop", PAL["shell_pale"], PAL["shell_rose"], rough=0.46)
    mat_cockle = _mat_shell_procedural("BW_Shell_Cockle", PAL["shell_pale"], PAL["shell_warm"], rough=0.48)

    W, D, H = 0.36, 0.22, 0.030
    wall_t = 0.010
    floor_t = 0.007

    # 1. Shallow weathered wooden tray with 2 slender interior row dividers (3 crisp display lanes!)
    bm_tray = bmesh.new()
    # Bottom plank base (resting cleanly on z = 0)
    _add_box_beveled(bm_tray, W - 0.004, D - 0.004, floor_t,
                     matrix=Matrix.Translation((0.0, 0.0, floor_t * 0.5)), bevel_w=0.001)
    # Front & back walls
    for sy in (-1.0, 1.0):
        _add_box_beveled(bm_tray, W, wall_t, H,
                         matrix=Matrix.Translation((0.0, sy * (D * 0.5 - wall_t * 0.5), H * 0.5)),
                         bevel_w=0.0015)
    # Left & right walls
    for sx in (-1.0, 1.0):
        _add_box_beveled(bm_tray, wall_t, D - 2.0 * wall_t + 0.002, H,
                         matrix=Matrix.Translation((sx * (W * 0.5 - wall_t * 0.5), 0.0, H * 0.5)),
                         bevel_w=0.0015)
    # Two crisp low internal lane dividers separating the 3 shell kinds
    div_h = 0.015
    for yd in (-0.030, 0.032):
        _add_box_beveled(bm_tray, W - 2.0 * wall_t, 0.005, div_h,
                         matrix=Matrix.Translation((0.0, yd, floor_t + div_h * 0.5)),
                         bevel_w=0.0008)
    _link_bm("BW_ShellTray_Wood", bm_tray, mat_teak, parent=root, smooth=False)

    # 2. Back lane (y = +0.068): 3 Poly Haven CC0 lambis_shell spider conchs in ascending size order!
    # Decimate gently (0.30 -> ~3,750 tris) and share ONE mesh datablock across the 3 scaled instances!
    gltf_path = os.path.join(ASSETS_POLYHAVEN, "lambis_shell", "lambis_shell_1k.gltf")
    proto_shell = _import_gltf_mesh_copy(
        gltf_path, "BW_LambisShell_1", "BW_LambisShell",
        sat_scale=0.40, val_scale=0.54, rough_min=0.56, warm_mix=0.0,
        decimate_ratio=0.30,
    )
    # Normalize prototype shell so its X length = 1.0, centered in X/Y, resting on z = 0
    pts = [v.co for v in proto_shell.data.vertices]
    x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
    y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
    z0 = min(p.z for p in pts)
    raw_len = max(x1 - x0, 1e-4)
    proto_shell.data.transform(
        Matrix.Scale(1.0 / raw_len, 4)
        @ Matrix.Translation((-0.5 * (x0 + x1), -0.5 * (y0 + y1), -z0))
    )

    lambis_specs = [
        # (x_pos, target_length, yaw_deg) — strictly ascending left -> right!
        (-0.108, 0.056, -12.0),
        (-0.008, 0.072, -10.0),
        ( 0.098, 0.090,  -8.0),
    ]
    for i, (lx, llen, lyaw) in enumerate(lambis_specs):
        if i == 0:
            ob = proto_shell
        else:
            ob = bpy.data.objects.new(f"BW_LambisShell_{i+1}", proto_shell.data)
            bpy.context.scene.collection.objects.link(ob)
        ob.location = (lx, 0.068, floor_t)
        ob.rotation_euler = (0.0, 0.0, math.radians(lyaw))
        ob.scale = (llen, llen, llen)
        ob.parent = root

    # 3. Middle lane (y = +0.001): 5 procedural fluted Scallop shells in ascending size order!
    bm_sc = bmesh.new()
    scallop_sizes = [0.032, 0.038, 0.044, 0.050, 0.056]
    scallop_xs = [-0.132, -0.076, -0.012, 0.056, 0.128]
    for sx, sz in zip(scallop_xs, scallop_sizes):
        _add_scallop_shell(bm_sc, sz, Vector((sx, 0.001, floor_t)), yaw=math.radians(180.0))
    _link_bm("BW_ShellTray_Scallops", bm_sc, mat_scallop, parent=root, smooth=True)

    # 4. Front lane (y = -0.066): 6 procedural ribbed Cockle shells in ascending size order!
    bm_ck = bmesh.new()
    cockle_sizes = [0.024, 0.028, 0.032, 0.036, 0.041, 0.046]
    cockle_xs = [-0.138, -0.092, -0.042, 0.012, 0.070, 0.132]
    for cx, cz in zip(cockle_xs, cockle_sizes):
        _add_cockle_shell(bm_ck, cz, Vector((cx, -0.066, floor_t)), yaw=math.radians(8.0))
    _link_bm("BW_ShellTray_Cockles", bm_ck, mat_cockle, parent=root, smooth=True)

    return root


# ==============================================================================
# Extra Public Function: Weathered Post & Twisted Manila Rope Rail
# ==============================================================================

def make_rope_rail(x0, x1, y, n_posts, post_h=0.22):
    """Create weathered round wooden posts (dia 0.03) along x0..x1 at y + gently sagging manila rope (dia 0.012)."""
    n_posts = max(int(n_posts), 2)
    root = _new_empty("BW_RopeRail_Root")
    mat_teak = _mat_weathered_teak("BW_WeatheredTeak")
    mat_brass = _mat_aged_brass()
    mat_rope = _mat_manila_rope()

    xs = [x0 + (x1 - x0) * i / (n_posts - 1) for i in range(n_posts)]
    post_r = 0.015  # diameter 0.030
    rope_r = 0.006  # diameter 0.012
    eye_z = max(0.06, post_h - 0.036)

    bm_posts = bmesh.new()
    bm_rings = bmesh.new()

    # Turned weathered round bollards with beveled cap + neck groove + forged eye collar
    post_prof = [
        (post_r * 1.03, 0.000),
        (post_r,        0.010),
        (post_r,        post_h - 0.026),
        (post_r * 0.92, post_h - 0.022),  # decorative collar groove
        (post_r,        post_h - 0.018),
        (post_r,        post_h - 0.006),
        (post_r * 0.78, post_h - 0.0015),
        (post_r * 0.25, post_h),
    ]
    collar_prof = [
        (post_r + 0.0022, eye_z - 0.0055),
        (post_r + 0.0028, eye_z),
        (post_r + 0.0022, eye_z + 0.0055),
    ]
    for px in xs:
        m = Matrix.Translation((px, y, 0.0))
        _add_lathe(bm_posts, post_prof, segs=18, matrix=m, smooth=True, cap_bottom=True, cap_top=True)
        _add_lathe(bm_rings, collar_prof, segs=18, matrix=m, smooth=True, cap_bottom=False, cap_top=False)

    _link_bm("BW_RopeRail_Posts", bm_posts, mat_teak, parent=root, smooth=True)
    _link_bm("BW_RopeRail_Collars", bm_rings, mat_brass, parent=root, smooth=True)

    # Natural twisted manila rope with catenary sag between each pair of posts
    bm_rope = bmesh.new()
    uv_layer = bm_rope.loops.layers.uv.new("UVMap")
    for i in range(n_posts - 1):
        xa, xb = xs[i], xs[i + 1]
        span = abs(xb - xa)
        # Gentle natural boardwalk sag (proportional to span, capped so rope never hits floor)
        sag = min(0.052, max(0.020, 0.135 * span), eye_z - 0.045)
        n_seg = 18
        pts = []
        for k in range(n_seg + 1):
            t = k / n_seg
            x = xa + (xb - xa) * t
            # Parabolic/catenary sag + tiny forward -Y offset to clear post center cleanly
            z = eye_z - 4.0 * sag * t * (1.0 - t)
            pts.append(Vector((x, y - 0.002 * math.sin(math.pi * t), z)))
        _add_tube(bm_rope, pts, [rope_r] * len(pts), segs=10, uv_layer=uv_layer, u_scale=1.0)

    # End-post rope knot caps on first and last post
    for px in (xs[0], xs[-1]):
        bmesh.ops.create_icosphere(
            bm_rope, subdivisions=2, radius=rope_r * 1.45,
            matrix=Matrix.Translation((px, y, eye_z)),
        )
    _link_bm("BW_RopeRail_Rope", bm_rope, mat_rope, parent=root, smooth=True)

    return root


# ==============================================================================
# Top-Level Public API
# ==============================================================================

def make_boardwalk_objects(seed=0):
    """Build all 7 World 1 (Boardwalk) object groups at (0, 0, 0), on z=0, facing -Y.

    Returns:
        dict with keys: deck_chairs, parasol, surfboards, towels,
                        buckets_spades, life_ring, shell_tray.
    """
    return {
        "deck_chairs":    make_deck_chairs(seed=seed + 1),
        "parasol":        make_parasol(seed=seed + 2),
        "surfboards":     make_surfboards(seed=seed + 3),
        "towels":         make_towels(seed=seed + 4),
        "buckets_spades": make_buckets_spades(seed=seed + 5),
        "life_ring":      make_life_ring(seed=seed + 6),
        "shell_tray":     make_shell_tray(seed=seed + 7),
    }


# ==============================================================================
# Verification & Queue Preview Harness (CLI only; never runs on import!)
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

    groups = make_boardwalk_objects(seed=0)
    rail = make_rope_rail(-2.6, -0.8, 2.06, 6)

    assert sc.world is w0 and sc.camera is c0, "API touched world or camera!"
    assert not any(o.type in ("LIGHT", "CAMERA") for o in bpy.data.objects), "API added light/camera!"

    expected_keys = ("deck_chairs", "parasol", "surfboards", "towels", "buckets_spades", "life_ring", "shell_tray")
    assert tuple(groups.keys()) == expected_keys, f"Keys mismatch: {groups.keys()}"

    total_tris = 0
    all_mats = set()
    print("=== BOARDWALK PROPS VERIFICATION ===")
    for k, root in list(groups.items()) + [("rope_rail", rail)]:
        tris, mn, mx, mats = _group_stats(root)
        sz = mx - mn
        total_tris += tris
        all_mats.update(mats)
        print(f"  {k:16s} tris={tris:6d}  size=({sz.x:.3f}, {sz.y:.3f}, {sz.z:.3f})  "
              f"z=[{mn.z:.4f}, {mx.z:.4f}]  mats={len(mats)}")
        assert mn.z >= -0.002 and mn.z <= 0.002, f"{k} not resting on z=0: min_z={mn.z}"
        assert mx.z <= 0.851, f"{k} exceeds 0.85 height cap: max_z={mx.z}"
        for m in mats:
            assert m.startswith("BW_"), f"Material not named BW_*: {m}"

    print(f"TOTAL TRIS (7 groups + 6-post rail): {total_tris}  (budget <= 150000)")
    print(f"MATERIALS ({len(all_mats)}): {', '.join(sorted(all_mats))}")
    assert total_tris <= 150000, f"Exceeded 150k triangle budget: {total_tris}"
    print("VERIFICATION PASSED!")


def _make_preview_plank_floor():
    """Mid-gray weathered boardwalk plank floor for lineup inspection (CLI --preview only)."""
    mat = bpy.data.materials.new("Preview_MidGrayBoardwalk")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    diff_p = os.path.join(ASSETS_POLYHAVEN, "weathered_planks", "weathered_planks_diff_2k.jpg")
    rough_p = os.path.join(ASSETS_POLYHAVEN, "weathered_planks", "weathered_planks_rough_2k.jpg")
    nor_p = os.path.join(ASSETS_POLYHAVEN, "weathered_planks", "weathered_planks_nor_gl_2k.jpg")

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (4.0, 4.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    if os.path.exists(diff_p):
        img_d = nt.nodes.new("ShaderNodeTexImage")
        img_d.image = bpy.data.images.load(diff_p, check_existing=True)
        nt.links.new(mp.outputs["Vector"], img_d.inputs["Vector"])
        # Desaturate & shift to mid weathered boardwalk gray so sand & props read cleanly
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 0.28
        hsv.inputs["Value"].default_value = 0.52
        nt.links.new(img_d.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

        img_r = nt.nodes.new("ShaderNodeTexImage")
        img_r.image = bpy.data.images.load(rough_p, check_existing=True)
        img_r.image.colorspace_settings.name = "Non-Color"
        nt.links.new(mp.outputs["Vector"], img_r.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = 0.65
        mr.inputs["To Max"].default_value = 0.90
        nt.links.new(img_r.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

        img_n = nt.nodes.new("ShaderNodeTexImage")
        img_n.image = bpy.data.images.load(nor_p, check_existing=True)
        img_n.image.colorspace_settings.name = "Non-Color"
        nt.links.new(mp.outputs["Vector"], img_n.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.6
        nt.links.new(img_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bsdf.inputs["Base Color"].default_value = _srgb("#5C5B58")
        bsdf.inputs["Roughness"].default_value = 0.78

    bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 0.3, 0.0))
    fl = bpy.context.active_object
    fl.name = "PreviewFloor"
    fl.data.materials.append(mat)
    return fl


def _setup_preview_lighting():
    """Replicate build.py LOOK exact sun (13.0, #FFBE7A, elev=26 deg, AgX Med-High) for honest L*/C* testing."""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 48
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    sc.view_settings.exposure = 0.0

    world = bpy.data.worlds.new("BW_PreviewWorld")
    sc.world = world
    wt = world.node_tree
    wt.nodes.clear()
    wo = wt.nodes.new("ShaderNodeOutputWorld")
    wb = wt.nodes.new("ShaderNodeBackground")
    # Soft warm-blue coastal sky ambient matching build.py sky=0.10..0.45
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
    # Low warm afternoon sun (26 deg elevation) raking from front-left (-54 deg) like build.py!
    sun_o.rotation_euler = (math.radians(90.0 - 26.0), 0.0, math.radians(-54.0))
    sc.collection.objects.link(sun_o)


def _run_preview():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    _setup_preview_lighting()
    _make_preview_plank_floor()

    # Build all 7 groups + a 7-post rope rail backdrop behind them
    groups = make_boardwalk_objects(seed=0)
    rail = make_rope_rail(-1.68, 1.68, 0.56, 7, post_h=0.22)

    # Arrange in two clean showcase tiers on the mid-gray boardwalk planks (all 7 + rope rail centered with clean margin!):
    groups["deck_chairs"].location    = (-0.98,  0.24, 0.0)
    groups["parasol"].location        = (-0.16,  0.24, 0.0)
    groups["surfboards"].location     = ( 0.62,  0.24, 0.0)

    groups["shell_tray"].location     = (-1.18, -0.36, 0.0)
    groups["buckets_spades"].location = (-0.50, -0.36, 0.0)
    groups["towels"].location         = ( 0.28, -0.34, 0.0)
    groups["life_ring"].location      = ( 0.90, -0.32, 0.0)

    # Small reference lit-sand calibration cone on the far right (direct visual L*/C* anchor!)
    import sculpt
    smat = sculpt.sand_material()
    bm_ref = bmesh.new()
    bmesh.ops.create_cone(bm_ref, cap_ends=True, cap_tris=False, segments=32,
                          radius1=0.11, radius2=0.08, depth=0.25,
                          matrix=Matrix.Translation((1.36, -0.32, 0.125)))
    _link_bm("Preview_SandRef", bm_ref, smat, smooth=True)

    def add_cam(name, loc, tgt, lens=50.0):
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
        # Main hero lineup requested by NEON-BOARDWALK.md (ALL 7 groups + rope rail + sand ref cleanly framed!)
        (os.path.join(out_prog, "neon-boardwalk-lineup.png"), 1920, 1080,
         (-0.04, -3.12, 1.88), (-0.04, -0.02, 0.22), 37.0),
        # Close-up 1: all 4 deck chairs + parasol
        (os.path.join(out_scr, "bw_close_left.png"), 1280, 720,
         (-0.62, -1.62, 0.88), (-0.62, 0.20, 0.30), 42.0),
        # Close-up 2: full shell tray + buckets & spades macro 3/4 overhead
        (os.path.join(out_scr, "bw_close_shells.png"), 1280, 720,
         (-0.84, -1.32, 0.72), (-0.84, -0.36, 0.06), 44.0),
        # Close-up 3: surfboards + rolled towels + life ring + rope rail
        (os.path.join(out_scr, "bw_close_right.png"), 1280, 720,
         (0.62, -1.65, 0.86), (0.60, 0.00, 0.24), 42.0),
    ]
    for path, rx, ry, loc, tgt, lens in shots:
        sc.render.resolution_x = rx
        sc.render.resolution_y = ry
        sc.camera = add_cam(os.path.basename(path), loc, tgt, lens=lens)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print("[preview] saved:", path)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        _verify_all()
    if "--preview" in sys.argv:
        _run_preview()
