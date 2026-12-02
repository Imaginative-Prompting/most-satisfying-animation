"""Five beach-mold sand sculptures, their turquoise plastic molds, and shared sand/plastic materials.

OWNER: loop5-neon.
Contract (from TEAM.md / common.py):
  sculpt.make_sculpture(k)  -> Mesh object at origin, base z=0, height common.HS (0.775), radius <= 0.50
  sculpt.make_mold(k)       -> Mesh object (opening down), origin at base centre, outer height common.HM (0.80),
                               wall common.MOLD_WALL (0.025), rim flange outer radius <= common.R_MOLD (0.56)
  sculpt.sand_material()    -> Shared procedural damp-sand material (EEVEE, object-space grain)
  sculpt.mold_material(k)   -> Turquoise plastic (#17B3AE) material with subtle sheen, translucency, scuffs
  sculpt.cavity_radius(k)   -> Max inscribed circle radius inside cavity at rim level (z=0), always >= 0.20

CLI:
  blender --factory-startup -b -P sculpt.py -- --verify-all [--save-steps]
  blender --factory-startup -b -P sculpt.py -- --preview    (run via gpu.py queue!)
"""

import math
import os
import sys

import bmesh
import bpy
import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import common


# ==============================================================================
# Math & Procedural Noise Utilities (deterministic, pure numpy)
# ==============================================================================

