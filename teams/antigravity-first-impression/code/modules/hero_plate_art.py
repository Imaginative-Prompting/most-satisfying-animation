#!/usr/bin/env python3
"""
Procedural 2048x2048 letterpress relief artwork & 16-bit 3D deboss heightmap generator
for "First Impression" (Vintage Cast-Iron Platen Letterpress).

Generates immutable textures in `assets/hero_plate/`:
  - emblem_ink_mask.png          (8-bit crisp inked botanical sun-and-fern medallion, ZERO text)
  - emblem_ink_edge.png          (8-bit authentic letterpress ink-squeeze dark edge bead)
  - emblem_deboss_height.png     (16-bit steep-shoulder physical deboss heightmap incl. blind-deboss center!)
  - plate_relief_height.png      (16-bit X-mirrored raised copper plate relief heightmap)
  - plate_inkable_mask.png       (8-bit X-mirrored mask of raised copper areas that take vermilion ink)
  - preview_card.png             (8-bit lit RGB preview on warm cotton ivory for quick QA inspection)

All geometry is drawn in physical millimeter coordinates (140mm x 100mm card aspect)
mapped onto 2048x2048 UV space so every circle and arc renders geometrically true on the card.
"""
import math
import os
import subprocess
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "assets", "hero_plate")


def get_plate_art_paths():
    return {
        "ink_mask": os.path.join(OUT_DIR, "emblem_ink_mask.png"),
        "ink_edge": os.path.join(OUT_DIR, "emblem_ink_edge.png"),
        "deboss_height": os.path.join(OUT_DIR, "emblem_deboss_height.png"),
        "plate_relief": os.path.join(OUT_DIR, "plate_relief_height.png"),
        "plate_inkable": os.path.join(OUT_DIR, "plate_inkable_mask.png"),
        "preview": os.path.join(OUT_DIR, "preview_card.png"),
    }

# Render at 2x supersampling (4096x4096 -> downsampled cleanly to 2048x2048) for razor anti-aliasing
RES = 2048
SS = 2
W_SS = RES * SS
H_SS = RES * SS

CARD_W_MM = 140.0
CARD_H_MM = 100.0


def mm_to_px(x_mm, y_mm):
    """Map physical card mm coords (center 0,0; +X right; +Y up) to supersampled PIL pixel coords."""
    u = (x_mm / CARD_W_MM) + 0.5
    v = 0.5 - (y_mm / CARD_H_MM)  # PIL Y goes down, card +Y goes up
    return (u * (W_SS - 1), v * (H_SS - 1))


def draw_poly_mm(draw, pts_mm, fill=255):
    pts_px = [mm_to_px(x, y) for x, y in pts_mm]
    draw.polygon(pts_px, fill=fill)


def draw_circle_mm(draw, cx, cy, r_mm, fill=255, segs=128):
    pts = [
        (cx + r_mm * math.cos(2 * math.pi * i / segs),
         cy + r_mm * math.sin(2 * math.pi * i / segs))
        for i in range(segs)
    ]
    draw_poly_mm(draw, pts, fill=fill)


def draw_ring_mm(draw, cx, cy, r_out, r_in, fill=255, segs=160):
    draw_circle_mm(draw, cx, cy, r_out, fill=fill, segs=segs)
    if r_in > 0:
        draw_circle_mm(draw, cx, cy, r_in, fill=0, segs=segs)


def draw_thick_stroke_mm(draw, pts_mm, width_mm, fill=255):
    """Draw a smooth round-capped stroke of exact physical width_mm along polyline pts_mm."""
    half = width_mm * 0.5
    for i in range(len(pts_mm) - 1):
        x0, y0 = pts_mm[i]
        x1, y1 = pts_mm[i + 1]
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L < 1e-6:
            continue
        nx, ny = -dy / L * half, dx / L * half
        quad = [
            (x0 + nx, y0 + ny),
            (x1 + nx, y1 + ny),
            (x1 - nx, y1 - ny),
            (x0 - nx, y0 - ny),
        ]
        draw_poly_mm(draw, quad, fill=fill)
        draw_circle_mm(draw, x0, y0, half, fill=fill, segs=24)
    if pts_mm:
        draw_circle_mm(draw, pts_mm[-1][0], pts_mm[-1][1], half, fill=fill, segs=24)


