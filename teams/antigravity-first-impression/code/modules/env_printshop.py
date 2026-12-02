"""
Heritage Printshop Environment & Storytelling Props for "First Impression".
Owned by loop4-agy-c.

Builds collection `ENV_Printshop` (idempotent):
- Heavy 6-plank oiled-oak workbench (Z = 0.000 top surface) with bevels, cleats, apron, legs, lower shelf
- Enclosed heritage printshop architecture: aged brick dado, weathered warm lime plaster walls,
  dark oiled timber floorboards, ceiling beams, and tall multipane industrial window on X = -1.55m
- Custom-built Oak California Job-Case Letterpress Type Cabinet (16 drawers, slightly staggered,
  antique brass cup pulls & ivory label cards) + wall shelf with cast-iron brackets
- Poly Haven CC0 3D props (hanging_industrial_lamp re-tinted vintage dark-green enamel #163222,
  book_encyclopedia_set_01, decorative_book_set_01, ceramic_vase_01, cleaner_tin_01,
  office_notepads, hanging_picture_frame_01)
- Custom foreground bokeh storytelling props strictly OUTSIDE HERO_CLEARANCE:
  * Left foreground: carved wooden display type blocks, brass composing stick with lead sorts,
    steel ink spatula with glossy vermilion ink dab
  * Right foreground: folded cream printshop linen rag, antique brass magnifier loupe
  * Far bench sides: wooden type galley tray, vermilion/Prussian ink tins, antique brass oil can
- Quiet looping ambient life (strictly periodic over LOOP_DURATION_S = 14.0s):
  * Sunlit dust motes drifting lazily on harmonic 3D paths through the window beam
  * Gentle periodic autumn foliage gobo outside the left window casting dappled motion on back wall
"""

import math
import random
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Euler, Matrix

from modules.spec import (
    BENCH,
    HERO_CLEARANCE,
    ROOM,
    PALETTE,
    LOOP_DURATION_S,
    BASE_FPS,
)

COLLECTION_NAME = "ENV_Printshop"
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "polyhaven"
TEX_DIR = ASSETS_DIR / "textures"
MOD_DIR = ASSETS_DIR / "models"


# ---------------------------------------------------------------------------
# UTILITIES
# ---------------------------------------------------------------------------

def _srgb_to_linear_channel(c: float) -> float:
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def _srgb(rgb):
    return (
        _srgb_to_linear_channel(rgb[0]),
        _srgb_to_linear_channel(rgb[1]),
        _srgb_to_linear_channel(rgb[2]),
        1.0,
    )


def _get_or_rebuild_collection(scene, name=COLLECTION_NAME):
    col = bpy.data.collections.get(name)
    if col is not None:
        # Remove child collections and objects cleanly
        def _purge_col(c):
            for child in list(c.children):
                _purge_col(child)
                bpy.data.collections.remove(child)
            for obj in list(c.objects):
                bpy.data.objects.remove(obj, do_unlink=True)

        _purge_col(col)
        if col.name not in scene.collection.children:
            scene.collection.children.link(col)
        return col
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col


def _link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def _set_smooth(obj, auto_angle_deg=None):
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh):
        return
    if len(mesh.polygons) > 0:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()