def _srgb_to_linear(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
    return (*lin, 1.0)


def _smoothstep(edge0, edge1, x):
    denom = np.where(np.abs(edge1 - edge0) < 1e-9, 1e-9, edge1 - edge0)
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _smootherstep(edge0, edge1, x):
    denom = np.where(np.abs(edge1 - edge0) < 1e-9, 1e-9, edge1 - edge0)
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return t * t * t * (t * (6.0 * t - 15.0) + 10.0)


def _wrap_angle(a):
    """Wrap angle difference to [-pi, pi]."""
    return (a + np.pi) % (2.0 * np.pi) - np.pi


def _smooth_periodic_1d(arr, passes=2, axis=-1):
    """[0.25, 0.5, 0.25] periodic smoothing kernel."""
    out = arr.copy()
    for _ in range(passes):
        out = 0.25 * np.roll(out, -1, axis=axis) + 0.5 * out + 0.25 * np.roll(out, 1, axis=axis)
    return out


def _smooth_clamped_s(arr, passes=2):
    """[0.25, 0.5, 0.25] smoothing along ring axis 0 with endpoints pinned."""
    out = arr.copy()
    for _ in range(passes):
        nxt = out.copy()
        nxt[1:-1] = 0.25 * out[:-2] + 0.5 * out[1:-1] + 0.25 * out[2:]
        out = nxt
    return out


def _enforce_monotone_r(r_grid, min_step=0.0005):
    """Guarantee r(s, theta) is strictly increasing with s => zero undercuts (single-valued height field)."""
    out = r_grid.copy()
    out[0] = np.maximum(out[0], 0.004)
    for i in range(1, out.shape[0]):
        out[i] = np.maximum(out[i], out[i - 1] + min_step)
    return out


def _profile_normals(r_grid, z_grid):
    """Compute upward-outward meridional unit normals (nr, nz) along ring axis s."""
    dr = np.empty_like(r_grid)
    dz = np.empty_like(z_grid)
    dr[1:-1] = r_grid[2:] - r_grid[:-2]
    dz[1:-1] = z_grid[2:] - z_grid[:-2]
    dr[0] = r_grid[1] - r_grid[0]
    dz[0] = z_grid[1] - z_grid[0]
    dr[-1] = r_grid[-1] - r_grid[-2]
    dz[-1] = z_grid[-1] - z_grid[-2]
    nr = -dz
    nz = dr
    mag = np.maximum(np.hypot(nr, nz), 1e-8)
    return nr / mag, nz / mag


def _fbm3(x, y, z, seed=0):
    """Fast deterministic multi-octave 3D pseudo-noise in [-1, 1] for subtle sand crumbling."""
    rng = np.random.default_rng(10007 + seed * 911)
    total = np.zeros_like(x, dtype=np.float64)
    amp = 0.52
    freq = 16.0
    amp_sum = 0.0
    for _ in range(4):
        for _w in range(3):
            v = rng.normal(size=3)
            v /= np.linalg.norm(v)
            ph = rng.uniform(0.0, 2.0 * np.pi)
            total += amp * np.sin((x * v[0] + y * v[1] + z * v[2]) * freq + ph)
        amp_sum += 3.0 * amp
        freq *= 2.07
        amp *= 0.54
    return total / max(amp_sum, 1e-8)


# Shared mold parting-seam plane angle (rad): passes through front-left sunlit graze zone (-112.5 deg / +67.5 deg)
# so the faint parting line catches the low golden-hour sun cleanly without bisecting front castle gate or pyramid stairs.
_SEAM_ANGLE = math.radians(-112.5)
_SEAM_NX = -math.sin(_SEAM_ANGLE)  # normal to parting plane
_SEAM_NY =  math.cos(_SEAM_ANGLE)


def _compute_curvature_and_crumble(r_clean, z_clean, theta, seed=0,
                                   edge_crumble=0.0056, edge_soften=0.0017, surface_grain=0.00050):
    """Apply subtle organic edge-softening & localized sand crumbling (strictly inward) plus a faint
    mould parting seam ridge & baked vertex attributes (sand_cavity, sand_edge, sand_seam).

    Strictly stays inside mold cavity clearance (>= 0.0055) so zero z-fighting or penetration occurs.
    """
    n_s, _n_t = r_clean.shape
    nr, nz = _profile_normals(r_clean, z_clean)

    tr, tz = nz, -nr
    dtr = np.zeros_like(tr)
    dtz = np.zeros_like(tz)
    dtr[1:-1] = tr[2:] - tr[:-2]
    dtz[1:-1] = tz[2:] - tz[:-2]
    curv_s = -(dtr * nr + dtz * nz)

    z_avg = 0.5 * (np.roll(z_clean, -1, axis=1) + np.roll(z_clean, 1, axis=1))
    r_avg = 0.5 * (np.roll(r_clean, -1, axis=1) + np.roll(r_clean, 1, axis=1))
    curv_t = ((r_clean - r_avg) * nr + (z_clean - z_avg) * nz) * 45.0

    curv = curv_s + curv_t
    edge_mask = np.clip((curv - 0.11) * 1.45, 0.0, 1.0)
    edge_mask[:2, :] = 0.0
    edge_mask[-1, :] = 0.0

    cav_curv = np.clip((-curv - 0.10) * 1.45, 0.0, 1.0)

    cos_t = np.cos(theta)[None, :]
    sin_t = np.sin(theta)[None, :]
    x = r_clean * cos_t
    y = r_clean * sin_t
    z = z_clean

    n_patch = _fbm3(x * 0.75, y * 0.75, z * 0.75, seed=seed * 3 + 1)
    n_fine = _fbm3(x * 2.4, y * 2.4, z * 2.4, seed=seed * 3 + 2)
    n_micro = _fbm3(x * 4.8, y * 4.8, z * 4.8, seed=seed * 3 + 7)

    # Gentle edge softening + patchy localized damp-sand crumbles along sharp moulded edges
    chip_gate = _smoothstep(0.02, 0.52, n_patch * 0.60 + n_fine * 0.45 + 0.14)
    # Also subtle rim-release crumble notches right above the base edge (z = 0.004..0.030)
    base_release = (1.0 - _smoothstep(0.006, 0.032, z_clean)) * _smoothstep(0.001, 0.006, z_clean)
    base_chips = base_release * _smoothstep(0.18, 0.62, n_fine * 0.65 + n_micro * 0.45) * 0.0032

    inward_disp = (
        edge_soften * edge_mask * (0.65 + 0.35 * np.abs(n_fine))
        + edge_crumble * edge_mask * chip_gate * (0.40 + 0.60 * np.abs(n_micro))
        + base_chips
        + surface_grain * (0.5 + 0.5 * n_fine)
    )

    fade_top = np.ones((n_s, 1))
    fade_top[0, 0] = 0.0
    fade_top[1, 0] = 0.35
    fade_bot = _smoothstep(0.0015, 0.014, z_clean)
    inward_disp = inward_disp * fade_top * fade_bot

    # Faint mould parting seam line running along _SEAM_ANGLE plane (broken subtly by organic sand crumble!)
    # Perpendicular distance to the two-half parting plane:
    d_plane = np.abs(x * _SEAM_NX + y * _SEAM_NY)
    # Subtle organic continuity mask so the faint ridge feels like real damp sand squeezed into a mold seam
    seam_break = _smoothstep(-0.35, 0.30, n_patch * 0.7 + n_fine * 0.35)
    # Mask off center pole & bottom contact; keep seam clean along exterior walls & shoulder
    seam_zone = _smoothstep(0.035, 0.090, r_clean) * _smoothstep(0.012, 0.045, z_clean)
    # Geometric whisper-ridge (+0.0011 max -> well inside 0.0055 mold clearance!)
    seam_geo = np.exp(-((d_plane / 0.0095) ** 2)) * seam_zone * seam_break
    # Shader attribute mask (0 on loose grains that lack the attribute; 1 in the parting zone on sculptures!)
    seam_attr = np.clip(seam_zone * seam_break, 0.0, 1.0)

    net_inward = inward_disp - 0.0011 * seam_geo
    r_sand = np.maximum(0.003, r_clean - net_inward * nr)
    z_sand = np.maximum(0.0, z_clean - net_inward * nz)
    z_sand[-1, :] = 0.0

    z_sand = np.minimum(z_sand, common.HS)
    r_sand = _enforce_monotone_r(r_sand, min_step=0.0004)

    cavity_attr = np.clip(cav_curv, 0.0, 1.0)
    edge_attr = np.clip(edge_mask * (0.45 + 0.55 * chip_gate), 0.0, 1.0)
    return r_sand, z_sand, cavity_attr, edge_attr, seam_attr


# ==============================================================================
# Watertight Mesh Builders (Sculpture & Exact Matching Mold)
# ==============================================================================

def _build_sculpture_mesh(name, r_grid, z_grid, theta, base_bevel=0.0018,
                          cavity_attr=None, edge_attr=None, seam_attr=None):
    """Build closed manifold sculpture mesh with flat base z=0 and vertex attributes."""
    n_s, n_t = r_grid.shape
    cos_t = np.cos(theta)[None, :]
    sin_t = np.sin(theta)[None, :]

    z_top = float(np.mean(z_grid[0]))
    r_rim = r_grid[-1]
    r_bot_edge = np.maximum(r_rim - base_bevel, 0.01)
    r_bot_in = r_bot_edge * 0.88

    z_use = z_grid.copy()
    z_use[-1, :] = 0.0

    all_r = np.vstack([r_grid, r_bot_edge[None, :], r_bot_in[None, :]])
    all_z = np.vstack([z_use, np.zeros((1, n_t)), np.zeros((1, n_t))])
    n_rings = all_r.shape[0]
    n_ring_verts = n_rings * n_t

    coords = np.empty((n_ring_verts + 2, 3), dtype=np.float64)
    coords[0] = (0.0, 0.0, z_top)
    coords[1:1 + n_ring_verts, 0] = (all_r * cos_t).reshape(-1)
    coords[1:1 + n_ring_verts, 1] = (all_r * sin_t).reshape(-1)
    coords[1:1 + n_ring_verts, 2] = all_z.reshape(-1)
    coords[-1] = (0.0, 0.0, 0.0)

    faces = []
    for j in range(n_t):
        jn = (j + 1) % n_t
        faces.append((0, 1 + j, 1 + jn))

    for i in range(n_rings - 1):
        b0 = 1 + i * n_t
        b1 = 1 + (i + 1) * n_t
        for j in range(n_t):
            jn = (j + 1) % n_t
            faces.append((b0 + j, b1 + j, b1 + jn, b0 + jn))

    bot_pole = n_ring_verts + 1
    b_last = 1 + (n_rings - 1) * n_t
    for j in range(n_t):
        jn = (j + 1) % n_t
        faces.append((bot_pole, b_last + jn, b_last + j))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(coords.tolist(), [], faces)

    n_faces = len(mesh.polygons)
    smooth = np.ones(n_faces, dtype=bool)
    smooth[-(2 * n_t):] = False
    mesh.polygons.foreach_set("use_smooth", smooth)

    if cavity_attr is not None:
        cav_all = np.zeros(n_ring_verts + 2, dtype=np.float32)
        cav_all[0] = float(np.mean(cavity_attr[0]))
        cav_all[1:1 + n_s * n_t] = cavity_attr.reshape(-1)
        attr = mesh.attributes.new(name="sand_cavity", type="FLOAT", domain="POINT")
        attr.data.foreach_set("value", cav_all)

    if edge_attr is not None:
        edg_all = np.zeros(n_ring_verts + 2, dtype=np.float32)
        edg_all[0] = float(np.mean(edge_attr[0]))
        edg_all[1:1 + n_s * n_t] = edge_attr.reshape(-1)
        attr = mesh.attributes.new(name="sand_edge", type="FLOAT", domain="POINT")
        attr.data.foreach_set("value", edg_all)

    if seam_attr is not None:
        sm_all = np.zeros(n_ring_verts + 2, dtype=np.float32)
        sm_all[0] = 0.0
        sm_all[1:1 + n_s * n_t] = seam_attr.reshape(-1)
        attr = mesh.attributes.new(name="sand_seam_mask", type="FLOAT", domain="POINT")
        attr.data.foreach_set("value", sm_all)

    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _build_mold_mesh(name, r_clean, z_clean, theta,
                     r_macro=None, z_macro=None,
                     flange_width=0.044, flange_h=0.022,
                     clearance=0.0055, circular_flange=False):
    """Build closed, watertight, exact-matching plastic mold (opening down, rim z=0, top z=HM).

    Cavity clearance is >= 0.0055 everywhere (> 0.004 spec) so zero z-fighting occurs at any zoom scale.
    """
    n_s, n_t = r_clean.shape
    wall = common.MOLD_WALL  # 0.025

    # 1. Inner cavity surface strictly >= clearance (0.0055) outside sculpture everywhere; rim flat at z=0
    nr_in, nz_in = _profile_normals(r_clean, z_clean)
    rim_blend = _smoothstep(0.0, 0.022, z_clean)
    r_in = r_clean + clearance * (nr_in * rim_blend + (1.0 - rim_blend))
    z_in = np.maximum(0.0, z_clean + clearance * nz_in * rim_blend)
    z_in = np.minimum(z_in, common.HS + clearance)
    z_in[-1, :] = 0.0
    r_in = _enforce_monotone_r(r_in, min_step=0.0005)

    # 2. Outer shell surface offset from smooth macro profile by MOLD_WALL
    if r_macro is None or z_macro is None:
        r_m = _smooth_periodic_1d(_smooth_clamped_s(r_clean, passes=2), passes=2)
        z_m = _smooth_periodic_1d(_smooth_clamped_s(z_clean, passes=2), passes=2)
    else:
        r_m, z_m = r_macro.copy(), z_macro.copy()
    r_m = _enforce_monotone_r(r_m, min_step=0.0006)
    nr_m, nz_m = _profile_normals(r_m, z_m)

    # Offset outer wall by wall + clearance*0.5 so net plastic wall thickness stays ~0.022..0.025
    r_out = r_m + (wall + 0.002) * nr_m
    z_out = z_m + (wall + 0.002) * nz_m

    # Ensure minimum wall thickness >= 0.0175 outside inner cavity everywhere
    min_thick = 0.0175
    signed_thick = (r_out - r_in) * nr_in + (z_out - z_in) * nz_in
    deficit = np.maximum(0.0, min_thick - signed_thick)
    r_out = r_out + deficit * nr_in
    z_out = z_out + deficit * nz_in

    # Clamp outer height strictly to [flange_h + 0.004, common.HM] (exact HM=0.80 at top!)
    z_out = np.minimum(z_out, common.HM)
    z_peak = float(np.max(z_out))
    if z_peak < common.HM - 1e-4 and z_peak > 0.1:
        top_w = _smoothstep(0.45, z_peak, z_out)
        z_out = np.minimum(common.HM, z_out + (common.HM - z_peak) * top_w)

    z_out[-1, :] = flange_h + 0.005
    z_out[-2, :] = np.maximum(z_out[-2, :], flange_h + 0.012)
    z_out = np.maximum(z_out, flange_h + 0.004)
    r_out = _enforce_monotone_r(r_out, min_step=0.0006)

    # Keep outer wall strictly inside R_MOLD - 0.020 so flange steps cleanly within common.R_MOLD (0.56)
    r_out_max = float(np.max(r_out))
    if r_out_max > common.R_MOLD - 0.020:
        scale_r = (common.R_MOLD - 0.020) / r_out_max
        r_out = np.maximum(r_in + 0.016, r_out * scale_r)

    r_rim_in = r_in[-1]
    if circular_flange:
        r_fl_base = np.full(n_t, min(float(np.max(r_out[-1])) + 0.032, common.R_MOLD - 0.005))
    else:
        r_fl_raw = np.maximum(r_rim_in + flange_width, r_out[-1] + 0.024)
        r_fl_base = _smooth_periodic_1d(r_fl_raw, passes=5)
    r_fl = np.minimum(r_fl_base, common.R_MOLD - 0.004)
    r_fl = np.maximum(r_fl, r_out[-1] + 0.013)

    r_w_bot = r_out[-1]
    flange_r = np.vstack([
        r_w_bot + 0.004,
        r_w_bot + 0.009,
        r_fl - 0.005,
        r_fl - 0.001,
        r_fl,
        r_fl,
        r_fl - 0.0015,
        r_fl - 0.005,
        r_rim_in + 0.004,
        r_rim_in + 0.001,
    ])
    flange_z = np.vstack([
        np.full(n_t, flange_h + 0.002),
        np.full(n_t, flange_h),
        np.full(n_t, flange_h),
        np.full(n_t, flange_h - 0.0025),
        np.full(n_t, flange_h - 0.006),
        np.full(n_t, 0.005),
        np.full(n_t, 0.0015),
        np.zeros(n_t),
        np.zeros(n_t),
        np.zeros(n_t),
    ])

    all_r = np.vstack([r_out, flange_r, r_in[::-1]])
    all_z = np.vstack([z_out, flange_z, z_in[::-1]])
    n_rings = all_r.shape[0]
    n_ring_verts = n_rings * n_t

    z_outer_pole = float(np.mean(z_out[0]))
    z_inner_pole = float(np.mean(z_in[0]))

    cos_t = np.cos(theta)[None, :]
    sin_t = np.sin(theta)[None, :]

    coords = np.empty((n_ring_verts + 2, 3), dtype=np.float64)
    coords[0] = (0.0, 0.0, z_outer_pole)
    coords[1:1 + n_ring_verts, 0] = (all_r * cos_t).reshape(-1)
    coords[1:1 + n_ring_verts, 1] = (all_r * sin_t).reshape(-1)
    coords[1:1 + n_ring_verts, 2] = all_z.reshape(-1)
    coords[-1] = (0.0, 0.0, z_inner_pole)

    faces = []
    for j in range(n_t):
        jn = (j + 1) % n_t
        faces.append((0, 1 + j, 1 + jn))

    for i in range(n_rings - 1):
        b0 = 1 + i * n_t
        b1 = 1 + (i + 1) * n_t
        for j in range(n_t):
            jn = (j + 1) % n_t
            faces.append((b0 + j, b1 + j, b1 + jn, b0 + jn))

    inner_pole = n_ring_verts + 1
    b_last = 1 + (n_rings - 1) * n_t
    for j in range(n_t):
        jn = (j + 1) % n_t
        faces.append((inner_pole, b_last + jn, b_last + j))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(coords.tolist(), [], faces)
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


# ==============================================================================
# Station 0: Bucket Castle (tapered keep, 8 battlements, 4 buttresses, arched gate)
# ==============================================================================

def _profile_bucket_castle():
    n_t = 256
    theta = np.linspace(0.0, 2.0 * np.pi, n_t, endpoint=False)

    merlon_phase = np.abs(_wrap_angle(theta * 8.0)) / 8.0
    merlon_mask = 1.0 - _smootherstep(0.185, 0.252, merlon_phase)

    butt_phase = np.abs(_wrap_angle((theta - np.pi / 4.0) * 4.0)) / 4.0
    butt_mask = 1.0 - _smootherstep(0.115, 0.215, butt_phase)

    rings_r, rings_z, rings_cav = [], [], []

    def add_ring(r_arr, z_arr, cav_arr=None):
        rings_r.append(np.broadcast_to(r_arr, (n_t,)).copy())
        rings_z.append(np.broadcast_to(z_arr, (n_t,)).copy())
        rings_cav.append(np.zeros(n_t) if cav_arr is None else np.broadcast_to(cav_arr, (n_t,)).copy())

    r_court = np.array([0.008, 0.022, 0.045, 0.075, 0.105, 0.130, 0.155, 0.180, 0.200, 0.215, 0.225, 0.232])
    z_court = 0.635 + 0.042 * (1.0 - _smootherstep(0.030, 0.130, r_court))
    for rc, zc in zip(r_court, z_court):
        add_ring(rc, zc, 0.35 * _smoothstep(0.18, 0.232, rc))

    z_crown = 0.668 + (common.HS - 0.668) * merlon_mask
    for u in np.linspace(0.0, 1.0, 8):
        su = _smootherstep(0.0, 1.0, u)
        add_ring(
            0.235 + 0.027 * u,
            0.635 + (z_crown - 0.635) * su,
            0.40 * (1.0 - su) * (0.4 + 0.6 * merlon_mask) + 0.28 * (1.0 - merlon_mask),
        )

    r_top_vals = [0.266, 0.273, 0.286, 0.302, 0.318, 0.330, 0.338, 0.343]
    z_bev =      [0.994, 1.000, 1.000, 1.000, 1.000, 1.000, 0.996, 0.986]
    for rt, zb in zip(r_top_vals, z_bev):
        add_ring(
            rt + 0.013 * butt_mask * _smoothstep(0.275, 0.343, rt),
            0.635 + (z_crown - 0.635) * zb,
            0.25 * (1.0 - merlon_mask),
        )

    for u in np.linspace(0.0, 1.0, 7):
        su = _smootherstep(0.0, 1.0, u)
        add_ring(
            0.347 + 0.018 * u + 0.015 * butt_mask,
            z_crown - (z_crown - 0.614) * su,
            0.18 * (1.0 - merlon_mask) * (1.0 - su),
        )

    for r_c, z_c, c_c in [(0.369, 0.612, 0.05), (0.376, 0.604, 0.00), (0.378, 0.594, 0.18)]:
        add_ring(r_c + 0.016 * butt_mask, z_c, c_c)

    n_wall = 28
    z_wall_levels = np.linspace(0.586, 0.098, n_wall)
    r_wall_base = np.linspace(0.378, 0.454, n_wall)
    ang_gate = np.abs(_wrap_angle(theta + 0.5 * np.pi))
    ang_win = np.minimum.reduce([
        np.abs(_wrap_angle(theta)),
        np.abs(_wrap_angle(theta - 0.5 * np.pi)),
        np.abs(_wrap_angle(theta - np.pi)),
    ])

    for i_w in range(n_wall):
        zw = z_wall_levels[i_w]
        rw = r_wall_base[i_w]
        r_arr = rw + 0.018 * butt_mask

        course_pos = (zw - 0.11) / 0.088
        course_idx = int(math.floor(course_pos))
        course_frac = course_pos - course_idx
        h_dist = min(course_frac, 1.0 - course_frac)
        wall_band = float(_smoothstep(0.12, 0.16, zw) * (1.0 - _smoothstep(0.54, 0.57, zw)))
        h_groove = (1.0 - _smoothstep(0.03, 0.12, h_dist)) * wall_band

        brick_shift = 0.5 * (course_idx % 2) * (2.0 * np.pi / 16.0)
        v_phase = np.abs(_wrap_angle((theta + brick_shift) * 16.0)) / 16.0
        v_groove = (1.0 - _smoothstep(0.014, 0.040, v_phase)) * wall_band
        mortar = np.maximum(h_groove, 0.80 * v_groove) * np.clip(1.0 - 1.25 * butt_mask, 0.0, 1.0)

        dz_g = max(0.0, zw - 0.285) / 0.115
        d_arch_g = np.hypot(ang_gate / 0.215, dz_g)
        gate_recess = (1.0 - _smootherstep(0.76, 0.95, d_arch_g)) * float(_smoothstep(0.09, 0.11, zw))
        gate_frame = (_smootherstep(0.86, 1.02, d_arch_g) * (1.0 - _smootherstep(1.18, 1.36, d_arch_g))
                      * float(_smoothstep(0.09, 0.12, zw)))

        dz_w = max(0.0, zw - 0.410) / 0.075
        d_arch_w = np.hypot(ang_win / 0.105, dz_w)
        win_recess = (1.0 - _smootherstep(0.74, 0.96, d_arch_w)) * float(_smoothstep(0.24, 0.28, zw))
        win_frame = (_smootherstep(0.88, 1.04, d_arch_w) * (1.0 - _smootherstep(1.18, 1.38, d_arch_w))
                     * float(_smoothstep(0.23, 0.27, zw)))

        opening_mask = np.clip(gate_recess + gate_frame + win_recess + win_frame, 0.0, 1.0)
        mortar = mortar * (1.0 - opening_mask)

        dr_relief = (
            -0.0046 * mortar
            - 0.0125 * gate_recess + 0.0072 * gate_frame
            - 0.0095 * win_recess + 0.0052 * win_frame
        )
        add_ring(r_arr + dr_relief, zw, np.clip(0.42 * mortar + 0.75 * gate_recess + 0.65 * win_recess, 0.0, 1.0))

    for rp, zp, cp in [
        (0.458, 0.092, 0.22), (0.464, 0.086, 0.10), (0.471, 0.078, 0.00),
        (0.475, 0.066, 0.00), (0.478, 0.050, 0.00), (0.481, 0.032, 0.00),
        (0.483, 0.016, 0.04), (0.484, 0.005, 0.10), (0.484, 0.000, 0.12),
    ]:
        gate_thresh = (1.0 - _smootherstep(0.15, 0.22, ang_gate)) * float(_smoothstep(0.04, 0.095, zp))
        add_ring(rp + 0.010 * butt_mask - 0.005 * gate_thresh, zp, cp + 0.35 * gate_thresh)

    r_clean = _enforce_monotone_r(np.array(rings_r, dtype=np.float64), min_step=0.0005)
    z_clean = np.array(rings_z, dtype=np.float64)
    cav_extra = np.array(rings_cav, dtype=np.float64)

    r_macro = _smooth_periodic_1d(_smooth_clamped_s(r_clean, passes=2), passes=2)
    z_macro = z_clean.copy()
    z_macro[12:38] = _smooth_periodic_1d(z_clean[12:38], passes=1)
    return r_clean, z_clean, theta, r_macro, z_macro, cav_extra


# ==============================================================================
# Station 1: Starfish — Crisp 2-Tier 5-Point Star Tower (reads immediately as STAR from 30 deg!)
# ==============================================================================

def _profile_starfish():
    """Crisp 5-point star tower: flat star top face, second star terrace tier, straight drafted arm ridges."""
    n_t = 260  # divisible by 5 -> exact vertices on all 5 outer tips and all 5 inner valleys!
    theta = np.linspace(0.0, 2.0 * np.pi, n_t, endpoint=False)

    # Rotate so 2 proud arms point forward-left / forward-right (-54 deg & -126 deg), 1 arm straight back (+90 deg)
    phi = theta - 0.5 * np.pi
    alpha = np.abs(_wrap_angle(phi * 5.0)) / 5.0  # in [0, pi/5 = 0.6283]

    # Exact straight-sided geometric 5-point star polygon connecting (r_tip, 0) to (r_val, pi/5)
    r_tip = 0.494
    r_val = 0.242  # guaranteed cavity_radius >= 0.23 >= 0.20!
    ang_v = math.pi / 5.0
    nx = r_val * math.sin(ang_v)
    ny = r_tip - r_val * math.cos(ang_v)
    r_star_raw = (r_tip * nx) / (np.cos(alpha) * nx + np.sin(alpha) * ny)
    # 2 light smoothing passes give crisp straight facets with realistic beach-mold ~0.014 tip/valley fillets
    r_star = _smooth_periodic_1d(r_star_raw, passes=2)
    valley_mask = _smootherstep(0.35, ang_v, alpha)

    # Crisp 2-tier 5-point star tower (~10% vertical draft on each tier, flat star top + flat star terrace!)
    # Control profile: (scale_of_r_star, z_height, cavity_weight)
    star_profile = [
        # Recessed flat inner 5-point star medallion on top face (scale 0.02 -> 0.44, z = 0.758)
        (0.020, 0.758, 0.12), (0.100, 0.758, 0.12), (0.220, 0.758, 0.14), (0.340, 0.758, 0.18),
        (0.415, 0.758, 0.30), (0.435, 0.766, 0.15), (0.455, 0.774, 0.02),
        # Raised crisp flat 5-point star rim top face at exact z = HS = 0.775!
        (0.485, common.HS, 0.00), (0.535, common.HS, 0.00), (0.575, common.HS, 0.00),
        (0.592, 0.771, 0.00), (0.600, 0.762, 0.00),
        # Upper star tier walls (straight drafted ~10% taper from z=0.762 down to z=0.555)
        (0.608, 0.725, 0.00), (0.618, 0.678, 0.00), (0.629, 0.630, 0.00), (0.639, 0.588, 0.06),
        (0.646, 0.562, 0.35), (0.654, 0.554, 0.32),
        # Crisp flat 5-point star terrace ledge (z = 0.554, stepping cleanly from 0.654 -> 0.875!)
        (0.700, 0.554, 0.10), (0.760, 0.554, 0.02), (0.820, 0.554, 0.00), (0.862, 0.553, 0.00),
        (0.878, 0.548, 0.00), (0.886, 0.536, 0.00),
        # Main lower 5-point star tower walls (crisp sharp arm ridges running straight down, ~10% taper!)
        (0.892, 0.495, 0.00), (0.900, 0.440, 0.00), (0.909, 0.385, 0.00), (0.918, 0.330, 0.00),
        (0.927, 0.275, 0.00), (0.936, 0.220, 0.00), (0.945, 0.165, 0.00), (0.954, 0.112, 0.00),
        (0.962, 0.072, 0.05),
        # Crisp stepped base plinth rim (z = 0.065 -> 0.000)
        (0.974, 0.064, 0.08), (0.984, 0.052, 0.00), (0.990, 0.036, 0.00),
        (0.995, 0.018, 0.04), (0.998, 0.006, 0.08), (1.000, 0.000, 0.10),
    ]

    rings_r, rings_z, rings_cav = [], [], []
    for sc, zk, ck in star_profile:
        # Innermost pole ring slightly circularized so pole stays smooth
        if sc < 0.05:
            r_ring = np.full(n_t, sc * 0.32)
        else:
            r_ring = sc * r_star
        cav = np.clip(ck + 0.38 * valley_mask * float(_smoothstep(0.02, 0.52, 1.0 - zk / common.HS)), 0.0, 1.0)
        rings_r.append(r_ring)
        rings_z.append(np.full(n_t, zk))
        rings_cav.append(cav)

    r_clean = _enforce_monotone_r(np.array(rings_r, dtype=np.float64), min_step=0.0005)
    z_clean = np.array(rings_z, dtype=np.float64)
    cav_extra = np.array(rings_cav, dtype=np.float64)

    # Mold macro exterior keeps both star tiers & crisp vertical star ridges super readable!
    r_macro = _smooth_periodic_1d(_smooth_clamped_s(r_clean, passes=1), passes=1)
    z_macro = _smooth_clamped_s(z_clean, passes=1)
    return r_clean, z_clean, theta, r_macro, z_macro, cav_extra


# ==============================================================================
# Station 2: Stepped Pyramid (5 crisp ziggurat tiers + 4 grand central staircases)
# ==============================================================================

def _profile_stepped_pyramid():
    """Crisp 5-tier square Mesoamerican ziggurat with 4 central grand stairways & balustrades."""
    n_t = 256
    theta = np.linspace(0.0, 2.0 * np.pi, n_t, endpoint=False)

    c_abs = np.abs(np.cos(theta))
    s_abs = np.abs(np.sin(theta))
    p = 26.0
    r_sq_unit = 1.0 / ((c_abs ** p + s_abs ** p) ** (1.0 / p))
    w_base = 0.354
    u_lat = np.minimum(c_abs, s_abs) * r_sq_unit

    tier_w = [
        (0.008, 0.746, 0.22), (0.028, 0.746, 0.22), (0.056, 0.746, 0.25), (0.080, 0.746, 0.35),
        (0.088, 0.758, 0.22), (0.095, 0.773, 0.04), (0.104, common.HS, 0.00), (0.118, common.HS, 0.00),
        (0.128, common.HS, 0.00), (0.133, 0.770, 0.00),
        (0.137, 0.725, 0.00), (0.143, 0.665, 0.00), (0.149, 0.610, 0.05), (0.154, 0.582, 0.40),
        (0.158, 0.578, 0.35), (0.170, 0.578, 0.06), (0.181, 0.577, 0.00), (0.185, 0.572, 0.00),
        (0.189, 0.535, 0.00), (0.194, 0.485, 0.00), (0.199, 0.445, 0.08), (0.202, 0.435, 0.42),
        (0.206, 0.432, 0.35), (0.218, 0.432, 0.06), (0.229, 0.431, 0.00), (0.233, 0.426, 0.00),
        (0.237, 0.390, 0.00), (0.242, 0.340, 0.00), (0.247, 0.300, 0.08), (0.250, 0.291, 0.42),
        (0.254, 0.288, 0.35), (0.266, 0.288, 0.06), (0.278, 0.287, 0.00), (0.282, 0.282, 0.00),
        (0.286, 0.246, 0.00), (0.291, 0.196, 0.00), (0.296, 0.156, 0.08), (0.299, 0.147, 0.42),
        (0.303, 0.144, 0.35), (0.315, 0.144, 0.06), (0.327, 0.143, 0.00), (0.331, 0.138, 0.00),
        (0.335, 0.108, 0.00), (0.340, 0.072, 0.00), (0.345, 0.040, 0.00), (0.349, 0.018, 0.05),
        (0.352, 0.005, 0.10), (w_base, 0.000, 0.12),
    ]

    rings_r, rings_z, rings_cav = [], [], []
    w_st_top, w_st_bot = 0.138, w_base

    for w_k, z_k, c_k in tier_w:
        r_base_ring = w_k * r_sq_unit
        y_lat = u_lat * w_k

        stair_mask = 1.0 - _smootherstep(0.050, 0.062, y_lat)
        balust_mask = _smootherstep(0.052, 0.062, y_lat) * (1.0 - _smootherstep(0.074, 0.086, y_lat))
        s_env = float(_smoothstep(0.133, 0.146, w_k) * (1.0 - _smoothstep(0.348, 0.3545, w_k)))

        t_st = np.clip((w_k - w_st_top) / max(w_st_bot - w_st_top, 1e-6), 0.0, 1.0)
        z_ramp_base = 0.715 * (1.0 - t_st)
        n_steps = 16.0
        step_x = t_st * n_steps
        step_frac = step_x - math.floor(step_x)
        step_z_ripple = (0.5 - step_frac) * (0.715 / n_steps) * 0.65
        z_stair = np.clip(z_ramp_base + step_z_ripple, 0.0, common.HS - 0.004)
        z_balust = np.clip(
            z_ramp_base + 0.032 * float(_smoothstep(0.0, 0.08, t_st) * (1.0 - _smoothstep(0.92, 1.0, t_st))),
            0.0, common.HS - 0.002,
        )

        w_st = stair_mask * s_env
        w_bl = balust_mask * s_env
        z_ring = z_k * (1.0 - np.clip(w_st + w_bl, 0.0, 1.0)) + z_stair * w_st + z_balust * w_bl

        r_ring = r_base_ring + 0.006 * w_bl * float(1.0 - _smoothstep(0.335, 0.354, w_k))
        if w_k >= w_base - 1e-6:
            z_ring[:] = 0.0
            r_ring = w_base * r_sq_unit

        cav = np.clip(
            c_k * (1.0 - 0.7 * w_bl) + 0.28 * w_st * (1.0 - _smoothstep(0.0, 0.35, step_frac)),
            0.0, 1.0,
        )
        rings_r.append(r_ring)
        rings_z.append(z_ring)
        rings_cav.append(cav)

    r_clean = _enforce_monotone_r(np.array(rings_r, dtype=np.float64), min_step=0.0005)
    z_clean = np.array(rings_z, dtype=np.float64)
    cav_extra = np.array(rings_cav, dtype=np.float64)

    r_macro = _smooth_periodic_1d(_smooth_clamped_s(r_clean, passes=1), passes=1)
    z_macro = _smooth_periodic_1d(_smooth_clamped_s(z_clean, passes=1), passes=1)
    return r_clean, z_clean, theta, r_macro, z_macro, cav_extra


# ==============================================================================
# Station 3: Fluted Shell Dome (14 plump coastal shell ribs + soft rosette finial)
# ==============================================================================

def _profile_fluted_shell_dome():
    """Classical coastal scalloped/fluted seashell cupola with 14 bold convex ribs & soft rosette crown."""
    n_flutes = 14
    n_t = n_flutes * 20  # 280
    theta = np.linspace(0.0, 2.0 * np.pi, n_t, endpoint=False)

    flute_wave = np.abs(np.sin(0.5 * n_flutes * (theta + np.pi / n_flutes)))
    rib_arch = flute_wave ** 0.62
    groove_mask = (1.0 - rib_arch) ** 1.6

    rings_r, rings_z, rings_cav = [], [], []

    r_crown = np.array([0.008, 0.025, 0.050, 0.078, 0.104, 0.124, 0.138, 0.150, 0.160, 0.170])
    for rc in r_crown:
        cap_drop = _smootherstep(0.088, 0.156, rc)
        collar_dip = math.exp(-((rc - 0.158) / 0.012) ** 2)
        petal = 0.010 * rib_arch * _smoothstep(0.055, 0.135, rc)
        z_arr = common.HS - 0.032 * cap_drop - 0.012 * collar_dip + petal * (1.0 - _smoothstep(0.145, 0.168, rc))
        z_arr = np.minimum(z_arr, common.HS)
        cav = np.clip(0.45 * collar_dip + 0.22 * groove_mask * _smoothstep(0.09, 0.16, rc), 0.0, 1.0)
        rings_r.append(np.full(n_t, rc))
        rings_z.append(z_arr)
        rings_cav.append(cav)

    n_dome = 48
    u_vals = np.linspace(0.0, 1.0, n_dome)
    for u in u_vals:
        ang = u * (0.485 * np.pi)
        r_mean = 0.172 + 0.292 * (math.sin(ang) ** 0.88)
        z_mean = 0.742 - 0.648 * ((1.0 - math.cos(ang)) ** 1.12)

        rib_env = _smoothstep(0.0, 0.14, u)
        rib_dr = (0.044 * rib_arch - 0.014) * rib_env * (0.45 + 0.55 * math.sin(ang))
        rib_dz = (0.022 * rib_arch - 0.008) * rib_env * math.cos(ang)

        growth = (
            math.exp(-((u - 0.30) / 0.022) ** 2)
            + math.exp(-((u - 0.56) / 0.020) ** 2)
            + math.exp(-((u - 0.80) / 0.018) ** 2)
        )
        r_arr = r_mean + rib_dr + 0.0055 * growth * (0.5 + 0.5 * rib_arch)
        z_arr = np.clip(z_mean + rib_dz + 0.003 * growth, 0.088, common.HS - 0.005)
        cav = np.clip(0.58 * groove_mask * rib_env + 0.20 * growth, 0.0, 1.0)
        rings_r.append(r_arr)
        rings_z.append(z_arr)
        rings_cav.append(cav)

    r_skirt_base = 0.436 + 0.052 * rib_arch
    for frac_r, zp, cp in [
        (0.955, 0.092, 0.22), (0.972, 0.084, 0.08), (0.982, 0.070, 0.00),
        (0.988, 0.052, 0.00), (0.993, 0.032, 0.00), (0.997, 0.015, 0.04),
        (0.999, 0.005, 0.10), (1.000, 0.000, 0.12),
    ]:
        rings_r.append(r_skirt_base * frac_r)
        rings_z.append(np.full(n_t, zp))
        rings_cav.append(np.clip(cp + 0.50 * groove_mask, 0.0, 1.0))

    r_clean = _enforce_monotone_r(np.array(rings_r, dtype=np.float64), min_step=0.0005)
    z_clean = np.array(rings_z, dtype=np.float64)
    cav_extra = np.array(rings_cav, dtype=np.float64)

    r_macro = _smooth_periodic_1d(_smooth_clamped_s(r_clean, passes=2), passes=2)
    z_macro = _smooth_periodic_1d(_smooth_clamped_s(z_clean, passes=2), passes=2)
    z_macro[:5, :] = np.maximum(z_macro[:5, :], common.HS - 0.001)
    return r_clean, z_clean, theta, r_macro, z_macro, cav_extra


# ==============================================================================
# Station 4: Turtle-Shell Dome — Broad Architectural Dome with Deep Clean Hex Scutes & Rim Band
# ==============================================================================

def _profile_turtle_shell_dome():
    """Unmistakable turtle-shell dome: broad plump dome, deep clean hex scute plates, bold marginal rim band."""
    n_t = 288  # divisible by 6 and 12 -> razor-clean 6-fold hex scutes & 12 marginal rim plates!
    theta = np.linspace(0.0, 2.0 * np.pi, n_t, endpoint=False)

    # Slight rotation so a crisp front hexagonal plate & marginal seam face the 3/4 camera cleanly
    phi = theta + math.radians(15.0)
    cos_p = np.cos(phi)
    sin_p = np.sin(phi)

    # Exact symmetric 6-fold architectural tortoise-shell scute centers in normalized dome projection (u, v):
    #   1 bold central hexagonal dorsal scute at (0, 0)
    #   6 bold hexagonal upper-flank costal scutes at r = 0.62
    #   12 marginal-ring border centers at r = 1.12 (forms clean lower hexagonal/pentagonal rows!)
    scute_centers = [(0.0, 0.0)]
    for i in range(6):
        a = i * (math.pi / 3.0)
        scute_centers.append((0.62 * math.cos(a), 0.62 * math.sin(a)))
    for i in range(12):
        a = (i + 0.5) * (math.pi / 6.0)
        scute_centers.append((1.02 * math.cos(a), 1.02 * math.sin(a)))
    scute_centers = np.array(scute_centers, dtype=np.float64)

    # 12 crisp marginal rim plate notches around the protruding shell brim band
    rim_notch_phase = np.abs(_wrap_angle((phi - math.pi / 12.0) * 12.0)) / 12.0
    rim_notch = 1.0 - _smootherstep(0.015, 0.055, rim_notch_phase)

    rings_r, rings_z, rings_cav = [], [], []

    # 1. Broad Lush Hemispherical Carapace Dome (58 rings)
    # Profile stays FULL & WIDE (like Fluted Shell Dome!) so silhouette is unmistakably a rich turtle shell dome!
    n_dome = 58
    u_vals = np.linspace(0.015, 1.0, n_dome)
    for u in u_vals:
        # Smooth full dome parameterization: u=0 top center -> u=1 shell brim (r=0.445, z=0.195)
        ang = u * (0.48 * math.pi)
        r_base_val = 0.446 * (math.sin(ang) ** 0.78)
        z_base_val = 0.195 + (common.HS - 0.195) * (math.cos(ang) ** 0.86)

        # Project onto normalized dome disk s_p in [0, 0.96] for uniform-sized hexagonal scutes everywhere
        s_p = 0.95 * (u ** 0.88)
        u_d = s_p * cos_p
        v_d = s_p * sin_p

        du = u_d[:, None] - scute_centers[None, :, 0]
        dv = v_d[:, None] - scute_centers[None, :, 1]
        dists = np.hypot(du, dv)
        dists.sort(axis=1)
        gap = dists[:, 1] - dists[:, 0]  # 0 on exact razor-crisp polygonal hex borders!

        # Active everywhere on dome except very pole center & right at brim transition
        active = float(_smoothstep(0.03, 0.08, u) * (1.0 - _smoothstep(0.95, 1.0, u)))
        # DEEP, CLEAN, GRAPHIC V-grooves between hexagonal plates!
        groove = (1.0 - _smootherstep(0.008, 0.072, gap)) * active
        # Crisp flat-beveled raised hexagonal plate step (+ subtle stepped inner growth hexagon!)
        plate_lift = _smootherstep(0.045, 0.105, gap) * active
        inner_step = _smootherstep(0.145, 0.185, gap) * active

        # Outward normal of the base dome for uniform normal-aligned carving (works identically on top & steep flanks!)
        # Tangent is (dr/du, dz/du) -> normal roughly (cos(ang), sin(ang)) -> wait: at ang=0 (top), normal=(0,1); at ang=pi/2 (side), normal=(1,0)
        n_r_dome = math.sin(ang)
        n_z_dome = math.cos(ang)
        # Net displacement: deep -0.024 V-groove + proud +0.014 raised beveled hex scute + +0.006 inner plate tier
        disp = (-0.024 * groove + 0.014 * plate_lift + 0.006 * inner_step)

        r_arr = np.maximum(0.005, r_base_val + disp * n_r_dome)
        z_arr = np.clip(z_base_val + disp * n_z_dome, 0.192, common.HS)

        # Keep central top hexagonal scute cleanly flat-ish near z = HS = 0.775 (rock-solid flat mold base!)
        if u < 0.24:
            # Inside the central hexagon (gap > 0.06 & u < 0.22): gently level toward HS
            center_hex = (1.0 - _smootherstep(0.15, 0.23, u)) * _smoothstep(0.04, 0.09, gap)
            z_arr = z_arr * (1.0 - 0.65 * center_hex) + common.HS * (0.65 * center_hex)
            if u < 0.06:
                z_arr[:] = common.HS
        z_arr = np.minimum(z_arr, common.HS)

        cav = np.clip(0.82 * groove, 0.0, 1.0)
        rings_r.append(r_arr)
        rings_z.append(z_arr)
        rings_cav.append(cav)

    # 2. Bold Protruding Architectural Marginal Rim Band + 12 Crisp Rim Plates (z: 0.192 -> 0.000)
    # Crisp groove right above rim band, then bold stepped rim collar stepping out to r = 0.488!
    rim_profile = [
        (0.448, 0.184, 0.72, 0.000),  # deep clean groove separating carapace dome from rim band
        (0.456, 0.178, 0.35, 0.003),
        (0.470, 0.174, 0.05, 0.006),  # crisp top shelf of protruding marginal rim band!
        (0.478, 0.166, 0.00, 0.008),
        (0.481, 0.145, 0.00, 0.009),  # bold vertical-ish drafted marginal rim plates (divided into 12 blocks!)
        (0.484, 0.115, 0.00, 0.009),
        (0.487, 0.082, 0.00, 0.009),
        (0.490, 0.048, 0.00, 0.008),
        (0.492, 0.020, 0.04, 0.006),
        (0.493, 0.006, 0.08, 0.003),
        (0.493, 0.000, 0.10, 0.000),
    ]
    for rr, zr, cr, notch_depth in rim_profile:
        r_arr = rr - notch_depth * rim_notch
        cav = np.clip(cr + 0.55 * rim_notch * (1.0 if notch_depth > 0.004 else 0.0), 0.0, 1.0)
        rings_r.append(r_arr)
        rings_z.append(np.full(n_t, zr))
        rings_cav.append(cav)

    r_clean = _enforce_monotone_r(np.array(rings_r, dtype=np.float64), min_step=0.0005)
    z_clean = np.array(rings_z, dtype=np.float64)
    cav_extra = np.array(rings_cav, dtype=np.float64)

    # Mold macro exterior keeps the bold hexagonal dome scutes & crisp marginal rim band clearly visible!
    r_macro = _smooth_periodic_1d(_smooth_clamped_s(r_clean, passes=1), passes=1)
    z_macro = _smooth_periodic_1d(_smooth_clamped_s(z_clean, passes=1), passes=1)
    z_macro[:6, :] = np.maximum(z_macro[:6, :], common.HS - 0.001)
    return r_clean, z_clean, theta, r_macro, z_macro, cav_extra


def _profile_dispatch(k):
    k = int(k) % common.N_STATIONS
    if k == 0:
        return _profile_bucket_castle()
    if k == 1:
        return _profile_starfish()
    if k == 2:
        return _profile_stepped_pyramid()
    if k == 3:
        return _profile_fluted_shell_dome()
    return _profile_turtle_shell_dome()


# ==============================================================================
# Procedural Materials (EEVEE, Blender 5.2, Object-space coordinates)
# ==============================================================================

def sand_material():
    """Shared damp-sand material: mostly even warm gold (#D2AE74 lit), 3x finer grain, soft damp mottling,
    roughness ~0.90, and a few tiny crisp sunlit quartz glints."""
    mat = bpy.data.materials.get("SandDamp")
    if mat is not None:
        return mat

    mat = bpy.data.materials.new("SandDamp")
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (940, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (600, 0)
    bsdf.inputs["Diffuse Roughness"].default_value = 0.84
    bsdf.inputs["IOR"].default_value = 1.54
    bsdf.inputs["Coat Roughness"].default_value = 0.09
    bsdf.inputs["Coat Tint"].default_value = _srgb_to_linear("#FFF6E2")
    bsdf.inputs["Subsurface Weight"].default_value = 0.04
    bsdf.inputs["Subsurface Scale"].default_value = 0.005
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.74, 0.44)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-1100, 0)

    # 3x finer individual beach-sand grains (Scale = 680 in level units!)
    vor_grain = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_grain.location = (-800, 260)
    vor_grain.feature = "F1"
    vor_grain.inputs["Scale"].default_value = 680.0
    vor_grain.inputs["Randomness"].default_value = 1.0
    nt.links.new(tex_coord.outputs["Object"], vor_grain.inputs["Vector"])

    sep_vor = nt.nodes.new("ShaderNodeSeparateColor")
    sep_vor.location = (-560, 320)
    nt.links.new(vor_grain.outputs["Color"], sep_vor.inputs["Color"])

    # Mostly even warm sand gold (#D2AE74 lit), dark specks cut ~70% (soft warm beach sand, never granite/cork!)
    ramp_grain = nt.nodes.new("ShaderNodeValToRGB")
    ramp_grain.location = (-340, 340)
    cr = ramp_grain.color_ramp
    cr.elements[0].position = 0.02
    cr.elements[0].color = _srgb_to_linear("#B38E58")   # rare subtle warm-tan mineral grain (never black!)
    cr.elements[1].position = 0.96
    cr.elements[1].color = _srgb_to_linear("#ECD4A4")   # pale sunlit quartz
    cr.elements.new(0.10).color = _srgb_to_linear("#C9A56B")
    cr.elements.new(0.50).color = _srgb_to_linear("#D6B378")  # dominant warm gold (#D2AE74 under AgX)
    cr.elements.new(0.84).color = _srgb_to_linear("#E1C28A")
    nt.links.new(sep_vor.outputs["Red"], ramp_grain.inputs["Fac"])

    # Soft large-scale damp / dry beach-sand mottling (Scale = 3.6)
    noise_damp = nt.nodes.new("ShaderNodeTexNoise")
    noise_damp.location = (-800, -40)
    noise_damp.inputs["Scale"].default_value = 3.6
    noise_damp.inputs["Detail"].default_value = 4.0
    noise_damp.inputs["Roughness"].default_value = 0.52
    nt.links.new(tex_coord.outputs["Object"], noise_damp.inputs["Vector"])

    # Subtle medium compaction micro-undulation
    noise_clump = nt.nodes.new("ShaderNodeTexNoise")
    noise_clump.location = (-800, -280)
    noise_clump.inputs["Scale"].default_value = 28.0
    noise_clump.inputs["Detail"].default_value = 5.0
    noise_clump.inputs["Roughness"].default_value = 0.58
    nt.links.new(tex_coord.outputs["Object"], noise_clump.inputs["Vector"])

    mix_damp = nt.nodes.new("ShaderNodeMix")
    mix_damp.data_type = "RGBA"
    mix_damp.blend_type = "MULTIPLY"
    mix_damp.location = (-20, 260)
    mix_damp.inputs["Factor"].default_value = 0.16
    nt.links.new(ramp_grain.outputs["Color"], mix_damp.inputs["A"])
    ramp_damp = nt.nodes.new("ShaderNodeValToRGB")
    ramp_damp.location = (-340, 40)
    ramp_damp.color_ramp.elements[0].position = 0.22
    ramp_damp.color_ramp.elements[0].color = _srgb_to_linear("#C4A47A")
    ramp_damp.color_ramp.elements[1].position = 0.80
    ramp_damp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(noise_damp.outputs["Fac"], ramp_damp.inputs["Fac"])
    nt.links.new(ramp_damp.outputs["Color"], mix_damp.inputs["B"])

    # Baked mesh attributes (gracefully 0 on Opus's loose sand grains!)
    attr_cav = nt.nodes.new("ShaderNodeAttribute")
    attr_cav.location = (-340, 560)
    attr_cav.attribute_name = "sand_cavity"

    attr_edge = nt.nodes.new("ShaderNodeAttribute")
    attr_edge.location = (-340, 720)
    attr_edge.attribute_name = "sand_edge"

    cav_scale = nt.nodes.new("ShaderNodeMath")
    cav_scale.operation = "MULTIPLY"
    cav_scale.location = (-60, 520)
    cav_scale.inputs[1].default_value = 0.22
    nt.links.new(attr_cav.outputs["Fac"], cav_scale.inputs[0])

    mix_cav = nt.nodes.new("ShaderNodeMix")
    mix_cav.data_type = "RGBA"
    mix_cav.blend_type = "MIX"
    mix_cav.location = (160, 320)
    mix_cav.inputs["B"].default_value = _srgb_to_linear("#967145")
    nt.links.new(cav_scale.outputs["Value"], mix_cav.inputs["Factor"])
    nt.links.new(mix_damp.outputs["Result"], mix_cav.inputs["A"])

    edge_scale = nt.nodes.new("ShaderNodeMath")
    edge_scale.operation = "MULTIPLY"
    edge_scale.location = (140, 560)
    edge_scale.inputs[1].default_value = 0.16
    nt.links.new(attr_edge.outputs["Fac"], edge_scale.inputs[0])

    mix_edge = nt.nodes.new("ShaderNodeMix")
    mix_edge.data_type = "RGBA"
    mix_edge.blend_type = "MIX"
    mix_edge.location = (360, 340)
    mix_edge.inputs["B"].default_value = _srgb_to_linear("#EED5A2")
    nt.links.new(edge_scale.outputs["Value"], mix_edge.inputs["Factor"])
    nt.links.new(mix_cav.outputs["Result"], mix_edge.inputs["A"])
    nt.links.new(mix_edge.outputs["Result"], bsdf.inputs["Base Color"])

    # Just a few tiny crisp quartz glints (~1.5% of ultra-fine grains!)
    sparkle_map = nt.nodes.new("ShaderNodeMapRange")
    sparkle_map.location = (-160, -140)
    sparkle_map.clamp = True
    sparkle_map.inputs["From Min"].default_value = 0.980
    sparkle_map.inputs["From Max"].default_value = 0.998
    nt.links.new(sep_vor.outputs["Green"], sparkle_map.inputs["Value"])

    # Soft powdery damp-sand roughness ~0.90 (0.86..0.94), dipping only on tiny quartz glints
    rough_base = nt.nodes.new("ShaderNodeMapRange")
    rough_base.location = (-160, -340)
    rough_base.clamp = True
    rough_base.inputs["From Min"].default_value = 0.2
    rough_base.inputs["From Max"].default_value = 0.8
    rough_base.inputs["To Min"].default_value = 0.86
    rough_base.inputs["To Max"].default_value = 0.94
    nt.links.new(noise_damp.outputs["Fac"], rough_base.inputs["Value"])

    mix_rough = nt.nodes.new("ShaderNodeMix")
    mix_rough.data_type = "FLOAT"
    mix_rough.location = (220, -160)
    mix_rough.inputs["B"].default_value = 0.18
    nt.links.new(sparkle_map.outputs["Result"], mix_rough.inputs["Factor"])
    nt.links.new(rough_base.outputs["Result"], mix_rough.inputs["A"])
    nt.links.new(mix_rough.outputs["Result"], bsdf.inputs["Roughness"])

    spec_map = nt.nodes.new("ShaderNodeMapRange")
    spec_map.location = (220, -320)
    spec_map.inputs["To Min"].default_value = 0.24
    spec_map.inputs["To Max"].default_value = 0.68
    nt.links.new(sparkle_map.outputs["Result"], spec_map.inputs["Value"])
    nt.links.new(spec_map.outputs["Result"], bsdf.inputs["Specular IOR Level"])

    coat_map = nt.nodes.new("ShaderNodeMapRange")
    coat_map.location = (220, -480)
    coat_map.inputs["To Min"].default_value = 0.0
    coat_map.inputs["To Max"].default_value = 0.45
    nt.links.new(sparkle_map.outputs["Result"], coat_map.inputs["Value"])
    nt.links.new(coat_map.outputs["Result"], bsdf.inputs["Coat Weight"])

    # Fine tactile beach-sand micro-bump (soft & fine, never coarse gravel!)
    bump_clump = nt.nodes.new("ShaderNodeBump")
    bump_clump.location = (40, -560)
    bump_clump.inputs["Strength"].default_value = 0.08
    bump_clump.inputs["Distance"].default_value = 0.0016
    nt.links.new(noise_clump.outputs["Fac"], bump_clump.inputs["Height"])

    # Faint mould parting-line micro-ridge (active ONLY on sculptures via sand_seam_mask; 0 on loose grains!)
    attr_seam = nt.nodes.new("ShaderNodeAttribute")
    attr_seam.location = (-820, -680)
    attr_seam.attribute_name = "sand_seam_mask"

    map_seam = nt.nodes.new("ShaderNodeMapping")
    map_seam.location = (-820, -520)
    map_seam.inputs["Rotation"].default_value = (0.0, 0.0, -_SEAM_ANGLE)
    nt.links.new(tex_coord.outputs["Object"], map_seam.inputs["Vector"])

    sep_seam = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_seam.location = (-600, -520)
    nt.links.new(map_seam.outputs["Vector"], sep_seam.inputs["Vector"])

    abs_sy = nt.nodes.new("ShaderNodeMath")
    abs_sy.operation = "ABSOLUTE"
    abs_sy.location = (-400, -520)
    nt.links.new(sep_seam.outputs["Y"], abs_sy.inputs[0])

    seam_profile = nt.nodes.new("ShaderNodeMapRange")
    seam_profile.location = (-200, -520)
    seam_profile.clamp = True
    seam_profile.inputs["From Min"].default_value = 0.0
    seam_profile.inputs["From Max"].default_value = 0.0055
    seam_profile.inputs["To Min"].default_value = 1.0
    seam_profile.inputs["To Max"].default_value = 0.0
    nt.links.new(abs_sy.outputs["Value"], seam_profile.inputs["Value"])

    seam_masked = nt.nodes.new("ShaderNodeMath")
    seam_masked.operation = "MULTIPLY"
    seam_masked.location = (20, -760)
    nt.links.new(seam_profile.outputs["Result"], seam_masked.inputs[0])
    nt.links.new(attr_seam.outputs["Fac"], seam_masked.inputs[1])

    bump_seam = nt.nodes.new("ShaderNodeBump")
    bump_seam.location = (220, -780)
    bump_seam.inputs["Strength"].default_value = 0.32
    bump_seam.inputs["Distance"].default_value = 0.0022
    nt.links.new(seam_masked.outputs["Value"], bump_seam.inputs["Height"])
    nt.links.new(bump_clump.outputs["Normal"], bump_seam.inputs["Normal"])

    bump_grain = nt.nodes.new("ShaderNodeBump")
    bump_grain.location = (400, -640)
    bump_grain.inputs["Strength"].default_value = 0.20
    bump_grain.inputs["Distance"].default_value = 0.00065
    nt.links.new(vor_grain.outputs["Distance"], bump_grain.inputs["Height"])
    nt.links.new(bump_seam.outputs["Normal"], bump_grain.inputs["Normal"])
    nt.links.new(bump_grain.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def mold_material(k=0):
    """Turquoise beach-toy plastic (#17B3AE): glossy, sunlit translucent rim glow, parting seam & crossed fine scratches."""
    k = int(k) % common.N_STATIONS
    name = f"MoldTurquoise_{k}"
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat

    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (960, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (600, 0)
    bsdf.inputs["IOR"].default_value = 1.49
    bsdf.inputs["Specular IOR Level"].default_value = 0.58
    bsdf.inputs["Coat Weight"].default_value = 0.48
    bsdf.inputs["Coat Roughness"].default_value = 0.065
    # Enhanced sunlit translucent thin-plastic scatter & forward anisotropy!
    bsdf.inputs["Subsurface Weight"].default_value = 0.44
    bsdf.inputs["Subsurface Scale"].default_value = 0.032
    bsdf.inputs["Subsurface Radius"].default_value = (0.38, 1.0, 0.94)
    bsdf.inputs["Subsurface Anisotropy"].default_value = 0.35
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-1140, 0)

    mapping_seed = nt.nodes.new("ShaderNodeMapping")
    mapping_seed.location = (-900, 80)
    mapping_seed.inputs["Location"].default_value = (k * 13.7, k * 7.3, k * 5.1)
    nt.links.new(tex_coord.outputs["Object"], mapping_seed.inputs["Vector"])

    noise_wear = nt.nodes.new("ShaderNodeTexNoise")
    noise_wear.location = (-640, 140)
    noise_wear.inputs["Scale"].default_value = 11.0
    noise_wear.inputs["Detail"].default_value = 5.0
    noise_wear.inputs["Roughness"].default_value = 0.55
    nt.links.new(mapping_seed.outputs["Vector"], noise_wear.inputs["Vector"])

    # Two crossed sets of fine beach-sand micro-scratches for crisp tactile plastic sheen breakup
    map_sc1 = nt.nodes.new("ShaderNodeMapping")
    map_sc1.location = (-660, -100)
    map_sc1.inputs["Scale"].default_value = (1.0, 18.0, 2.8)
    map_sc1.inputs["Rotation"].default_value = (0.2, 0.35, 0.4 + k * 0.5)
    nt.links.new(mapping_seed.outputs["Vector"], map_sc1.inputs["Vector"])

    noise_sc1 = nt.nodes.new("ShaderNodeTexNoise")
    noise_sc1.location = (-440, -100)
    noise_sc1.inputs["Scale"].default_value = 30.0
    noise_sc1.inputs["Detail"].default_value = 6.0
    noise_sc1.inputs["Roughness"].default_value = 0.72
    nt.links.new(map_sc1.outputs["Vector"], noise_sc1.inputs["Vector"])

    sc_mask1 = nt.nodes.new("ShaderNodeMapRange")
    sc_mask1.location = (-220, -100)
    sc_mask1.clamp = True
    sc_mask1.inputs["From Min"].default_value = 0.69
    sc_mask1.inputs["From Max"].default_value = 0.80
    nt.links.new(noise_sc1.outputs["Fac"], sc_mask1.inputs["Value"])

    map_sc2 = nt.nodes.new("ShaderNodeMapping")
    map_sc2.location = (-660, -320)
    map_sc2.inputs["Scale"].default_value = (22.0, 1.0, 3.2)
    map_sc2.inputs["Rotation"].default_value = (-0.28, 0.18, 1.25 + k * 0.7)
    nt.links.new(mapping_seed.outputs["Vector"], map_sc2.inputs["Vector"])

    noise_sc2 = nt.nodes.new("ShaderNodeTexNoise")
    noise_sc2.location = (-440, -320)
    noise_sc2.inputs["Scale"].default_value = 46.0
    noise_sc2.inputs["Detail"].default_value = 5.0
    noise_sc2.inputs["Roughness"].default_value = 0.68
    nt.links.new(map_sc2.outputs["Vector"], noise_sc2.inputs["Vector"])

    sc_mask2 = nt.nodes.new("ShaderNodeMapRange")
    sc_mask2.location = (-220, -320)
    sc_mask2.clamp = True
    sc_mask2.inputs["From Min"].default_value = 0.72
    sc_mask2.inputs["From Max"].default_value = 0.82
    nt.links.new(noise_sc2.outputs["Fac"], sc_mask2.inputs["Value"])

    sc_mask = nt.nodes.new("ShaderNodeMath")
    sc_mask.operation = "MAXIMUM"
    sc_mask.location = (-10, -180)
    nt.links.new(sc_mask1.outputs["Result"], sc_mask.inputs[0])
    nt.links.new(sc_mask2.outputs["Result"], sc_mask.inputs[1])

    # Subtle grazing thin-plastic sunlit rim translucency lift (Layer Weight Facing -> luminous aqua edge!)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-220, 420)
    lw.inputs["Blend"].default_value = 0.28

    rim_pow = nt.nodes.new("ShaderNodeMath")
    rim_pow.operation = "POWER"
    rim_pow.location = (-10, 420)
    rim_pow.inputs[1].default_value = 2.4
    nt.links.new(lw.outputs["Facing"], rim_pow.inputs[0])

    rim_fac = nt.nodes.new("ShaderNodeMath")
    rim_fac.operation = "MULTIPLY"
    rim_fac.location = (160, 420)
    rim_fac.inputs[1].default_value = 0.26
    nt.links.new(rim_pow.outputs["Value"], rim_fac.inputs[0])

    mix_rim = nt.nodes.new("ShaderNodeMix")
    mix_rim.data_type = "RGBA"
    mix_rim.location = (220, 260)
    mix_rim.inputs["A"].default_value = _srgb_to_linear("#1EC3BE")
    mix_rim.inputs["B"].default_value = _srgb_to_linear("#5AF0E8")  # luminous thin-plastic edge glow
    nt.links.new(rim_fac.outputs["Value"], mix_rim.inputs["Factor"])

    # Hairline pale scuffs on scratches
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.location = (400, 240)
    mix_col.inputs["B"].default_value = _srgb_to_linear("#8BE8E4")
    sc_col_fac = nt.nodes.new("ShaderNodeMath")
    sc_col_fac.operation = "MULTIPLY"
    sc_col_fac.location = (190, 120)
    sc_col_fac.inputs[1].default_value = 0.13
    nt.links.new(sc_mask.outputs["Value"], sc_col_fac.inputs[0])
    nt.links.new(sc_col_fac.outputs["Value"], mix_col.inputs["Factor"])
    nt.links.new(mix_rim.outputs["Result"], mix_col.inputs["A"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Glossy plastic 0.14..0.22 lifted to 0.42 along fine sand scratches
    rough_wear = nt.nodes.new("ShaderNodeMapRange")
    rough_wear.location = (-10, 60)
    rough_wear.clamp = True
    rough_wear.inputs["From Min"].default_value = 0.25
    rough_wear.inputs["From Max"].default_value = 0.75
    rough_wear.inputs["To Min"].default_value = 0.14
    rough_wear.inputs["To Max"].default_value = 0.22
    nt.links.new(noise_wear.outputs["Fac"], rough_wear.inputs["Value"])

    mix_rough = nt.nodes.new("ShaderNodeMix")
    mix_rough.data_type = "FLOAT"
    mix_rough.location = (320, 20)
    mix_rough.inputs["B"].default_value = 0.42
    nt.links.new(sc_mask.outputs["Value"], mix_rough.inputs["Factor"])
    nt.links.new(rough_wear.outputs["Result"], mix_rough.inputs["A"])
    nt.links.new(mix_rough.outputs["Result"], bsdf.inputs["Roughness"])

    # Subtle injection-molding parting seam aligned with sculpture's _SEAM_ANGLE plane
    map_pseam = nt.nodes.new("ShaderNodeMapping")
    map_pseam.location = (-880, -540)
    map_pseam.inputs["Rotation"].default_value = (0.0, 0.0, -_SEAM_ANGLE)
    nt.links.new(tex_coord.outputs["Object"], map_pseam.inputs["Vector"])

    sep_xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_xyz.location = (-660, -540)
    nt.links.new(map_pseam.outputs["Vector"], sep_xyz.inputs["Vector"])

    abs_y = nt.nodes.new("ShaderNodeMath")
    abs_y.operation = "ABSOLUTE"
    abs_y.location = (-460, -540)
    nt.links.new(sep_xyz.outputs["Y"], abs_y.inputs[0])

    seam_ridge = nt.nodes.new("ShaderNodeMapRange")
    seam_ridge.location = (-260, -540)
    seam_ridge.clamp = True
    seam_ridge.inputs["From Min"].default_value = 0.0
    seam_ridge.inputs["From Max"].default_value = 0.0045
    seam_ridge.inputs["To Min"].default_value = 1.0
    seam_ridge.inputs["To Max"].default_value = 0.0
    nt.links.new(abs_y.outputs["Value"], seam_ridge.inputs["Value"])

    bump_seam = nt.nodes.new("ShaderNodeBump")
    bump_seam.location = (40, -520)
    bump_seam.inputs["Strength"].default_value = 0.22
    bump_seam.inputs["Distance"].default_value = 0.0009
    nt.links.new(seam_ridge.outputs["Result"], bump_seam.inputs["Height"])

    bump_scuff = nt.nodes.new("ShaderNodeBump")
    bump_scuff.location = (300, -400)
    bump_scuff.inputs["Strength"].default_value = 0.11
    bump_scuff.inputs["Distance"].default_value = 0.0006
    nt.links.new(sc_mask.outputs["Value"], bump_scuff.inputs["Height"])
    nt.links.new(bump_seam.outputs["Normal"], bump_scuff.inputs["Normal"])
    nt.links.new(bump_scuff.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


# ==============================================================================
# Public API (TEAM.md contract)
# ==============================================================================

_CAVITY_RADII = {
    0: 0.465,  # bucket castle (base r >= 0.48)
    1: 0.232,  # 5-point star tower (valley r >= 0.242)
    2: 0.340,  # stepped pyramid (square half-width 0.354)
    3: 0.425,  # fluted shell dome (trough r >= 0.436)
    4: 0.470,  # turtle-shell dome (rim band r >= 0.484)
}


def cavity_radius(k):
    """Radius of the largest circle centered at (0,0) inside the mold cavity at rim level (z=0)."""
    return _CAVITY_RADII[int(k) % common.N_STATIONS]


def make_sculpture(k):
    """Create and return the sand sculpture mesh object for station k at origin (base z=0, height HS)."""
    k = int(k) % common.N_STATIONS
    r_clean, z_clean, theta, _rm, _zm, cav_extra = _profile_dispatch(k)
    r_sand, z_sand, cav_curv, edge_attr, seam_attr = _compute_curvature_and_crumble(
        r_clean, z_clean, theta, seed=k, edge_crumble=0.0056, edge_soften=0.0017, surface_grain=0.00050
    )
    cav = np.clip(np.maximum(cav_curv, cav_extra), 0.0, 1.0)
    label = common.SCULPTURES[k].replace(" ", "_")
    obj = _build_sculpture_mesh(f"Sculpture_{k}_{label}", r_sand, z_sand, theta,
                                cavity_attr=cav, edge_attr=edge_attr, seam_attr=seam_attr)
    obj.data.materials.append(sand_material())
    return obj


def make_mold(k):
    """Create and return the turquoise plastic mold for station k (opening down, origin at rim centre)."""
    k = int(k) % common.N_STATIONS
    r_clean, z_clean, theta, r_macro, z_macro, _cav = _profile_dispatch(k)
    label = common.SCULPTURES[k].replace(" ", "_")
    circular_flange = (k in (0, 4))
    obj = _build_mold_mesh(f"Mold_{k}_{label}", r_clean, z_clean, theta,
                           r_macro=r_macro, z_macro=z_macro,
                           clearance=0.0055, circular_flange=circular_flange)
    obj.data.materials.append(mold_material(k))
    return obj


# ==============================================================================
# Verification & Standalone Preview CLI
# ==============================================================================

def _verify_object(obj, label):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    vol = bm.calc_volume(signed=True)
    zs = [v.co.z for v in bm.verts]
    rs = [math.hypot(v.co.x, v.co.y) for v in bm.verts]
    rim_rs = [math.hypot(v.co.x, v.co.y) for v in bm.verts if 0.002 <= v.co.z <= 0.025]
    n_faces = len(bm.faces)
    bm.free()
    min_rim = min(rim_rs) if rim_rs else 0.0
    print(f"[verify] {label}: faces={n_faces}, non_manifold={non_manifold}, boundary={boundary}, "
          f"vol={vol:.5f}, z=[{min(zs):.4f}, {max(zs):.4f}], r_max={max(rs):.4f}, r_rim_min={min_rim:.4f}")
    assert non_manifold == 0, f"{label} has {non_manifold} non-manifold edges"
    assert boundary == 0, f"{label} has {boundary} boundary edges"
    assert vol > 0.0, f"{label} has non-positive signed volume ({vol})"
    return min(zs), max(zs), max(rs), min_rim


def _setup_preview_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass

    world = bpy.data.worlds.new("GoldenPreviewWorld")
    scene.world = world
    wt = world.node_tree
    wt.nodes.clear()
    w_out = wt.nodes.new("ShaderNodeOutputWorld")
    w_bg = wt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 1.05
    w_tc = wt.nodes.new("ShaderNodeTexCoord")
    w_sep = wt.nodes.new("ShaderNodeSeparateXYZ")
    w_ramp = wt.nodes.new("ShaderNodeValToRGB")
    w_ramp.color_ramp.elements[0].position = 0.0
    w_ramp.color_ramp.elements[0].color = _srgb_to_linear("#7D8A96")
    w_ramp.color_ramp.elements[1].position = 0.45
    w_ramp.color_ramp.elements[1].color = _srgb_to_linear("#3A5A72")
    wt.links.new(w_tc.outputs["Generated"], w_sep.inputs["Vector"])
    wt.links.new(w_sep.outputs["Z"], w_ramp.inputs["Fac"])
    wt.links.new(w_ramp.outputs["Color"], w_bg.inputs["Color"])
    wt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    sun_data = bpy.data.lights.new("GoldenSun", type="SUN")
    sun_data.energy = 6.2
    sun_data.color = _srgb_to_linear("#FFD9A8")[:3]
    sun_data.angle = math.radians(1.2)
    sun_obj = bpy.data.objects.new("GoldenSun", sun_data)
    sun_obj.rotation_euler = (math.radians(66.0), 0.0, math.radians(-115.0))
    scene.collection.objects.link(sun_obj)

    bpy.ops.mesh.primitive_plane_add(size=20.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "PreviewFloor"
    fmat = bpy.data.materials.new("PreviewFloorMat")
    fbsdf = fmat.node_tree.nodes.get("Principled BSDF")
    fbsdf.inputs["Base Color"].default_value = _srgb_to_linear("#E2DCD2")
    fbsdf.inputs["Roughness"].default_value = 0.25
    floor.data.materials.append(fmat)

    return scene


def _add_camera(scene, name, loc, target, lens=50.0):
    from mathutils import Vector
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = loc
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam_obj)
    return cam_obj


def _run_preview():
    out_dir = os.path.join(common.ROOT, "scratch", "neon")
    os.makedirs(out_dir, exist_ok=True)
    scene = _setup_preview_scene()

    xs = [-2.5, -1.25, 0.0, 1.25, 2.5]
    for k, x in enumerate(xs):
        sc = make_sculpture(k)
        sc.location = (x, 0.0, 0.0)
        md = make_mold(k)
        md.location = (x, 1.25, 0.0)

    # Shot 1: Wide full 5-sculpture + 5-mold golden-hour lineup
    cam1 = _add_camera(scene, "CamLineup", loc=(0.95, -6.5, 3.35), target=(0.0, 0.50, 0.35), lens=44.0)
    scene.camera = cam1
    p1 = os.path.join(out_dir, "preview_lineup.png")
    scene.render.filepath = p1
    bpy.ops.render.render(write_still=True)

    # Shot 2: Hero close-up of Bucket Castle (0) + 5-Point Star Tower (1) from ~32 deg above
    cam2 = _add_camera(scene, "CamClose01", loc=(-1.30, -3.05, 1.85), target=(-1.88, 0.15, 0.36), lens=55.0)
    scene.camera = cam2
    p2 = os.path.join(out_dir, "preview_close_01.png")
    scene.render.filepath = p2
    bpy.ops.render.render(write_still=True)

    # Shot 3: Hero close-up of Fluted Shell (3) + Hex Turtle-Shell Dome (4) from ~32 deg above
    cam3 = _add_camera(scene, "CamClose34", loc=(2.45, -3.05, 1.85), target=(1.88, 0.15, 0.36), lens=55.0)
    scene.camera = cam3
    p3 = os.path.join(out_dir, "preview_close_34.png")
    scene.render.filepath = p3
    bpy.ops.render.render(write_still=True)
    print("Preview renders saved:", p1, p2, p3)


if __name__ == "__main__":
    if "--verify-all" in sys.argv:
        save_steps = "--save-steps" in sys.argv
        for k in range(common.N_STATIONS):
            bpy.ops.wm.read_factory_settings(use_empty=True)
            sc = make_sculpture(k)
            z0, z1, r1, r_rim_min = _verify_object(sc, f"Sculpture {k} ({common.SCULPTURES[k]})")
            assert abs(z0) < 1e-4, f"Sculpture {k} base z={z0}"
            assert common.HS - 0.008 <= z1 <= common.HS + 1e-4, f"Sculpture {k} height z={z1}"
            assert r1 <= common.R_SCULPT + 1e-4, f"Sculpture {k} radius={r1}"
            assert cavity_radius(k) >= 0.20 and cavity_radius(k) <= r_rim_min + 0.005, (
                f"Sculpture {k} cavity_radius={cavity_radius(k)} vs r_rim_min={r_rim_min}"
            )
            md = make_mold(k)
            md.location = (1.18, 0.0, 0.0)
            mz0, mz1, mr1, _ = _verify_object(md, f"Mold {k} ({common.SCULPTURES[k]})")
            assert abs(mz0) < 1e-4, f"Mold {k} base z={mz0}"
            assert abs(mz1 - common.HM) < 0.0025, f"Mold {k} height z={mz1}"
            assert mr1 <= common.R_MOLD + 1e-4, f"Mold {k} radius={mr1}"

        if save_steps:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            for k, x in enumerate([-2.4, -1.2, 0.0, 1.2, 2.4]):
                sc = make_sculpture(k)
                sc.location = (x, 0.0, 0.0)
                md = make_mold(k)
                md.location = (x, 1.25, 0.0)
            common.save_step("sculptures: softened crumbled edges and faint mould parting seam; plastic rim glow and crossed fine scratches", who="neon")
        print("ALL FIVE sculptures + molds verified cleanly!")

    elif "--preview" in sys.argv:
        _run_preview()