def draw_leaf_mm(draw, bx, by, angle_rad, length_mm, width_mm, curve_mm=0.0, fill=255):
    """Draw a graceful tapered botanical fern/laurel leaflet."""
    ca, sa = math.cos(angle_rad), math.sin(angle_rad)
    left_pts = []
    right_pts = []
    steps = 20
    for i in range(steps + 1):
        t = i / steps
        # Teardrop/lanceolate width profile: fuller at t=0.35, crisp tapered tip at t=1
        w = width_mm * (math.sin(math.pi * (t ** 0.78)) ** 0.92) * (1.0 - 0.15 * t)
        s = t * length_mm
        bend = curve_mm * (t ** 1.8)
        cx = bx + s * ca - bend * sa
        cy = by + s * sa + bend * ca
        nx, ny = -sa, ca
        left_pts.append((cx + w * 0.5 * nx, cy + w * 0.5 * ny))
        right_pts.append((cx - w * 0.5 * nx, cy - w * 0.5 * ny))
    poly = left_pts + list(reversed(right_pts))
    draw_poly_mm(draw, poly, fill=fill)


def draw_tapered_ray_mm(draw, angle_rad, r0, r1, w_base, w_mid, wave_amp=0.0, fill=255):
    """Draw a bold flame/sunbeam ray radiating from r0 to r1."""
    ca, sa = math.cos(angle_rad), math.sin(angle_rad)
    nx, ny = -sa, ca
    left_pts, right_pts = [], []
    steps = 22
    for i in range(steps + 1):
        t = i / steps
        r = r0 + (r1 - r0) * t
        # Swell slightly near base then taper to razor tip
        if t < 0.25:
            w = w_base + (w_mid - w_base) * (t / 0.25)
        else:
            u = (t - 0.25) / 0.75
            w = w_mid * ((1.0 - u) ** 1.28)
        lat = wave_amp * math.sin(math.pi * 1.65 * t) * math.sin(math.pi * t)
        cx = r * ca + lat * nx
        cy = r * sa + lat * ny
        left_pts.append((cx + 0.5 * w * nx, cy + 0.5 * w * ny))
        right_pts.append((cx - 0.5 * w * nx, cy - 0.5 * w * ny))
    draw_poly_mm(draw, left_pts + list(reversed(right_pts)), fill=fill)


