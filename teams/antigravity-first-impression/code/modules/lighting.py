"""
Lighting, World HDRI & Cycles Metal Render Setup for "First Impression" (Look v2 Chiaroscuro).
Owned by loop4-agy-c.

Supports TWO dramatically distinct, museum-grade cinematic lighting looks:
- Look A ("Late-Afternoon Golden Shafts"): Low 15.5-deg warm amber sun (3550K) slicing
  through the tall left multipane industrial window, carving diagonal window-mullion
  light-and-shadow bands across the darkened walnut job-case cabinet & brick wall while
  an unobstructed golden beam rakes cleanly across the open cotton card, 3D deboss, copper
  plate, and brass flywheel. Velvety cool-slate shadows (#1D2938) via low-fill sky bounce
  and restrained HDRI reflections — zero harsh white box reflections on the ink disc!
- Look B ("Blue-Hour Atelier + Warm Enamel Lamp Pool"): Moody Vermeer chiaroscuro!
  Deep cool cobalt-indigo dusk sky (9800K) through the left window against a tight, focused
  warm tungsten spotlight (2500K, 46-deg cone) from the hanging green-enamel lamp pooling
  intimately over the hero press, cotton card, and brass details while the printshop walls
  recede into rich twilight blue!
"""

import math
from pathlib import Path

import bpy
from mathutils import Vector, Euler

from modules.spec import PRESS, ROOM

COLLECTION_NAME = "ENV_Lighting"
HDRI_DIR = Path(__file__).resolve().parent.parent / "assets" / "polyhaven" / "hdris"


def _get_or_rebuild_collection(scene, name=COLLECTION_NAME):
    col = bpy.data.collections.get(name)
    if col is not None:
        for obj in list(col.objects):
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data and data.users == 0:
                if isinstance(data, bpy.types.Light):
                    bpy.data.lights.remove(data)
                elif isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
        if col.name not in scene.collection.children:
            scene.collection.children.link(col)
        return col
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col


def _aim_object(obj, target_pos: Vector):
    direction = (target_pos - obj.location).normalized()
    obj.rotation_mode = "XYZ"
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler("XYZ")


def _kelvin_hint_rgb(temp_k: float):
    """Physical warm/cool linear light RGB values calibrated for AgX."""
    if temp_k <= 2550:
        return (1.00, 0.50, 0.18)   # Deep rich Vermeer warm amber tungsten
    if temp_k <= 2750:
        return (1.00, 0.58, 0.25)   # Warm vintage workshop Edison bulb
    if temp_k <= 3650:
        return (1.00, 0.69, 0.37)   # Late-afternoon low golden-hour autumn sun
    if temp_k <= 7800:
        return (0.56, 0.74, 1.00)   # Cool slate north-sky shadow fill
    return (0.28, 0.48, 1.00)       # Deep cobalt blue-hour twilight sky