def _box_uv_project(bm, scale=1.0):
    """Clean triplanar-style box UV unwrap directly in bmesh so PBR textures tile seamlessly."""
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def _make_bevel_box(name, size, center, col, mat=None, bevel_width=0.004,
                    bevel_segments=2, uv_scale=1.0, rotation=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel_width > 0.0 and len(bm.edges) > 0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel_width,
            segments=bevel_segments,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    bm.normal_update()
    _box_uv_project(bm, scale=uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(center)
    obj.rotation_euler = Euler(rotation, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    _set_smooth(obj)
    return _link_obj(obj, col)


def _make_cylinder(name, radius, depth, center, col, mat=None, segments=32,
                   bevel_width=0.0015, rotation=(0.0, 0.0, 0.0), uv_scale=2.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
    )
    if bevel_width > 0.0:
        cap_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
        if cap_edges:
            bmesh.ops.bevel(
                bm,
                geom=cap_edges,
                offset=bevel_width,
                segments=2,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
    bm.normal_update()
    _box_uv_project(bm, scale=uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(center)
    obj.rotation_euler = Euler(rotation, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    _set_smooth(obj)
    return _link_obj(obj, col)


def _set_fcurves_cyclic_and_smooth(obj):
    anim = obj.animation_data
    if not anim or not anim.action:
        return
    action = anim.action
    fcurves = []
    if hasattr(action, "fcurves") and len(action.fcurves) > 0:
        fcurves = list(action.fcurves)
    elif hasattr(action, "layers"):
        for layer in action.layers:
            for strip in getattr(layer, "strips", []):
                if hasattr(strip, "channelbags"):
                    for bag in strip.channelbags:
                        fcurves.extend(list(bag.fcurves))
    for fc in fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"
        if not any(m.type == "CYCLES" for m in fc.modifiers):
            mod = fc.modifiers.new(type="CYCLES")
            mod.mode_before = "REPEAT"
            mod.mode_after = "REPEAT"


# ---------------------------------------------------------------------------
# PBR MATERIAL LIBRARY (Poly Haven 2K Textures + Custom Craft Shaders)
# ---------------------------------------------------------------------------

def _load_image(path: Path, colorspace="sRGB"):
    path_str = str(path.resolve())
    for img in bpy.data.images:
        if img.filepath and Path(bpy.path.abspath(img.filepath)).resolve() == path.resolve():
            img.colorspace_settings.name = colorspace
            return img
    img = bpy.data.images.load(path_str, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def _build_pbr_material(name, tex_id, uv_scale=(1.0, 1.0, 1.0), uv_rot_z=0.0,
                        tint_rgb=(1.0, 1.0, 1.0), tint_fac=0.0,
                        sat=1.0, val=1.0, rough_mult=1.0, rough_add=0.0,
                        normal_strength=0.85, ao_strength=0.45,
                        coat_weight=0.0, coat_rough=0.15,
                        metallic=0.0, add_ink_patina=False,
                        add_object_variation=False):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (920, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (580, 0)
    bsdf.inputs["Metallic"].default_value = metallic
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1040, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-740, 0)
    mp.inputs["Scale"].default_value = uv_scale
    mp.inputs["Rotation"].default_value = (0.0, 0.0, uv_rot_z)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    obj_info = None
    if add_object_variation:
        # Per-object grain offset & organic wood-tone variation (eliminates CG drawer uniformity!)
        obj_info = nt.nodes.new("ShaderNodeObjectInfo")
        obj_info.location = (-1040, 360)
        comb_uv = nt.nodes.new("ShaderNodeCombineXYZ")
        comb_uv.location = (-860, 200)
        mul_u = nt.nodes.new("ShaderNodeMath")
        mul_u.operation = "MULTIPLY"
        mul_u.location = (-940, 220)
        mul_u.inputs[1].default_value = 3.7
        nt.links.new(obj_info.outputs["Random"], mul_u.inputs[0])
        nt.links.new(mul_u.outputs["Value"], comb_uv.inputs["X"])
        nt.links.new(obj_info.outputs["Random"], comb_uv.inputs["Y"])
        nt.links.new(comb_uv.outputs["Vector"], mp.inputs["Location"])

    tdir = TEX_DIR / tex_id
    diff_p = tdir / f"{tex_id}_diff_2k.jpg"
    ao_p = tdir / f"{tex_id}_ao_2k.jpg"
    rough_p = tdir / f"{tex_id}_rough_2k.jpg"
    nor_p = tdir / f"{tex_id}_nor_gl_2k.jpg"

    # Base Color chain
    col_out = None
    if diff_p.exists():
        n_diff = nt.nodes.new("ShaderNodeTexImage")
        n_diff.location = (-420, 260)
        n_diff.image = _load_image(diff_p, "sRGB")
        nt.links.new(mp.outputs["Vector"], n_diff.inputs["Vector"])
        col_out = n_diff.outputs["Color"]

        if ao_p.exists() and ao_strength > 0.0:
            n_ao = nt.nodes.new("ShaderNodeTexImage")
            n_ao.location = (-420, 40)
            n_ao.image = _load_image(ao_p, "Non-Color")
            nt.links.new(mp.outputs["Vector"], n_ao.inputs["Vector"])
            mix_ao = nt.nodes.new("ShaderNodeMix")
            mix_ao.data_type = "RGBA"
            mix_ao.blend_type = "MULTIPLY"
            mix_ao.location = (-120, 220)
            mix_ao.inputs["Factor"].default_value = ao_strength
            nt.links.new(col_out, mix_ao.inputs["A"])
            nt.links.new(n_ao.outputs["Color"], mix_ao.inputs["B"])
            col_out = mix_ao.outputs["Result"]

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (60, 220)
        hsv.inputs["Saturation"].default_value = sat
        hsv.inputs["Value"].default_value = val
        nt.links.new(col_out, hsv.inputs["Color"])
        col_out = hsv.outputs["Color"]

        if tint_fac > 0.0:
            mix_t = nt.nodes.new("ShaderNodeMix")
            mix_t.data_type = "RGBA"
            mix_t.blend_type = "MIX"
            mix_t.location = (240, 220)
            mix_t.inputs["Factor"].default_value = tint_fac
            nt.links.new(col_out, mix_t.inputs["A"])
            mix_t.inputs["B"].default_value = _srgb(tint_rgb)
            col_out = mix_t.outputs["Result"]

        if add_ink_patina:
            # Targeted printshop oil patina & faint vintage ink smudges concentrated realistically
            # around the hero press anchor feet (0, 0) and the left slate ink-mixing station (-0.44, 0.16)!
            noise_pat = nt.nodes.new("ShaderNodeTexNoise")
            noise_pat.location = (-560, 560)
            noise_pat.inputs["Scale"].default_value = 4.6
            noise_pat.inputs["Detail"].default_value = 7.0
            noise_pat.inputs["Roughness"].default_value = 0.68
            nt.links.new(tc.outputs["Object"], noise_pat.inputs["Vector"])

            # Distance falloff around press anchor zone (0.0, -0.02, 0.0) & left ink station (-0.44, 0.16, 0.0)
            d_press = nt.nodes.new("ShaderNodeVectorMath")
            d_press.operation = "DISTANCE"
            d_press.location = (-560, 760)
            d_press.inputs[1].default_value = (0.0, -0.02, 0.0)
            nt.links.new(tc.outputs["Object"], d_press.inputs[0])

            m_press = nt.nodes.new("ShaderNodeMapRange")
            m_press.location = (-360, 760)
            m_press.inputs["From Min"].default_value = 0.18
            m_press.inputs["From Max"].default_value = 0.56
            m_press.inputs["To Min"].default_value = 0.85
            m_press.inputs["To Max"].default_value = 0.20
            nt.links.new(d_press.outputs["Value"], m_press.inputs["Value"])

            d_slab = nt.nodes.new("ShaderNodeVectorMath")
            d_slab.operation = "DISTANCE"
            d_slab.location = (-560, 940)
            d_slab.inputs[1].default_value = (-0.44, 0.16, 0.0)
            nt.links.new(tc.outputs["Object"], d_slab.inputs[0])

            m_slab = nt.nodes.new("ShaderNodeMapRange")
            m_slab.location = (-360, 940)
            m_slab.inputs["From Min"].default_value = 0.08
            m_slab.inputs["From Max"].default_value = 0.30
            m_slab.inputs["To Min"].default_value = 0.95
            m_slab.inputs["To Max"].default_value = 0.0
            nt.links.new(d_slab.outputs["Value"], m_slab.inputs["Value"])

            m_zone = nt.nodes.new("ShaderNodeMath")
            m_zone.operation = "MAXIMUM"
            m_zone.location = (-180, 820)
            nt.links.new(m_press.outputs["Result"], m_zone.inputs[0])
            nt.links.new(m_slab.outputs["Result"], m_zone.inputs[1])

            m_pat = nt.nodes.new("ShaderNodeMath")
            m_pat.operation = "MULTIPLY"
            m_pat.location = (-100, 620)
            nt.links.new(noise_pat.outputs["Fac"], m_pat.inputs[0])
            nt.links.new(m_zone.outputs["Value"], m_pat.inputs[1])

            ramp_pat = nt.nodes.new("ShaderNodeValToRGB")
            ramp_pat.location = (80, 560)
            ramp_pat.color_ramp.elements[0].position = 0.28
            ramp_pat.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
            ramp_pat.color_ramp.elements[1].position = 0.62
            ramp_pat.color_ramp.elements[1].color = (0.42, 0.42, 0.42, 1.0)
            nt.links.new(m_pat.outputs["Value"], ramp_pat.inputs["Fac"])

            mix_pat = nt.nodes.new("ShaderNodeMix")
            mix_pat.data_type = "RGBA"
            mix_pat.blend_type = "MULTIPLY"
            mix_pat.location = (330, 320)
            mix_pat.inputs["B"].default_value = (0.24, 0.11, 0.08, 1.0)  # Deep oiled walnut + vintage oxblood ink patina
            nt.links.new(ramp_pat.outputs["Color"], mix_pat.inputs["Factor"])
            nt.links.new(col_out, mix_pat.inputs["A"])
            col_out = mix_pat.outputs["Result"]

        if add_object_variation and obj_info is not None:
            # Subtle per-drawer antique walnut value (0.86..1.12), hue (0.488..0.512) & sat variation
            mr_val = nt.nodes.new("ShaderNodeMapRange")
            mr_val.location = (180, 440)
            mr_val.inputs["To Min"].default_value = 0.85
            mr_val.inputs["To Max"].default_value = 1.13
            nt.links.new(obj_info.outputs["Random"], mr_val.inputs["Value"])

            mr_hue = nt.nodes.new("ShaderNodeMapRange")
            mr_hue.location = (180, 620)
            mr_hue.inputs["To Min"].default_value = 0.488
            mr_hue.inputs["To Max"].default_value = 0.512
            nt.links.new(obj_info.outputs["Random"], mr_hue.inputs["Value"])

            hsv_var = nt.nodes.new("ShaderNodeHueSaturation")
            hsv_var.location = (400, 260)
            hsv_var.inputs["Saturation"].default_value = 1.0
            nt.links.new(mr_hue.outputs["Result"], hsv_var.inputs["Hue"])
            nt.links.new(mr_val.outputs["Result"], hsv_var.inputs["Value"])
            nt.links.new(col_out, hsv_var.inputs["Color"])
            col_out = hsv_var.outputs["Color"]

        nt.links.new(col_out, bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = _srgb(tint_rgb)

    # Roughness chain
    if rough_p.exists():
        n_r = nt.nodes.new("ShaderNodeTexImage")
        n_r.location = (-420, -200)
        n_r.image = _load_image(rough_p, "Non-Color")
        nt.links.new(mp.outputs["Vector"], n_r.inputs["Vector"])

        math_m = nt.nodes.new("ShaderNodeMath")
        math_m.operation = "MULTIPLY_ADD"
        math_m.use_clamp = True
        math_m.location = (-80, -200)
        math_m.inputs[1].default_value = rough_mult
        math_m.inputs[2].default_value = rough_add
        nt.links.new(n_r.outputs["Color"], math_m.inputs[0])
        nt.links.new(math_m.outputs["Value"], bsdf.inputs["Roughness"])

    # Normal chain
    if nor_p.exists():
        n_nor = nt.nodes.new("ShaderNodeTexImage")
        n_nor.location = (-420, -450)
        n_nor.image = _load_image(nor_p, "Non-Color")
        nt.links.new(mp.outputs["Vector"], n_nor.inputs["Vector"])

        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (120, -420)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(n_nor.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_simple_material(name, base_srgb, metallic=0.0, roughness=0.45,
                           coat_weight=0.0, coat_rough=0.1,
                           bump_scale=0.0, bump_strength=0.0,
                           transmission=0.0, ior=1.50,
                           emission_srgb=None, emission_strength=0.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    bsdf.inputs["Base Color"].default_value = _srgb(base_srgb)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["IOR"].default_value = ior
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if "Transmission Weight" in bsdf.inputs and transmission > 0.0:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    if emission_srgb is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = _srgb(emission_srgb)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if bump_scale > 0.0 and bump_strength > 0.0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-500, -180)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-280, -180)
        ns.inputs["Scale"].default_value = bump_scale
        ns.inputs["Detail"].default_value = 6.0
        ns.inputs["Roughness"].default_value = 0.6
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])

        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.location = (-40, -180)
        bmp.inputs["Strength"].default_value = bump_strength
        bmp.inputs["Distance"].default_value = 0.002
        nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_broadside_art_material(name, accent_srgb):
    """Subtle procedural cream-and-vermilion specimen broadside print for wall frames."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (650, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (380, 0)
    bsdf.inputs["Roughness"].default_value = 0.85
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-550, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-360, 0)
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    # Create tasteful centered dark charcoal typographic bands + vermilion medallion mark
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.location = (-360, 220)
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 4.5
    wave.inputs["Distortion"].default_value = 0.2
    nt.links.new(tc.outputs["UV"], wave.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-120, 220)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = _srgb((0.91, 0.86, 0.78))
    e1 = ramp.color_ramp.elements.new(0.76)
    e1.color = _srgb((0.91, 0.86, 0.78))
    e2 = ramp.color_ramp.elements.new(0.84)
    e2.color = _srgb((0.20, 0.19, 0.18))
    ramp.color_ramp.elements[1].position = 0.94
    ramp.color_ramp.elements[1].color = _srgb(accent_srgb)
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _build_linen_rag_material(name):
    """
    Rich warm unbleached natural oatmeal-flax linen (#8F7B60) with fine woven thread bump
    (scale ~320), restrained warm sheen, and an organic heritage-vermilion ink smudge broken
    up by the actual linen weave threads so it looks genuinely soaked into the cloth!
    """
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1120, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (760, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.22
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.14
        bsdf.inputs["Sheen Roughness"].default_value = 0.82
    if "Sheen Tint" in bsdf.inputs:
        bsdf.inputs["Sheen Tint"].default_value = _srgb((0.68, 0.56, 0.40))
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1080, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-860, 0)
    mp.inputs["Scale"].default_value = (14.0, 14.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    tdir = TEX_DIR / "rough_linen"
    diff_p = tdir / "rough_linen_diff_2k.jpg"
    ao_p = tdir / "rough_linen_ao_2k.jpg"
    rough_p = tdir / "rough_linen_rough_2k.jpg"
    nor_p = tdir / "rough_linen_nor_gl_2k.jpg"

    n_diff = nt.nodes.new("ShaderNodeTexImage")
    n_diff.location = (-560, 260)
    n_diff.image = _load_image(diff_p, "sRGB")
    nt.links.new(mp.outputs["Vector"], n_diff.inputs["Vector"])

    n_ao = nt.nodes.new("ShaderNodeTexImage")
    n_ao.location = (-560, 30)
    n_ao.image = _load_image(ao_p, "Non-Color")
    nt.links.new(mp.outputs["Vector"], n_ao.inputs["Vector"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.location = (-260, 220)
    mix_ao.inputs["Factor"].default_value = 0.72
    nt.links.new(n_diff.outputs["Color"], mix_ao.inputs["A"])
    nt.links.new(n_ao.outputs["Color"], mix_ao.inputs["B"])

    # Deep warm unbleached oatmeal-flax (#8F7B60)
    mix_flax = nt.nodes.new("ShaderNodeMix")
    mix_flax.data_type = "RGBA"
    mix_flax.blend_type = "MULTIPLY"
    mix_flax.location = (-40, 220)
    mix_flax.inputs["Factor"].default_value = 1.0
    mix_flax.inputs["B"].default_value = _srgb((0.561, 0.482, 0.376))  # #8F7B60
    nt.links.new(mix_ao.outputs["Result"], mix_flax.inputs["A"])

    hsv_flax = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_flax.location = (160, 220)
    hsv_flax.inputs["Saturation"].default_value = 1.24
    hsv_flax.inputs["Value"].default_value = 0.68
    nt.links.new(mix_flax.outputs["Result"], hsv_flax.inputs["Color"])

    # High-frequency woven cross-hatch linen thread texture (scale ~320 in Object space!)
    # Used BOTH to break up the wiped ink smudge edge into fabric fibers AND to boost tactile bump!
    wave_x = nt.nodes.new("ShaderNodeTexWave")
    wave_x.location = (-620, -680)
    wave_x.wave_type = "BANDS"
    wave_x.bands_direction = "X"
    wave_x.inputs["Scale"].default_value = 320.0
    wave_x.inputs["Distortion"].default_value = 2.4
    wave_x.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], wave_x.inputs["Vector"])

    wave_y = nt.nodes.new("ShaderNodeTexWave")
    wave_y.location = (-620, -900)
    wave_y.wave_type = "BANDS"
    wave_y.bands_direction = "Y"
    wave_y.inputs["Scale"].default_value = 320.0
    wave_y.inputs["Distortion"].default_value = 2.4
    wave_y.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], wave_y.inputs["Vector"])

    weave_mix = nt.nodes.new("ShaderNodeMath")
    weave_mix.operation = "MULTIPLY_ADD"
    weave_mix.location = (-360, -780)
    weave_mix.inputs[1].default_value = 0.5
    nt.links.new(wave_x.outputs["Fac"], weave_mix.inputs[0])
    weave_half = nt.nodes.new("ShaderNodeMath")
    weave_half.operation = "MULTIPLY"
    weave_half.location = (-440, -900)
    weave_half.inputs[1].default_value = 0.5
    nt.links.new(wave_y.outputs["Fac"], weave_half.inputs[0])
    nt.links.new(weave_half.outputs["Value"], weave_mix.inputs[2])

    # Organic wiped heritage-vermilion smudge broken up by medium blotch + fine linen weave!
    vec_sub = nt.nodes.new("ShaderNodeVectorMath")
    vec_sub.operation = "SUBTRACT"
    vec_sub.location = (-820, 560)
    vec_sub.inputs[1].default_value = (0.008, -0.002, 0.017)
    nt.links.new(tc.outputs["Object"], vec_sub.inputs[0])

    vec_sc = nt.nodes.new("ShaderNodeVectorMath")
    vec_sc.operation = "MULTIPLY"
    vec_sc.location = (-620, 560)
    vec_sc.inputs[1].default_value = (1.0, 1.55, 0.20)
    nt.links.new(vec_sub.outputs["Vector"], vec_sc.inputs[0])

    v_len = nt.nodes.new("ShaderNodeVectorMath")
    v_len.operation = "LENGTH"
    v_len.location = (-440, 560)
    nt.links.new(vec_sc.outputs["Vector"], v_len.inputs[0])

    m_rad = nt.nodes.new("ShaderNodeMapRange")
    m_rad.location = (-240, 560)
    m_rad.inputs["From Min"].default_value = 0.006
    m_rad.inputs["From Max"].default_value = 0.044
    m_rad.inputs["To Min"].default_value = 1.0
    m_rad.inputs["To Max"].default_value = 0.0
    nt.links.new(v_len.outputs["Value"], m_rad.inputs["Value"])

    ns_smudge = nt.nodes.new("ShaderNodeTexNoise")
    ns_smudge.location = (-440, 760)
    ns_smudge.inputs["Scale"].default_value = 34.0
    ns_smudge.inputs["Detail"].default_value = 9.0
    ns_smudge.inputs["Roughness"].default_value = 0.74
    nt.links.new(tc.outputs["Object"], ns_smudge.inputs["Vector"])

    # Modulate smudge mask by weave threads (0.55..1.15) so ink wicks unevenly into linen grain!
    weave_mod = nt.nodes.new("ShaderNodeMapRange")
    weave_mod.location = (-240, 820)
    weave_mod.inputs["From Min"].default_value = 0.0
    weave_mod.inputs["From Max"].default_value = 1.0
    weave_mod.inputs["To Min"].default_value = 0.52
    weave_mod.inputs["To Max"].default_value = 1.18
    nt.links.new(weave_mix.outputs["Value"], weave_mod.inputs["Value"])

    m_blotch = nt.nodes.new("ShaderNodeMath")
    m_blotch.operation = "MULTIPLY"
    m_blotch.location = (-40, 680)
    nt.links.new(ns_smudge.outputs["Fac"], m_blotch.inputs[0])
    nt.links.new(weave_mod.outputs["Result"], m_blotch.inputs[1])

    m_mul = nt.nodes.new("ShaderNodeMath")
    m_mul.operation = "MULTIPLY"
    m_mul.location = (120, 600)
    nt.links.new(m_rad.outputs["Result"], m_mul.inputs[0])
    nt.links.new(m_blotch.outputs["Value"], m_mul.inputs[1])

    ramp_sm = nt.nodes.new("ShaderNodeValToRGB")
    ramp_sm.location = (280, 600)
    ramp_sm.color_ramp.elements[0].position = 0.16
    ramp_sm.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    e_mid = ramp_sm.color_ramp.elements.new(0.30)
    e_mid.color = (0.52, 0.52, 0.52, 1.0)
    ramp_sm.color_ramp.elements[1].position = 0.50
    ramp_sm.color_ramp.elements[1].color = (0.86, 0.86, 0.86, 1.0)
    nt.links.new(m_mul.outputs["Value"], ramp_sm.inputs["Fac"])

    mix_sm = nt.nodes.new("ShaderNodeMix")
    mix_sm.data_type = "RGBA"
    mix_sm.blend_type = "MIX"
    mix_sm.location = (520, 260)
    mix_sm.inputs["B"].default_value = _srgb((0.36, 0.072, 0.052))  # Soaked-in dried heritage vermilion
    nt.links.new(ramp_sm.outputs["Color"], mix_sm.inputs["Factor"])
    nt.links.new(hsv_flax.outputs["Color"], mix_sm.inputs["A"])
    nt.links.new(mix_sm.outputs["Result"], bsdf.inputs["Base Color"])

    n_r = nt.nodes.new("ShaderNodeTexImage")
    n_r.location = (-560, -200)
    n_r.image = _load_image(rough_p, "Non-Color")
    nt.links.new(mp.outputs["Vector"], n_r.inputs["Vector"])
    m_r = nt.nodes.new("ShaderNodeMath")
    m_r.operation = "MULTIPLY_ADD"
    m_r.use_clamp = True
    m_r.location = (-100, -200)
    m_r.inputs[1].default_value = 0.22
    m_r.inputs[2].default_value = 0.78
    nt.links.new(n_r.outputs["Color"], m_r.inputs[0])
    nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])

    # Boosted rough_linen normal map + crisp scale=320 cross-weave flax micro-bump!
    n_nor = nt.nodes.new("ShaderNodeTexImage")
    n_nor.location = (-560, -450)
    n_nor.image = _load_image(nor_p, "Non-Color")
    nt.links.new(mp.outputs["Vector"], n_nor.inputs["Vector"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (40, -420)
    nmap.inputs["Strength"].default_value = 2.25
    nt.links.new(n_nor.outputs["Color"], nmap.inputs["Color"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (400, -420)
    bmp.inputs["Strength"].default_value = 0.44
    bmp.inputs["Distance"].default_value = 0.0014
    nt.links.new(weave_mix.outputs["Value"], bmp.inputs["Height"])
    nt.links.new(nmap.outputs["Normal"], bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_welsh_slate_with_ink_material(name):
    """
    Dark cleft Welsh charcoal slate (#1D2126) with a procedural, soft-feathered freshly rolled
    glossy oxblood-vermilion ink track (#5C0E0A, Coat=1.0, Roughness=0.07) directly in the slab
    shader — zero sharp polygon sticker edges!
    """
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1020, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (700, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.045
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1040, 0)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1040, 320)

    # Top-face mask only (Normal.Z > 0.85 so rolled ink never bleeds down slate sides!)
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_n.location = (-820, 320)
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])
    top_mask = nt.nodes.new("ShaderNodeMapRange")
    top_mask.location = (-600, 320)
    top_mask.inputs["From Min"].default_value = 0.82
    top_mask.inputs["From Max"].default_value = 0.96
    top_mask.inputs["To Min"].default_value = 0.0
    top_mask.inputs["To Max"].default_value = 1.0
    nt.links.new(sep_n.outputs["Z"], top_mask.inputs["Value"])

    # Soft organically feathered rolled-brayer ink track centered at (0.012, 0.008) on top of 17.2x13.8cm slab
    # Distort Object coordinates slightly with low-freq noise for hand-rolled irregular edges
    ns_edge = nt.nodes.new("ShaderNodeTexNoise")
    ns_edge.location = (-820, 80)
    ns_edge.inputs["Scale"].default_value = 26.0
    ns_edge.inputs["Detail"].default_value = 7.0
    ns_edge.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], ns_edge.inputs["Vector"])

    vec_sub = nt.nodes.new("ShaderNodeVectorMath")
    vec_sub.operation = "SUBTRACT"
    vec_sub.location = (-820, -140)
    vec_sub.inputs[1].default_value = (0.012, 0.008, 0.0)
    nt.links.new(tc.outputs["Object"], vec_sub.inputs[0])

    # Anisotropic elliptical brayer track (~10.5cm x 6.8cm soft rectangle-oval)
    vec_sc = nt.nodes.new("ShaderNodeVectorMath")
    vec_sc.operation = "MULTIPLY"
    vec_sc.location = (-620, -140)
    vec_sc.inputs[1].default_value = (1.0, 1.48, 0.0)
    nt.links.new(vec_sub.outputs["Vector"], vec_sc.inputs[0])

    v_len = nt.nodes.new("ShaderNodeVectorMath")
    v_len.operation = "LENGTH"
    v_len.location = (-440, -140)
    nt.links.new(vec_sc.outputs["Vector"], v_len.inputs[0])

    # Perturb radial distance with organic rolled-ink noise (+/- 1.6cm soft brush/brayer edge!)
    ns_off = nt.nodes.new("ShaderNodeMapRange")
    ns_off.location = (-560, 80)
    ns_off.inputs["From Min"].default_value = 0.25
    ns_off.inputs["From Max"].default_value = 0.78
    ns_off.inputs["To Min"].default_value = -0.014
    ns_off.inputs["To Max"].default_value = 0.018
    nt.links.new(ns_edge.outputs["Fac"], ns_off.inputs["Value"])

    r_pert = nt.nodes.new("ShaderNodeMath")
    r_pert.operation = "ADD"
    r_pert.location = (-260, -40)
    nt.links.new(v_len.outputs["Value"], r_pert.inputs[0])
    nt.links.new(ns_off.outputs["Result"], r_pert.inputs[1])

    # Smooth feathering ramp: solid wet ink core inside r < 0.036 -> feathered dry-brayer fade to r = 0.062!
    ink_radial = nt.nodes.new("ShaderNodeMapRange")
    ink_radial.interpolation_type = "SMOOTHSTEP"
    ink_radial.location = (-60, -40)
    ink_radial.inputs["From Min"].default_value = 0.032
    ink_radial.inputs["From Max"].default_value = 0.062
    ink_radial.inputs["To Min"].default_value = 1.0
    ink_radial.inputs["To Max"].default_value = 0.0
    nt.links.new(r_pert.outputs["Value"], ink_radial.inputs["Value"])

    ink_mask = nt.nodes.new("ShaderNodeMath")
    ink_mask.operation = "MULTIPLY"
    ink_mask.use_clamp = True
    ink_mask.location = (140, 120)
    nt.links.new(top_mask.outputs["Result"], ink_mask.inputs[0])
    nt.links.new(ink_radial.outputs["Result"], ink_mask.inputs[1])

    # 1. Base Color: cleft dark Welsh slate (#1D2126) -> deep rich oxblood-vermilion (#5C0E0A)
    ns_slate = nt.nodes.new("ShaderNodeTexNoise")
    ns_slate.location = (-440, 520)
    ns_slate.inputs["Scale"].default_value = 48.0
    ns_slate.inputs["Detail"].default_value = 8.0
    ns_slate.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], ns_slate.inputs["Vector"])

    slate_ramp = nt.nodes.new("ShaderNodeValToRGB")
    slate_ramp.location = (-160, 520)
    slate_ramp.color_ramp.elements[0].position = 0.25
    slate_ramp.color_ramp.elements[0].color = _srgb((0.088, 0.098, 0.112))
    slate_ramp.color_ramp.elements[1].position = 0.78
    slate_ramp.color_ramp.elements[1].color = _srgb((0.145, 0.158, 0.175))
    nt.links.new(ns_slate.outputs["Fac"], slate_ramp.inputs["Fac"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.location = (420, 260)
    mix_col.inputs["B"].default_value = _srgb((0.361, 0.055, 0.039))  # #5C0E0A deep oxblood-vermilion ink
    nt.links.new(ink_mask.outputs["Value"], mix_col.inputs["Factor"])
    nt.links.new(slate_ramp.outputs["Color"], mix_col.inputs["A"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # 2. Roughness: matte slate (0.66) -> wet rolled ink (0.07)
    mr_rough = nt.nodes.new("ShaderNodeMapRange")
    mr_rough.location = (420, 40)
    mr_rough.inputs["From Min"].default_value = 0.0
    mr_rough.inputs["From Max"].default_value = 1.0
    mr_rough.inputs["To Min"].default_value = 0.66
    mr_rough.inputs["To Max"].default_value = 0.07
    nt.links.new(ink_mask.outputs["Value"], mr_rough.inputs["Value"])
    nt.links.new(mr_rough.outputs["Result"], bsdf.inputs["Roughness"])

    # 3. Clearcoat: subtle mineral sheen (0.06) -> mirror-wet rolled ink (1.0)
    if "Coat Weight" in bsdf.inputs:
        mr_coat = nt.nodes.new("ShaderNodeMapRange")
        mr_coat.location = (420, -160)
        mr_coat.inputs["From Min"].default_value = 0.0
        mr_coat.inputs["From Max"].default_value = 1.0
        mr_coat.inputs["To Min"].default_value = 0.06
        mr_coat.inputs["To Max"].default_value = 1.0
        nt.links.new(ink_mask.outputs["Value"], mr_coat.inputs["Value"])
        nt.links.new(mr_coat.outputs["Result"], bsdf.inputs["Coat Weight"])

    # 4. Bump: strong cleft slate texture attenuated cleanly under the thick viscous ink coat
    #    plus fine tacky brayer micro-stipple in the ink!
    ns_stip = nt.nodes.new("ShaderNodeTexNoise")
    ns_stip.location = (-260, -380)
    ns_stip.inputs["Scale"].default_value = 420.0
    ns_stip.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], ns_stip.inputs["Vector"])

    mix_h = nt.nodes.new("ShaderNodeMix")
    mix_h.data_type = "FLOAT"
    mix_h.location = (180, -340)
    nt.links.new(ink_mask.outputs["Value"], mix_h.inputs["Factor"])
    nt.links.new(ns_slate.outputs["Fac"], mix_h.inputs["A"])
    nt.links.new(ns_stip.outputs["Fac"], mix_h.inputs["B"])

    mr_str = nt.nodes.new("ShaderNodeMapRange")
    mr_str.location = (180, -520)
    mr_str.inputs["To Min"].default_value = 0.24
    mr_str.inputs["To Max"].default_value = 0.055
    nt.links.new(ink_mask.outputs["Value"], mr_str.inputs["Value"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (440, -380)
    bmp.inputs["Distance"].default_value = 0.0018
    nt.links.new(mr_str.outputs["Result"], bmp.inputs["Strength"])
    nt.links.new(mix_h.outputs["Result"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_glazed_brayer_material(name):
    """
    Black vulcanized rubber brayer roller glazed across its rolling barrel with matching
    wet glossy oxblood-vermilion ink (#5C0E0A, Coat=0.95, Roughness=0.09) — dark rubber
    bands cleanly visible at the outer edges near the brass axle hubs!
    """
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (920, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (600, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.05
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Roller cylinder local Z runs along its length (-0.037..+0.037)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-560, 120)
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    ab_z = nt.nodes.new("ShaderNodeMath")
    ab_z.operation = "ABSOLUTE"
    ab_z.location = (-360, 120)
    nt.links.new(sep.outputs["Z"], ab_z.inputs[0])

    # Wet ink band covers middle 82% of roller length, feathering smoothly into matte black rubber ends!
    glaze_mask = nt.nodes.new("ShaderNodeMapRange")
    glaze_mask.interpolation_type = "SMOOTHSTEP"
    glaze_mask.location = (-140, 120)
    glaze_mask.inputs["From Min"].default_value = 0.025
    glaze_mask.inputs["From Max"].default_value = 0.034
    glaze_mask.inputs["To Min"].default_value = 1.0
    glaze_mask.inputs["To Max"].default_value = 0.0
    nt.links.new(ab_z.outputs["Value"], glaze_mask.inputs["Value"])

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.location = (280, 220)
    mix_c.inputs["A"].default_value = _srgb((0.055, 0.052, 0.055))  # Matte black vulcanized rubber ends
    mix_c.inputs["B"].default_value = _srgb((0.361, 0.055, 0.039))  # Glossy oxblood-vermilion ink glaze (#5C0E0A)
    nt.links.new(glaze_mask.outputs["Result"], mix_c.inputs["Factor"])
    nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.location = (280, 0)
    mr_r.inputs["To Min"].default_value = 0.42
    mr_r.inputs["To Max"].default_value = 0.085
    nt.links.new(glaze_mask.outputs["Result"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    if "Coat Weight" in bsdf.inputs:
        mr_cw = nt.nodes.new("ShaderNodeMapRange")
        mr_cw.location = (280, -180)
        mr_cw.inputs["To Min"].default_value = 0.05
        mr_cw.inputs["To Max"].default_value = 0.96
        nt.links.new(glaze_mask.outputs["Result"], mr_cw.inputs["Value"])
        nt.links.new(mr_cw.outputs["Result"], bsdf.inputs["Coat Weight"])

    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-140, -340)
    ns.inputs["Scale"].default_value = 340.0
    ns.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (280, -360)
    bmp.inputs["Strength"].default_value = 0.045
    bmp.inputs["Distance"].default_value = 0.001
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_cabinet_label_material(name):
    """
    Muted antique sepia-kraft drawer index card (#8A7960) with subtle letterpress typeface
    rule lines so drawer labels feel authentic and NEVER compete with the hero cotton card!
    """
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (340, 0)
    bsdf.inputs["Roughness"].default_value = 0.90
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-520, 0)
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.location = (-280, 120)
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 14.0
    wave.inputs["Distortion"].default_value = 0.5
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-40, 120)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = _srgb((0.48, 0.41, 0.32))  # Muted antique sepia-kraft (#7A6952)
    e1 = ramp.color_ramp.elements.new(0.76)
    e1.color = _srgb((0.541, 0.475, 0.376))  # #8A7960 max muted card tone
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = _srgb((0.20, 0.16, 0.12))  # Subtle dark inked typeface lines
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _build_test_proof_sheet_material(name):
    """Warm aged cotton proof sheet with subtle centered vermilion test-press medallion ring."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (440, 0)
    bsdf.inputs["Roughness"].default_value = 0.88
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-600, 0)
    # Radial distance from sheet center (Object coords X in [-0.088,0.088], Y in [-0.118,0.118])
    vlen = nt.nodes.new("ShaderNodeVectorMath")
    vlen.operation = "LENGTH"
    vlen.location = (-340, 120)
    nt.links.new(tc.outputs["Object"], vlen.inputs[0])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-100, 140)
    base_col = _srgb((0.76, 0.70, 0.60))  # Warm muted antique cotton proof
    ink_col = _srgb((0.54, 0.15, 0.11))   # Soft vermilion press test proof
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = base_col
    for pos, col in (
        (0.022, base_col), (0.025, ink_col), (0.029, base_col),
        (0.037, base_col), (0.041, ink_col), (0.045, base_col),
    ):
        el = ramp.color_ramp.elements.new(pos)
        el.color = col
    ramp.color_ramp.elements[-1].position = 0.12
    ramp.color_ramp.elements[-1].color = base_col
    nt.links.new(vlen.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-340, -180)
    ns.inputs["Scale"].default_value = 340.0
    ns.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (120, -180)
    bmp.inputs["Strength"].default_value = 0.08
    bmp.inputs["Distance"].default_value = 0.001
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_engraved_brass_gauge_material(name):
    """Antique brass printer's pica ruler with fine dark-etched pica/point graduation ticks along one edge."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (480, 0)
    bsdf.inputs["Metallic"].default_value = 0.92
    bsdf.inputs["Roughness"].default_value = 0.30
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-720, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-500, -140)
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    # Fine graduation ticks along X, restricted near one ruler edge (Y < -0.002)
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.location = (-500, 140)
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.inputs["Scale"].default_value = 180.0
    wave.inputs["Distortion"].default_value = 0.0
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

    edge_m = nt.nodes.new("ShaderNodeMapRange")
    edge_m.location = (-280, -140)
    edge_m.inputs["From Min"].default_value = -0.009
    edge_m.inputs["From Max"].default_value = -0.001
    edge_m.inputs["To Min"].default_value = 1.0
    edge_m.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Y"], edge_m.inputs["Value"])

    tick_ramp = nt.nodes.new("ShaderNodeValToRGB")
    tick_ramp.location = (-280, 140)
    tick_ramp.color_ramp.elements[0].position = 0.80
    tick_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    tick_ramp.color_ramp.elements[1].position = 0.90
    tick_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(wave.outputs["Fac"], tick_ramp.inputs["Fac"])

    tick_mask = nt.nodes.new("ShaderNodeMath")
    tick_mask.operation = "MULTIPLY"
    tick_mask.location = (-20, 40)
    nt.links.new(tick_ramp.outputs["Color"], tick_mask.inputs[0])
    nt.links.new(edge_m.outputs["Result"], tick_mask.inputs[1])

    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.location = (220, 140)
    mix_c.inputs["A"].default_value = _srgb((0.68, 0.49, 0.23))  # Antique brass
    mix_c.inputs["B"].default_value = _srgb((0.12, 0.09, 0.05))  # Etched dark ticks
    nt.links.new(tick_mask.outputs["Value"], mix_c.inputs["Factor"])
    nt.links.new(mix_c.outputs["Result"], bsdf.inputs["Base Color"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (220, -160)
    bmp.inputs["Strength"].default_value = 0.25
    bmp.inputs["Distance"].default_value = 0.0005
    bmp.invert = True
    nt.links.new(tick_mask.outputs["Value"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_materials():
    mats = {}
    # 1. Heavy oiled antique walnut-oak workbench top (#3D2516, rich oiled grain speculars + dark patina)
    mats["oak_bench"] = _build_pbr_material(
        "Mat_Env_OakBench",
        "dark_wooden_planks",
        uv_scale=(0.85, 0.85, 1.0),
        tint_rgb=(0.239, 0.145, 0.086),  # #3D2516 rich oiled walnut-oak
        tint_fac=0.46,
        sat=1.35,
        val=0.42,
        rough_mult=0.46,
        rough_add=0.08,
        normal_strength=0.92,
        ao_strength=0.68,
        coat_weight=0.28,
        coat_rough=0.24,
        add_ink_patina=True,
    )
    # 2. Darker oiled walnut structural frame/legs/floor
    mats["oak_dark"] = _build_pbr_material(
        "Mat_Env_OakDark",
        "dark_wooden_planks",
        uv_scale=(1.2, 1.2, 1.0),
        tint_rgb=(0.16, 0.095, 0.055),
        tint_fac=0.52,
        sat=1.20,
        val=0.30,
        rough_mult=0.70,
        rough_add=0.10,
        normal_strength=0.78,
    )
    # 3. Deep antique oiled walnut/heritage oak California job-case cabinet (#382214)
    #    with per-drawer Object Info random value/hue/UV grain variation!
    mats["oak_cabinet"] = _build_pbr_material(
        "Mat_Env_OakCabinet",
        "oak_veneer_01",
        uv_scale=(1.35, 1.35, 1.0),
        tint_rgb=(0.220, 0.133, 0.078),  # #382214 deep antique oiled walnut-oak
        tint_fac=0.48,
        sat=1.28,
        val=0.34,
        rough_mult=0.62,
        rough_add=0.10,
        normal_strength=0.80,
        ao_strength=0.65,
        coat_weight=0.22,
        coat_rough=0.28,
        add_object_variation=True,
    )
    # 4. Rich antique dark-walnut ink-stained woodblock display type
    mats["wood_type"] = _build_pbr_material(
        "Mat_Env_WoodType",
        "oak_veneer_01",
        uv_scale=(3.5, 3.5, 1.0),
        tint_rgb=(0.175, 0.102, 0.058),  # #2C1A0F dark seasoned boxwood/walnut
        tint_fac=0.55,
        sat=1.22,
        val=0.30,
        rough_mult=0.55,
        rough_add=0.08,
        normal_strength=0.75,
        coat_weight=0.28,
        coat_rough=0.24,
    )
    # Ink-stained carved raised woodblock face (deep dried vermilion-black patina!)
    mats["wood_type_inked"] = _build_simple_material(
        "Mat_Env_WoodTypeInked", (0.14, 0.045, 0.038),
        metallic=0.0, roughness=0.28, coat_weight=0.42, coat_rough=0.18,
        bump_scale=240.0, bump_strength=0.10,
    )
    mats["wood_type_vermilion"] = _build_simple_material(
        "Mat_Env_WoodTypeVermilion", (0.24, 0.055, 0.042),  # Deep antique dried oxblood woodstain (#4E120E toned)
        metallic=0.0, roughness=0.36, coat_weight=0.28, coat_rough=0.22,
        bump_scale=240.0, bump_strength=0.10,
    )
    # 5. Aged heritage factory brick dado & window wall
    mats["brick"] = _build_pbr_material(
        "Mat_Env_FactoryBrick",
        "factory_brick",
        uv_scale=(0.85, 0.85, 1.0),
        tint_rgb=(0.30, 0.21, 0.17),
        tint_fac=0.32,
        sat=0.72,
        val=0.56,
        rough_mult=0.95,
        rough_add=0.05,
        normal_strength=1.05,
        ao_strength=0.60,
    )
    # 6. Weathered warm aged lime plaster upper wall (deeper heritage warmth for chiaroscuro shafts)
    mats["plaster"] = _build_pbr_material(
        "Mat_Env_LimePlaster",
        "plastered_wall_02",
        uv_scale=(0.65, 0.65, 1.0),
        tint_rgb=(0.56, 0.51, 0.45),
        tint_fac=0.35,
        sat=0.80,
        val=0.64,
        rough_mult=0.92,
        rough_add=0.05,
        normal_strength=0.82,
        ao_strength=0.45,
    )
    # 7. Dark wrought-iron window mullions & shelf brackets
    mats["iron_dark"] = _build_pbr_material(
        "Mat_Env_WroughtIron",
        "metal_plate",
        uv_scale=(2.0, 2.0, 1.0),
        tint_rgb=PALETTE["cast_iron_dark"],
        tint_fac=0.68,
        sat=0.50,
        val=0.26,
        rough_mult=0.66,
        rough_add=0.14,
        normal_strength=0.58,
        metallic=0.82,
    )
    # 8. Warm unbleached natural flax printshop linen rag (#C4B69F + wiped vermilion smudge!)
    mats["linen_rag"] = _build_linen_rag_material("Mat_Env_LinenRag")
    # 9. Antique aged brass (drawer pulls, composing stick, loupe, oil can)
    mats["brass"] = _build_simple_material(
        "Mat_Env_AntiqueBrass", (0.68, 0.49, 0.23),
        metallic=0.94, roughness=0.30, bump_scale=220.0, bump_strength=0.06,
    )
    # 10. Brushed steel (spatula blade, lead sorts, ink tin rims)
    mats["steel"] = _build_simple_material(
        "Mat_Env_BrushedSteel", (0.54, 0.56, 0.58),
        metallic=0.94, roughness=0.28, bump_scale=300.0, bump_strength=0.05,
    )
    # 11. Glossy wet vermilion ink dab on spatula
    mats["vermilion_wet"] = _build_simple_material(
        "Mat_Env_VermilionWet", PALETTE["vermilion_wet"],
        metallic=0.0, roughness=0.14, coat_weight=0.85, coat_rough=0.06,
        bump_scale=120.0, bump_strength=0.03,
    )
    # 12. Warm aged parchment/ivory (proof sheets, bottle/tin labels, muted drawer index cards!)
    mats["cotton_ivory"] = _build_simple_material(
        "Mat_Env_CottonIvory", (0.76, 0.70, 0.60),
        metallic=0.0, roughness=0.88, bump_scale=360.0, bump_strength=0.08,
    )
    mats["aged_label"] = _build_simple_material(
        "Mat_Env_AgedLabel", (0.58, 0.51, 0.41),
        metallic=0.0, roughness=0.90, bump_scale=320.0, bump_strength=0.08,
    )
    mats["cabinet_label"] = _build_cabinet_label_material("Mat_Env_CabinetLabel")
    mats["proof_top"] = _build_test_proof_sheet_material("Mat_Env_ProofTop")
    # 13. Tin label bands & weathered dark pewter tin body
    mats["tin_label_vermilion"] = _build_simple_material(
        "Mat_Env_TinLabelVermilion", (0.52, 0.12, 0.08),
        metallic=0.0, roughness=0.58,
    )
    mats["tin_label_slate"] = _build_simple_material(
        "Mat_Env_TinLabelSlate", (0.14, 0.20, 0.27),
        metallic=0.0, roughness=0.58,
    )
    mats["tin_body"] = _build_simple_material(
        "Mat_Env_TinBody", (0.26, 0.27, 0.29),
        metallic=0.88, roughness=0.38, bump_scale=180.0, bump_strength=0.06,
    )
    # 14. Crystal-Clear Optical Crown Glass (loupe) + Matte Black Optical Cavity + Amber/Green Glass + Cork
    mats["loupe_glass"] = _build_simple_material(
        "Mat_Env_LoupeGlass", (1.0, 1.0, 1.0),
        metallic=0.0, roughness=0.022, coat_weight=0.50, coat_rough=0.015,
        transmission=1.0, ior=1.52,
    )
    mats["loupe_interior"] = _build_simple_material(
        "Mat_Env_LoupeOpticalBlack", (0.042, 0.044, 0.048),
        metallic=0.0, roughness=0.90,
    )
    mats["amber_glass"] = _build_simple_material(
        "Mat_Env_AmberGlass", (0.34, 0.13, 0.03),
        metallic=0.0, roughness=0.07, coat_weight=0.65, coat_rough=0.04,
        transmission=0.82, ior=1.52,
    )
    mats["green_glass"] = _build_simple_material(
        "Mat_Env_BottleGreenGlass", (0.06, 0.18, 0.09),
        metallic=0.0, roughness=0.07, coat_weight=0.65, coat_rough=0.04,
        transmission=0.80, ior=1.52,
    )
    mats["cork"] = _build_simple_material(
        "Mat_Env_Cork", (0.46, 0.33, 0.20),
        metallic=0.0, roughness=0.90, bump_scale=320.0, bump_strength=0.22,
    )
    # 15. Dark walnut tool handles
    mats["walnut_handle"] = _build_simple_material(
        "Mat_Env_WalnutHandle", (0.16, 0.09, 0.05),
        metallic=0.0, roughness=0.32, coat_weight=0.26, coat_rough=0.22,
        bump_scale=140.0, bump_strength=0.05,
    )
    # 16. Exterior foliage gobo blocker
    mats["gobo_leaf"] = _build_simple_material(
        "Mat_Env_GoboFoliage", (0.12, 0.08, 0.04),
        metallic=0.0, roughness=0.90,
    )
    # 17. Sunlit dust motes (dreamy Gaussian-feathered radial alpha falloff + low warm emission
    #     so out-of-focus sunlit motes read unmistakably as soft bokeh dust, NEVER pinpoint fireflies!)
    mat_dust = bpy.data.materials.get("Mat_Env_SunlitDust")
    if mat_dust is None:
        mat_dust = bpy.data.materials.new("Mat_Env_SunlitDust")
    mat_dust.use_nodes = True
    nt = mat_dust.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-440, 220)
    lw.inputs["Blend"].default_value = 0.50
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.use_clamp = True
    inv.location = (-220, 220)
    inv.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], inv.inputs[1])

    # Power 2.6 feathers edges smoothly to 0.0 (dreamy soft bokeh orb profile!)
    pwr = nt.nodes.new("ShaderNodeMath")
    pwr.operation = "POWER"
    pwr.use_clamp = True
    pwr.location = (-20, 220)
    pwr.inputs[1].default_value = 2.6
    nt.links.new(inv.outputs["Value"], pwr.inputs[0])

    scale_op = nt.nodes.new("ShaderNodeMath")
    scale_op.operation = "MULTIPLY"
    scale_op.location = (180, 220)
    scale_op.inputs[1].default_value = 0.22
    nt.links.new(pwr.outputs["Value"], scale_op.inputs[0])

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (460, 0)
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (160, 40)
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.location = (160, -110)
    emis.inputs["Color"].default_value = _srgb((1.0, 0.80, 0.44))
    emis.inputs["Strength"].default_value = 0.70
    nt.links.new(scale_op.outputs["Value"], mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(emis.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    mats["dust"] = mat_dust

    mats["broadside_a"] = _build_broadside_art_material("Mat_Env_BroadsideA", PALETTE["vermilion_matte"])
    mats["broadside_b"] = _build_broadside_art_material("Mat_Env_BroadsideB", PALETTE["slate_shadow"])
    # 18. Phase 4 Pass 3/4.5 Printshop Micro-Craft Materials:
    #     Welsh slate with integrated soft-feathered rolled oxblood ink track (zero polygon sticker!),
    #     glazed oxblood rubber brayer matching hero rollers, engraved brass pica gauge, lead sorts & hemp!
    mats["welsh_slate"] = _build_welsh_slate_with_ink_material("Mat_Env_WelshSlate")
    mats["brayer_rubber"] = _build_glazed_brayer_material("Mat_Env_BrayerRubber")
    mats["brass_pica_gauge"] = _build_engraved_brass_gauge_material("Mat_Env_BrassPicaGauge")
    mats["lead_type"] = _build_simple_material(
        "Mat_Env_FoundryLead", (0.44, 0.46, 0.49),
        metallic=0.92, roughness=0.34, bump_scale=260.0, bump_strength=0.06,
    )
    mats["hemp_twine"] = _build_simple_material(
        "Mat_Env_HempTwine", (0.56, 0.45, 0.30),
        metallic=0.0, roughness=0.90, bump_scale=420.0, bump_strength=0.32,
    )
    return mats


# ---------------------------------------------------------------------------
# POLY HAVEN .BLEND MODEL IMPORTER
# ---------------------------------------------------------------------------

def _append_polyhaven_objects(model_id: str, target_col, filter_fn=None):
    blend_path = MOD_DIR / model_id / f"{model_id}_2k.blend"
    if not blend_path.exists():
        print(f"[env_printshop] WARNING: Missing Poly Haven model {blend_path}")
        return []
    with bpy.data.libraries.load(str(blend_path), link=False) as (src, dst):
        names = [n for n in src.objects if (filter_fn is None or filter_fn(n))]
        dst.objects = names
    loaded = []
    for obj in dst.objects:
        if obj is not None and obj.type == "MESH":
            _link_obj(obj, target_col)
            loaded.append(obj)
    return loaded


def _recolor_hanging_lamp_to_green_enamel(lamp_obj):
    """
    Re-tint Poly Haven hanging_industrial_lamp to authentic vintage dark-green porcelain enamel
    (#163222) on the metal shade + warm glowing tungsten filament glass bulb.
    """
    for slot in lamp_obj.material_slots:
        mat = slot.material
        if not mat or not mat.use_nodes:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue

        if "glass" in mat.name.lower():
            # Warm smoked-amber Edison filament diffuser (never a clipped white half-circle!)
            bsdf.inputs["Base Color"].default_value = _srgb((0.92, 0.64, 0.30))
            bsdf.inputs["Roughness"].default_value = 0.22
            if "Transmission Weight" in bsdf.inputs:
                bsdf.inputs["Transmission Weight"].default_value = 0.45
            bsdf.inputs["Emission Color"].default_value = _srgb((1.0, 0.56, 0.16))
            bsdf.inputs["Emission Strength"].default_value = 3.2
        else:
            # Vintage dark-green enamel shade (#163222) with glossy porcelain clearcoat
            enamel_col = _srgb((0.068, 0.165, 0.110))  # Richer deep vintage bottle-green enamel
            base_in = bsdf.inputs["Base Color"]
            if base_in.is_linked:
                src_socket = base_in.links[0].from_socket
                nt.links.remove(base_in.links[0])
                mix = nt.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                mix.blend_type = "MIX"
                mix.location = (bsdf.location.x - 220, bsdf.location.y + 180)
                mix.inputs["Factor"].default_value = 0.84
                nt.links.new(src_socket, mix.inputs["A"])
                mix.inputs["B"].default_value = enamel_col
                nt.links.new(mix.outputs["Result"], base_in)
            else:
                base_in.default_value = enamel_col

            # Porcelain enamel sheen (non-metallic enamel coat over subtle worn texture)
            met_in = bsdf.inputs["Metallic"]
            if met_in.is_linked:
                src_m = met_in.links[0].from_socket
                nt.links.remove(met_in.links[0])
                mm = nt.nodes.new("ShaderNodeMath")
                mm.operation = "MULTIPLY"
                mm.location = (bsdf.location.x - 220, bsdf.location.y - 40)
                mm.inputs[1].default_value = 0.25
                nt.links.new(src_m, mm.inputs[0])
                nt.links.new(mm.outputs["Value"], met_in)
            else:
                met_in.default_value = 0.15

            if "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = 0.88
                bsdf.inputs["Coat Roughness"].default_value = 0.08


# ---------------------------------------------------------------------------
# BUILDERS: WORKBENCH, ARCHITECTURE, JOB-CASE CABINET, PROPS, AMBIENT LIFE
# ---------------------------------------------------------------------------

def _build_workbench(col, mats):
    """Heavy 6-plank oiled-oak letterpress workbench with top surface at exact Z = 0.000."""
    top_z = BENCH["top_z"]
    w = BENCH["width_x"]
    d = BENCH["depth_y"]
    t = BENCH["thickness_z"]
    floor_z = BENCH["floor_z"]

    # 6 individual chamfered oak planks along X (breadboard cleats at +/- X ends)
    cleat_w = 0.085
    inner_w = w - 2.0 * cleat_w
    n_planks = 6
    plank_d = d / n_planks
    gap = 0.0015

    for i in range(n_planks):
        y_center = -0.5 * d + (i + 0.5) * plank_d
        # Tiny realistic height micro-step (<0.25mm) never exceeding Z=0.000 on hero planks
        z_micro = 0.0 if 1 <= i <= 4 else -0.00025
        _make_bevel_box(
            f"Env_Bench_Plank_{i+1:02d}",
            size=(inner_w - 0.001, plank_d - gap, t),
            center=(0.0, y_center, top_z - 0.5 * t + z_micro),
            col=col,
            mat=mats["oak_bench"],
            bevel_width=0.0032,
            bevel_segments=2,
            uv_scale=0.85,
        )

    # End breadboard cleats (grain rotated 90 deg visually via UV)
    for side, sx in (("L", -1.0), ("R", 1.0)):
        _make_bevel_box(
            f"Env_Bench_Cleat_{side}",
            size=(cleat_w, d, t),
            center=(sx * (0.5 * w - 0.5 * cleat_w), 0.0, top_z - 0.5 * t),
            col=col,
            mat=mats["oak_bench"],
            bevel_width=0.0035,
            bevel_segments=2,
            uv_scale=0.85,
        )

    # Heavy oak apron rails underneath (Z = -0.175 .. -0.068)
    apron_h = 0.115
    apron_z = top_z - t - 0.5 * apron_h
    inset_x = 0.10
    inset_y = 0.075
    _make_bevel_box(
        "Env_Bench_Apron_Front",
        size=(w - 2.0 * inset_x, 0.036, apron_h),
        center=(0.0, -0.5 * d + inset_y, apron_z),
        col=col, mat=mats["oak_dark"], bevel_width=0.003,
    )
    _make_bevel_box(
        "Env_Bench_Apron_Back",
        size=(w - 2.0 * inset_x, 0.036, apron_h),
        center=(0.0, 0.5 * d - inset_y, apron_z),
        col=col, mat=mats["oak_dark"], bevel_width=0.003,
    )
    for side, sx in (("L", -1.0), ("R", 1.0)):
        _make_bevel_box(
            f"Env_Bench_Apron_{side}",
            size=(0.036, d - 2.0 * inset_y, apron_h),
            center=(sx * (0.5 * w - inset_x), 0.0, apron_z),
            col=col, mat=mats["oak_dark"], bevel_width=0.003,
        )

    # 4 stout 92x92mm chamfered oak legs + lower storage shelf
    leg_h = (top_z - t) - floor_z
    leg_z = floor_z + 0.5 * leg_h
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            tag = f"{'L' if sx < 0 else 'R'}{'F' if sy < 0 else 'B'}"
            _make_bevel_box(
                f"Env_Bench_Leg_{tag}",
                size=(0.092, 0.092, leg_h),
                center=(sx * (0.5 * w - 0.13), sy * (0.5 * d - 0.11), leg_z),
                col=col, mat=mats["oak_dark"], bevel_width=0.005,
            )

    _make_bevel_box(
        "Env_Bench_LowerShelf",
        size=(w - 0.34, d - 0.28, 0.032),
        center=(0.0, 0.0, floor_z + 0.22),
        col=col, mat=mats["oak_dark"], bevel_width=0.003,
    )

    # Subtle recessed iron lag-bolt heads along front apron
    for bx in (-0.84, -0.35, 0.35, 0.84):
        _make_cylinder(
            f"Env_Bench_Bolt_{bx:+.2f}",
            radius=0.0085, depth=0.009,
            center=(bx, -0.5 * d + inset_y - 0.020, apron_z),
            col=col, mat=mats["iron_dark"], segments=6, bevel_width=0.001,
            rotation=(math.radians(90.0), 0.0, 0.0),
        )


def _build_room_and_window(col, mats):
    """Enclosed heritage printshop room with tall multipane left industrial window."""
    wx = ROOM["window_wall_x"]       # -1.55
    by = ROOM["back_wall_y"] + 0.22  # +1.47 (extra depth so job-case cabinet melts into bokeh!)
    rx = ROOM["right_wall_x"]        # +2.20
    cz = ROOM["ceiling_z"]           # +2.65
    fz = BENCH["floor_z"]            # -0.82
    fy = -2.65                       # Behind camera closure wall

    wall_t = 0.16
    room_w = rx - wx
    room_d = by - fy
    room_h = cz - fz
    cx = 0.5 * (wx + rx)
    cy = 0.5 * (fy + by)

    # Floor & Ceiling
    _make_bevel_box(
        "Env_Room_Floor",
        size=(room_w + 0.4, room_d + 0.4, 0.08),
        center=(cx, cy, fz - 0.04),
        col=col, mat=mats["oak_dark"], bevel_width=0.0, uv_scale=0.65,
    )
    _make_bevel_box(
        "Env_Room_Ceiling",
        size=(room_w + 0.4, room_d + 0.4, 0.10),
        center=(cx, cy, cz + 0.05),
        col=col, mat=mats["plaster"], bevel_width=0.0, uv_scale=0.5,
    )
    # Exposed dark timber ceiling joists
    for jx in (-1.15, -0.25, 0.65, 1.55):
        _make_bevel_box(
            f"Env_Ceiling_Joist_{jx:+.2f}",
            size=(0.12, room_d, 0.16),
            center=(jx, cy, cz - 0.08),
            col=col, mat=mats["oak_dark"], bevel_width=0.006,
        )

    # Back Wall (Y = +1.25): aged brick dado (fz..0.42) + oak chair rail + lime plaster (0.47..cz)
    dado_top = 0.42
    _make_bevel_box(
        "Env_BackWall_BrickDado",
        size=(room_w + 0.3, wall_t, dado_top - fz),
        center=(cx, by + 0.5 * wall_t, 0.5 * (fz + dado_top)),
        col=col, mat=mats["brick"], bevel_width=0.0, uv_scale=0.75,
    )
    _make_bevel_box(
        "Env_BackWall_ChairRail",
        size=(room_w + 0.2, 0.045, 0.055),
        center=(cx, by - 0.015, dado_top + 0.025),
        col=col, mat=mats["oak_dark"], bevel_width=0.005,
    )
    _make_bevel_box(
        "Env_BackWall_Plaster",
        size=(room_w + 0.3, wall_t, cz - (dado_top + 0.04)),
        center=(cx, by + 0.5 * wall_t, 0.5 * ((dado_top + 0.04) + cz)),
        col=col, mat=mats["plaster"], bevel_width=0.0, uv_scale=0.60,
    )

    # Right Wall (X = +2.20) & Behind-Camera Closure Wall (Y = -2.65)
    _make_bevel_box(
        "Env_RightWall",
        size=(wall_t, room_d + 0.3, room_h),
        center=(rx + 0.5 * wall_t, cy, 0.5 * (fz + cz)),
        col=col, mat=mats["plaster"], bevel_width=0.0, uv_scale=0.60,
    )
    _make_bevel_box(
        "Env_BehindWall",
        size=(room_w + 0.3, wall_t, room_h),
        center=(cx, fy - 0.5 * wall_t, 0.5 * (fz + cz)),
        col=col, mat=mats["brick"], bevel_width=0.0, uv_scale=0.65,
    )

    # -------------------------------------------------------------------------
    # Left Wall (X = -1.55) with TALL MULTIPANE INDUSTRIAL WINDOW
    # Opening spans Y in [-0.90, +0.90] (width 1.80m), Z in [-0.04, 2.32] (height 2.36m).
    # Carefully spaced mullions so the sun ray to PRESS["platen_open_center"]
    # passes cleanly through the middle of an open pane, while surrounding bars
    # cast rich diagonal window-frame sunlight shafts onto the bench and back wall!
    # -------------------------------------------------------------------------
    win_y0, win_y1 = -0.90, 0.90
    win_z0, win_z1 = -0.04, 2.32
    left_cx = wx - 0.5 * wall_t

    # Wall below window
    _make_bevel_box(
        "Env_LeftWall_Lower",
        size=(wall_t, room_d + 0.3, win_z0 - fz),
        center=(left_cx, cy, 0.5 * (fz + win_z0)),
        col=col, mat=mats["brick"], bevel_width=0.0, uv_scale=0.75,
    )
    # Wall above window
    _make_bevel_box(
        "Env_LeftWall_Header",
        size=(wall_t, room_d + 0.3, cz - win_z1),
        center=(left_cx, cy, 0.5 * (win_z1 + cz)),
        col=col, mat=mats["plaster"], bevel_width=0.0, uv_scale=0.60,
    )
    # Wall pier front of window (Y in [fy, win_y0])
    _make_bevel_box(
        "Env_LeftWall_PierFront",
        size=(wall_t, win_y0 - fy, win_z1 - win_z0),
        center=(left_cx, 0.5 * (fy + win_y0), 0.5 * (win_z0 + win_z1)),
        col=col, mat=mats["brick"], bevel_width=0.0, uv_scale=0.75,
    )
    # Wall pier back of window (Y in [win_y1, by])
    _make_bevel_box(
        "Env_LeftWall_PierBack",
        size=(wall_t, by - win_y1, win_z1 - win_z0),
        center=(left_cx, 0.5 * (win_y1 + by), 0.5 * (win_z0 + win_z1)),
        col=col, mat=mats["brick"], bevel_width=0.0, uv_scale=0.75,
    )

    # Heavy oiled oak window sill & perimeter iron frame
    _make_bevel_box(
        "Env_Window_OakSill",
        size=(0.24, (win_y1 - win_y0) + 0.14, 0.048),
        center=(wx - 0.04, 0.5 * (win_y0 + win_y1), win_z0 + 0.022),
        col=col, mat=mats["oak_dark"], bevel_width=0.005,
    )
    frame_x = wx - 0.05
    frame_t = 0.045
    win_w = win_y1 - win_y0
    win_h = win_z1 - win_z0
    # Outer iron jambs/head/bottom
    for tag, sy in (("Front", win_y0 + 0.02), ("Back", win_y1 - 0.02)):
        _make_bevel_box(
            f"Env_Window_Jamb_{tag}",
            size=(0.06, frame_t, win_h),
            center=(frame_x, sy, 0.5 * (win_z0 + win_z1)),
            col=col, mat=mats["iron_dark"], bevel_width=0.003,
        )
    for tag, sz in (("Bot", win_z0 + 0.045), ("Top", win_z1 - 0.02)):
        _make_bevel_box(
            f"Env_Window_Rail_{tag}",
            size=(0.06, win_w, frame_t),
            center=(frame_x, 0.5 * (win_y0 + win_y1), sz),
            col=col, mat=mats["iron_dark"], bevel_width=0.003,
        )

    # Multipane wrought-iron mullions:
    # Front pane Y in [-0.90, -0.02] gives unobstructed golden raking sun to platen, copper bed & ink disc,
    # while Y=(-0.02, +0.36, +0.72) & Z=(0.40, 0.96, 1.50, 1.98) carve crisp diagonal window-mullion
    # light-and-shadow bars across the darkened walnut California job-case cabinet & brick wall!
    for idx, my in enumerate((-0.02, 0.36, 0.72)):
        _make_bevel_box(
            f"Env_Window_MullionV_{idx+1}",
            size=(0.042, 0.038, win_h),
            center=(frame_x, my, 0.5 * (win_z0 + win_z1)),
            col=col, mat=mats["iron_dark"], bevel_width=0.002,
        )
    for idx, mz in enumerate((0.40, 0.96, 1.50, 1.98)):
        _make_bevel_box(
            f"Env_Window_MullionH_{idx+1}",
            size=(0.042, win_w, 0.036),
            center=(frame_x, 0.5 * (win_y0 + win_y1), mz),
            col=col, mat=mats["iron_dark"], bevel_width=0.002,
        )


def _build_california_job_case_cabinet(col, mats):
    """
    Authentic Antique Walnut-Oak California Job-Case Letterpress Type Cabinet along the back wall.
    Shifted +22cm deeper (Y in [+1.00, +1.44]) so shallow cinema DOF melts the brass pulls
    and warm aged parchment labels into sumptuous background bokeh!
    """
    cab_x0, cab_x1 = -0.74, 0.86
    cab_cx = 0.5 * (cab_x0 + cab_x1)
    cab_w = cab_x1 - cab_x0       # 1.60 m
    cab_y0, cab_y1 = 1.00, 1.44
    cab_cy = 0.5 * (cab_y0 + cab_y1)
    cab_d = cab_y1 - cab_y0       # 0.44 m
    fz = BENCH["floor_z"]         # -0.82
    top_z = 0.92
    cab_h = top_z - fz            # 1.74 m

    # Main solid oak carcass sides, back, center stile, top slab & gallery lip
    panel_t = 0.038
    _make_bevel_box(
        "Env_JobCase_BackPanel",
        size=(cab_w, 0.026, cab_h),
        center=(cab_cx, cab_y1 - 0.013, fz + 0.5 * cab_h),
        col=col, mat=mats["oak_dark"], bevel_width=0.002,
    )
    for tag, px in (("L", cab_x0 + 0.5 * panel_t), ("Mid", cab_cx), ("R", cab_x1 - 0.5 * panel_t)):
        _make_bevel_box(
            f"Env_JobCase_Stile_{tag}",
            size=(panel_t, cab_d, cab_h - 0.04),
            center=(px, cab_cy, fz + 0.5 * (cab_h - 0.04)),
            col=col, mat=mats["oak_cabinet"], bevel_width=0.004,
        )
    # Recessed plinth base & bevelled top work counter
    _make_bevel_box(
        "Env_JobCase_Plinth",
        size=(cab_w - 0.04, cab_d - 0.04, 0.10),
        center=(cab_cx, cab_cy + 0.02, fz + 0.05),
        col=col, mat=mats["oak_dark"], bevel_width=0.003,
    )
    _make_bevel_box(
        "Env_JobCase_TopSlab",
        size=(cab_w + 0.04, cab_d + 0.04, 0.042),
        center=(cab_cx, cab_cy - 0.01, top_z - 0.021),
        col=col, mat=mats["oak_cabinet"], bevel_width=0.005,
    )
    # Back lip gallery rail on top of cabinet
    _make_bevel_box(
        "Env_JobCase_TopGallery",
        size=(cab_w + 0.02, 0.024, 0.055),
        center=(cab_cx, cab_y1 - 0.01, top_z + 0.026),
        col=col, mat=mats["oak_cabinet"], bevel_width=0.003,
    )

    # Drawers: 2 columns x 14 rows from plinth to top (top 9 rows visible above bench!)
    col_w = 0.5 * (cab_w - 3.0 * panel_t) - 0.006
    n_rows = 14
    z_bot = fz + 0.12
    z_top = top_z - 0.055
    row_pitch = (z_top - z_bot) / n_rows
    drawer_h = row_pitch - 0.007

    # Authentic living printshop pull-out offsets (meters toward -Y):
    # 3 prominently cracked-open drawers (3.4..4.4 cm ajar!) revealing dark oak side rails,
    # recessed inner divider lips & lead-sort rims catching golden raking sun highlights!
    pull_map = {
        (0, 12): 0.042,
        (1, 11): 0.036,
        (0, 9):  0.038,
        (1, 9):  0.016,
        (1, 8):  0.028,
        (0, 7):  0.014,
    }

    for ci, col_cx in enumerate((cab_x0 + panel_t + 0.5 * col_w + 0.003,
                                 cab_cx + 0.5 * panel_t + 0.5 * col_w + 0.003)):
        for ri in range(n_rows):
            dz = z_bot + (ri + 0.5) * row_pitch
            pull = pull_map.get((ci, ri), 0.0)
            front_y = cab_y0 + 0.012 - pull

            # Drawer oak face
            _make_bevel_box(
                f"Env_JobCase_Drawer_C{ci}_R{ri:02d}",
                size=(col_w, 0.024, drawer_h),
                center=(col_cx, front_y, dz),
                col=col, mat=mats["oak_cabinet"], bevel_width=0.0035,
            )

            # If pulled ajar, build true hollow wooden drawer box + crisp oak divider lips
            # + shadowy lead-type sorts nested inside so golden window light kisses the rims!
            if pull > 0.008:
                box_d = pull + 0.055
                box_cy = front_y + 0.5 * box_d + 0.010
                inner_h = drawer_h - 0.016
                side_t = 0.010
                # Left & right drawer side walls
                for s_tag, sx_dir in (("L", -1.0), ("R", 1.0)):
                    _make_bevel_box(
                        f"Env_JobCase_DrawerSide{s_tag}_C{ci}_R{ri:02d}",
                        size=(side_t, box_d, inner_h),
                        center=(col_cx + sx_dir * (0.5 * col_w - 0.5 * side_t - 0.004), box_cy, dz - 0.004),
                        col=col, mat=mats["oak_cabinet"], bevel_width=0.0015,
                    )
                # Dark recessed drawer bottom
                _make_bevel_box(
                    f"Env_JobCase_DrawerFloor_C{ci}_R{ri:02d}",
                    size=(col_w - 0.022, box_d, 0.010),
                    center=(col_cx, box_cy, dz - 0.5 * inner_h + 0.002),
                    col=col, mat=mats["oak_dark"], bevel_width=0.001,
                )
                # 4 authentic California job-case thin wooden inner divider lips catching golden rim light!
                for di, frac_x in enumerate((-0.30, -0.10, 0.12, 0.31)):
                    _make_bevel_box(
                        f"Env_JobCase_Div{di}_C{ci}_R{ri:02d}",
                        size=(0.006, box_d - 0.008, inner_h - 0.006),
                        center=(col_cx + frac_x * col_w, box_cy, dz - 0.006),
                        col=col, mat=mats["oak_cabinet"], bevel_width=0.001,
                    )
                # Cross divider rail near front opening
                if pull >= 0.028:
                    _make_bevel_box(
                        f"Env_JobCase_DivCross_C{ci}_R{ri:02d}",
                        size=(col_w - 0.024, 0.006, inner_h - 0.008),
                        center=(col_cx, front_y + 0.032, dz - 0.007),
                        col=col, mat=mats["oak_cabinet"], bevel_width=0.001,
                    )

            # Only detail brass pulls & label cards on drawers above floor-obscured zone (ri >= 5)
            if ri >= 5:
                # Antique brass cup pull handle centered below label card
                _make_bevel_box(
                    f"Env_JobCase_Pull_C{ci}_R{ri:02d}",
                    size=(0.082, 0.018, 0.022),
                    center=(col_cx, front_y - 0.018, dz - 0.014),
                    col=col, mat=mats["brass"], bevel_width=0.004,
                )
                # Brass label frame + warm ivory type-face specimen card
                _make_bevel_box(
                    f"Env_JobCase_LabelFrame_C{ci}_R{ri:02d}",
                    size=(0.098, 0.006, 0.028),
                    center=(col_cx, front_y - 0.014, dz + 0.016),
                    col=col, mat=mats["brass"], bevel_width=0.0015,
                )
                _make_bevel_box(
                    f"Env_JobCase_LabelCard_C{ci}_R{ri:02d}",
                    size=(0.084, 0.004, 0.020),
                    center=(col_cx, front_y - 0.0165, dz + 0.016),
                    col=col, mat=mats["cabinet_label"], bevel_width=0.0005,
                )

    # Back wall floating oak reference shelf above the job-case cabinet (Z = 1.24m, shifted +0.22m with wall)
    shelf_z = 1.24
    shelf_y = 1.33
    shelf_w = 2.08
    shelf_d = 0.26
    _make_bevel_box(
        "Env_WallShelf_OakPlank",
        size=(shelf_w, shelf_d, 0.036),
        center=(0.08, shelf_y, shelf_z),
        col=col, mat=mats["oak_cabinet"], bevel_width=0.004,
    )
    # Cast-iron wall shelf brackets
    for bx in (-0.72, 0.08, 0.88):
        _make_bevel_box(
            f"Env_ShelfBracket_V_{bx:+.2f}",
            size=(0.024, 0.022, 0.20),
            center=(bx, 1.452, shelf_z - 0.115),
            col=col, mat=mats["iron_dark"], bevel_width=0.002,
        )
        _make_bevel_box(
            f"Env_ShelfBracket_H_{bx:+.2f}",
            size=(0.024, 0.21, 0.020),
            center=(bx, 1.355, shelf_z - 0.026),
            col=col, mat=mats["iron_dark"], bevel_width=0.002,
        )
        # Diagonal strut
        _make_bevel_box(
            f"Env_ShelfBracket_Diag_{bx:+.2f}",
            size=(0.018, 0.21, 0.016),
            center=(bx, 1.375, shelf_z - 0.105),
            col=col, mat=mats["iron_dark"], bevel_width=0.002,
            rotation=(math.radians(44.0), 0.0, 0.0),
        )


def _build_ink_tin(name, center, col, mats, label_mat, radius=0.044, height=0.095, rot_z=0.0):
    """Authentic cylindrical vintage letterpress ink tin with rolled rims & aged parchment label."""
    cx, cy, cz = center
    _make_cylinder(
        f"{name}_Body", radius=radius, depth=height,
        center=(cx, cy, cz + 0.5 * height), col=col, mat=mats["tin_body"],
        segments=32, bevel_width=0.002,
    )
    _make_cylinder(
        f"{name}_Lid", radius=radius * 1.045, depth=0.014,
        center=(cx, cy, cz + height - 0.005), col=col, mat=mats["tin_body"],
        segments=32, bevel_width=0.002,
    )
    _make_cylinder(
        f"{name}_LabelCream", radius=radius * 1.012, depth=height * 0.64,
        center=(cx, cy, cz + 0.48 * height), col=col, mat=mats["aged_label"],
        segments=32, bevel_width=0.0005,
    )
    _make_cylinder(
        f"{name}_LabelBand", radius=radius * 1.016, depth=height * 0.20,
        center=(cx, cy, cz + 0.56 * height), col=col, mat=label_mat,
        segments=32, bevel_width=0.0004,
    )


def _build_amber_apothecary_bottle(name, center, col, mats, radius=0.032, height=0.145):
    """Turned dark amber glass printshop solvent/linseed-oil bottle with cork stopper & aged label."""
    cx, cy, cz = center
    # Cylindrical lower body
    body_h = height * 0.60
    _make_cylinder(
        f"{name}_Body", radius=radius, depth=body_h,
        center=(cx, cy, cz + 0.5 * body_h), col=col, mat=mats["amber_glass"],
        segments=32, bevel_width=0.003,
    )
    # Tapered glass shoulder
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=radius, radius2=radius * 0.38, depth=height * 0.20)
    bm.normal_update()
    m_sh = bpy.data.meshes.new(f"{name}_Shoulder")
    bm.to_mesh(m_sh)
    bm.free()
    o_sh = bpy.data.objects.new(f"{name}_Shoulder", m_sh)
    o_sh.location = Vector((cx, cy, cz + body_h + height * 0.095))
    o_sh.data.materials.append(mats["amber_glass"])
    _set_smooth(o_sh)
    _link_obj(o_sh, col)
    # Slender neck + lip + cork stopper
    neck_z = cz + body_h + height * 0.24
    _make_cylinder(
        f"{name}_Neck", radius=radius * 0.36, depth=height * 0.14,
        center=(cx, cy, neck_z), col=col, mat=mats["amber_glass"], segments=24, bevel_width=0.001,
    )
    _make_cylinder(
        f"{name}_Lip", radius=radius * 0.44, depth=0.008,
        center=(cx, cy, neck_z + height * 0.068), col=col, mat=mats["amber_glass"], segments=24, bevel_width=0.0015,
    )
    _make_cylinder(
        f"{name}_Cork", radius=radius * 0.30, depth=0.022,
        center=(cx, cy, neck_z + height * 0.098), col=col, mat=mats["cork"], segments=20, bevel_width=0.002,
    )
    # Aged parchment apothecary label with vermilion accent stripe
    _make_cylinder(
        f"{name}_Label", radius=radius * 1.015, depth=body_h * 0.56,
        center=(cx, cy, cz + body_h * 0.52), col=col, mat=mats["aged_label"], segments=32, bevel_width=0.0004,
    )
    _make_cylinder(
        f"{name}_LabelRule", radius=radius * 1.019, depth=body_h * 0.10,
        center=(cx, cy, cz + body_h * 0.64), col=col, mat=mats["tin_label_vermilion"], segments=32, bevel_width=0.0003,
    )


def _build_fanned_proof_sheets(col, mats, center, yaw_deg=-15.0):
    """Warm aged-ivory loose stack of 10 thin staggered cotton proof sheets (replaces stark white block!)."""
    cx, cy, cz = center
    rng = random.Random(7124)
    n_sheets = 10
    sheet_t = 0.00085
    for si in range(n_sheets):
        dx = rng.uniform(-0.0045, 0.0045)
        dy = rng.uniform(-0.0040, 0.0040)
        dyaw = math.radians(yaw_deg + rng.uniform(-3.8, 3.8))
        sz = cz + (si + 0.5) * (sheet_t + 0.00025)
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=8, y_segments=8, size=1.0)
        for v in bm.verts:
            u, w = v.co.x, v.co.y
            v.co.x = u * 0.088
            v.co.y = w * 0.118
            # Subtle organic curled corner lift on top 3 sheets!
            curl = 0.0
            if si >= n_sheets - 3 and u < -0.35 and w < -0.35:
                curl = 0.0028 * ((-u - 0.35) * (-w - 0.35)) * (si - (n_sheets - 4))
            v.co.z = curl
        bm.normal_update()
        _box_uv_project(bm, scale=4.0)
        m_s = bpy.data.meshes.new(f"Env_Bench_ProofSheet_{si+1:02d}")
        bm.to_mesh(m_s)
        bm.free()
        o_s = bpy.data.objects.new(f"Env_Bench_ProofSheet_{si+1:02d}", m_s)
        o_s.location = Vector((cx + dx, cy + dy, sz))
        o_s.rotation_euler = Euler((0.0, 0.0, dyaw), "XYZ")
        if si == n_sheets - 1:
            o_s.data.materials.append(mats["proof_top"])
        else:
            o_s.data.materials.append(mats["cotton_ivory"] if si % 2 == 0 else mats["aged_label"])
        sol = o_s.modifiers.new("Solidify", "SOLIDIFY")
        sol.thickness = sheet_t
        sol.offset = 0.0
        _set_smooth(o_s)
        _link_obj(o_s, col)


def _build_polyhaven_props(col, mats):
    """
    Place Poly Haven CC0 3D models cleanly across ceiling, back wall, shelf, cabinet top,
    and far bench corners — strictly outside HERO_CLEARANCE.
    """
    shelf_top_z = 1.24 + 0.018   # 1.258 m
    cab_top_z = 0.920            # 0.920 m
    y_shift = 0.22               # Matches +22cm deeper cabinet & back wall

    # 1. Hanging Vintage Green-Enamel Workshop Lamp (Poly Haven hanging_industrial_lamp)
    #    Raised ~10cm & shifted slightly back-right (0.34, 0.38, canopy=1.70 -> shade bottom ~0.92m)
    #    so it NEVER stamps a clipped white reflection onto the ink disc, while gracefully
    #    crowning the top of 9:16 with warm vintage amber elegance!
    lamps = _append_polyhaven_objects("hanging_industrial_lamp", col)
    if lamps:
        lamp = lamps[0]
        lamp.name = "Env_HangingLamp_Hero"
        lamp.scale = (0.54, 0.54, 0.54)
        lamp_x, lamp_y = 0.34, 0.38
        lamp_canopy_z = 1.62
        lamp.location = Vector((lamp_x, lamp_y, lamp_canopy_z))
        _recolor_hanging_lamp_to_green_enamel(lamp)
        # Prevent frosted lamp diffuser bowl from stamping a bright white oval specular onto
        # the curved glossy red ink disc while keeping full direct camera & diffuse visibility!
        if hasattr(lamp, "visible_glossy"):
            lamp.visible_glossy = False
        rod_h = ROOM["ceiling_z"] - lamp_canopy_z + 0.04
        _make_cylinder(
            "Env_HangingLamp_ConduitRod",
            radius=0.0085, depth=rod_h,
            center=(lamp_x, lamp_y, lamp_canopy_z + 0.5 * rod_h - 0.02),
            col=col, mat=mats["iron_dark"], segments=16, bevel_width=0.0,
        )

    # 2. Encyclopedia Set on Upper Back Shelf (skipping rogue Sphere_stash_0!)
    books = _append_polyhaven_objects(
        "book_encyclopedia_set_01", col,
        filter_fn=lambda n: "book" in n.lower() and "sphere" not in n.lower(),
    )
    if books:
        books.sort(key=lambda o: o.name)
        kept = books[:15]
        for extra in books[15:]:
            bpy.data.objects.remove(extra, do_unlink=True)
        x_cursor = 0.12
        for idx, b in enumerate(kept):
            b.scale = (0.86, 0.86, 0.86)
            b.rotation_euler = Euler((0.0, 0.0, math.radians(180.0)), "XYZ")
            if idx == len(kept) - 1:
                b.rotation_euler = Euler((0.0, math.radians(-14.0), math.radians(180.0)), "XYZ")
                b.location = Vector((x_cursor + 0.045, 1.10 + y_shift, shelf_top_z + 0.004))
            else:
                b.location = Vector((x_cursor, 1.11 + y_shift, shelf_top_z))
                x_cursor += 0.028

    # 3. Decorative Hardcover Books on Left Shelf & Cabinet Top
    dec_books = _append_polyhaven_objects(
        "decorative_book_set_01", col,
        filter_fn=lambda n: "hardcover" in n.lower(),
    )
    if dec_books:
        dec_books.sort(key=lambda o: o.name)
        chosen = dec_books[:9]
        for extra in dec_books[9:]:
            bpy.data.objects.remove(extra, do_unlink=True)
        x_cur = -0.76
        for b in chosen[:6]:
            b.scale = (0.85, 0.85, 0.85)
            b.rotation_euler = Euler((0.0, 0.0, math.radians(180.0)), "XYZ")
            b.location = Vector((x_cur, 1.11 + y_shift, shelf_top_z))
            x_cur += 0.032
        z_cur = cab_top_z
        for idx, b in enumerate(chosen[6:9]):
            b.scale = (0.85, 0.85, 0.85)
            b.rotation_euler = Euler((0.0, math.radians(90.0), math.radians(14.0 - idx * 7.0)), "XYZ")
            b.location = Vector((0.54, 0.99 + y_shift, z_cur + 0.015))
            z_cur += 0.030

    # 4. Artisan Ceramic Stoneware Crock on Upper Back Shelf
    vases = _append_polyhaven_objects("ceramic_vase_01", col)
    if vases:
        v = vases[0]
        v.name = "Env_Shelf_CeramicCrock"
        v.scale = (0.52, 0.52, 0.52)
        v.location = Vector((-0.14, 1.10 + y_shift, shelf_top_z - 0.001))
        for bi, (dx, dy, rx, ry) in enumerate(((-0.012, 0.0, 8.0, 12.0), (0.014, 0.008, -6.0, -14.0))):
            _make_cylinder(
                f"Env_Shelf_BrushHandle_{bi+1}",
                radius=0.006, depth=0.26,
                center=(-0.14 + dx, 1.10 + y_shift + dy, shelf_top_z + 0.14),
                col=col, mat=mats["walnut_handle"], segments=12,
                rotation=(math.radians(rx), math.radians(ry), 0.0),
            )

    # 5. Vintage Metal Solvent/Cleaner Tins on Shelf & Cabinet Top
    tins = _append_polyhaven_objects("cleaner_tin_01", col)
    if tins:
        tin1 = tins[0]
        tin1.name = "Env_Shelf_SolventTin_01"
        tin1.scale = (1.05, 1.05, 1.05)
        tin1.location = Vector((0.84, 1.08 + y_shift, shelf_top_z))
        tin1.rotation_euler = Euler((0.0, 0.0, math.radians(-26.0)), "XYZ")

        tin2 = tin1.copy()
        tin2.data = tin1.data
        tin2.name = "Env_Cab_SolventTin_02"
        tin2.scale = (0.95, 0.95, 0.95)
        tin2.location = Vector((0.73, 0.95 + y_shift, cab_top_z))
        tin2.rotation_euler = Euler((0.0, 0.0, math.radians(38.0)), "XYZ")
        _link_obj(tin2, col)

    # 6. Printshop Proof Paper Stack on Cabinet Top ONLY (back-right bench slab replaced below!)
    pads = _append_polyhaven_objects(
        "office_notepads", col,
        filter_fn=lambda n: "a4_stack" in n.lower() or "note_stack" in n.lower(),
    )
    for p in pads:
        if "a4_stack" in p.name.lower():
            p.name = "Env_Cab_ProofStack"
            p.scale = (0.95, 0.95, 1.4)
            p.location = Vector((-0.38, 0.98 + y_shift, cab_top_z))
            p.rotation_euler = Euler((0.0, 0.0, math.radians(8.0)), "XYZ")
        else:
            p.name = "Env_Cab_OrderPad"
            p.scale = (1.0, 1.0, 1.2)
            p.location = Vector((-0.14, 0.95 + y_shift, cab_top_z))
            p.rotation_euler = Euler((0.0, 0.0, math.radians(-12.0)), "XYZ")

    # 7. Framed Vintage Letterpress Broadsides on Back Plaster Wall
    frames = _append_polyhaven_objects("hanging_picture_frame_01", col)
    if frames:
        f1 = frames[0]
        f1.name = "Env_Wall_BroadsideFrame_L"
        f1.scale = (0.62, 0.62, 0.62)
        f1.location = Vector((-1.08, ROOM["back_wall_y"] + y_shift - 0.008, 1.15))
        for i, slot in enumerate(f1.material_slots):
            if slot.material and "artwork" in slot.material.name.lower():
                f1.material_slots[i].material = mats["broadside_a"]

        f2 = f1.copy()
        f2.data = f1.data.copy()
        f2.name = "Env_Wall_BroadsideFrame_R"
        f2.scale = (0.48, 0.48, 0.48)
        # Positioned above right brick dado so its dark walnut molding & aged specimen
        # border peek quietly in the shadowy upper-right bokeh of 9:16!
        f2.location = Vector((1.22, ROOM["back_wall_y"] + y_shift - 0.008, 0.72))
        for i, slot in enumerate(f2.material_slots):
            if slot.material and ("artwork" in slot.material.name.lower() or "broadside" in slot.material.name.lower()):
                f2.material_slots[i].material = mats["broadside_a"]
        _link_obj(f2, col)

    # Quiet dark-oak wall ledge along the right brick wall (Z = 0.245m, Y = 1.38m)
    # Visible softly in upper-right bokeh of BOTH 16:9 (v~0.88) and 9:16 (v~0.79) — dark bottle-green
    # apothecary bottle + aged pewter ink tin catching delicate specular rim glints without clutter!
    ledge_z = 0.245
    _make_bevel_box(
        "Env_RightBrick_Ledge",
        size=(0.60, 0.16, 0.026),
        center=(1.34, 1.38, ledge_z - 0.013),
        col=col, mat=mats["oak_dark"], bevel_width=0.003,
    )
    _build_amber_apothecary_bottle("Env_RightLedge_GreenBottle", (1.26, 1.36, ledge_z), col, mats, radius=0.030, height=0.145)
    for part_s in ("Body", "Shoulder", "Neck", "Lip"):
        bo = bpy.data.objects.get(f"Env_RightLedge_GreenBottle_{part_s}")
        if bo and bo.data and bo.data.materials:
            bo.data.materials[0] = mats["green_glass"]
    _build_ink_tin("Env_RightLedge_InkTin", (1.42, 1.37, ledge_z), col, mats, mats["tin_label_slate"], radius=0.038, height=0.088)

    # 8. Custom Heritage Ink Tins & Rolled Cotton Rag Paper Stock on Cabinet Top
    _build_ink_tin("Env_Cab_InkTin_Vermilion", (0.14, 0.97 + y_shift, cab_top_z), col, mats, mats["tin_label_vermilion"], radius=0.044, height=0.105)
    _build_ink_tin("Env_Cab_InkTin_Slate", (0.26, 1.02 + y_shift, cab_top_z), col, mats, mats["tin_label_slate"], radius=0.040, height=0.092)
    _build_ink_tin("Env_Shelf_InkTin_Vermilion", (-0.34, 1.09 + y_shift, shelf_top_z), col, mats, mats["tin_label_vermilion"], radius=0.046, height=0.108)

    for ri, (rx, ry, rz, yaw) in enumerate((
        (-0.62, 1.02 + y_shift, cab_top_z + 0.028, 6.0),
        (-0.56, 1.04 + y_shift, cab_top_z + 0.028, -3.0),
        (-0.59, 1.03 + y_shift, cab_top_z + 0.074, 2.0),
    )):
        _make_cylinder(
            f"Env_Cab_PaperRoll_{ri+1}",
            radius=0.027, depth=0.34,
            center=(rx, ry, rz), col=col, mat=mats["cotton_ivory"],
            segments=24, bevel_width=0.002,
            rotation=(math.radians(90.0), 0.0, math.radians(yaw)),
        )

    # Far-left bench ink tins tucked cleanly behind the slate ink-mixing station (zero left-edge cropping!)
    _build_ink_tin("Env_Bench_FarLeft_InkTin", (-0.57, 0.35, BENCH["top_z"]), col, mats, mats["tin_label_vermilion"], radius=0.044, height=0.098)
    _build_ink_tin("Env_Bench_FarLeft_InkTin2", (-0.47, 0.39, BENCH["top_z"]), col, mats, mats["tin_label_slate"], radius=0.036, height=0.082)

    # Far-right bench storytelling cluster (cleanly spaced from brass oil can at (+0.52, +0.18)!):
    _build_fanned_proof_sheets(col, mats, center=(0.72, 0.14, BENCH["top_z"]), yaw_deg=-18.0)
    _build_amber_apothecary_bottle("Env_Bench_AmberBottle_01", (0.60, 0.32, BENCH["top_z"]), col, mats, radius=0.033, height=0.148)
    _build_ink_tin("Env_Bench_FarRight_InkPot", (0.72, 0.34, BENCH["top_z"]), col, mats, mats["tin_label_vermilion"], radius=0.034, height=0.074)

    # Antique conical brass oil can (X = +0.52, Y = +0.18)
    oil_x, oil_y, oil_z = 0.52, 0.18, BENCH["top_z"]
    _make_cylinder(
        "Env_Bench_OilCan_Base", radius=0.036, depth=0.032,
        center=(oil_x, oil_y, oil_z + 0.016), col=col, mat=mats["brass"], segments=28,
    )
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=28, radius1=0.035, radius2=0.009, depth=0.048)
    bm.normal_update()
    m_cone = bpy.data.meshes.new("Env_Bench_OilCan_Shoulder")
    bm.to_mesh(m_cone)
    bm.free()
    o_cone = bpy.data.objects.new("Env_Bench_OilCan_Shoulder", m_cone)
    o_cone.location = Vector((oil_x, oil_y, oil_z + 0.056))
    o_cone.data.materials.append(mats["brass"])
    _set_smooth(o_cone)
    _link_obj(o_cone, col)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.006, radius2=0.0018, depth=0.095)
    bm.normal_update()
    m_sp = bpy.data.meshes.new("Env_Bench_OilCan_Spout")
    bm.to_mesh(m_sp)
    bm.free()
    o_sp = bpy.data.objects.new("Env_Bench_OilCan_Spout", m_sp)
    o_sp.location = Vector((oil_x - 0.008, oil_y - 0.005, oil_z + 0.122))
    o_sp.rotation_euler = Euler((math.radians(8.0), math.radians(-10.0), 0.0), "XYZ")
    o_sp.data.materials.append(mats["brass"])
    _set_smooth(o_sp)
    _link_obj(o_sp, col)


def _build_foreground_bokeh_props(col, mats):
    """
    Storytelling foreground props sitting on the bench front edge (Y in [-0.50, -0.34]),
    strictly OUTSIDE HERO_CLEARANCE (y_min = -0.28).
    Creates lush shallow-DOF cinema framing in both 16:9 and 9:16!
    """
    z0 = BENCH["top_z"]

    # -------------------------------------------------------------------------
    # LEFT FOREGROUND: Authentic dark-walnut ink-stained woodblock letterpress type
    # (varied antique display sizes + carved ornamental borders/pillars — zero toy '+' blocks!),
    # antique brass composing stick with lead sorts, and steel vermilion ink spatula!
    # -------------------------------------------------------------------------
    type_blocks = [
        # (name, (w, d, h), (x, y), yaw_deg, relief_style, ink_mat_key)
        # Foreground-left cluster (cleanly separated from composing stick & spatula, visible in 9:16!)
        ("Env_FG_TypeBlock_01", (0.040, 0.064, 0.0235), (-0.39, -0.37),  12.0, "serif_pillar", "wood_type_inked"),
        ("Env_FG_TypeBlock_02", (0.032, 0.060, 0.0235), (-0.45, -0.39),   8.0, "border_frame", "wood_type_vermilion"),
        ("Env_FG_TypeBlock_03", (0.052, 0.044, 0.0235), (-0.35, -0.45),  -9.0, "medallion",    "wood_type_vermilion"),
        ("Env_FG_TypeBlock_04", (0.036, 0.050, 0.0235), (-0.43, -0.47),  22.0, "serif_pillar", "wood_type_inked"),
        ("Env_FG_TypeBlock_05", (0.026, 0.058, 0.0235), (-0.51, -0.43),  -5.0, "rule_bars",    "wood_type_inked"),
        # Mid-left bench woodtype cluster (strictly X < -0.40, 10cm+ outside HERO_CLEARANCE!)
        # Gently nudged inward/back (+4cm) so they enjoy clean bottom-left breathing room in 16:9!
        ("Env_FG_TypeBlock_06", (0.046, 0.068, 0.0235), (-0.43, -0.01),  16.0, "medallion",    "wood_type_vermilion"),
        ("Env_FG_TypeBlock_07", (0.036, 0.064, 0.0235), (-0.50,  0.04),   7.0, "serif_pillar", "wood_type_inked"),
        ("Env_FG_TypeBlock_08", (0.0235, 0.048, 0.056), (-0.53, -0.05), -18.0, "none",         "wood_type_inked"),
    ]
    for name, (bw, bd, bh), (bx, by), yaw, rstyle, imat_key in type_blocks:
        yaw_r = math.radians(yaw)
        rot_m = Matrix.Rotation(yaw_r, 4, "Z")
        orig = Vector((bx, by, z0))
        _make_bevel_box(
            name, size=(bw, bd, bh),
            center=(bx, by, z0 + 0.5 * bh),
            col=col, mat=mats["wood_type"], bevel_width=0.0014,
            rotation=(0.0, 0.0, yaw_r),
        )
        # Sculpted authentic vintage woodcut relief faces with dried vermilion/carbon ink patina
        rz = bh + 0.0014
        imat = mats[imat_key]
        if rstyle == "serif_pillar":
            for suffix, sz, lpos in (
                ("StemL", (bw * 0.22, bd * 0.72, 0.0032), (-bw * 0.20, 0.0, rz)),
                ("StemR", (bw * 0.22, bd * 0.72, 0.0032), ( bw * 0.20, 0.0, rz)),
                ("CapT",  (bw * 0.78, bd * 0.14, 0.0032), (0.0,  bd * 0.32, rz)),
                ("CapB",  (bw * 0.78, bd * 0.14, 0.0032), (0.0, -bd * 0.32, rz)),
                ("Mid",   (bw * 0.44, bd * 0.11, 0.0032), (0.0,  0.0,       rz)),
            ):
                _make_bevel_box(
                    f"{name}_{suffix}", size=sz, center=orig + (rot_m @ Vector(lpos)),
                    col=col, mat=imat, bevel_width=0.0005, rotation=(0.0, 0.0, yaw_r),
                )
        elif rstyle == "border_frame":
            for suffix, sz, lpos in (
                ("BarT", (bw * 0.78, bd * 0.12, 0.0030), (0.0,  bd * 0.34, rz)),
                ("BarB", (bw * 0.78, bd * 0.12, 0.0030), (0.0, -bd * 0.34, rz)),
                ("BarL", (bw * 0.16, bd * 0.78, 0.0030), (-bw * 0.31, 0.0, rz)),
                ("BarR", (bw * 0.16, bd * 0.78, 0.0030), ( bw * 0.31, 0.0, rz)),
                ("Dia",  (bw * 0.34, bw * 0.34, 0.0030), (0.0, 0.0, rz)),
            ):
                r_extra = math.radians(45.0) if suffix == "Dia" else 0.0
                _make_bevel_box(
                    f"{name}_{suffix}", size=sz, center=orig + (rot_m @ Vector(lpos)),
                    col=col, mat=imat, bevel_width=0.0004, rotation=(0.0, 0.0, yaw_r + r_extra),
                )
        elif rstyle == "medallion":
            _make_cylinder(
                f"{name}_RingOut", radius=min(bw, bd) * 0.38, depth=0.0030,
                center=orig + (rot_m @ Vector((0.0, 0.0, rz))), col=col, mat=imat,
                segments=24, bevel_width=0.0005,
            )
            _make_cylinder(
                f"{name}_BossIn", radius=min(bw, bd) * 0.16, depth=0.0038,
                center=orig + (rot_m @ Vector((0.0, 0.0, rz + 0.0004))), col=col, mat=mats["wood_type_inked"],
                segments=20, bevel_width=0.0004,
            )
        elif rstyle == "rule_bars":
            for ri, rx in enumerate((-0.24, 0.0, 0.24)):
                _make_bevel_box(
                    f"{name}_Rule{ri}", size=(bw * 0.14, bd * 0.80, 0.0030),
                    center=orig + (rot_m @ Vector((bw * rx, 0.0, rz))),
                    col=col, mat=imat, bevel_width=0.0004, rotation=(0.0, 0.0, yaw_r),
                )

    # Antique Brass Printer's Composing Stick (cleanly spaced from TypeBlock_03 & PicaGauge!)
    cs_x, cs_y, cs_yaw = -0.22, -0.425, math.radians(-14.0)
    cs_rot = Matrix.Rotation(cs_yaw, 4, "Z")
    cs_orig = Vector((cs_x, cs_y, z0))

    def _cs_part(pname, size, local_pos, mat):
        world_pos = cs_orig + (cs_rot @ Vector(local_pos))
        _make_bevel_box(
            pname, size=size, center=world_pos, col=col, mat=mat,
            bevel_width=0.0012, rotation=(0.0, 0.0, cs_yaw),
        )

    # Brass base plate, back flange, fixed end wall, sliding knee, and tiny steel lead sorts inside
    _cs_part("Env_FG_CompStick_Base",   (0.155, 0.044, 0.004), (0.0, 0.0, 0.002), mats["brass"])
    _cs_part("Env_FG_CompStick_Back",   (0.155, 0.005, 0.022), (0.0, 0.0195, 0.011), mats["brass"])
    _cs_part("Env_FG_CompStick_End",    (0.006, 0.044, 0.022), (-0.0745, 0.0, 0.011), mats["brass"])
    _cs_part("Env_FG_CompStick_Knee",   (0.014, 0.040, 0.022), (0.028, 0.0, 0.011), mats["brass"])
    # Knurled thumbscrew on sliding knee
    knob_world = cs_orig + (cs_rot @ Vector((0.036, -0.018, 0.012)))
    _make_cylinder(
        "Env_FG_CompStick_Knob", radius=0.007, depth=0.014,
        center=knob_world, col=col, mat=mats["brass"], segments=20,
        rotation=(math.radians(90.0), 0.0, cs_yaw),
    )
    # Row of 10 gleaming silvery lead type sorts set neatly inside the composing stick!
    for si in range(10):
        sx = -0.065 + si * 0.0085
        _cs_part(f"Env_FG_CompStick_Sort_{si:02d}", (0.0072, 0.018, 0.019), (sx, 0.007, 0.0135), mats["steel"])

    # Steel Ink Spatula / Palette Knife with Glossy Vermilion Ink Dab (cleanly separated from woodblocks!)
    sp_x, sp_y, sp_yaw = -0.47, -0.23, math.radians(14.0)
    sp_rot = Matrix.Rotation(sp_yaw, 4, "Z")
    sp_orig = Vector((sp_x, sp_y, z0))
    # Turned dark walnut handle
    _make_cylinder(
        "Env_FG_Spatula_Handle", radius=0.0095, depth=0.095,
        center=sp_orig + (sp_rot @ Vector((-0.055, 0.0, 0.0095))),
        col=col, mat=mats["walnut_handle"], segments=20,
        rotation=(0.0, math.radians(90.0), sp_yaw),
    )
    # Brass ferrule
    _make_cylinder(
        "Env_FG_Spatula_Ferrule", radius=0.0088, depth=0.016,
        center=sp_orig + (sp_rot @ Vector((-0.002, 0.0, 0.0092))),
        col=col, mat=mats["brass"], segments=20,
        rotation=(0.0, math.radians(90.0), sp_yaw),
    )
    # Tapered spring-steel spatula blade
    _make_bevel_box(
        "Env_FG_Spatula_Blade", size=(0.105, 0.020, 0.0018),
        center=sp_orig + (sp_rot @ Vector((0.056, 0.0, 0.0065))),
        col=col, mat=mats["steel"], bevel_width=0.0005,
        rotation=(0.0, math.radians(3.5), sp_yaw),
    )
    # Glossy sculpted vermilion ink dab glistening on the tip of the spatula!
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    for v in bm.verts:
        v.co.x *= 0.018
        v.co.y *= 0.0085
        v.co.z *= 0.0042 * (1.0 + 0.35 * math.sin(v.co.x * 160.0))
        if v.co.z < 0.0:
            v.co.z *= 0.15
    bm.normal_update()
    m_dab = bpy.data.meshes.new("Env_FG_Spatula_InkDab")
    bm.to_mesh(m_dab)
    bm.free()
    o_dab = bpy.data.objects.new("Env_FG_Spatula_InkDab", m_dab)
    o_dab.location = sp_orig + (sp_rot @ Vector((0.088, 0.0, 0.0058)))
    o_dab.rotation_euler = Euler((0.0, math.radians(3.5), sp_yaw), "XYZ")
    o_dab.data.materials.append(mats["vermilion_wet"])
    _set_smooth(o_dab)
    _link_obj(o_dab, col)

    # -------------------------------------------------------------------------
    # RIGHT FOREGROUND: Folded natural flax printshop rag + hollow optical brass loupe!
    # -------------------------------------------------------------------------
    _build_linen_rag_and_loupe(col, mats)


def _build_linen_rag_and_loupe(col, mats):
    """
    Build the organically draped 3-layer natural flax printshop rag (smooth strictly-ordered
    non-intersecting folds — zero pinched blue-shadow corner flaps!) and the precision turned
    antique brass printer's loupe with a TRUE hollow dark optical cavity & crystal-clear crown glass lens!
    """
    z0 = BENCH["top_z"]
    rag_cx, rag_cy, rag_yaw = 0.48, -0.32, math.radians(-18.0)

    for layer_i in range(3):
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=28, y_segments=22, size=1.0)
        uv_layer = bm.loops.layers.uv.verify()
        w_l = 0.090 - layer_i * 0.007
        d_l = 0.066 - layer_i * 0.005
        # Strictly monotonically separated vertical layer bases so solidified layers NEVER clip!
        z_base = 0.0018 + layer_i * 0.0068
        for v in bm.verts:
            u = v.co.x       # [-1, +1]
            w_c = v.co.y     # [-1, +1]
            # Smooth elliptical corner softening (no sharp rectangular flaps)
            r_sq = min(1.5, u * u + w_c * w_c)
            soft_pinch = 1.0 - 0.14 * max(0.0, r_sq - 0.55)
            v.co.x = u * w_l * soft_pinch
            v.co.y = w_c * d_l * soft_pinch
            # Smooth gentle pillow dome + natural cloth ripple strictly separated per layer!
            dome = 0.0018 * math.cos(u * 1.15) * math.cos(w_c * 1.15)
            fold_wave = (
                0.0020 * math.sin(u * 4.4 + layer_i * 1.3) * math.cos(w_c * 2.8)
                + 0.0010 * math.cos((u - w_c) * 4.6 + layer_i * 0.9)
            )
            v.co.z = z_base + max(0.0, dome) + 0.0012 + fold_wave * 0.50
        bm.normal_update()
        # Clean continuous planar UVs before Solidify so rim polygons inherit crisp linen weave!
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                loop[uv_layer].uv = (co.x * 5.0 + 0.5, co.y * 5.0 + 0.5)
        m_rag = bpy.data.meshes.new(f"Env_FG_LinenRag_L{layer_i+1}")
        bm.to_mesh(m_rag)
        bm.free()
        o_rag = bpy.data.objects.new(f"Env_FG_LinenRag_L{layer_i+1}", m_rag)
        o_rag.location = Vector((rag_cx + layer_i * 0.0035, rag_cy - layer_i * 0.0025, z0))
        o_rag.rotation_euler = Euler((0.0, 0.0, rag_yaw + math.radians(layer_i * 4.0)), "XYZ")
        o_rag.data.materials.append(mats["linen_rag"])
        sol = o_rag.modifiers.new("Solidify", "SOLIDIFY")
        sol.thickness = 0.0022
        sol.offset = 1.0
        _set_smooth(o_rag)
        _link_obj(o_rag, col)

    # Antique Brass Printer's Magnifier Loupe:
    # Hollow lathe-turned brass barrel + matte optical-black interior cavity + crystal-clear crown glass!
    lp_x, lp_y = 0.30, -0.37
    bm = bmesh.new()
    # Spun hollow brass barrel profile (outer wall with flared foot, waist, top bezel & recessed inner wall!)
    prof = [
        (0.0185, 0.000),  # inner bottom lip
        (0.0248, 0.000),  # outer flared base rim
        (0.0252, 0.0055),
        (0.0222, 0.0085),
        (0.0212, 0.0180), # waist
        (0.0218, 0.0305),
        (0.0242, 0.0330), # top bezel flange
        (0.0242, 0.0385),
        (0.0205, 0.0392), # inner top bezel rim gripping lens
        (0.0196, 0.0345),
        (0.0185, 0.0335),
        (0.0185, 0.0030), # hollow optical tube interior wall
    ]
    verts = [bm.verts.new((r, 0.0, z)) for r, z in prof]
    edges = [bm.edges.new((verts[i], verts[(i + 1) % len(verts)])) for i in range(len(verts))]
    bmesh.ops.spin(bm, geom=verts + edges, cent=(0, 0, 0), axis=(0, 0, 1), angle=2.0 * math.pi, steps=44)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    m_bar = bpy.data.meshes.new("Env_FG_Loupe_HollowBarrel")
    bm.to_mesh(m_bar)
    bm.free()
    o_bar = bpy.data.objects.new("Env_FG_Loupe_HollowBarrel", m_bar)
    o_bar.location = Vector((lp_x, lp_y, z0))
    o_bar.data.materials.append(mats["brass"])
    _set_smooth(o_bar)
    _link_obj(o_bar, col)

    # Dark anodized matte-black optical cavity liner inside the hollow loupe barrel
    _make_cylinder(
        "Env_FG_Loupe_OpticalCavity", radius=0.0183, depth=0.029,
        center=(lp_x, lp_y, z0 + 0.0165), col=col, mat=mats["loupe_interior"], segments=36, bevel_width=0.0,
    )

    # Crystal-clear curved biconvex crown glass optical lens nested cleanly in the top brass bezel!
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=44, v_segments=22, radius=0.0202)
    for v in bm.verts:
        v.co.z *= 0.19
    bm.normal_update()
    m_lens = bpy.data.meshes.new("Env_FG_Loupe_GlassLens")
    bm.to_mesh(m_lens)
    bm.free()
    o_lens = bpy.data.objects.new("Env_FG_Loupe_GlassLens", m_lens)
    o_lens.location = Vector((lp_x, lp_y, z0 + 0.0362))
    o_lens.data.materials.append(mats["loupe_glass"])
    _set_smooth(o_lens)
    _link_obj(o_lens, col)


# ---------------------------------------------------------------------------
# PHASE 4 PASS 3: MODULAR PRINTSHOP MICRO-CRAFT STORYTELLING LAYERS
# (Strictly outside HERO_CLEARANCE; each callable independently or staged!)
# ---------------------------------------------------------------------------

def _build_ink_mixing_station(col, mats):
    """
    Left-rear ink-mixing station (X in [-0.56, -0.35], Y in [+0.05, +0.25], strictly outside
    HERO_CLEARANCE x_min=-0.30): bevelled dark Welsh slate slab + freshly rolled glossy
    oxblood-vermilion ink patch + hand-turned walnut & black-rubber ink brayer with brass fork!
    """
    z0 = BENCH["top_z"]
    # Nudged slightly inward/back to (-0.43, +0.20) so entire slate slab, rolled ink patch &
    # turned walnut brayer handle breathe cleanly inside left-mid 16:9 with zero border crop!
    slab_x, slab_y = -0.43, 0.20
    slab_w, slab_d, slab_h = 0.172, 0.138, 0.015
    slab_yaw = math.radians(6.0)
    slab_rot = Matrix.Rotation(slab_yaw, 4, "Z")
    slab_orig = Vector((slab_x, slab_y, z0))

    # 1. Bevelled Dark Welsh Slate Ink-Mixing Slab with integrated procedural soft-feathered
    #    rolled oxblood-vermilion ink track directly in Mat_Env_WelshSlate (zero polygon edge!)
    _make_bevel_box(
        "Env_Craft_InkSlab_Slate",
        size=(slab_w, slab_d, slab_h),
        center=(slab_x, slab_y, z0 + 0.5 * slab_h),
        col=col, mat=mats["welsh_slate"], bevel_width=0.0032, bevel_segments=2,
        rotation=(0.0, 0.0, slab_yaw),
    )

    # 2. Classic Hand-Turned Walnut & Oxblood-Glazed Rubber Ink Brayer Roller with Curved Brass Fork
    #    Roller rests cleanly on the slate top; turned walnut handle angles out toward (-0.54, +0.16)
    #    cleanly above bench (Z > 0.002) and 100% clear of all woodblock type & ink tins!
    br_yaw = math.radians(-52.0)
    br_rot = Matrix.Rotation(br_yaw, 4, "Z")
    roller_r = 0.0135
    roller_len = 0.074
    br_orig = Vector((-0.425, 0.200, z0 + slab_h + roller_r))

    # Vulcanized rubber roller cylinder + subtle brass end hubs
    _make_cylinder(
        "Env_Craft_Brayer_Roller",
        radius=roller_r, depth=roller_len,
        center=br_orig, col=col, mat=mats["brayer_rubber"], segments=28, bevel_width=0.0012,
        rotation=(0.0, math.radians(90.0), br_yaw),
    )
    for tag, sx in (("L", -1.0), ("R", 1.0)):
        cap_p = br_orig + (br_rot @ Vector((sx * (0.5 * roller_len + 0.003), 0.0, 0.0)))
        _make_cylinder(
            f"Env_Craft_Brayer_Hub_{tag}",
            radius=0.0055, depth=0.007,
            center=cap_p, col=col, mat=mats["brass"], segments=18,
            rotation=(0.0, math.radians(90.0), br_yaw),
        )
        # Side fork arm sweeping cleanly toward handle neck (gentle 4 deg pitch so handle stays above Z=0!)
        arm_p = br_orig + (br_rot @ Vector((sx * (0.5 * roller_len + 0.005), -0.024, -0.0015)))
        _make_bevel_box(
            f"Env_Craft_Brayer_ForkArm_{tag}",
            size=(0.0038, 0.052, 0.0075),
            center=arm_p, col=col, mat=mats["brass"], bevel_width=0.001,
            rotation=(math.radians(3.5), 0.0, br_yaw),
        )
    # Brass yoke crossbar & tapered ferrule neck
    yoke_p = br_orig + (br_rot @ Vector((0.0, -0.049, -0.0030)))
    _make_bevel_box(
        "Env_Craft_Brayer_YokeBar",
        size=(roller_len + 0.014, 0.008, 0.008),
        center=yoke_p, col=col, mat=mats["brass"], bevel_width=0.0018,
        rotation=(math.radians(3.5), 0.0, br_yaw),
    )
    ferr_p = br_orig + (br_rot @ Vector((0.0, -0.060, -0.0038)))
    _make_cylinder(
        "Env_Craft_Brayer_Ferrule",
        radius=0.0075, depth=0.016,
        center=ferr_p, col=col, mat=mats["brass"], segments=20,
        rotation=(math.radians(93.5), 0.0, br_yaw),
    )

    # Lathe-turned ergonomic antique walnut brayer handle
    bm = bmesh.new()
    prof_pts = [
        (0.0001, 0.000),
        (0.0068, 0.000),
        (0.0062, 0.014),
        (0.0096, 0.036),
        (0.0114, 0.056),
        (0.0108, 0.072),
        (0.0076, 0.084),
        (0.0035, 0.089),
        (0.0001, 0.090),
    ]
    verts = [bm.verts.new((r, 0.0, h)) for r, h in prof_pts]
    edges = [bm.edges.new((verts[i], verts[i + 1])) for i in range(len(verts) - 1)]
    bmesh.ops.spin(bm, geom=verts + edges, cent=(0, 0, 0), axis=(0, 0, 1), angle=2.0 * math.pi, steps=24)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    m_hdl = bpy.data.meshes.new("Env_Craft_Brayer_WalnutHandle")
    bm.to_mesh(m_hdl)
    bm.free()
    o_hdl = bpy.data.objects.new("Env_Craft_Brayer_WalnutHandle", m_hdl)
    o_hdl.location = br_orig + (br_rot @ Vector((0.0, -0.066, -0.0042)))
    o_hdl.rotation_euler = Euler((math.radians(93.5), 0.0, br_yaw), "XYZ")
    o_hdl.data.materials.append(mats["walnut_handle"])
    _set_smooth(o_hdl)
    _link_obj(o_hdl, col)


def _build_printers_tools_foreground(col, mats):
    """
    Foreground-left authentic printer's hand tools (strictly Y < -0.32, outside HERO_CLEARANCE):
    - Antique engraved brass pica ruler / line gauge resting diagonally beside the composing stick
    - 4 tiny scattered silvery foundry lead metal type sorts lying naturally next to the stick!
    """
    z0 = BENCH["top_z"]

    # 1. Engraved Brass Printer's Pica Ruler / Line Gauge (18.4cm x 1.85cm x 2.4mm, clear of composing stick!)
    rg_x, rg_y, rg_yaw = -0.02, -0.365, math.radians(-8.0)
    rg_rot = Matrix.Rotation(rg_yaw, 4, "Z")
    rg_orig = Vector((rg_x, rg_y, z0))

    _make_bevel_box(
        "Env_Craft_PicaGauge_Body",
        size=(0.184, 0.0185, 0.0024),
        center=rg_orig + Vector((0.0, 0.0, 0.0012)),
        col=col, mat=mats["brass_pica_gauge"], bevel_width=0.0005,
        rotation=(0.0, 0.0, rg_yaw),
    )
    _make_bevel_box(
        "Env_Craft_PicaGauge_Hook",
        size=(0.0045, 0.022, 0.0065),
        center=rg_orig + (rg_rot @ Vector((-0.090, 0.0015, 0.00325))),
        col=col, mat=mats["brass"], bevel_width=0.0006,
        rotation=(0.0, 0.0, rg_yaw),
    )

    # 2. 4 Tiny Scattered Silvery Foundry Lead Metal Type Sorts lying organically beside composing stick & gauge
    sorts = [
        ("Env_Craft_LeadSort_01", (-0.125, -0.432),  28.0, (0.0075, 0.0233, 0.0065)),
        ("Env_Craft_LeadSort_02", (-0.098, -0.418), -14.0, (0.0062, 0.0233, 0.0062)),
        ("Env_Craft_LeadSort_03", (-0.068, -0.440),  62.0, (0.0082, 0.0233, 0.0068)),
        ("Env_Craft_LeadSort_04", (-0.285, -0.340), -38.0, (0.0070, 0.0233, 0.0064)),
    ]
    for sname, (sx, sy), syaw, (sw, sd, sh) in sorts:
        syaw_r = math.radians(syaw)
        srot = Matrix.Rotation(syaw_r, 4, "Z")
        _make_bevel_box(
            sname, size=(sw, sd, sh),
            center=(sx, sy, z0 + 0.5 * sh),
            col=col, mat=mats["lead_type"], bevel_width=0.0006,
            rotation=(0.0, 0.0, syaw_r),
        )
        # Tiny raised ink-stained character face on the printing end of each sort!
        _make_bevel_box(
            f"{sname}_Face", size=(sw * 0.65, 0.0022, sh * 0.65),
            center=Vector((sx, sy, z0 + 0.5 * sh)) + (srot @ Vector((0.0, 0.5 * sd + 0.0009, 0.0))),
            col=col, mat=mats["wood_type_inked"], bevel_width=0.0003,
            rotation=(0.0, 0.0, syaw_r),
        )


def _build_right_bench_craft(col, mats):
    """
    Right-bench tactile craft props (strictly outside HERO_CLEARANCE x_max=+0.30, clear of
    fanned proof sheets, oil can, and linen rag):
    - Coiled natural hemp twine spool with turned wooden flanges & loose trailing twine curl
    - Delicate antique brass printer's tweezers resting beside the proof sheets!
    """
    z0 = BENCH["top_z"]

    # 1. Coiled Natural Hemp Twine Spool at (+0.51, -0.04) — visible in mid-right of 16:9 & right edge of 9:16!
    sp_x, sp_y = 0.51, -0.04
    flange_r = 0.027
    spool_h = 0.056
    # Bottom & top turned dark-walnut wooden flanges + center dowel
    _make_cylinder(
        "Env_Craft_TwineSpool_BotFlange", radius=flange_r, depth=0.0065,
        center=(sp_x, sp_y, z0 + 0.00325), col=col, mat=mats["walnut_handle"], segments=28, bevel_width=0.0014,
    )
    _make_cylinder(
        "Env_Craft_TwineSpool_TopFlange", radius=flange_r, depth=0.0065,
        center=(sp_x, sp_y, z0 + spool_h - 0.00325), col=col, mat=mats["walnut_handle"], segments=28, bevel_width=0.0014,
    )
    _make_cylinder(
        "Env_Craft_TwineSpool_Core", radius=0.011, depth=spool_h - 0.002,
        center=(sp_x, sp_y, z0 + 0.5 * spool_h + 0.001), col=col, mat=mats["walnut_handle"], segments=20, bevel_width=0.001,
    )
    # 11 stacked organic coiled hemp twine rings wrapping the spool barrel!
    bm = bmesh.new()
    n_coils = 11
    for ci in range(n_coils):
        cz_local = 0.0085 + ci * ((spool_h - 0.017) / (n_coils - 1))
        # Slightly plump barrel profile in middle of twine spool
        t_mid = 1.0 - 2.0 * abs(ci / (n_coils - 1) - 0.5)
        maj_r = 0.0205 + 0.0024 * t_mid + 0.0005 * math.sin(ci * 2.3)
        min_r = 0.0024
        u_segs, v_segs = 28, 10
        ring_verts = []
        for ui in range(u_segs):
            th = 2.0 * math.pi * ui / u_segs
            ct, st = math.cos(th), math.sin(th)
            # Subtle helical pitch & organic hand-wound ripple
            z_off = cz_local + 0.0006 * math.sin(th * 2.0 + ci)
            row = []
            for vi in range(v_segs):
                ph = 2.0 * math.pi * vi / v_segs
                rr = maj_r + min_r * math.cos(ph)
                zz = z_off + min_r * math.sin(ph)
                row.append(bm.verts.new((rr * ct, rr * st, zz)))
            ring_verts.append(row)
        for ui in range(u_segs):
            u2 = (ui + 1) % u_segs
            for vi in range(v_segs):
                v2 = (vi + 1) % v_segs
                bm.faces.new((ring_verts[ui][vi], ring_verts[u2][vi], ring_verts[u2][v2], ring_verts[ui][v2]))
    bm.normal_update()
    m_tw = bpy.data.meshes.new("Env_Craft_TwineSpool_Coils")
    bm.to_mesh(m_tw)
    bm.free()
    o_tw = bpy.data.objects.new("Env_Craft_TwineSpool_Coils", m_tw)
    o_tw.location = Vector((sp_x, sp_y, z0))
    o_tw.data.materials.append(mats["hemp_twine"])
    _set_smooth(o_tw)
    _link_obj(o_tw, col)

    # Loose natural twine tail curving delicately onto the walnut bench beside the spool
    curve_data = bpy.data.curves.new("Env_Craft_TwineTail_Curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 0.0014
    curve_data.bevel_resolution = 4
    sp_line = curve_data.splines.new("NURBS")
    tail_pts = [
        (sp_x + 0.018, sp_y - 0.012, z0 + 0.012, 1.0),
        (sp_x + 0.036, sp_y - 0.026, z0 + 0.004, 1.0),
        (sp_x + 0.056, sp_y - 0.018, z0 + 0.0016, 1.0),
        (sp_x + 0.072, sp_y - 0.036, z0 + 0.0015, 1.0),
        (sp_x + 0.064, sp_y - 0.056, z0 + 0.0015, 1.0),
    ]
    sp_line.points.add(len(tail_pts) - 1)
    for idx, pt in enumerate(tail_pts):
        sp_line.points[idx].co = pt
    sp_line.use_endpoint_u = True
    o_tail = bpy.data.objects.new("Env_Craft_TwineTail", curve_data)
    o_tail.data.materials.append(mats["hemp_twine"])
    _link_obj(o_tail, col)

    # 2. Delicate Antique Brass Printer's Tweezers resting beside proof sheets & twine spool (+0.52, -0.14)
    tw_x, tw_y, tw_yaw = 0.52, -0.14, math.radians(-26.0)
    tw_rot = Matrix.Rotation(tw_yaw, 4, "Z")
    tw_orig = Vector((tw_x, tw_y, z0))

    # Build twin slender spring-brass tweezer blades meeting cleanly at tail & tapering to crisp tips
    for side_tag, s_sign in (("L", -1.0), ("R", 1.0)):
        bm = bmesh.new()
        n_seg = 12
        blade_len = 0.118
        rings = []
        for si in range(n_seg + 1):
            t = si / float(n_seg)
            lx = -0.5 * blade_len + t * blade_len
            # Joined smoothly at tail (t=0), gently arching apart then curving to sharp tip (t=1)
            gap = 0.0014 + 0.0068 * math.sin(t * math.pi * 0.78) * (1.0 - 0.58 * (t ** 2))
            ly = s_sign * gap
            bw = 0.0012 * (1.0 - 0.45 * t)       # thin spring thickness
            bh = 0.0072 * (1.0 - 0.76 * (t ** 1.3))  # tall handle -> fine delicate point
            lz_base = 0.0036 - 0.0022 * t
            r_verts = [
                bm.verts.new((lx, ly - bw, lz_base)),
                bm.verts.new((lx, ly + bw, lz_base)),
                bm.verts.new((lx, ly + bw, lz_base + bh)),
                bm.verts.new((lx, ly - bw, lz_base + bh)),
            ]
            rings.append(r_verts)
        for si in range(n_seg):
            a, b = rings[si], rings[si + 1]
            for k in range(4):
                k2 = (k + 1) % 4
                bm.faces.new((a[k], b[k], b[k2], a[k2]))
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
        bm.normal_update()
        m_twz = bpy.data.meshes.new(f"Env_Craft_Tweezers_Blade_{side_tag}")
        bm.to_mesh(m_twz)
        bm.free()
        o_twz = bpy.data.objects.new(f"Env_Craft_Tweezers_Blade_{side_tag}", m_twz)
        o_twz.location = tw_orig
        o_twz.rotation_euler = Euler((0.0, 0.0, tw_yaw), "XYZ")
        o_twz.data.materials.append(mats["brass"])
        _set_smooth(o_twz)
        _link_obj(o_twz, col)
    # Joined tail bridge
    _make_bevel_box(
        "Env_Craft_Tweezers_Tail",
        size=(0.012, 0.0052, 0.0072),
        center=tw_orig + (tw_rot @ Vector((-0.055, 0.0, 0.0070))),
        col=col, mat=mats["brass"], bevel_width=0.001,
        rotation=(0.0, 0.0, tw_yaw),
    )


def _animate_dust_and_gobo_fcurves(fps: int):
    """Apply exact 1-based periodic animation [1, 1 + LOOP_DURATION_S * fps] to dust motes & gobo."""
    total_frames = int(round(LOOP_DURATION_S * fps))
    samples = 28
    rng = random.Random(4214)

    n_motes = 36
    for i in range(n_motes):
        x0 = rng.uniform(-0.85, 0.52)
        y0 = rng.uniform(-0.22, 0.65)
        z0 = rng.uniform(0.24, 0.78)
        if abs(x0) < 0.14 and -0.22 < y0 < -0.02 and 0.16 < z0 < 0.32:
            x0 -= 0.30
            z0 += 0.22
        _rad = rng.uniform(0.00075, 0.00145)
        ax = rng.uniform(0.012, 0.032)
        ay = rng.uniform(0.008, 0.022)
        az = rng.uniform(0.010, 0.026)
        phx = rng.uniform(0.0, 2.0 * math.pi)
        phy = rng.uniform(0.0, 2.0 * math.pi)
        phz = rng.uniform(0.0, 2.0 * math.pi)
        hz = 1 if i % 3 != 0 else 2

        mote = bpy.data.objects.get(f"Env_DustMote_{i+1:02d}")
        if mote is None:
            continue
        if mote.animation_data:
            mote.animation_data_clear()
        for s in range(samples + 1):
            frac = s / float(samples)
            frame = 1.0 + frac * total_frames
            ang = 2.0 * math.pi * frac
            mote.location = Vector((
                x0 + ax * math.sin(ang + phx),
                y0 + ay * math.cos(ang + phy),
                z0 + az * math.sin(hz * ang + phz),
            ))
            mote.keyframe_insert(data_path="location", frame=frame)
        _set_fcurves_cyclic_and_smooth(mote)

    gobo_pivot = bpy.data.objects.get("Env_ExteriorFoliageGobo_Pivot")
    if gobo_pivot is not None:
        if gobo_pivot.animation_data:
            gobo_pivot.animation_data_clear()
        for s in range(samples + 1):
            frac = s / float(samples)
            frame = 1.0 + frac * total_frames
            ang = 2.0 * math.pi * frac
            rx = math.radians(2.6 * math.sin(ang) + 0.9 * math.sin(2.0 * ang + 0.8))
            ry = math.radians(1.8 * math.cos(ang + 0.5))
            rz = math.radians(1.5 * math.sin(ang + 1.2))
            gobo_pivot.rotation_euler = Euler((rx, ry, rz), "XYZ")
            gobo_pivot.keyframe_insert(data_path="rotation_euler", frame=frame)
        _set_fcurves_cyclic_and_smooth(gobo_pivot)


def animate_quiet_life(fps: int = None, scene=None):
    """Public hook called by scene/assemble.py to apply/refresh periodic ambient life keyframes."""
    if scene is None:
        scene = bpy.context.scene
    if fps is None:
        fps = scene.render.fps if scene.render.fps in (30, 60) else BASE_FPS
    _animate_dust_and_gobo_fcurves(fps)


def _build_quiet_looping_life(col, mats, fps):
    """
    Two subtle, strictly periodic (T = 14.0s) ambient life elements:
    1. 36 sunlit dust motes drifting lazily on slow 3D harmonic arcs through the golden window beam.
    2. Exterior autumn foliage gobo outside the left window casting gentle swaying dappled
       shadows across the distant plaster wall & upper oak cabinet (keeping hero platen sunlit!).
    """
    rng = random.Random(4214)

    # 1. Sunlit dust motes (strictly periodic Lissajous orbits)
    dust_col = bpy.data.collections.new("ENV_DustMotes")
    col.children.link(dust_col)

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    m_dust = bpy.data.meshes.new("Env_DustMote_Mesh")
    bm.to_mesh(m_dust)
    bm.free()
    m_dust.polygons.foreach_set("use_smooth", [True] * len(m_dust.polygons))
    m_dust.update()
    m_dust.materials.append(mats["dust"])

    n_motes = 36
    for i in range(n_motes):
        x0 = rng.uniform(-0.85, 0.52)
        y0 = rng.uniform(-0.22, 0.65)
        z0 = rng.uniform(0.24, 0.78)
        if abs(x0) < 0.14 and -0.22 < y0 < -0.02 and 0.16 < z0 < 0.32:
            x0 -= 0.30
            z0 += 0.22
        rad = rng.uniform(0.0022, 0.0034)
        # Consume exact same RNG values as _animate_dust_and_gobo_fcurves
        _ = (rng.uniform(0.012, 0.032), rng.uniform(0.008, 0.022), rng.uniform(0.010, 0.026),
             rng.uniform(0.0, 2.0 * math.pi), rng.uniform(0.0, 2.0 * math.pi), rng.uniform(0.0, 2.0 * math.pi))

        mote = bpy.data.objects.new(f"Env_DustMote_{i+1:02d}", m_dust)
        mote.location = Vector((x0, y0, z0))
        mote.scale = (rad, rad, rad)
        if hasattr(mote, "visible_shadow"):
            mote.visible_shadow = False
        # Prevent floating sunlit dust motes from reflecting as tiny yellow dots on the glossy red ink disc!
        if hasattr(mote, "visible_glossy"):
            mote.visible_glossy = False
        _link_obj(mote, dust_col)

    # 2. Exterior Autumn Foliage Gobo outside left window (X = -2.28m, high Z = 1.92m)
    gobo_pivot = bpy.data.objects.new("Env_ExteriorFoliageGobo_Pivot", None)
    gobo_pivot.location = Vector((-2.28, 0.42, 1.92))
    _link_obj(gobo_pivot, col)

    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, segments=8, radius1=0.022, radius2=0.008, depth=1.35,
        matrix=Matrix.Translation((0.0, -0.25, -0.18)) @ Matrix.Rotation(math.radians(72.0), 4, "X"),
    )
    leaf_rng = random.Random(9014)
    for li in range(28):
        ly = leaf_rng.uniform(-0.85, 0.55)
        lz = leaf_rng.uniform(-0.52, 0.25)
        lx = leaf_rng.uniform(-0.18, 0.18)
        l_rad = leaf_rng.uniform(0.055, 0.115)
        rot_m = Euler((
            leaf_rng.uniform(-0.6, 0.6),
            leaf_rng.uniform(-0.6, 0.6),
            leaf_rng.uniform(0.0, 6.28),
        ), "XYZ").to_matrix().to_4x4()
        mat_l = Matrix.Translation((lx, ly, lz)) @ rot_m @ Matrix.Diagonal((0.18, 1.0, 0.72, 1.0))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=l_rad, matrix=mat_l)
    bm.normal_update()
    m_gobo = bpy.data.meshes.new("Env_ExteriorFoliageGobo")
    bm.to_mesh(m_gobo)
    bm.free()

    o_gobo = bpy.data.objects.new("Env_ExteriorFoliageGobo", m_gobo)
    o_gobo.parent = gobo_pivot
    o_gobo.data.materials.append(mats["gobo_leaf"])
    if hasattr(o_gobo, "visible_camera"):
        o_gobo.visible_camera = False
    _link_obj(o_gobo, col)

    _animate_dust_and_gobo_fcurves(fps)


# ---------------------------------------------------------------------------
# PUBLIC ENTRYPOINTS & CLEARANCE SELF-AUDIT
# ---------------------------------------------------------------------------

def audit_hero_clearance(col):
    """Verify no environment object penetrates HERO_CLEARANCE."""
    hc = HERO_CLEARANCE
    violations = []
    bpy.context.view_layer.update()

    def _walk(c):
        for o in c.objects:
            if o.type != "MESH" or "DustMote" in o.name:
                continue
            bb = [o.matrix_world @ Vector(corner) for corner in o.bound_box]
            xs = [p.x for p in bb]
            ys = [p.y for p in bb]
            zs = [p.z for p in bb]
            # Strict AABB overlap check (allow top of workbench touching Z = 0.000 from below!)
            if (max(xs) > hc["x_min"] + 1e-4 and min(xs) < hc["x_max"] - 1e-4 and
                max(ys) > hc["y_min"] + 1e-4 and min(ys) < hc["y_max"] - 1e-4 and
                max(zs) > hc["z_min"] + 1e-3 and min(zs) < hc["z_max"] - 1e-4):
                violations.append((o.name, (min(xs), max(xs)), (min(ys), max(ys)), (min(zs), max(zs))))
        for child in c.children:
            _walk(child)

    _walk(col)
    return violations


def build_environment_staged(snapshot_fn=None, scene=None, fps: int = None):
    """
    Build the heritage printshop environment stage-by-stage inside `ENV_Printshop`,
    calling `snapshot_fn(slug, note, stage="environment")` after each major structural milestone
    so genuine sequential timelapse `.blend` steps are captured as the room comes together.
    """
    if scene is None:
        scene = bpy.context.scene
    if fps is None:
        fps = scene.render.fps if scene.render.fps in (30, 60) else BASE_FPS

    def _snap(slug, note):
        if snapshot_fn is not None:
            snapshot_fn(slug, note, stage="environment")

    col = _get_or_rebuild_collection(scene, COLLECTION_NAME)
    mats = _build_materials()

    _build_workbench(col, mats)
    _snap("env-workbench", "Built heavy 6-plank oiled-oak letterpress workbench with cleats, apron, legs, and lower shelf.")

    _build_room_and_window(col, mats)
    _snap("env-room-window", "Built heritage factory-brick dado, lime-plaster printshop walls, ceiling joists, and tall multipane left window.")

    _build_california_job_case_cabinet(col, mats)
    _snap("env-job-case-cabinet", "Built 28-drawer oak California job-case letterpress type cabinet with staggered pulls and wall shelf.")

    _build_polyhaven_props(col, mats)
    _snap("env-workshop-props", "Dressed printshop with dark-green enamel hanging lamp, reference books, stoneware crock, solvent tins, ink tins, paper rolls, and framed broadsides.")

    _build_foreground_bokeh_props(col, mats)
    _snap("env-foreground-props", "Placed foreground storytelling bokeh props: carved wood display type, brass composing stick, vermilion ink spatula, linen rag, and brass loupe.")

    _build_ink_mixing_station(col, mats)
    _snap("env-ink-mixing-station", "Added left-bench dark Welsh slate ink-mixing slab with freshly rolled glossy oxblood ink patch and hand-turned walnut/rubber ink brayer roller.")

    _build_printers_tools_foreground(col, mats)
    _snap("env-printers-tools", "Added engraved brass printer's pica line gauge and scattered silvery foundry lead metal type sorts beside the composing stick.")

    _build_right_bench_craft(col, mats)
    _snap("env-right-bench-craft", "Added coiled natural hemp twine spool with trailing twine tail and delicate antique brass printer's tweezers near the proof sheets.")

    _build_quiet_looping_life(col, mats, fps=fps)
    _snap("env-dust-and-foliage", "Added periodic sunlit dust motes and exterior autumn foliage shadow gobo outside the left window.")

    violations = audit_hero_clearance(col)
    if violations:
        raise RuntimeError(f"HERO_CLEARANCE violation(s) in ENV_Printshop: {violations}")

    return {
        "collection": col,
        "materials": mats,
        "clearance_violations": violations,
    }


def build_environment(scene=None, fps: int = None):
    """Build the complete heritage printshop environment without timelapse snapshots."""
    return build_environment_staged(snapshot_fn=None, scene=scene, fps=fps)


def add_ink_mixing_station(scene=None):
    """Standalone helper: add left-bench Welsh slate ink slab + turned brayer to existing ENV_Printshop."""
    if scene is None:
        scene = bpy.context.scene
    col = bpy.data.collections.get(COLLECTION_NAME) or _get_or_rebuild_collection(scene, COLLECTION_NAME)
    mats = _build_materials()
    _build_ink_mixing_station(col, mats)
    violations = audit_hero_clearance(col)
    if violations:
        raise RuntimeError(f"HERO_CLEARANCE violation(s): {violations}")


def add_printers_tools(scene=None):
    """Standalone helper: add engraved brass pica gauge + scattered lead sorts to existing ENV_Printshop."""
    if scene is None:
        scene = bpy.context.scene
    col = bpy.data.collections.get(COLLECTION_NAME) or _get_or_rebuild_collection(scene, COLLECTION_NAME)
    mats = _build_materials()
    _build_printers_tools_foreground(col, mats)
    violations = audit_hero_clearance(col)
    if violations:
        raise RuntimeError(f"HERO_CLEARANCE violation(s): {violations}")


def add_right_bench_craft(scene=None):
    """Standalone helper: add coiled hemp twine spool + brass printer's tweezers to existing ENV_Printshop."""
    if scene is None:
        scene = bpy.context.scene
    col = bpy.data.collections.get(COLLECTION_NAME) or _get_or_rebuild_collection(scene, COLLECTION_NAME)
    mats = _build_materials()
    _build_right_bench_craft(col, mats)
    violations = audit_hero_clearance(col)
    if violations:
        raise RuntimeError(f"HERO_CLEARANCE violation(s): {violations}")


def apply_slate_brayer_finish(scene=None):
    """Pass 4.5 standalone hook: upgrade Welsh slate ink shader, glaze brayer rubber, darken woodtype stain."""
    old_patch = bpy.data.objects.get("Env_Craft_InkSlab_Patch")
    if old_patch is not None:
        bpy.data.objects.remove(old_patch, do_unlink=True)
    m_slate = _build_welsh_slate_with_ink_material("Mat_Env_WelshSlate")
    m_brayer = _build_glazed_brayer_material("Mat_Env_BrayerRubber")
    m_wt = _build_simple_material(
        "Mat_Env_WoodTypeVermilion", (0.24, 0.055, 0.042),
        metallic=0.0, roughness=0.36, coat_weight=0.28, coat_rough=0.22,
        bump_scale=240.0, bump_strength=0.10,
    )
    slab = bpy.data.objects.get("Env_Craft_InkSlab_Slate")
    if slab and slab.data:
        slab.data.materials.clear(); slab.data.materials.append(m_slate)
    br = bpy.data.objects.get("Env_Craft_Brayer_Roller")
    if br and br.data:
        br.data.materials.clear(); br.data.materials.append(m_brayer)
    return {"slate": m_slate, "brayer": m_brayer, "woodtype": m_wt}


def apply_rag_loupe_finish(scene=None):
    """Pass 4.5 standalone hook: rebuild smooth linen rag + woven smudge & hollow optical-glass brass loupe."""
    if scene is None:
        scene = bpy.context.scene
    col = bpy.data.collections.get(COLLECTION_NAME) or _get_or_rebuild_collection(scene, COLLECTION_NAME)
    for obj in list(bpy.data.objects):
        if obj.name.startswith(("Env_FG_LinenRag_", "Env_FG_Loupe_")):
            bpy.data.objects.remove(obj, do_unlink=True)
    mats = _build_materials()
    _build_linen_rag_and_loupe(col, mats)
    violations = audit_hero_clearance(col)
    if violations:
        raise RuntimeError(f"HERO_CLEARANCE violation(s): {violations}")


def apply_dust_finish(scene=None):
    """Pass 4.5 standalone hook: disable glossy reflections on all dust motes & soften golden emission -26%."""
    count = 0
    for obj in bpy.data.objects:
        if obj.name.startswith("Env_DustMote_"):
            if hasattr(obj, "visible_glossy"):
                obj.visible_glossy = False
            if hasattr(obj, "visible_shadow"):
                obj.visible_shadow = False
            count += 1
    mat_dust = bpy.data.materials.get("Mat_Env_SunlitDust")
    if mat_dust and mat_dust.use_nodes:
        for n in mat_dust.node_tree.nodes:
            if n.type == "EMISSION":
                n.inputs["Strength"].default_value = 0.70
    return {"dust_motes_updated": count}