def draw_border_frame(draw):
    """Crisp architectural double-hairline letterpress border with clean concave Art-Nouveau corners."""
    ox, oy = 59.0, 39.5
    ix, iy = 55.6, 36.1
    notch_o = 6.2
    notch_i = 4.6

    def notched_rect_pts(hx, hy, r_notch):
        # Trace cleanly counter-clockwise:
        # Top edge (+hy, from hx-r to -hx+r) -> TL concave notch around (-hx, +hy) from 0 to -pi/2
        # -> Left edge (-hx, from hy-r to -hy+r) -> BL concave notch around (-hx, -hy) from +pi/2 to 0
        # -> Bottom edge (-hy, from -hx+r to hx-r) -> BR concave notch around (+hx, -hy) from pi to pi/2
        # -> Right edge (+hx, from -hy+r to hy-r) -> TR concave notch around (+hx, +hy) from -pi/2 to -pi
        pts = []
        corners = [
            (-hx,  hy, 0.0,            -0.5 * math.pi),  # Top-Left: (-hx+r, hy) -> (-hx, hy-r)
            (-hx, -hy, 0.5 * math.pi,   0.0),            # Bottom-Left: (-hx, -hy+r) -> (-hx+r, -hy)
            ( hx, -hy, math.pi,         0.5 * math.pi),  # Bottom-Right: (hx-r, -hy) -> (hx, -hy+r)
            ( hx,  hy, -0.5 * math.pi, -math.pi),        # Top-Right: (hx, hy-r) -> (hx-r, hy)
        ]
        for cx, cy, a0, a1 in corners:
            for k in range(17):
                a = a0 + (a1 - a0) * (k / 16.0)
                pts.append((cx + r_notch * math.cos(a), cy + r_notch * math.sin(a)))
        pts.append(pts[0])
        return pts

    # Outer bold architectural rule (1.75 mm) & inner crisp rule (0.90 mm) for strong thumbnail legibility!
    draw_thick_stroke_mm(draw, notched_rect_pts(ox, oy, notch_o), 1.75, fill=255)
    draw_thick_stroke_mm(draw, notched_rect_pts(ix, iy, notch_i), 0.90, fill=255)

    # Crisp corner botanical anchors & inward 3-leaf flourishes
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            # Clean dot sitting neatly in the concave corner pocket outside the notch
            draw_circle_mm(draw, sx * (ox - 1.9), sy * (oy - 1.9), 1.45, fill=255, segs=32)
            # Inward-pointing 3-leaf sprig nestled cleanly inside the inner corner
            base_x = sx * (ix - 4.8)
            base_y = sy * (iy - 4.8)
            ang_in = math.atan2(-sy * 0.75, -sx * 1.0)
            draw_leaf_mm(draw, base_x, base_y, ang_in, 7.2, 2.2, curve_mm=0.0, fill=255)
            draw_leaf_mm(draw, base_x, base_y, ang_in + 0.48, 5.4, 1.75, curve_mm=0.55, fill=255)
            draw_leaf_mm(draw, base_x, base_y, ang_in - 0.48, 5.4, 1.75, curve_mm=-0.55, fill=255)

    # Small crisp diamond keystone accents centered on top/bottom/left/right outer frame midpoints
    for sy in (-1.0, 1.0):
        yc = sy * oy
        draw_poly_mm(draw, [(0, yc + 2.3), (3.4, yc), (0, yc - 2.3), (-3.4, yc)], fill=255)
    for sx in (-1.0, 1.0):
        xc = sx * ox
        draw_poly_mm(draw, [(xc, 3.0), (xc + 2.1, 0), (xc, -3.0), (xc - 2.1, 0)], fill=255)


def draw_side_fern_boughs(draw):
    """Symmetrical sweeping heritage laurel/fern boughs hugging the central sun medallion."""
    for sx in (-1.0, 1.0):
        # Two mirrored graceful wreath branches per side (upper bough sweeping up, lower sweeping down)
        # emerging from a crisp equatorial botanical medallion at (sx * 43.5, 0)
        draw_circle_mm(draw, sx * 44.5, 0.0, 1.65, fill=255, segs=28)
        draw_circle_mm(draw, sx * 48.2, 0.0, 1.05, fill=255, segs=24)

        for sy in (-1.0, 1.0):
            stem_pts = []
            for i in range(29):
                t = i / 28.0  # 0 at equator -> 1 near top/bottom crown
                ang = t * 1.08
                r = 41.0 - 5.5 * (t ** 1.2)
                x = sx * (r * math.cos(ang) + 2.5)
                y = sy * (r * math.sin(ang) * 0.80)
                stem_pts.append((x, y))
            draw_thick_stroke_mm(draw, stem_pts, 1.20, fill=255)

            # 5 clean paired laurel leaflets sweeping forward along the stem growth direction
            n_pairs = 5
            for k in range(n_pairs):
                frac = 0.16 + 0.72 * (k / (n_pairs - 1))
                idx = int(round(frac * (len(stem_pts) - 1)))
                bx, by = stem_pts[idx]
                i0 = max(0, idx - 1)
                i1 = min(len(stem_pts) - 1, idx + 1)
                tang = math.atan2(stem_pts[i1][1] - stem_pts[i0][1],
                                  stem_pts[i1][0] - stem_pts[i0][0])
                env = 1.05 - 0.35 * frac
                draw_leaf_mm(draw, bx, by, tang + 0.58, 8.2 * env, 2.75 * env, curve_mm=-0.7, fill=255)
                draw_leaf_mm(draw, bx, by, tang - 0.58, 7.3 * env, 2.50 * env, curve_mm=0.7, fill=255)

            # Graceful terminal tip leaf at end of each branch
            ex, ey = stem_pts[-1]
            tang_end = math.atan2(stem_pts[-1][1] - stem_pts[-2][1],
                                  stem_pts[-1][0] - stem_pts[-2][0])
            draw_leaf_mm(draw, ex, ey, tang_end, 6.2, 2.0, curve_mm=0.0, fill=255)
            draw_circle_mm(draw, ex + 7.2 * math.cos(tang_end), ey + 7.2 * math.sin(tang_end), 1.0, fill=255, segs=22)


