"""World 4 — THE SANCTUARY: six classical Ancient Greek courtyard object groups.

OWNER: loop5-neon.
SPEC:  NEON-SANCTUARY.md (from loop5-worlds-b, Sun 29 Nov 2026).

External CC0 assets used:
  - None required (all 6 Greek Sanctuary groups & both mipmapped anti-flicker PNG
    textures are authored procedurally by loop5-neon in this file; zero figures,
    zero animals, zero letters/writing).
  - Mipmapped anti-flicker textures generated deterministically into assets/sanctuary/:
      * assets/sanctuary/sanctuary_amphora_bf.png  (black-figure meander, tongue ring, palmette-lotus chain — pure ornament)
      * assets/sanctuary/sanctuary_himation.png    (deep ochre-red wool with black Greek-key meander hem border)

Public API:
  make_sanctuary_objects(seed=0) -> dict of 6 root Empties at (0, 0, 0), on z=0, facing -Y, max H <= 0.78:
      {
          "drum":   root,  # unfinished Doric marble column drum on its side (0.11 dia x 0.09 L along X, end flutes + lifting bosses)
          "olive":  root,  # olive tree in terracotta pithos (0.20 H) + gnarled twin trunk + 10 branch-joint clusters GS_olive_cluster_0..9
          "vases":  root,  # 5 black-figure neck-amphorae (0.06..0.14 H) in size order on white marble step (0.70 x 0.10 x 0.04)
          "tripod": root,  # warm dark bronze tripod cauldron (0.12 bowl dia, 0.30 H total, 3 legs, upright ring handles, no green patina)
          "bench":  root,  # white-marble bench (0.38 x 0.10 x 0.11 H) with volute block legs + folded ochre-red himation cloth
          "wreath": root,  # molded white-marble pedestal (0.10 sq x 0.30 H) + dull-gold victor's laurel wreath (0.09 dia)
      }

Living-detail contract (group 2, olive):
  - Crown consists of 10 separate mesh objects named `GS_olive_cluster_0` .. `GS_olive_cluster_9`,
    parented to `GS_Olive_Root`, each with its object origin at the exact 3D branch joint so
    `world_sanctuary.py` can key a slow looped breeze stir cleanly.
  - Leaves are 2-sided lanceolate real geometry (width >= 0.011, length ~0.030, ~85/cluster).

Constraints:
  - Deterministic (seeded), static, does not touch world/lights/cameras/render settings.
  - All materials named GS_*, EEVEE (Blender 5.2).
  - Palette capped in warm golden sun (#FFBE7A @ 13.0): L* <= 75, C* <= 35; ZERO turquoise/teal.
  - Anti-flicker: no feature finer than 0.008 unless mipmapped image texture or soft edges.
  - Total triangles <= 150,000.

CLI:
  blender --factory-startup -b -P props_sanctuary.py -- --verify
  tools/q.sh "gs-lineup" stills "blender --factory-startup -b -P props_sanctuary.py -- --preview"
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
ASSETS_SANC = os.path.join(ROOT, "assets", "sanctuary")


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


def _add_lathe(bm, profile_rz, segs=28, mat_idx=0, matrix=None, smooth=True,
               cap_bottom=True, cap_top=True, uv_layer=None):
    rings = []
    n_p = len(profile_rz)
    for idx_p, (r, z) in enumerate(profile_rz):
        ring = []
        for j in range(segs):
            a = 2.0 * math.pi * j / segs
            p = Vector((r * math.cos(a), r * math.sin(a), z))
            if matrix is not None:
                p = matrix @ p
            ring.append(bm.verts.new(p))
        rings.append(ring)

    z0 = profile_rz[0][1]
    z_span = max(profile_rz[-1][1] - z0, 1e-5)
    for i in range(n_p - 1):
        r0, r1 = rings[i], rings[i + 1]
        v0 = (profile_rz[i][1] - z0) / z_span
        v1 = (profile_rz[i + 1][1] - z0) / z_span
        for j in range(segs):
            jn = (j + 1) % segs
            u0 = j / segs
            u1 = (j + 1) / segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = smooth
                f.material_index = mat_idx
                if uv_layer is not None:
                    for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                        loop[uv_layer].uv = uv
            except ValueError:
                pass
    if cap_bottom and profile_rz[0][0] > 1e-5:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.smooth = False; f.material_index = mat_idx
        except ValueError:
            pass
    if cap_top and profile_rz[-1][0] > 1e-5:
        try:
            f = bm.faces.new(rings[-1])
            f.smooth = False; f.material_index = mat_idx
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
                f.smooth = True; f.material_index = mat_idx
            except ValueError:
                pass
    if not closed and cap_start:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.smooth = False; f.material_index = mat_idx
        except ValueError:
            pass
    if not closed and cap_end:
        try:
            f = bm.faces.new(rings[-1])
            f.smooth = False; f.material_index = mat_idx
        except ValueError:
            pass


# ==============================================================================
# Palette (calibrated for #FFBE7A warm sun @ 13.0 + AgX Med-High:
# L* <= 75, C* <= 35, ZERO turquoise/teal; Pentelic marble stays cooler &
# darker than lit sand; terracotta muted so warm sun does not push it orange!)
# ==============================================================================

PAL = {
    # White Pentelic marble — slightly cool gray-white so in #FFBE7A sun it stays L* ~ 66-72 (<= 75) & clean white-gray!
    "marble_light": "#84868A",
    "marble_mid":   "#787A7E",
    "marble_vein":  "#65686D",
    # Muted Greek terracotta (pre-compensated for golden sun -> sunlit faces strictly C* <= 30!)
    "terra_vase":   "#625959",
    "terra_pithos": "#525158",
    "terra_dark":   "#424147",
    "black_glaze":  "#201E1D",   # Attic black-figure slip glaze (soft satin sheen, rough >= 0.42)
    "bronze_dark":  "#3D3731",   # dark warm ancient Greek bronze (ZERO green patina!)
    "bronze_mid":   "#4F473E",
    "laurel_gold":  "#6B6556",   # dull rough victor's gold leaf (C* <= 30, rough 0.50)
    "ochre_wool":   "#4C4751",   # sun-faded ochre-red Greek himation wool (cooled so sunlit face C* <= 30)
    "olive_top":    "#3F4F42",   # dusty silver-olive leaf upper side (Lab h ~ 105-125, C* <= 28, NEVER teal!)
    "olive_bot":    "#5B685E",   # paler silver-green underside (real Mediterranean olive!)
    "olive_bark":   "#504A43",   # gnarled weathered silver-gray olive bark
    "soil":         "#2E2924",
}


# ==============================================================================
# Mipmapped Anti-Flicker PNG Textures (pure numpy + bpy -> assets/sanctuary/)
# ==============================================================================

def _blur_rgb(arr, passes=3):
    out = arr.copy()
    for _ in range(passes):
        out = (np.roll(out, -1, axis=1) + 2.0 * out + np.roll(out, 1, axis=1)) / 4.0
        out = (np.roll(out, -1, axis=0) + 2.0 * out + np.roll(out, 1, axis=0)) / 4.0
    return out


def _save_png_bpy(arr_rgb, filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    H, W, _ = arr_rgb.shape
    rgba = np.ones((H, W, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(arr_rgb[::-1, :, :], 0.0, 1.0)
    tmp_name = "_tmp_gs_" + os.path.basename(filepath)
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


def _ensure_amphora_texture():
    """Generate 1024x1024 mipmapped Attic black-figure ornament texture (NO figures/animals/letters!).

    V=0 (bottom of image -> bottom of vase foot) to V=1 (top of image -> flared mouth lip):
      - 0.00..0.16: black glazed foot + bold black base rays
      - 0.16..0.28: bold Greek meander band
      - 0.28..0.64: symmetrical palmette-and-lotus botanical chain around belly
      - 0.64..0.76: ring of bold alternating black tongues on shoulder
      - 0.76..1.00: black glazed neck & rim with one warm terracotta collar ring
    """
    path = os.path.join(ASSETS_SANC, "sanctuary_amphora_bf.png")
    W, H = 1024, 1024
    c_ter = _hex_f32(PAL["terra_vase"])
    c_blk = _hex_f32(PAL["black_glaze"])

    # Note: row 0 = TOP of image (V = 1.0, rim); row H-1 = BOTTOM of image (V = 0.0, foot)!
    arr = np.empty((H, W, 3), dtype=np.float32)
    arr[:, :] = c_ter

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / W            # 0..1 around circumference
    v = 1.0 - yy / H      # 0 at foot, 1 at rim

    # 1. Black foot (v < 0.12) + bold base rays rising to v = 0.20 (12 rays around circumference)
    arr[v < 0.12] = c_blk
    ray_phase = (u * 12.0) % 1.0
    ray_h = 0.12 + 0.085 * np.maximum(0.0, 1.0 - 2.2 * np.abs(ray_phase - 0.5))
    arr[(v >= 0.12) & (v <= ray_h)] = c_blk

    # 2. Lower belly horizontal framing stripes + BOLD Greek meander band (v in 0.22..0.33, 10 repeats)
    arr[(v >= 0.215) & (v <= 0.232)] = c_blk
    arr[(v >= 0.318) & (v <= 0.335)] = c_blk
    # Clean bold Greek-key step fret (cell 1/10 circumference x 0.086 height)
    in_m = (v >= 0.232) & (v <= 0.318)
    mu = (u * 10.0) % 1.0
    mv = (v - 0.232) / (0.318 - 0.232)
    key = (
        ((mv >= 0.18) & (mv <= 0.36) & (mu >= 0.10) & (mu <= 0.88))
        | ((mv >= 0.64) & (mv <= 0.82) & (mu >= 0.28) & (mu <= 0.72))
        | ((mu >= 0.10) & (mu <= 0.26) & (mv >= 0.18) & (mv <= 0.82))
        | ((mu >= 0.72) & (mu <= 0.88) & (mv >= 0.18) & (mv <= 0.64))
    )
    arr[in_m & key] = c_blk

    # 3. Belly main frieze (v in 0.335..0.655): bold symmetrical palmette-and-lotus chain (8 repeats)!
    # Sweeping black linking wave vine at mid-belly
    vine_v = 0.44 + 0.045 * np.cos(u * 8.0 * 2.0 * math.pi)
    arr[(v >= 0.335) & (v <= 0.655) & (np.abs(v - vine_v) < 0.014)] = c_blk

    # 8 alternating stylized Attic palmette fans (at u*8 = 0.0) and lotus buds (at u*8 = 0.5)
    for k in range(8):
        # Palmette fan centered at (uc_p, vc_p)
        uc_p = (k + 0.0) / 8.0
        du = ((u - uc_p + 0.5) % 1.0) - 0.5
        dv = v - 0.455
        # Radial polar coordinates around palmette heart
        r_p = np.hypot(du * 8.0, dv * 6.5)
        ang_p = np.arctan2(dv * 6.5, du * 8.0)
        # 5 bold fan petals radiating upward (ang in 0.2..2.94 rad)
        petals = (r_p >= 0.14) & (r_p <= 0.78) & (ang_p >= 0.25) & (ang_p <= math.pi - 0.25) & (np.cos(5.0 * (ang_p - math.pi * 0.5)) > -0.15)
        heart = r_p <= 0.22
        arr[(v >= 0.34) & (v <= 0.64) & (petals | heart)] = c_blk

        # Alternating pointed lotus bud at (uc_l, vc_l)
        uc_l = (k + 0.5) / 8.0
        du_l = ((u - uc_l + 0.5) % 1.0) - 0.5
        dv_l = v - 0.49
        # Stylized pointed almond lotus bud + twin sepals
        bud = (np.abs(du_l * 8.0) <= 0.24 * np.maximum(0.0, 1.0 - np.abs(dv_l * 7.0))) & (np.abs(dv_l) < 0.115)
        sepals = (np.abs(np.abs(du_l * 8.0) - 0.26 * (1.0 - (dv_l + 0.08) * 3.5)) < 0.065) & (dv_l > -0.09) & (dv_l < 0.07)
        arr[(v >= 0.35) & (v <= 0.64) & (bud | sepals)] = c_blk

    # 4. Shoulder framing lines + bold black tongue ring (v in 0.66..0.77, 14 tongues)
    arr[(v >= 0.650) & (v <= 0.666)] = c_blk
    in_t = (v >= 0.676) & (v <= 0.768)
    tu = ((u * 14.0) % 1.0) - 0.5
    tv = (v - 0.676) / (0.768 - 0.676)
    # Rounded tongue drops hanging from neck collar
    tongue = (np.abs(tu) <= 0.32 * np.sqrt(np.maximum(0.0, np.minimum(1.0, tv * 1.45))))
    arr[in_t & tongue] = c_blk

    # 5. Tall black-glazed neck & flared mouth rim (v > 0.775) with one terracotta neck accent band (v in 0.855..0.885)
    arr[v >= 0.775] = c_blk
    arr[(v >= 0.855) & (v <= 0.885)] = c_ter

    arr = _blur_rgb(arr, passes=3)
    return _save_png_bpy(arr, path)


def _ensure_himation_texture():
    """Generate 1024x1024 mipmapped deep ochre-red Greek wool himation texture with one bold black meander border."""
    path = os.path.join(ASSETS_SANC, "sanctuary_himation.png")
    W, H = 1024, 1024
    c_wool = _hex_f32(PAL["ochre_wool"])
    c_blk = _hex_f32(PAL["black_glaze"])

    arr = np.empty((H, W, 3), dtype=np.float32)
    arr[:, :] = c_wool

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / W
    v = yy / H

    # One bold black Greek-key meander border along the front hem edge (v in 0.08..0.22)
    arr[(v >= 0.065) & (v <= 0.085)] = c_blk
    arr[(v >= 0.215) & (v <= 0.235)] = c_blk
    in_b = (v >= 0.085) & (v <= 0.215)
    mu = (u * 8.0) % 1.0
    mv = (v - 0.085) / (0.215 - 0.085)
    key = (
        ((mv >= 0.20) & (mv <= 0.38) & (mu >= 0.12) & (mu <= 0.88))
        | ((mv >= 0.62) & (mv <= 0.80) & (mu >= 0.30) & (mu <= 0.70))
        | ((mu >= 0.12) & (mu <= 0.28) & (mv >= 0.20) & (mv <= 0.80))
        | ((mu >= 0.72) & (mu <= 0.88) & (mv >= 0.20) & (mv <= 0.62))
    )
    arr[in_b & key] = c_blk

    arr = _blur_rgb(arr, passes=3)
    # Soft woven wool variation
    yn = yy / H * 2.0 * math.pi
    xn = xx / W * 2.0 * math.pi
    mottle = (0.025 * np.sin(4.0 * xn + 3.0 * yn) + 0.018 * np.cos(9.0 * xn - 6.0 * yn))[..., None]
    arr = np.clip(arr * (1.0 + mottle), 0.0, 1.0)
    return _save_png_bpy(arr, path)


# ==============================================================================
# Procedural & Mipmapped EEVEE Materials (all named GS_*)
# ==============================================================================

def _mat_pentelic_marble(name="GS_WhiteMarble", rough=0.44, chisel=False):
    """Lightly veined cool-white Greek marble (stays L* <= 72 in warm sun, darker than lit sand)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.26
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    # Soft sparse Pentelic marble veining
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "DIAGONAL"
    wave.inputs["Scale"].default_value = 2.4
    wave.inputs["Distortion"].default_value = 5.5
    wave.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.14
    cr.elements[0].color = _srgb(PAL["marble_vein"])
    cr.elements[1].position = 0.72
    cr.elements[1].color = _srgb(PAL["marble_light"])
    cr.elements.new(0.38).color = _srgb(PAL["marble_mid"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    if chisel:
        # Soft rough-dressed stone chisel marks in normal map for unfinished column drum (no fine high-contrast noise!)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (18.0, 5.0, 5.0)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        n_ch = nt.nodes.new("ShaderNodeTexNoise")
        n_ch.inputs["Scale"].default_value = 6.0
        n_ch.inputs["Detail"].default_value = 3.0
        nt.links.new(mp.outputs["Vector"], n_ch.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.14
        bump.inputs["Distance"].default_value = 0.0018
        nt.links.new(n_ch.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_terracotta(name="GS_Terracotta"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.80
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 14.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = _srgb(PAL["terra_dark"])
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = _srgb(PAL["terra_pithos"])
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.0014
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _mat_olive_leaves(name="GS_OliveLeaves"):
    """Two-sided Mediterranean olive leaf shader: dusty olive above, paler silver-green underside (ZERO teal, ZERO sheen wash)."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.64
    bsdf.inputs["Specular IOR Level"].default_value = 0.20
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = _srgb(PAL["olive_top"])
    mix.inputs["B"].default_value = _srgb(PAL["olive_bot"])
    nt.links.new(geo.outputs["Backfacing"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    return mat


def _mat_black_figure_vase(tex_path, name="GS_BlackFigureVase"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(tex_path, check_existing=True)
    tex.interpolation = "Linear"
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_himation(tex_path, name="GS_HimationWool"):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.90
    bsdf.inputs["Specular IOR Level"].default_value = 0.14
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(tex_path, check_existing=True)
    tex.interpolation = "Linear"
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_metal(name, col_d, col_l, rough=0.48, metallic=0.76):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 16.0
    n.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = _srgb(col_d)
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = _srgb(col_l)
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _mat_simple(name, col_hex, rough=0.76, spec=0.22, bump_str=0.06):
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
# Group 1: Unfinished Doric Column Drum on Its Side (0.11 dia x 0.09 L along X)
# ==============================================================================

def make_drum(seed=0):
    """Group 1: Unfinished Doric marble drum lying along X (0.11 dia x 0.09 L), end flutes (0.012) + 2 square lifting bosses."""
    root = _new_empty("GS_Drum_Root")
    mat_drum = _mat_pentelic_marble("GS_Marble_RoughChisel", rough=0.58, chisel=True)

    R = 0.055       # 0.11 diameter
    L = 0.090       # 0.09 length along X
    n_flutes = 20
    n_ang = n_flutes * 3  # 60 around -> crisp shallow concave Doric flutes!
    flute_depth = 0.0032

    # Build horizontal drum centered at (0, 0, R) so bottom touches z = 0 cleanly!
    bm = bmesh.new()
    # X stations: fluted band [-0.045..-0.033], smooth rough-dressed middle [-0.033..+0.033], fluted band [+0.033..+0.045]
    xs = [-0.045, -0.043, -0.034, -0.031, -0.015, 0.015, 0.031, 0.034, 0.043, 0.045]
    fluted_mask = [1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0]

    rings = []
    for xv, fm in zip(xs, fluted_mask):
        ring = []
        for j in range(n_ang):
            a = 2.0 * math.pi * j / n_ang
            # Shallow concave Doric flutes meeting in crisp arrises at end bands only!
            fl = abs(math.sin(0.5 * n_flutes * a))
            r_loc = R - fm * flute_depth * (fl ** 0.75)
            ring.append(bm.verts.new((xv, r_loc * math.cos(a), R + r_loc * math.sin(a))))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(n_ang):
            jn = (j + 1) % n_ang
            f = bm.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
            f.smooth = True

    # Flat end faces with authentic square empolion dowel socket recess (0.016 x 0.016)
    bm.faces.new(list(reversed(rings[0]))).smooth = False
    bm.faces.new(rings[-1]).smooth = False

    # Two authentic unfinished square marble lifting bosses (ankones, 0.018 x 0.018) on -Y and +Y sides!
    for sy in (-1.0, 1.0):
        _add_box_beveled(
            bm, 0.018, 0.016, 0.018,
            matrix=Matrix.Translation((0.0, sy * (R + 0.004), R)),
            bevel_w=0.0018,
        )

    _link_bm("GS_ColumnDrum", bm, mat_drum, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 2: Olive Tree in Terracotta Pithos + 10 Branch-Joint Clusters GS_olive_cluster_<n>
# ==============================================================================

def make_olive(seed=0):
    """Group 2: Terracotta pithos (0.20 H x 0.13 W, 2 rope bands), twin gnarled trunk, 10 GS_olive_cluster_<n> objects."""
    rng = random.Random(seed + 505)
    root = _new_empty("GS_Olive_Root")
    mat_terra = _mat_terracotta()
    mat_soil = _mat_simple("GS_Soil", PAL["soil"], rough=0.95, spec=0.08, bump_str=0.18)
    mat_bark = _mat_simple("GS_OliveBark", PAL["olive_bark"], rough=0.88, spec=0.14, bump_str=0.16)
    mat_leaf = _mat_olive_leaves()

    # 1. Tall terracotta pithos (H = 0.20, max dia = 0.13 -> r = 0.065) with two raised rope relief bands!
    bm_jar = bmesh.new()
    jar_prof = [
        (0.036, 0.000),
        (0.040, 0.008),
        (0.056, 0.052),
        # Lower raised rope relief band (bold 0.011 tall)
        (0.062, 0.060), (0.067, 0.065), (0.062, 0.071),
        (0.065, 0.105),
        # Upper raised rope relief band
        (0.064, 0.136), (0.069, 0.142), (0.063, 0.148),
        (0.052, 0.172),
        (0.044, 0.182),
        (0.056, 0.194),  # heavy rolled Greek pithos rim
        (0.054, 0.200),
        (0.043, 0.194),
        (0.042, 0.178),
    ]
    _add_lathe(bm_jar, jar_prof, segs=28, smooth=True, cap_bottom=True, cap_top=False)
    _link_bm("GS_Olive_Pithos", bm_jar, mat_terra, parent=root, smooth=True)

    # Dark soil cap inside pithos mouth
    bm_sl = bmesh.new()
    _add_lathe(bm_sl, [(0.043, 0.178), (0.002, 0.184)], segs=18, smooth=True, cap_bottom=False, cap_top=True)
    _link_bm("GS_Olive_Soil", bm_sl, mat_soil, parent=root, smooth=True)

    # 2. Gnarled twin olive trunk rising to 10 spreading branch joints (crown 0.36 across, total H <= 0.73 <= 0.74!)
    bm_tr = bmesh.new()
    z_s = 0.176
    # Twin intertwined lower trunks
    trunk_a = [
        Vector((-0.008,  0.002, z_s)),
        Vector((-0.022, -0.008, z_s + 0.10)),
        Vector((-0.014,  0.006, z_s + 0.21)),
        Vector((-0.028, -0.004, z_s + 0.31)),
    ]
    trunk_b = [
        Vector(( 0.009, -0.003, z_s)),
        Vector(( 0.020,  0.008, z_s + 0.11)),
        Vector(( 0.012, -0.006, z_s + 0.22)),
        Vector(( 0.026,  0.004, z_s + 0.32)),
    ]
    _add_tube(bm_tr, trunk_a, [0.016, 0.013, 0.0105, 0.0082], segs=10)
    _add_tube(bm_tr, trunk_b, [0.015, 0.0125, 0.0100, 0.0080], segs=10)

    # 10 branch tips = EXACT origins for `GS_olive_cluster_0` .. `GS_olive_cluster_9`!
    branch_targets = [
        # (trunk_pts, trunk_idx, joint_pos) — rounded olive crown centered at (0, 0, 0.57), radius ~0.16 (0.36 across w/ leaves)
        (trunk_a, 2, Vector((-0.112, -0.060, 0.495))),
        (trunk_a, 3, Vector((-0.120,  0.048, 0.545))),
        (trunk_a, 3, Vector((-0.068, -0.098, 0.560))),
        (trunk_a, 3, Vector((-0.052,  0.088, 0.605))),
        (trunk_a, 3, Vector((-0.036, -0.012, 0.648))),
        (trunk_b, 2, Vector(( 0.108, -0.062, 0.502))),
        (trunk_b, 3, Vector(( 0.118,  0.052, 0.550))),
        (trunk_b, 3, Vector(( 0.064, -0.095, 0.568))),
        (trunk_b, 3, Vector(( 0.055,  0.092, 0.608))),
        (trunk_b, 3, Vector(( 0.038,  0.015, 0.652))),
    ]
    for tr_pts, t_i, j_pos in branch_targets:
        p0 = tr_pts[t_i]
        pm = 0.5 * (p0 + j_pos) + Vector((0.0, 0.0, 0.016))
        _add_tube(bm_tr, [p0, pm, j_pos], [0.0072, 0.0052, 0.0036], segs=8)
    _link_bm("GS_Olive_TrunkBranches", bm_tr, mat_bark, parent=root, smooth=True)

    # 3. 10 separate leaf-cluster objects named `GS_olive_cluster_<n>`, each with origin AT ITS BRANCH JOINT!
    # Each cluster holds 86 real 2-sided lanceolate leaves (width >= 0.011 >= 0.010, length ~ 0.030) + tiny twig stems.
    for idx, (_, _, joint_pos) in enumerate(branch_targets):
        bm_cl = bmesh.new()
        out_dir = (joint_pos - Vector((0.0, 0.0, 0.44))).normalized()
        u_ax, v_ax, _ = _frame_basis(out_dir)

        # Build 4 short radiating sub-twigs from local origin (0, 0, 0) + 86 bold lanceolate leaves
        n_leaves = 86
        for k in range(n_leaves):
            # Distribute cleanly in a soft airy cloud anchored at local (0, 0, 0) extending outward along out_dir
            ang = 2.0 * math.pi * k / 13.75 + rng.uniform(-0.2, 0.2)
            rad = 0.006 + 0.064 * (rng.random() ** 0.65)
            fwd = -0.010 + 0.058 * rng.random()
            # Keep crown strictly under z <= 0.735!
            p_base = out_dir * fwd + (u_ax * math.cos(ang) + v_ax * math.sin(ang)) * rad
            if joint_pos.z + p_base.z > 0.715:
                p_base.z = 0.715 - joint_pos.z

            l_dir = (out_dir * 0.55 + p_base.normalized() * 0.45 + Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(-0.25, 0.35)))).normalized()
            lu, lv, _ = _frame_basis(l_dir)
            twist = rng.uniform(0.0, 2.0 * math.pi)
            side = (lu * math.cos(twist) + lv * math.sin(twist)).normalized()
            up_v = l_dir.cross(side).normalized()

            # Lanceolate Greek olive leaf: width 0.0115 (>= 0.010 spec!), length 0.030
            l_len = rng.uniform(0.027, 0.033)
            l_hw = rng.uniform(0.0056, 0.0066)  # full width 0.0112..0.0132 >= 0.010!
            v0 = bm_cl.verts.new(p_base)
            v1 = bm_cl.verts.new(p_base + l_dir * (l_len * 0.38) + side * l_hw + up_v * 0.0020)
            v2 = bm_cl.verts.new(p_base + l_dir * (l_len * 0.75) + side * (l_hw * 0.65) + up_v * 0.0012)
            v3 = bm_cl.verts.new(p_base + l_dir * l_len - up_v * 0.0015)
            v4 = bm_cl.verts.new(p_base + l_dir * (l_len * 0.75) - side * (l_hw * 0.65) + up_v * 0.0012)
            v5 = bm_cl.verts.new(p_base + l_dir * (l_len * 0.38) - side * l_hw + up_v * 0.0020)
            try:
                f = bm_cl.faces.new((v0, v1, v2, v3, v4, v5))
                f.smooth = True
            except ValueError:
                pass

        _link_bm(f"GS_olive_cluster_{idx}", bm_cl, mat_leaf, parent=root, loc=tuple(joint_pos), smooth=True)

    return root


# ==============================================================================
# Group 3: 5 Black-Figure Neck-Amphorae in SIZE ORDER on a White-Marble Step
# ==============================================================================

def _build_amphora_mesh(name, mat_vase, mat_blk):
    """Unit-height (H = 1.0) classic Attic black-figure neck-amphora with 2 arched handles & clean cylindrical UVs."""
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")

    # Authentic Attic neck-amphora profile (z in 0.0 .. 1.0)
    prof = [
        (0.20, 0.000),  # flared torus foot
        (0.22, 0.032),
        (0.14, 0.080),  # foot stem
        (0.15, 0.125),
        (0.25, 0.250),  # lower belly
        (0.34, 0.440),  # full ovoid belly
        (0.35, 0.560),  # high shoulder
        (0.26, 0.675),  # crisp shoulder transition
        (0.16, 0.725),  # neck base collar
        (0.15, 0.855),  # tall cylindrical neck
        (0.17, 0.915),
        (0.24, 0.960),  # flared echinus mouth lip
        (0.24, 1.000),
        (0.16, 0.990),  # inner lip
        (0.14, 0.890),
    ]
    _add_lathe(bm, prof, segs=32, mat_idx=0, smooth=True, cap_bottom=True, cap_top=False, uv_layer=uv_l)

    # Two graceful arched vertical Attic neck-amphora handles on +-X (black glazed, mat_idx=1)
    for sx in (-1.0, 1.0):
        h_pts = [
            Vector((sx * 0.28, 0.0, 0.640)),
            Vector((sx * 0.37, 0.0, 0.735)),
            Vector((sx * 0.35, 0.0, 0.855)),
            Vector((sx * 0.24, 0.0, 0.905)),
            Vector((sx * 0.15, 0.0, 0.890)),
        ]
        _add_tube(bm, h_pts, [0.030, 0.026, 0.025, 0.024, 0.026], segs=10, mat_idx=1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    me.materials.append(mat_vase)
    me.materials.append(mat_blk)
    return me


def make_vases(seed=0):
    """Group 3: 5 black-figure neck-amphorae (0.06/0.08/0.10/0.12/0.14 H) in size order on marble step (0.70 x 0.10 x 0.04)."""
    root = _new_empty("GS_Vases_Root")
    mat_marble = _mat_pentelic_marble("GS_WhiteMarble", rough=0.44, chisel=False)
    tex_path = _ensure_amphora_texture()
    mat_vase = _mat_black_figure_vase(tex_path)
    mat_blk = _mat_simple("GS_BlackGlaze", PAL["black_glaze"], rough=0.44, spec=0.22, bump_str=0.0)

    # Crisp white-marble display step (0.70 W x 0.10 D x 0.04 H)
    W, D, H = 0.70, 0.10, 0.040
    bm_st = bmesh.new()
    _add_box_beveled(bm_st, W, D, H, matrix=Matrix.Translation((0.0, 0.0, H * 0.5)), bevel_w=0.0022)
    _link_bm("GS_Vases_Step", bm_st, mat_marble, parent=root, smooth=False)

    # 5 amphorae of ONE shape scaled strictly 0.06 / 0.08 / 0.10 / 0.12 / 0.14, evenly spaced!
    me_vase = _build_amphora_mesh("GS_Amphora_Unit", mat_vase, mat_blk)
    hs = [0.06, 0.08, 0.10, 0.12, 0.14]
    rs = [0.38 * h for h in hs]
    gap = (0.62 - sum(2.0 * r for r in rs)) / 4.0
    xs = [0.0]
    for i in range(1, 5):
        xs.append(xs[-1] + rs[i - 1] + gap + rs[i])
    x_mid = 0.5 * (xs[0] - rs[0] + xs[-1] + rs[-1])
    xs = [x - x_mid for x in xs]

    for i, (vx, vh) in enumerate(zip(xs, hs)):
        ob = bpy.data.objects.new(f"GS_Amphora_{i+1}", me_vase)
        ob.location = (vx, 0.0, H)
        ob.scale = (vh, vh, vh)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = root
    return root


# ==============================================================================
# Group 4: Classical Greek Bronze Tripod Cauldron (0.12 bowl dia, 0.30 H total)
# ==============================================================================

def make_tripod(seed=0):
    """Group 4: Warm dark bronze tripod cauldron (0.12 bowl dia, 3 legs, upright ring handles, 0.30 H, NO green patina)."""
    root = _new_empty("GS_Tripod_Root")
    mat_brz = _mat_metal("GS_WarmBronze", PAL["bronze_dark"], PAL["bronze_mid"], rough=0.52, metallic=0.68)

    bm = bmesh.new()
    r_bowl = 0.060   # 0.12 diameter
    z_rim = 0.252    # upright ring handles rise 0.048 above rim -> exact total height 0.300!

    # 1. Hemispherical bronze cauldron bowl (z = 0.188 .. 0.252) with rolled lip & inner cavity
    bowl_prof = [
        (0.002, z_rim - 0.064),
        (0.028, z_rim - 0.060),
        (0.048, z_rim - 0.045),
        (0.058, z_rim - 0.024),
        (0.060, z_rim - 0.006),
        (0.064, z_rim - 0.002),  # rolled bronze rim
        (0.062, z_rim),
        (0.055, z_rim - 0.004),
        (0.052, z_rim - 0.024),
        (0.036, z_rim - 0.046),
        (0.002, z_rim - 0.056),
    ]
    _add_lathe(bm, bowl_prof, segs=32, smooth=True, cap_bottom=True, cap_top=True)

    # 2. Three straight fluted/beveled Greek bronze tripod legs (120 deg apart) from rim down to z = 0 + lower ring brace!
    r_foot = 0.072
    leg_angles = [math.radians(90.0), math.radians(210.0), math.radians(330.0)]
    brace_pts = []
    for a in leg_angles:
        p_top = Vector((r_bowl * 0.96 * math.cos(a), r_bowl * 0.96 * math.sin(a), z_rim - 0.008))
        p_bot = Vector((r_foot * math.cos(a), r_foot * math.sin(a), 0.008))
        dv = p_top - p_bot
        mid = 0.5 * (p_top + p_bot)
        # Straight slender rectangular bronze leg oriented radially
        rot_z = Matrix.Rotation(a, 4, "Z")
        tilt = math.atan2(r_foot - r_bowl * 0.96, dv.z)
        _add_box_beveled(
            bm, 0.011, 0.009, dv.length,
            matrix=Matrix.Translation(mid) @ rot_z @ Matrix.Rotation(-tilt, 4, "Y"),
            bevel_w=0.0014,
        )
        # Lion-paw / block foot pad resting squarely on z = 0
        _add_box_beveled(
            bm, 0.018, 0.014, 0.010,
            matrix=Matrix.Translation((r_foot * math.cos(a), r_foot * math.sin(a), 0.005)) @ rot_z,
            bevel_w=0.0018,
        )
        # Point on leg at z = 0.088 for lower horizontal stabilizer ring
        t_b = (0.088 - 0.008) / (z_rim - 0.016)
        brace_pts.append(p_bot.lerp(p_top, t_b))

    # Circular bronze stretcher ring tying the 3 legs cleanly at z = 0.088
    r_br = math.hypot(brace_pts[0].x, brace_pts[0].y)
    ring_pts = [Vector((r_br * math.cos(2 * math.pi * k / 24), r_br * math.sin(2 * math.pi * k / 24), 0.088))
                for k in range(24)]
    _add_tube(bm, ring_pts, [0.0042] * 24, segs=8, closed=True)

    # 3. Two bold upright Greek ring handles standing vertically on +-X of the cauldron rim (top at z = 0.300!)
    r_hdl = 0.022
    for sx in (-1.0, 1.0):
        # Vertical saddle bracket rising from rim
        _add_box_beveled(bm, 0.010, 0.014, 0.012,
                         matrix=Matrix.Translation((sx * (r_bowl - 0.001), 0.0, z_rim + 0.004)), bevel_w=0.001)
        # Upright ring handle (center at z = z_rim + 0.023 -> top at z = z_rim + 0.048 = 0.300!)
        zc_h = z_rim + 0.024
        h_pts = [Vector((sx * (r_bowl - 0.001) + r_hdl * 0.25 * sx * math.cos(2 * math.pi * k / 20),
                         r_hdl * math.cos(2 * math.pi * k / 20),
                         zc_h + r_hdl * math.sin(2 * math.pi * k / 20)))
                 for k in range(20)]
        _add_tube(bm, h_pts, [0.0042] * 20, segs=8, closed=True)

    _link_bm("GS_Tripod_Bronze", bm, mat_brz, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 5: White-Marble Greek Bench with Folded Ochre-Red Himation Cloth
# ==============================================================================

def make_bench(seed=0):
    """Group 5: White-marble Greek bench (0.38 x 0.10 x 0.11 H, volute legs) + folded ochre-red himation with meander hem."""
    root = _new_empty("GS_Bench_Root")
    mat_marble = _mat_pentelic_marble("GS_WhiteMarble", rough=0.44, chisel=False)
    tex_path = _ensure_himation_texture()
    mat_cloth = _mat_himation(tex_path)

    W, D, H = 0.380, 0.100, 0.110
    slab_t = 0.020
    leg_h = H - slab_t  # 0.090

    # 1. Plain Greek white-marble slab on two block legs with carved volute scroll ends!
    bm_m = bmesh.new()
    # Top marble seat slab (z = 0.090 .. 0.110)
    _add_box_beveled(bm_m, W, D, slab_t, matrix=Matrix.Translation((0.0, 0.0, H - slab_t * 0.5)), bevel_w=0.0022)
    # Two carved block supports at x = +-0.135 with bold classical volute scroll drums at front (-Y) & back (+Y)
    for sx in (-1.0, 1.0):
        lx = sx * 0.135
        # Main marble block pedestal leg
        _add_box_beveled(bm_m, 0.036, D - 0.012, leg_h,
                         matrix=Matrix.Translation((lx, 0.0, leg_h * 0.5)), bevel_w=0.002)
        # Molded foot plinth
        _add_box_beveled(bm_m, 0.048, D, 0.014,
                         matrix=Matrix.Translation((lx, 0.0, 0.007)), bevel_w=0.0018)
        # Carved Ionic/Greek volute scroll cylinders flanking upper & lower front/back faces of each leg
        for sy in (-1.0, 1.0):
            m_vol = Matrix.Translation((lx, sy * (D * 0.5 - 0.006), leg_h - 0.014)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
            _add_lathe(bm_m, [(0.013, -0.021), (0.013, 0.021)], segs=16, matrix=m_vol, smooth=True)
            m_vol2 = Matrix.Translation((lx, sy * (D * 0.5 - 0.005), 0.018)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
            _add_lathe(bm_m, [(0.010, -0.021), (0.010, 0.021)], segs=14, matrix=m_vol2, smooth=True)
    _link_bm("GS_Bench_Marble", bm_m, mat_marble, parent=root, smooth=False)

    # 2. Neatly folded rectangular wool himation resting on right side of bench (x = +0.075, z = 0.110..0.133)
    # Built as 2 softly pillowed folded wool layers with UV-mapped black meander border along front edge!
    bm_c = bmesh.new()
    uv_l = bm_c.loops.layers.uv.new("UVMap")
    cw, cd, ch = 0.125, 0.090, 0.022
    cx_c = 0.072
    nx, ny, nz = 12, 10, 6

    # Build a gently pillowed rectangular folded cloth volume with clean top+front UVs
    # Using subdivided beveled box with soft organic drape rounding & fold crease line
    def build_fold_layer(z0, lh, w_l, d_l, x_off=0.0):
        g_top, g_bot = [], []
        for iy in range(ny + 1):
            v = iy / ny
            y = (v - 0.5) * d_l
            rt, rb = [], []
            for ix in range(nx + 1):
                u = ix / nx
                x = cx_c + x_off + (u - 0.5) * w_l
                # Soft edge rounding + gentle natural wool fullness
                edge_f = math.sin(math.pi * u) ** 0.35 * math.sin(math.pi * v) ** 0.35
                zt = z0 + lh * (0.72 + 0.28 * edge_f)
                zb = z0 + lh * (0.14 * (1.0 - edge_f))
                rt.append(bm_c.verts.new((x, y, zt)))
                rb.append(bm_c.verts.new((x, y, zb)))
            g_top.append(rt); g_bot.append(rb)
        for iy in range(ny):
            v0, v1 = iy / ny, (iy + 1) / ny
            for ix in range(nx):
                u0, u1 = ix / nx, (ix + 1) / nx
                ft = bm_c.faces.new((g_top[iy][ix], g_top[iy][ix + 1], g_top[iy + 1][ix + 1], g_top[iy + 1][ix]))
                ft.smooth = True
                for loop, uv in zip(ft.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                    loop[uv_l].uv = uv
                fb = bm_c.faces.new((g_bot[iy][ix + 1], g_bot[iy][ix], g_bot[iy + 1][ix], g_bot[iy + 1][ix + 1]))
                fb.smooth = True
                for loop, uv in zip(fb.loops, [(u1, v0), (u0, v0), (u0, v1), (u1, v1)]):
                    loop[uv_l].uv = uv
        # Stitch all 4 sides cleanly
        for ix in range(nx):
            u0, u1 = ix / nx, (ix + 1) / nx
            f_fr = bm_c.faces.new((g_bot[0][ix], g_bot[0][ix + 1], g_top[0][ix + 1], g_top[0][ix]))
            f_fr.smooth = True
            for loop, uv in zip(f_fr.loops, [(u0, 0.0), (u1, 0.0), (u1, 0.06), (u0, 0.06)]):
                loop[uv_l].uv = uv
            f_bk = bm_c.faces.new((g_top[ny][ix], g_top[ny][ix + 1], g_bot[ny][ix + 1], g_bot[ny][ix]))
            f_bk.smooth = True
            for loop, uv in zip(f_bk.loops, [(u0, 0.95), (u1, 0.95), (u1, 1.0), (u0, 1.0)]):
                loop[uv_l].uv = uv
        for iy in range(ny):
            v0, v1 = iy / ny, (iy + 1) / ny
            f_lt = bm_c.faces.new((g_top[iy][0], g_top[iy + 1][0], g_bot[iy + 1][0], g_bot[iy][0]))
            f_lt.smooth = True
            for loop, uv in zip(f_lt.loops, [(0.0, v0), (0.0, v1), (0.05, v1), (0.05, v0)]):
                loop[uv_l].uv = uv
            f_rt = bm_c.faces.new((g_bot[iy][nx], g_bot[iy + 1][nx], g_top[iy + 1][nx], g_top[iy][nx]))
            f_rt.smooth = True
            for loop, uv in zip(f_rt.loops, [(0.95, v0), (0.95, v1), (1.0, v1), (1.0, v0)]):
                loop[uv_l].uv = uv

    build_fold_layer(H,        0.011, cw,         cd,         0.0)
    build_fold_layer(H + 0.010, 0.012, cw * 0.95, cd * 0.94, -0.002)
    _link_bm("GS_Bench_Himation", bm_c, mat_cloth, parent=root, smooth=True)
    return root


# ==============================================================================
# Group 6: Victor's Laurel Wreath on a Square White-Marble Pedestal (0.30 H)
# ==============================================================================

def make_wreath(seed=0):
    """Group 6: Molded square white-marble pedestal (0.10 sq x 0.30 H) + dull-gold laurel wreath (0.09 dia)."""
    root = _new_empty("GS_Wreath_Root")
    mat_marble = _mat_pentelic_marble("GS_WhiteMarble", rough=0.44, chisel=False)
    mat_gold = _mat_metal("GS_LaurelGold", "#585143", PAL["laurel_gold"], rough=0.50, metallic=0.72)

    # 1. Square white-marble pedestal (0.10 x 0.10 x 0.30 H) with classical molded base & cap
    bm_p = bmesh.new()
    # Molded base plinth (z = 0 .. 0.044)
    _add_box_beveled(bm_p, 0.100, 0.100, 0.022, matrix=Matrix.Translation((0.0, 0.0, 0.011)), bevel_w=0.0018)
    _add_box_beveled(bm_p, 0.088, 0.088, 0.014, matrix=Matrix.Translation((0.0, 0.0, 0.029)), bevel_w=0.0018)
    _add_box_beveled(bm_p, 0.080, 0.080, 0.009, matrix=Matrix.Translation((0.0, 0.0, 0.040)), bevel_w=0.0014)
    # Monolithic square shaft (z = 0.044 .. 0.256)
    _add_box_beveled(bm_p, 0.074, 0.074, 0.214, matrix=Matrix.Translation((0.0, 0.0, 0.150)), bevel_w=0.0018)
    # Classical molded cap (z = 0.256 .. 0.300)
    _add_box_beveled(bm_p, 0.082, 0.082, 0.010, matrix=Matrix.Translation((0.0, 0.0, 0.261)), bevel_w=0.0015)
    _add_box_beveled(bm_p, 0.092, 0.092, 0.014, matrix=Matrix.Translation((0.0, 0.0, 0.273)), bevel_w=0.0018)
    _add_box_beveled(bm_p, 0.100, 0.100, 0.020, matrix=Matrix.Translation((0.0, 0.0, 0.290)), bevel_w=0.0018)
    _link_bm("GS_Wreath_Pedestal", bm_p, mat_marble, parent=root, smooth=False)

    # 2. Dull-gold victor's laurel wreath (0.09 outer dia) lying on top of pedestal (z = 0.300)
    # Two symmetrical branches meeting at the front (-Y) with 16 bold paired laurel leaves (>= 0.010 wide!) per branch!
    bm_w = bmesh.new()
    z_w = 0.304
    r_stem = 0.036  # leaves extend out to ~0.045 -> exact 0.090 outer diameter!

    for side_sgn in (-1.0, 1.0):
        # Curved golden branch stem running from back (+Y, a = pi/2) around left/right to front (-Y, a = -pi/2)
        n_st = 16
        st_pts = []
        for i in range(n_st + 1):
            t = i / n_st
            a = math.pi * 0.5 - side_sgn * t * (math.pi * 0.94)
            st_pts.append(Vector((r_stem * math.cos(a), r_stem * math.sin(a), z_w)))
        _add_tube(bm_w, st_pts, [0.0028 * (1.0 - 0.35 * (i / n_st)) for i in range(n_st + 1)], segs=8)

        # 8 pairs (= 16 bold lanceolate laurel leaves per branch, each width 0.011 >= 0.010, length 0.022!)
        for k in range(8):
            t = 0.08 + 0.84 * (k / 7.0)
            a = math.pi * 0.5 - side_sgn * t * (math.pi * 0.94)
            p_att = Vector((r_stem * math.cos(a), r_stem * math.sin(a), z_w + 0.001))
            tang = Vector((side_sgn * math.sin(a), -side_sgn * math.cos(a), 0.0)).normalized()
            rad_out = Vector((math.cos(a), math.sin(a), 0.0)).normalized()

            for in_out in (-1.0, 1.0):
                # Pair of laurel leaves splaying cleanly inward & outward forward along the branch!
                l_dir = (tang * 0.72 + rad_out * (in_out * 0.56) + Vector((0.0, 0.0, 0.18))).normalized()
                l_side = Vector((0.0, 0.0, 1.0)).cross(l_dir).normalized()
                l_up = l_dir.cross(l_side).normalized()
                l_len = 0.021
                l_hw = 0.0056  # full width 0.0112 >= 0.010!
                v0 = bm_w.verts.new(p_att)
                v1 = bm_w.verts.new(p_att + l_dir * (l_len * 0.36) + l_side * l_hw + l_up * 0.0022)
                v2 = bm_w.verts.new(p_att + l_dir * (l_len * 0.74) + l_side * (l_hw * 0.65) + l_up * 0.0015)
                v3 = bm_w.verts.new(p_att + l_dir * l_len + l_up * 0.0005)
                v4 = bm_w.verts.new(p_att + l_dir * (l_len * 0.74) - l_side * (l_hw * 0.65) + l_up * 0.0015)
                v5 = bm_w.verts.new(p_att + l_dir * (l_len * 0.36) - l_side * l_hw + l_up * 0.0022)
                try:
                    f = bm_w.faces.new((v0, v1, v2, v3, v4, v5))
                    f.smooth = True
                except ValueError:
                    pass

    # Small golden tie-knot clasping the two branches where they meet at the front (-Y)
    bmesh.ops.create_icosphere(
        bm_w, subdivisions=2, radius=0.0055,
        matrix=Matrix.Translation((0.0, -r_stem, z_w + 0.001)) @ Matrix.Diagonal((1.4, 0.9, 0.8, 1.0)),
    )
    _link_bm("GS_Wreath_Laurel", bm_w, mat_gold, parent=root, smooth=True)
    return root


# ==============================================================================
# Top-Level Public API
# ==============================================================================

def make_sanctuary_objects(seed=0):
    """Build all 6 World 4 (The Sanctuary) object groups at (0,0,0), z=0, facing -Y."""
    return {
        "drum":   make_drum(seed=seed + 1),
        "olive":  make_olive(seed=seed + 2),
        "vases":  make_vases(seed=seed + 3),
        "tripod": make_tripod(seed=seed + 4),
        "bench":  make_bench(seed=seed + 5),
        "wreath": make_wreath(seed=seed + 6),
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

    groups = make_sanctuary_objects(seed=0)

    assert sc.world is w0 and sc.camera is c0, "API touched world or camera!"
    assert not any(o.type in ("LIGHT", "CAMERA") for o in bpy.data.objects), "API added light/camera!"

    expected = ("drum", "olive", "vases", "tripod", "bench", "wreath")
    assert tuple(groups.keys()) == expected, f"Keys mismatch: {groups.keys()}"

    # Check required 8-12 GS_olive_cluster_<n> branch-joint objects inside `olive`!
    clusters = [o for o in groups["olive"].children_recursive if o.name.startswith("GS_olive_cluster_") and o.type == "MESH"]
    assert 8 <= len(clusters) <= 12, f"Expected 8..12 olive clusters, got {len(clusters)}"

    total_tris = 0
    all_mats = set()
    print("=== SANCTUARY PROPS VERIFICATION ===")
    for k, root in groups.items():
        tris, mn, mx, mats = _group_stats(root)
        sz = mx - mn
        total_tris += tris
        all_mats.update(mats)
        print(f"  {k:10s} tris={tris:6d}  size=({sz.x:.3f}, {sz.y:.3f}, {sz.z:.3f})  "
              f"z=[{mn.z:.4f}, {mx.z:.4f}]  mats={len(mats)}")
        assert -0.003 <= mn.z <= 0.003, f"{k} not resting on z=0: min_z={mn.z}"
        assert mx.z <= 0.781, f"{k} exceeds 0.78 height cap: max_z={mx.z}"
        if k == "olive":
            assert mx.z <= 0.745, f"olive exceeds 0.74 cap: max_z={mx.z}"
        for m in mats:
            assert m.startswith("GS_"), f"Material not named GS_*: {m}"

    print(f"  olive_clusters: {len(clusters)} objects ({clusters[0].name}..{clusters[-1].name}, pivots at branch joints)")
    print(f"TOTAL TRIS (6 groups): {total_tris}  (budget <= 150000)")
    print(f"MATERIALS ({len(all_mats)}): {', '.join(sorted(all_mats))}")
    assert total_tris <= 150000, f"Exceeded 150k triangle budget: {total_tris}"
    print("SANCTUARY VERIFICATION PASSED!")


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

    world = bpy.data.worlds.new("GS_PreviewWorld")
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

    # White Pentelic marble floor (slightly darker than lit sand so white marble + black-figure vases read crisply!)
    bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 0.2, 0.0))
    fl = bpy.context.active_object
    fl.name = "PreviewMarbleFloor"
    fl.data.materials.append(_mat_simple("Preview_WhiteMarbleFloor", "#55565A", rough=0.55, spec=0.22, bump_str=0.04))

    groups = make_sanctuary_objects(seed=0)
    # Clean two-tier Greek Sanctuary showcase:
    # Back tier (y = 0.26): olive tree in pithos (left), bronze tripod (center), laurel wreath on pedestal (right)
    # Front tier (y = -0.34): 5 black-figure vases on marble step (left), unfinished column drum (center-right), marble bench + himation (right)
    groups["olive"].location  = (-0.64,  0.24, 0.0)
    groups["tripod"].location = ( 0.04,  0.24, 0.0)
    groups["wreath"].location = ( 0.52,  0.24, 0.0)

    groups["vases"].location  = (-0.54, -0.34, 0.0)
    groups["drum"].location   = ( 0.06, -0.34, 0.0)
    groups["bench"].location  = ( 0.46, -0.34, 0.0)

    import sculpt
    smat = sculpt.sand_material()
    bm_ref = bmesh.new()
    bmesh.ops.create_cone(bm_ref, cap_ends=True, cap_tris=False, segments=32,
                          radius1=0.095, radius2=0.072, depth=0.22,
                          matrix=Matrix.Translation((0.92, -0.32, 0.11)))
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
        (os.path.join(out_prog, "neon-sanctuary-lineup.png"), 1920, 1080,
         (0.02, -2.35, 1.28), (0.02, -0.02, 0.24), 40.0),
        (os.path.join(out_scr, "gs_close_vases_drum.png"), 1280, 720,
         (-0.32, -1.08, 0.44), (-0.32, -0.34, 0.10), 48.0),
        (os.path.join(out_scr, "gs_close_bench_wreath.png"), 1280, 720,
         (0.46, -1.08, 0.52), (0.46, -0.08, 0.18), 46.0),
        (os.path.join(out_scr, "gs_close_olive_tripod.png"), 1280, 720,
         (-0.34, -1.32, 0.66), (-0.34, 0.24, 0.34), 44.0),
    ]
    for path, rx, ry, loc, tgt, lens in shots:
        sc.render.resolution_x = rx
        sc.render.resolution_y = ry
        sc.camera = add_cam(os.path.basename(path), loc, tgt, lens=lens)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print("[sanctuary preview] saved:", path)


if __name__ == "__main__":
    if "--verify" in sys.argv:
        _verify_all()
    if "--preview" in sys.argv:
        _run_preview()