def _configure_cycles_metal(scene, look: str = "A", samples: int = None):
    """Configure Blender 5.2 Cycles Metal GPU, GPU OIDN, Light Tree, Adaptive Sampling & AgX."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"

    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        gpu_found = False
        for d in prefs.devices:
            if d.type == "METAL":
                d.use = True
                gpu_found = True
            else:
                d.use = False
        if not gpu_found:
            for d in prefs.devices:
                d.use = True
    except Exception as e:
        print(f"[lighting] Warning configuring Metal preferences: {e}")

    c = scene.cycles
    if samples is not None:
        c.samples = int(samples)
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.015
    c.adaptive_min_samples = 24

    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    if hasattr(c, "denoising_use_gpu"):
        c.denoising_use_gpu = True
    c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(c, "denoising_prefilter"):
        c.denoising_prefilter = "ACCURATE"
    if hasattr(c, "denoising_quality"):
        c.denoising_quality = "HIGH"

    if hasattr(c, "use_light_tree"):
        c.use_light_tree = True

    c.max_bounces = 8
    c.diffuse_bounces = 4
    c.glossy_bounces = 4
    c.transmission_bounces = 6
    c.transparent_max_bounces = 8
    c.volume_bounces = 0
    c.sample_clamp_direct = 15.0
    c.sample_clamp_indirect = 6.0
    c.caustics_reflective = False
    c.caustics_refractive = False

    # Filmic AgX calibrated cleanly for exposure = 0.0 (matching scene/assemble.py)
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def _setup_world_hdri(scene, hdri_filename: str, strength: float,
                      rot_z_deg: float = 0.0, tint_rgb=(1.0, 1.0, 1.0),
                      tint_fac: float = 0.0):
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("World_Printshop")
        scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (600, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (360, 0)
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    hdri_path = HDRI_DIR / hdri_filename
    if hdri_path.exists():
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-560, 0)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-360, 0)
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_z_deg))
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])

        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.location = (-120, 0)
        img = None
        for existing in bpy.data.images:
            if existing.filepath and Path(bpy.path.abspath(existing.filepath)).resolve() == hdri_path.resolve():
                img = existing
                break
        if img is None:
            img = bpy.data.images.load(str(hdri_path.resolve()), check_existing=True)
        env.image = img
        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])

        col_out = env.outputs["Color"]
        if tint_fac > 0.0:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.location = (140, 0)
            mix.inputs["Factor"].default_value = tint_fac
            nt.links.new(col_out, mix.inputs["A"])
            mix.inputs["B"].default_value = (tint_rgb[0], tint_rgb[1], tint_rgb[2], 1.0)
            col_out = mix.outputs["Result"]
        nt.links.new(col_out, bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = (0.04, 0.06, 0.10, 1.0)


def _tune_lamp_bulb_emission(strength: float, color_rgb=(1.0, 0.56, 0.16)):
    """Sync the Poly Haven hanging lamp smoked-amber glass diffuser cleanly without white clipping."""
    for mat in bpy.data.materials:
        if "hanging_industrial_lamp_glass" in mat.name.lower() and mat.use_nodes:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.88, 0.54, 0.20, 1.0)
                bsdf.inputs["Emission Color"].default_value = (color_rgb[0], color_rgb[1], color_rgb[2], 1.0)
                bsdf.inputs["Emission Strength"].default_value = strength


def _add_light(name, light_type, col, location, target=None, color=(1, 1, 1),
               energy=10.0, **kwargs):
    ldata = bpy.data.lights.new(name, type=light_type)
    ldata.color = color
    ldata.energy = energy

    if light_type == "SUN":
        ldata.angle = math.radians(kwargs.get("angle_deg", 1.8))
    elif light_type == "AREA":
        ldata.shape = kwargs.get("shape", "RECTANGLE")
        if ldata.shape == "RECTANGLE":
            ldata.size = kwargs.get("size_x", 1.0)
            ldata.size_y = kwargs.get("size_y", 1.0)
        else:
            ldata.size = kwargs.get("size", 0.3)
        if "spread_deg" in kwargs and hasattr(ldata, "spread"):
            ldata.spread = math.radians(kwargs["spread_deg"])
    elif light_type == "SPOT":
        ldata.shadow_soft_size = kwargs.get("radius", 0.05)
        ldata.spot_size = math.radians(kwargs.get("spot_deg", 50.0))
        ldata.spot_blend = kwargs.get("spot_blend", 0.52)
    elif light_type == "POINT":
        ldata.shadow_soft_size = kwargs.get("radius", 0.05)

    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = Vector(location)
    if target is not None:
        _aim_object(lobj, Vector(target))
    elif "rotation_deg" in kwargs:
        r = kwargs["rotation_deg"]
        lobj.rotation_euler = Euler((math.radians(r[0]), math.radians(r[1]), math.radians(r[2])), "XYZ")

    # Optional ray visibility control (prevents rectangular specular artifacts on curved glossy ink disc!)
    if "visible_glossy" in kwargs and hasattr(lobj, "visible_glossy"):
        lobj.visible_glossy = bool(kwargs["visible_glossy"])

    col.objects.link(lobj)
    return lobj


def _add_localized_sunbeam_haze(col):
    """
    Create a strictly bounded, edge-feathered localized golden haze volume box inside
    the left-window sunbeam corridor for Look 'A_mist' A/B experimentation.
    Uses single-scatter Mie forward scattering (anisotropy=0.65, whisper-subtle density=0.015)
    with smooth 3D edge falloff to 0.0 so shadow blacks stay deep and box bounds are invisible!
    """
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    mesh = bpy.data.meshes.new("Env_Light_GoldenHazeBox_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    box = bpy.data.objects.new("Env_Light_GoldenHazeBox", mesh)
    # Strictly spans window-to-press sunbeam corridor: X in [-1.52, +0.48], Y in [-0.30, +0.90], Z in [0.18, 1.38]
    box.location = Vector((-0.52, 0.30, 0.78))
    box.scale = Vector((2.00, 1.20, 1.20))
    box.display_type = "WIRE"
    if hasattr(box, "visible_shadow"):
        box.visible_shadow = False
    if hasattr(box, "visible_glossy"):
        box.visible_glossy = False
    col.objects.link(box)

    mat = bpy.data.materials.get("Mat_Light_GoldenHazeVolume")
    if mat is None:
        mat = bpy.data.materials.new("Mat_Light_GoldenHazeVolume")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (860, 0)

    vol = nt.nodes.new("ShaderNodeVolumeScatter")
    vol.location = (600, 0)
    vol.inputs["Color"].default_value = (1.00, 0.84, 0.56, 1.0)
    vol.inputs["Anisotropy"].default_value = 0.65
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])

    # Smooth 3D edge feathering in local Object coords [-0.5, +0.5] so density fades cleanly to 0 at edges!
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-780, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-560, 0)
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    def _axis_fade(axis_socket, y_loc):
        ab = nt.nodes.new("ShaderNodeMath")
        ab.operation = "ABSOLUTE"
        ab.location = (-360, y_loc)
        nt.links.new(axis_socket, ab.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        mr.location = (-160, y_loc)
        mr.inputs["From Min"].default_value = 0.22
        mr.inputs["From Max"].default_value = 0.49
        mr.inputs["To Min"].default_value = 1.0
        mr.inputs["To Max"].default_value = 0.0
        nt.links.new(ab.outputs["Value"], mr.inputs["Value"])
        return mr.outputs["Result"]

    fx = _axis_fade(sep.outputs["X"], 220)
    fy = _axis_fade(sep.outputs["Y"], 0)
    fz = _axis_fade(sep.outputs["Z"], -220)

    m_xy = nt.nodes.new("ShaderNodeMath")
    m_xy.operation = "MULTIPLY"
    m_xy.location = (60, 100)
    nt.links.new(fx, m_xy.inputs[0])
    nt.links.new(fy, m_xy.inputs[1])

    m_xyz = nt.nodes.new("ShaderNodeMath")
    m_xyz.operation = "MULTIPLY"
    m_xyz.location = (220, 0)
    nt.links.new(m_xy.outputs["Value"], m_xyz.inputs[0])
    nt.links.new(fz, m_xyz.inputs[1])

    # Whisper-subtle peak density = 0.015 (preserves deep blacks while giving sunlit air glow!)
    m_dens = nt.nodes.new("ShaderNodeMath")
    m_dens.operation = "MULTIPLY"
    m_dens.location = (400, 0)
    m_dens.inputs[1].default_value = 0.015
    nt.links.new(m_xyz.outputs["Value"], m_dens.inputs[0])
    nt.links.new(m_dens.outputs["Value"], vol.inputs["Density"])

    box.data.materials.append(mat)
    return box


def setup_lighting(look: str = "A", scene=None, samples: int = None):
    """
    Build Look v2/Phase 4 lighting rig & Cycles Metal settings for Look "A", "A_mist", or "B".
    - "A": Winning Late-Afternoon Golden Shafts (untouched baseline!).
    - "A_mist": Disciplined A/B experiment adding a whisper-subtle localized sunlit golden haze
      volume (anisotropy=0.65, edge-feathered, single-scatter) + +8% warmer golden flywheel rim.
    - "B": Blue-Hour Atelier + Warm Enamel Lamp Pool.
    """
    if scene is None:
        scene = bpy.context.scene
    raw_key = look.strip().upper().replace("-", "_")
    if raw_key in ("A", "A_MIST", "AMIST", "B"):
        look_key = "A_MIST" if raw_key in ("A_MIST", "AMIST") else raw_key
    else:
        raise ValueError(f"Unsupported look '{look}'. Use 'A', 'A_mist', or 'B'.")

    col = _get_or_rebuild_collection(scene, COLLECTION_NAME)
    _configure_cycles_metal(scene, look=("A" if look_key.startswith("A") else "B"), samples=samples)

    platen_target = Vector(PRESS["platen_open_center"])  # (0.0, -0.145, 0.215)
    bed_target = Vector(PRESS["bed_center"])             # (0.0, +0.025, 0.255)
    fly_target = Vector(PRESS["flywheel_center"])        # (0.225, +0.035, 0.220)
    wx = ROOM["window_wall_x"]                           # -1.55

    # Matches repositioned Env_HangingLamp_Hero at (0.34, 0.38, canopy=1.62, shade bottom ~0.89m)
    lamp_bulb_pos = Vector((0.34, 0.38, 0.90))

    lights = {}

    if look_key in ("A", "A_MIST"):
        # ---------------------------------------------------------------------
        # LOOK A: "LATE-AFTERNOON GOLDEN SHAFTS" (winning baseline)
        # LOOK A_MIST: Adds whisper-subtle localized window sunbeam golden haze
        #              + +8% warmer golden flywheel rim for disciplined A/B test!
        # ---------------------------------------------------------------------
        is_mist = (look_key == "A_MIST")
        _setup_world_hdri(
            scene, "artist_workshop_2k.exr",
            strength=0.13, rot_z_deg=72.0,
        )
        # Warm amber glow inside hanging enamel lamp (calm, never clipped white)
        _tune_lamp_bulb_emission(strength=1.6, color_rgb=(1.0, 0.50, 0.14))

        # 1. Low-angle Late-Afternoon Golden Sun (~15.5 deg elevation, crisp 1.6 deg penumbra)
        lights["key_sun"] = _add_light(
            "Light_A_KeySun_Golden", "SUN", col,
            location=(-3.40, -0.76, 1.15),
            target=platen_target,
            color=_kelvin_hint_rgb(3550),
            energy=10.5,
            angle_deg=1.6,
        )

        # 2. Cool North-Sky Window Fill (7800K) — rich cool slate shadow separation
        lights["window_fill"] = _add_light(
            "Light_A_WindowSkyFill", "AREA", col,
            location=(wx + 0.10, -0.05, 1.05),
            target=Vector((0.15, 0.05, 0.28)),
            color=(0.50, 0.71, 1.00),
            energy=50.0,
            shape="RECTANGLE", size_x=1.50, size_y=1.90, spread_deg=96.0,
        )

        # 3. Warm Vintage Green-Enamel Practical Rim (2550K, visible_glossy=False kills ink-disc spot!)
        lights["lamp_practical"] = _add_light(
            "Light_A_EnamelLamp_Rim", "SPOT", col,
            location=lamp_bulb_pos,
            target=Vector((0.20, -0.02, 0.20)),
            color=_kelvin_hint_rgb(2500) if is_mist else _kelvin_hint_rgb(2550),
            energy=45.5 if is_mist else 42.0,
            spot_deg=56.0, spot_blend=0.58, radius=0.055,
            visible_glossy=False,
        )

        # 4. Subtle Soft Rim separating flywheel & right apothecary ledge from dark brick
        lights["flywheel_edge"] = _add_light(
            "Light_A_FlywheelEdge", "SPOT", col,
            location=(1.12, 0.62, 0.86),
            target=Vector((0.55, 0.45, 0.35)),
            color=(0.94, 0.84, 0.72) if is_mist else (0.86, 0.84, 0.82),
            energy=24.0 if is_mist else 22.0,
            spot_deg=48.0, spot_blend=0.68, radius=0.09,
        )

        # 5. Tight Warm Copper-Relief Grazing Glint (Phase 4 Pass 4):
        #    Ultra-narrow 15-deg spotlight positioned low front-left aimed exclusively into
        #    the recessed copper botanical chase (bed_center), mathematically verified OUTSIDE
        #    the ink disc cone (zero ink-disc glare!) while making etched copper sing like jewelry!
        lights["copper_glint"] = _add_light(
            "Light_A_CopperRelief_Glint", "SPOT", col,
            location=(-0.54, -0.78, 0.24),
            target=bed_target,
            color=(1.00, 0.74, 0.44),
            energy=14.0,
            spot_deg=15.0, spot_blend=0.70, radius=0.036,
        )

        if is_mist:
            # Localized single-scatter sunbeam golden haze (strictly bounded, zero shadow fog!)
            scene.cycles.volume_bounces = 0
            if hasattr(scene.cycles, "volume_step_rate"):
                scene.cycles.volume_step_rate = 1.5
            lights["haze_volume"] = _add_localized_sunbeam_haze(col)

    else:
        # ---------------------------------------------------------------------
        # LOOK B v2: "BLUE-HOUR ATELIER + WARM ENAMEL LAMP POOL" (Vermeer Mood!)
        # - Rich moody cobalt-indigo twilight (9800K) through left window & dimmed cool HDRI
        # - Tight 46-deg warm amber tungsten spotlight (2500K) from hanging enamel lamp
        #   carving an intimate glowing pool onto press, cotton card & brass flywheel while
        #   the dark walnut cabinet & aged brick fall off into deep twilight blue!
        # ---------------------------------------------------------------------
        _setup_world_hdri(
            scene, "carpentry_shop_01_2k.exr",
            strength=0.14, rot_z_deg=45.0,
            tint_rgb=(0.22, 0.42, 1.00), tint_fac=0.82,
        )
        # Warm glowing vintage amber bulb (stronger than Look A, still rich amber — never clipped white!)
        _tune_lamp_bulb_emission(strength=6.8, color_rgb=(1.0, 0.48, 0.12))

        # 1. Deep Cobalt Blue-Hour Window Sky (9800K, restrained & directional)
        lights["window_twilight"] = _add_light(
            "Light_B_WindowTwilight", "AREA", col,
            location=(wx + 0.10, 0.00, 1.08),
            target=Vector((0.20, 0.12, 0.30)),
            color=_kelvin_hint_rgb(9800),
            energy=92.0,
            shape="RECTANGLE", size_x=1.50, size_y=1.95, spread_deg=82.0,
        )

        # 2. Focused Vermeer Warm Tungsten Hero Pool (2500K, tight 46-deg cone!)
        #    Positioned cleanly beneath the green enamel shade, bathing ONLY the hero press,
        #    card, trays & immediate oak bench in warm golden chiaroscuro!
        lights["lamp_hero"] = _add_light(
            "Light_B_EnamelLamp_HeroSpot", "SPOT", col,
            location=Vector((0.28, 0.24, 0.90)),
            target=Vector((0.00, -0.10, 0.20)),
            color=_kelvin_hint_rgb(2500),
            energy=255.0,
            spot_deg=46.0, spot_blend=0.56, radius=0.045,
        )

        # 3. Tight Warm Raking Deboss Kicker (low front-left warm desk candle/sconce feel)
        #    Sculpts razor-crisp relief shadows inside the 3D debossed vermilion emblem!
        lights["warm_rake"] = _add_light(
            "Light_B_WarmRakingDeboss", "SPOT", col,
            location=(-0.86, -0.34, 0.42),
            target=platen_target,
            color=_kelvin_hint_rgb(2550),
            energy=36.0,
            spot_deg=34.0, spot_blend=0.58, radius=0.032,
            visible_glossy=False,  # Zero stray specular dot on ink disc!
        )

        # 4. Deep Twilight Blue Edge Rim on Ink Disc & Cast-Iron Crown
        lights["cool_rim"] = _add_light(
            "Light_B_CoolTwilightRim", "SPOT", col,
            location=(-0.72, 0.72, 0.98),
            target=bed_target,
            color=(0.30, 0.56, 1.00),
            energy=42.0,
            spot_deg=52.0, spot_blend=0.60, radius=0.09,
        )

    return {
        "look": look_key,
        "collection": col,
        "lights": lights,
    }