def draw_sun_medallion_ink(draw):
    """Central bold vermilion sun-and-fern medallion (leaves inner R<12.2mm blank for blind deboss!)."""
    # 16 primary bold tapered sun-rays (strong crisp silhouette even at 160px thumbnail!)
    for k in range(16):
        ang = 2.0 * math.pi * k / 16.0
        if k % 2 == 0:
            draw_tapered_ray_mm(draw, ang, r0=16.2, r1=29.8, w_base=3.4, w_mid=3.9, wave_amp=0.0, fill=255)
        else:
            draw_tapered_ray_mm(draw, ang, r0=16.2, r1=26.8, w_base=2.7, w_mid=3.1, wave_amp=0.80, fill=255)

    # 16 crisp pearl dots nestled between outer ray tips
    for k in range(16):
        ang = 2.0 * math.pi * (k + 0.5) / 16.0
        r_dot = 24.4
        draw_circle_mm(draw, r_dot * math.cos(ang), r_dot * math.sin(ang), 1.30, fill=255, segs=24)

    # Bold outer coronal ring (strong thumbnail read!)
    draw_ring_mm(draw, 0.0, 0.0, r_out=17.6, r_in=13.9, fill=255, segs=180)
    # Fine scalloped inner bead ring right inside coronal ring (leaves R<12.2 clean)
    for k in range(24):
        ang = 2.0 * math.pi * k / 24.0
        draw_circle_mm(draw, 13.2 * math.cos(ang), 13.2 * math.sin(ang), 0.62, fill=255, segs=20)

    # Clear the inner blind-deboss chamber cleanly to 0 so ZERO ink enters R < 12.0mm!
    draw_circle_mm(draw, 0.0, 0.0, 12.0, fill=0, segs=160)


def draw_blind_deboss_core(draw):
    """
    THE SMALL SURPRISE: Crisp un-inked blind-debossed inner sun ring & 8-petal solar compass
    inside R < 11.8mm. Zero vermilion ink — catches a razor-sharp warm/cool crescent shadow
    in raking golden light!
    """
    # Deep crisp concentric inner solar ring (R = 8.9..11.2 mm)
    draw_ring_mm(draw, 0.0, 0.0, r_out=11.1, r_in=8.9, fill=255, segs=160)
    # 8 sculptural compass-rose petals radiating cleanly from center disc
    for k in range(8):
        ang = 2.0 * math.pi * k / 8.0
        r_tip = 8.4 if (k % 2 == 0) else 7.2
        draw_tapered_ray_mm(draw, ang, r0=3.4, r1=r_tip, w_base=2.2, w_mid=2.5, wave_amp=0.0, fill=255)
    # Recessed central solar eye ring + center dot
    draw_ring_mm(draw, 0.0, 0.0, r_out=4.1, r_in=2.1, fill=255, segs=120)
    draw_circle_mm(draw, 0.0, 0.0, 1.3, fill=255, segs=64)


def build_height_and_edge_maps(ink_ss, blind_ss):
    """
    Compute physically accurate 16-bit steep-shoulder deboss heightmap, copper plate relief map,
    and authentic letterpress ink-squeeze edge bead from supersampled binary masks.
    """
    from PIL import Image
    from scipy.ndimage import distance_transform_edt, gaussian_filter
    # Downsample crisp anti-aliased masks to RES x RES
    ink_f = np.asarray(
        ink_ss.resize((RES, RES), Image.Resampling.LANCZOS), dtype=np.float32
    ) / 255.0
    blind_f = np.asarray(
        blind_ss.resize((RES, RES), Image.Resampling.LANCZOS), dtype=np.float32
    ) / 255.0

    # Combined pressed mask (both inked botanical medallion AND blind-debossed inner sun core)
    pressed_bin = (np.maximum(ink_f, blind_f) > 0.35)

    # Signed distance field in pixels (1 px = ~0.068mm in X, ~0.049mm in Y; avg ~0.058mm)
    dist_in = distance_transform_edt(pressed_bin).astype(np.float32)
    dist_out = distance_transform_edt(~pressed_bin).astype(np.float32)

    # 1) Authentic 3D Letterpress Deboss Profile on 600gsm cotton rag paper:
    #    - Flat unpressed cotton surface sits at H = 0.85
    #    - Subtle displaced-fiber pillow bulge (+0.045 -> 0.895) just outside the bite edge (2-8 px)
    #    - Steep beveled shoulder plunging cleanly across ~3.5 px (~0.20mm) down to recessed floor H = 0.12
    #    - Blind-debossed inner sun core bites slightly deeper (down to H = 0.05) for extra raking shadow drama!
    shoulder_px = 4.2
    bite_depth = np.clip(dist_in / shoulder_px, 0.0, 1.0)
    # Smooth cubic ramp for clean bevel normal (no harsh stairstep aliasing in Cycles!)
    bite_depth = bite_depth * bite_depth * (3.0 - 2.0 * bite_depth)

    # Subtle upward cotton fiber displacement ridge immediately outside the bite
    pillow = np.exp(-(((dist_out - 3.0) / 3.8) ** 2)) * (~pressed_bin).astype(np.float32)
    pillow = gaussian_filter(pillow, sigma=1.4)

    # Extra depth inside blind-debossed center sun ring
    blind_mask_smooth = gaussian_filter(blind_f, sigma=0.9)
    base_level = 0.85
    depth_amt = 0.72 + 0.09 * blind_mask_smooth
    deboss_h = base_level + 0.042 * pillow - depth_amt * bite_depth
    # Slight smooth filter (0.65 px) guarantees velvety clean normal derivatives in Cycles micro-bump/disp
    deboss_h = gaussian_filter(deboss_h, sigma=0.65)
    deboss_h = np.clip(deboss_h, 0.0, 1.0)

    # 2) Authentic Letterpress Ink-Squeeze Edge Bead ("squash halo"):
    #    Ink accumulates slightly darker along the inner 1-4px perimeter of each inked stroke!
    ink_bin = ink_f > 0.35
    ink_dist_in = distance_transform_edt(ink_bin).astype(np.float32)
    edge_bead = np.exp(-(((ink_dist_in - 1.8) / 2.2) ** 2)) * ink_f
    edge_bead = np.clip(gaussian_filter(edge_bead, sigma=0.6) * 1.15, 0.0, 1.0)

    # 3) Copper Relief Printing Plate Heightmap (horizontally mirrored X -> -X, raised relief = 1.0, etched valley = 0.12)
    plate_in = np.fliplr(dist_in)
    plate_shoulder = np.clip(plate_in / 3.2, 0.0, 1.0)
    plate_shoulder = plate_shoulder * plate_shoulder * (3.0 - 2.0 * plate_shoulder)
    plate_h = 0.12 + 0.85 * plate_shoulder
    plate_h = np.clip(gaussian_filter(plate_h, sigma=0.55), 0.0, 1.0)

    plate_inkable = np.fliplr(ink_f)
    return ink_f, edge_bead, deboss_h, plate_h, plate_inkable


def save_png16(arr01, path):
    from PIL import Image
    arr16 = np.clip(np.round(arr01 * 65535.0), 0, 65535).astype(np.uint16)
    Image.fromarray(arr16).save(path)


def save_png8(arr01, path):
    from PIL import Image
    arr8 = np.clip(np.round(arr01 * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(arr8, mode="L").save(path)


def make_raking_preview(ink_f, edge_bead, deboss_h, out_path):
    """Generate a physically shaded raking-light preview on warm cotton ivory (aspect-true 1400x1000)."""
    from PIL import Image
    # Compute surface normals from deboss_h under low-angle left golden raking light
    gy, gx = np.gradient(deboss_h * 18.0)
    nx, ny, nz = -gx, gy, np.ones_like(gx)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    nx, ny, nz = nx / norm, ny / norm, nz / norm

    # Left raking warm sun direction (-X, -Y, +Z)
    lx, ly, lz = -0.82, -0.28, 0.50
    ln = math.sqrt(lx * lx + ly * ly + lz * lz)
    ndotl = np.clip((nx * lx + ny * ly + nz * lz) / ln, 0.0, 1.0)

    # Cotton ivory (#F2EAE0) -> Vermilion matte (#9C2117) with dark edge bead (#6F120C)
    ivory = np.array([242, 234, 224], dtype=np.float32)
    verm = np.array([156, 33, 23], dtype=np.float32)
    verm_dark = np.array([108, 18, 12], dtype=np.float32)

    ink_col = verm[None, None, :] * (1.0 - 0.55 * edge_bead[:, :, None]) + verm_dark[None, None, :] * (0.55 * edge_bead[:, :, None])
    albedo = ivory[None, None, :] * (1.0 - ink_f[:, :, None]) + ink_col * ink_f[:, :, None]

    # Ambient cool slate fill + warm golden key highlight
    cool_fill = np.array([0.46, 0.50, 0.56], dtype=np.float32)
    warm_key = np.array([0.74, 0.67, 0.57], dtype=np.float32)
    lit = albedo * (cool_fill[None, None, :] + warm_key[None, None, :] * ndotl[:, :, None])
    # Subtle cavity AO inside deboss recess
    ao = 0.84 + 0.16 * np.clip((deboss_h - 0.08) / 0.77, 0.0, 1.0)
    lit = np.clip(lit * ao[:, :, None], 0.0, 255.0).astype(np.uint8)

    im = Image.fromarray(lit, mode="RGB").resize((1400, 1000), Image.Resampling.LANCZOS)
    im.save(out_path)


def generate_plate_art(force=False):
    os.makedirs(OUT_DIR, exist_ok=True)
    paths = get_plate_art_paths()
    if not force and all(os.path.exists(p) for p in paths.values()):
        return paths

    try:
        from PIL import Image, ImageDraw
        import scipy.ndimage  # noqa: F401
    except ImportError:
        # Called inside Blender's bundled Python: invoke system python3 to generate textures cleanly!
        subprocess.run(["python3", os.path.abspath(__file__)], check=True)
        return paths

    ink_img = Image.new("L", (W_SS, H_SS), 0)
    d_ink = ImageDraw.Draw(ink_img)
    draw_border_frame(d_ink)
    draw_side_fern_boughs(d_ink)
    draw_sun_medallion_ink(d_ink)

    blind_img = Image.new("L", (W_SS, H_SS), 0)
    d_blind = ImageDraw.Draw(blind_img)
    draw_blind_deboss_core(d_blind)

    ink_f, edge_bead, deboss_h, plate_h, plate_inkable = build_height_and_edge_maps(ink_img, blind_img)

    save_png8(ink_f, paths["ink_mask"])
    save_png8(edge_bead, paths["ink_edge"])
    save_png16(deboss_h, paths["deboss_height"])
    save_png16(plate_h, paths["plate_relief"])
    save_png8(plate_inkable, paths["plate_inkable"])
    make_raking_preview(ink_f, edge_bead, deboss_h, paths["preview"])

    print("[hero_plate_art] Generated 2048x2048 letterpress relief & 16-bit deboss maps in", OUT_DIR)
    for k, p in paths.items():
        print(f"  {k:15s}: {os.path.basename(p)} ({os.path.getsize(p)//1024} KB)")
    return paths


if __name__ == "__main__":
    generate_plate_art(force=True)
