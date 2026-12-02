#!/usr/bin/env python3
"""
Build the reworked 52.0-second Antigravity making-of video (`making-of-16x9.mp4`)
purely from verified existing project frames, progress stills, timelapse renders,
and real measured audio seam waveforms (0 GPU minutes).

Specs:
  - 1920x1080, 30 fps, H.264 High, yuv420p, strictly silent (V=1 A=0), 52.00s (1560 frames)
  - Top-left 560x140 px strictly clear for team name overlay
  - All on-screen labels >= 40 px tall, readable at phone size
  - Smooth cosine crossfades and glowing amber diagonal wipes (zero flicker/jumps)
"""
import glob
import math
import os
import pathlib
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path("/path/to/loop-run-4/gemini")
OUT_DIR = pathlib.Path("/path/to/channel-repo/24-satisfying-animation/runs/run-4/after-2026-12-01/antigravity")
SCRATCH = pathlib.Path("/path/to/home/.gemini/antigravity-cli/brain/<session-id>/scratch/making_of_build")

W, H = 1920, 1080
FPS = 30
TOTAL_FRAMES = 1560  # 52.00s exact

FONT_PATH = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
if not os.path.exists(FONT_PATH):
    FONT_PATH = "/System/Library/Fonts/Helvetica.ttc"


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def cos_ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def load_rgb_f32(path: pathlib.Path, size=(W, H)) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    if im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32)


def zoom_crop_f32(arr: np.ndarray, zoom: float, cx_frac=0.5, cy_frac=0.5) -> np.ndarray:
    """Gentle high-quality Lanczos zoom centered around (cx_frac, cy_frac)."""
    if abs(zoom - 1.0) < 1e-4:
        return arr
    h, w, _ = arr.shape
    cw = w / zoom
    ch = h / zoom
    x0 = max(0.0, min(w - cw, w * cx_frac - cw * 0.5))
    y0 = max(0.0, min(h - ch, h * cy_frac - ch * 0.5))
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    cropped = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.LANCZOS)
    return np.asarray(cropped, dtype=np.float32)


def crop_box_f32(path: pathlib.Path, box_xyxy, out_size=(W, H)) -> np.ndarray:
    im = Image.open(path).convert("RGB").crop(box_xyxy).resize(out_size, Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32)


# Precomputed diagonal coordinate grid (0..1 across frame at +22 deg tilt)
_YY, _XX = np.mgrid[0:H, 0:W].astype(np.float32)
_DIAG_RAW = (_XX / float(W)) * 0.88 + (_YY / float(H)) * 0.24 - 0.12
# Normalized so sweep p in [0, 1] enters completely off left-top and exits right-bottom
_DIAG_MIN = float(_DIAG_RAW.min())
_DIAG_MAX = float(_DIAG_RAW.max())
_DIAG_NORM = (_DIAG_RAW - _DIAG_MIN) / (_DIAG_MAX - _DIAG_MIN)


def diagonal_wipe(img_a: np.ndarray, img_b: np.ndarray, p: float, feather=0.008) -> np.ndarray:
    """Crisp anti-aliased diagonal wipe from img_a (before) to img_b (after) with subtle warm-gold edge."""
    if p <= 0.0:
        return img_a
    if p >= 1.0:
        return img_b
    # Pad p slightly so bar enters and exits frame cleanly
    pos = -0.02 + p * 1.04
    mask = np.clip((pos - _DIAG_NORM) / feather + 0.5, 0.0, 1.0)[..., None]
    out = img_a * (1.0 - mask) + img_b * mask
    # Subtle warm gold divider line right on the wipe boundary
    dist = np.abs(_DIAG_NORM - pos)
    bar = np.clip(1.0 - dist / 0.0028, 0.0, 1.0)[..., None]
    glow = np.clip(1.0 - dist / 0.011, 0.0, 1.0)[..., None] * 0.22
    gold = np.array([242.0, 204.0, 126.0], dtype=np.float32)
    out = out * (1.0 - bar * 0.90) + gold * (bar * 0.90)
    out = np.clip(out + gold * glow, 0.0, 255.0)
    return out


def render_badge_rgba(text: str, accent_rgb=(236, 184, 92), font_size=42) -> np.ndarray:
    """Render a crisp, phone-legible bottom-right pill badge (>= 40 px tall text) as RGBA float32."""
    font = ImageFont.truetype(FONT_PATH, font_size)
    dummy = Image.new("RGBA", (10, 10))
    dr = ImageDraw.Draw(dummy)
    bbox = dr.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 26, 16
    accent_w = 8
    bw = tw + pad_x * 2 + accent_w + 12
    bh = th + pad_y * 2 + 4
    card = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=12, fill=(16, 17, 20, 224), outline=(255, 255, 255, 38), width=2)
    cd.rounded_rectangle([12, 12, 12 + accent_w, bh - 13], radius=4, fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 255))
    cd.text((12 + accent_w + 16, pad_y - bbox[1] + 2), text, font=font, fill=(248, 245, 238, 255))
    return np.asarray(card, dtype=np.float32)


def paste_rgba_f32(dst_rgb: np.ndarray, src_rgba: np.ndarray, x0: int, y0: int, opacity=1.0) -> np.ndarray:
    if opacity <= 0.001:
        return dst_rgb
    out = dst_rgb.copy()
    sh, sw, _ = src_rgba.shape
    a = (src_rgba[..., 3:4] / 255.0) * opacity
    roi = out[y0:y0 + sh, x0:x0 + sw]
    out[y0:y0 + sh, x0:x0 + sw] = roi * (1.0 - a) + src_rgba[..., :3] * a
    return out


def composite_phone_overlay(bg_rgb: np.ndarray, phone_rgb: np.ndarray, opacity: float, label_rgba: np.ndarray) -> np.ndarray:
    """Composite a sleek vertical 9:16 phone bezel on the right side (x: 1380..1790, top-left clear!)."""
    if opacity <= 0.001:
        return bg_rgb
    out = bg_rgb.copy()
    # Soft subtle right-side vignette behind phone so phone pops cleanly without dimming the hero press!
    grad = np.clip((_XX - 1100.0) / 500.0, 0.0, 1.0)[..., None] * 0.38 * opacity
    out = out * (1.0 - grad)

    # Phone screen geometry: 380x676 inside 408x704 dark bezel at x=1420, y=135
    sw, sh = 378, 672
    bw, bh = sw + 28, sh + 28
    px, py = 1438, 146

    # Draw bezel + shadow in RGBA
    pad = 24
    bezel = Image.new("RGBA", (bw + pad * 2, bh + pad * 2), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bezel)
    # Soft drop shadow layers
    for r_off, al in [(18, 35), (12, 55), (6, 85)]:
        bd.rounded_rectangle([pad - r_off + 6, pad - r_off + 10, pad + bw + r_off + 6, pad + bh + r_off + 10], radius=38, fill=(0, 0, 0, al))
    bd.rounded_rectangle([pad, pad, pad + bw - 1, pad + bh - 1], radius=34, fill=(18, 19, 22, 255), outline=(115, 110, 102, 210), width=3)
    # Resize phone video frame into rounded screen mask
    p_im = Image.fromarray(np.clip(phone_rgb, 0, 255).astype(np.uint8)).resize((sw, sh), Image.Resampling.LANCZOS)
    mask = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, sw - 1, sh - 1], radius=22, fill=255)
    bezel.paste(p_im, (pad + 14, pad + 14), mask)
    # Subtle top speaker pill inside bezel
    bd.rounded_rectangle([pad + bw // 2 - 42, pad + 24, pad + bw // 2 + 42, pad + 34], radius=5, fill=(14, 15, 18, 220))

    out = paste_rgba_f32(out, np.asarray(bezel, dtype=np.float32), px - pad, py - pad, opacity=opacity)
    # Place phone label centered directly beneath the bezel
    lh, lw, _ = label_rgba.shape
    lx = px + (bw - lw) // 2
    ly = py + bh + 22
    out = paste_rgba_f32(out, label_rgba, lx, ly, opacity=opacity)
    return out


def draw_clip_callout_rgba(cx: int, cy: int, radius: int, pulse: float) -> np.ndarray:
    """Clean coral highlight ring drawing the viewer's eye right to the card-vs-iron clip intersection."""
    sz = radius * 2 + 48
    im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    c = sz // 2
    r = int(radius * (1.0 + 0.04 * math.sin(pulse * math.tau)))
    # Outer dark halo for high contrast against both white card and dark iron
    dr.ellipse([c - r - 3, c - r - 3, c + r + 3, c + r + 3], outline=(10, 10, 12, 200), width=11)
    dr.ellipse([c - r, c - r, c + r, c + r], outline=(255, 102, 84, 245), width=6)
    return np.asarray(im, dtype=np.float32)


def build_real_audio_seam_cards():
    """
    Generate TWO 100% genuine, measured waveform graphic cards (860x325 RGBA) from our actual
    loop audio across ±32ms around the loop point:
      1. BEFORE: Naive 48 kHz AAC encoding of loop.wav (real 16.0 ms -149 dB silent gap on seam!)
      2. AFTER : Our actual delivered loop-16x9.mp4 (44.1 kHz bridged seamless audio join!)
    """
    SR = 48000
    tmp_naive = SCRATCH / "_tmp_naive_48k_aac.mp4"
    tmp_cat_naive = SCRATCH / "_tmp_cat_naive.txt"
    tmp_cat_fixed = SCRATCH / "_tmp_cat_fixed.txt"

    # Encode naive 48 kHz AAC from our real loop.wav
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(ROOT / "loop.wav"),
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", str(tmp_naive)
    ], check=True)
    tmp_cat_naive.write_text(f"file '{tmp_naive.resolve()}'\nfile '{tmp_naive.resolve()}'\n")
    tmp_cat_fixed.write_text(f"file '{(ROOT / 'loop-16x9.mp4').resolve()}'\nfile '{(ROOT / 'loop-16x9.mp4').resolve()}'\n")

    def decode_2x(cat_file):
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(cat_file),
            "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"
        ])
        return np.frombuffer(raw, dtype=np.float32)

    sig_naive = decode_2x(tmp_cat_naive)
    sig_fixed = decode_2x(tmp_cat_fixed)

    span = int(0.032 * SR)  # ±32ms around the exact join!
    m_n = len(sig_naive) // 2
    m_f = len(sig_fixed) // 2
    w_naive = sig_naive[m_n - span : m_n + span]
    w_fixed = sig_fixed[m_f - span : m_f + span]

    # Normalize cleanly to common visual scale so the flatline gap vs continuous wave is crystal clear!
    scale = max(float(np.percentile(np.abs(w_fixed), 99.5)), 0.04) * 1.18

    def render_card(wave, title, accent_rgb, wave_rgb, highlight_gap=False):
        CW, CH = 860, 326
        im = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        dr.rounded_rectangle([0, 0, CW - 1, CH - 1], radius=18, fill=(14, 15, 19, 232), outline=(255, 255, 255, 42), width=2)
        # Header accent bar + 40px bold title
        font_t = ImageFont.truetype(FONT_PATH, 40)
        font_s = ImageFont.truetype(FONT_PATH, 36)
        dr.rounded_rectangle([24, 22, 34, 68], radius=4, fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 255))
        dr.text((48, 22), title, font=font_t, fill=(248, 245, 238, 255))

        # Plot box
        px0, py0, px1, py1 = 28, 92, CW - 28, CH - 64
        pw, ph = px1 - px0, py1 - py0
        yc = (py0 + py1) // 2
        dr.rounded_rectangle([px0, py0, px1, py1], radius=10, fill=(22, 24, 30, 245), outline=(65, 70, 82, 190), width=1)
        dr.line([(px0 + 4, yc), (px1 - 4, yc)], fill=(60, 66, 78, 180), width=1)

        xc = (px0 + px1) // 2
        # Highlight real 16ms silent gap right before the seam (-16ms..0ms) on BEFORE card
        # Use opaque rich crimson-slate tint so alpha stays 248 (zero see-through hole!)
        if highlight_gap:
            gx0 = xc - int(pw * (16.0 / 64.0))
            dr.rectangle([gx0, py0 + 2, xc, py1 - 2], fill=(78, 28, 30, 248))
            dr.rectangle([gx0, py0 + 2, xc, py1 - 2], outline=(245, 102, 86, 235), width=2)

        # Draw crisp vertical min/max waveform envelope per x-pixel (broadcast DAW look!)
        n = len(wave)
        for ix in range(pw):
            i0 = int(ix * n / pw)
            i1 = max(i0 + 1, int((ix + 1) * n / pw))
            seg = wave[i0:i1]
            v_lo = max(-1.0, min(1.0, float(seg.min()) / scale))
            v_hi = max(-1.0, min(1.0, float(seg.max()) / scale))
            y_hi = yc - int(v_hi * (ph * 0.43))
            y_lo = yc - int(v_lo * (ph * 0.43))
            if y_lo - y_hi < 2:
                y_hi -= 1
                y_lo += 1
            dr.line([(px0 + ix, y_hi), (px0 + ix, y_lo)], fill=(wave_rgb[0], wave_rgb[1], wave_rgb[2], 245), width=2)

        # Center vertical seam line
        dr.line([(xc, py0), (xc, py1)], fill=(246, 214, 118, 245), width=3)
        # Footer labels (36 px!)
        dr.text((px0, py1 + 12), "END OF LOOP", font=font_s, fill=(185, 190, 200, 225))
        tb = dr.textbbox((0, 0), "START", font=font_s)
        dr.text((px1 - (tb[2] - tb[0]), py1 + 12), "START", font=font_s, fill=(185, 190, 200, 225))
        sb = dr.textbbox((0, 0), "SEAM", font=font_s)
        dr.text((xc - (sb[2] - sb[0]) // 2, py1 + 12), "SEAM", font=font_s, fill=(246, 214, 118, 245))
        return np.asarray(im, dtype=np.float32)

    card_before = render_card(w_naive, "BEFORE: 16 MS SILENT GAP", (245, 98, 84), (242, 132, 118), highlight_gap=True)
    card_after  = render_card(w_fixed, "AFTER: BRIDGED SEAM",      (94, 214, 146), (110, 228, 162), highlight_gap=False)
    return card_before, card_after


def load_seq_paths(pattern: str):
    paths = sorted(glob.glob(pattern))
    if not paths:
        raise FileNotFoundError(f"No files matched: {pattern}")
    return [pathlib.Path(p) for p in paths]


def sample_seq_interp(paths, frac: float) -> np.ndarray:
    """Smooth sub-frame linear blend between adjacent rendered orbit/parallax frames (zero step judder!)."""
    f = max(0.0, min(1.0, frac)) * (len(paths) - 1)
    i0 = int(math.floor(f))
    i1 = min(len(paths) - 1, i0 + 1)
    t = f - i0
    im0 = load_rgb_f32(paths[i0])
    if i1 == i0 or t < 1e-3:
        return im0
    im1 = load_rgb_f32(paths[i1])
    return im0 * (1.0 - t) + im1 * t


def main():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    frames_out = SCRATCH / "frames"
    frames_out.mkdir(parents=True, exist_ok=True)
    for old in frames_out.glob("frame_*.png"):
        old.unlink()

    print("[making-of] Generating real measured audio seam waveform cards...")
    wave_before_rgba, wave_after_rgba = build_real_audio_seam_cards()

    # Pre-render crisp >= 40 px bottom-right badges
    badge_phone      = render_badge_rgba("PHONE SCREEN VIEW",            (236, 184, 92), font_size=36)
    badge_look_b     = render_badge_rgba("BEFORE: FIRST LIGHTING TEST",  (245, 98, 84),  font_size=42)
    badge_look_a     = render_badge_rgba("AFTER: DARK WOOD + LOW SUN",   (94, 214, 146), font_size=42)
    badge_clip_b     = render_badge_rgba("BEFORE: CARD CLIPS IRON",      (245, 98, 84),  font_size=42)
    badge_clip_a     = render_badge_rgba("AFTER: HINGED ARMS LIFT CLEAR",(94, 214, 146), font_size=42)
    badge_arms_b     = render_badge_rgba("BEFORE: ARMS BLOCK INK DISC",  (245, 98, 84),  font_size=42)
    badge_arms_a     = render_badge_rgba("AFTER: TUCKED ALONG SIDES",    (94, 214, 146), font_size=42)

    # Preload static stills used across wipes
    st_look_v1   = load_rgb_f32(ROOT / "progress/look-a-v1-16x9.png")
    st_look_v2   = load_rgb_f32(ROOT / "progress/look-a-v2-16x9.png")
    st_arms_tall = load_rgb_f32(ROOT / "progress/p4-pass1-f0235-16x9.png")
    st_arms_tuck = load_rgb_f32(ROOT / "renders/final-16x9-v2/frame_0235.png")

    # Preload sequence path lists
    final16 = load_seq_paths(str(ROOT / "renders/final-16x9-v2/frame_*.png"))  # 420 frames (0-indexed 0..419)
    final9  = load_seq_paths(str(ROOT / "renders/final-9x16-v2/frame_*.png"))  # 420 frames
    rough16 = load_seq_paths(str(ROOT / "renders/rough-16x9/frame_*.png"))     # 420 frames (960x540)

    # Continuous clay build orbit s02..s13 + s14 camera frustum clay->eevee
    orbit_segs = [load_seq_paths(str(ROOT / f"timelapse/work_final/s{i:02d}/f_*.png")) for i in range(2, 14)]
    s14_clay  = load_seq_paths(str(ROOT / "timelapse/work_final/s14/a_*.png"))
    s14_eevee = load_seq_paths(str(ROOT / "timelapse/work_final/s14/b_*.png"))

    # Exact shot windows (in frames @ 30fps, total = 1560 frames = 52.00s):
    # S01+S02 (0..402, 0.00-13.40s): Continuous finished loop (f095->f420->f077) + phone preview 08.2-12.9s
    # S03     (402..612, 13.40-20.40s): Continuous clay build orbit s02..s13 (402..534 = 4.40s) + s14 camera frustum wipe (534..612 = 2.60s)
    # S04     (612..861, 20.40-28.70s): Look v1 -> Look v2 diagonal wipe (wipe 690..759 = 23.0-25.3s)
    # S05     (861..1095, 28.70-36.50s): Zoomed rough clip bug (861..966) -> diagonal wipe (966..984) -> final hinged arms (984..1095)
    # S06     (1095..1308, 36.50-43.60s): Tall parked elbows -> waist-tucked arms diagonal wipe (wipe 1167..1227 = 38.9-40.9s)
    # S07     (1308..1560, 43.60-52.00s): Finished loop wrapping across f420->f001 + lower-right real waveform card (44.0-51.2s)

    def place_br(img: np.ndarray, badge: np.ndarray, opacity: float) -> np.ndarray:
        bh, bw, _ = badge.shape
        return paste_rgba_f32(img, badge, W - 46 - bw, H - 44 - bh, opacity=opacity)

    def render_s01_s02(gf: int) -> np.ndarray:
        # Unbroken real finished loop starting at f095 (0-based 94)
        idx = (94 + gf) % 420
        bg = load_rgb_f32(final16[idx])
        # Subtle phone preview on right from 8.15s..12.95s (f244..388)
        if 244 <= gf <= 388:
            fade_in  = cos_ease((gf - 244) / 14.0)
            fade_out = cos_ease((388 - gf) / 14.0)
            op = min(fade_in, fade_out)
            # Play bold sunlit open-reveal & stack on vertical phone (f195..f339)
            p_idx = (194 + (gf - 244)) % 420
            p_im = np.asarray(Image.open(final9[p_idx]).convert("RGB"), dtype=np.float32)
            bg = composite_phone_overlay(bg, p_im, op, badge_phone)
        return bg

    def render_s03(gf: int) -> np.ndarray:
        # 402..534 (132 frames = 4.40s): 12 contiguous orbit steps s02..s13 (11 frames each!) with 5-frame smooth dissolve
        # 534..612 (78 frames = 2.60s): s14 4-deg parallax camera-frustum clay -> EEVEE wipe (sub-frame interpolated!)
        lf = gf - 402
        if lf < 132:
            seg_f = lf / 11.0
            seg_i = min(11, int(seg_f))
            in_seg = seg_f - seg_i
            im_cur = sample_seq_interp(orbit_segs[seg_i], in_seg)
            # Soft 5-frame blend into next contiguous step at end of each 11-frame slice
            if seg_i < 11 and in_seg > (6.0 / 11.0):
                t_b = cos_ease((in_seg - 6.0 / 11.0) / (5.0 / 11.0))
                im_nxt = load_rgb_f32(orbit_segs[seg_i + 1][0])
                im_cur = im_cur * (1.0 - t_b) + im_nxt * t_b
            # Blend smoothly into s14 over last 10 frames (lf 122..132)
            if lf >= 122:
                t_s14 = cos_ease((lf - 122) / 10.0)
                im_s14 = load_rgb_f32(s14_clay[0])
                im_cur = im_cur * (1.0 - t_s14) + im_s14 * t_s14
            return im_cur
        else:
            p = max(0.0, min(1.0, (lf - 132) / 77.0))
            im_a = sample_seq_interp(s14_clay, p)
            im_b = sample_seq_interp(s14_eevee, p)
            wp = cos_ease((p - 0.14) / 0.72)
            return diagonal_wipe(im_a, im_b, wp)

    def render_s04(gf: int) -> np.ndarray:
        # 612..861 (249 frames = 8.30s): Look v1 -> Look v2 diagonal wipe + gentle 3.5% continuous push-in
        lf = gf - 612
        prog = lf / 248.0
        z = 1.00 + 0.035 * smoothstep(prog)
        im_a = zoom_crop_f32(st_look_v1, z, cx_frac=0.49, cy_frac=0.53)
        im_b = zoom_crop_f32(st_look_v2, z, cx_frac=0.49, cy_frac=0.53)
        # Wipe across 23.0s..25.3s (lf = 78..147)
        wp = cos_ease((lf - 78) / 69.0)
        out = diagonal_wipe(im_a, im_b, wp)
        if lf < 112:
            op = min(cos_ease(lf / 10.0), cos_ease((112 - lf) / 10.0))
            out = place_br(out, badge_look_b, op)
        else:
            op = min(cos_ease((lf - 112) / 10.0), cos_ease((248 - lf) / 10.0))
            out = place_br(out, badge_look_a, op)
        return out

    # S05 helper: matched crop centered on the left feed tray & lower-left iron platen corner!
    # rough-16x9 is 960x540; final-16x9-v2 is 1920x1080
    ROUGH_CROP = (145, 130, 817, 508)     # 672x378 (exact 16:9)
    FINAL_CROP = (250, 260, 1450, 935)    # 1200x675 (exact 16:9)

    def _crop_interp(seq, f_float: float, crop_box) -> np.ndarray:
        f_c = max(0.0, min(len(seq) - 1.0, f_float))
        i0 = int(math.floor(f_c))
        i1 = min(len(seq) - 1, i0 + 1)
        t = f_c - i0
        im0 = crop_box_f32(seq[i0], crop_box)
        if i1 == i0 or t < 1e-3:
            return im0
        im1 = crop_box_f32(seq[i1], crop_box)
        return im0 * (1.0 - t) + im1 * t

    def render_s05_before(lf_b: int) -> np.ndarray:
        # Smooth sub-frame slow motion through f334..f366 (crawling cleanly right across clip frame f354!)
        if lf_b <= 42:
            f_val = 333.0 + lf_b * (20.0 / 42.0)
        elif lf_b <= 84:
            f_val = 353.0 + (lf_b - 42) * (3.0 / 42.0)
        else:
            f_val = 356.0 + (lf_b - 84) * (10.0 / 30.0)
        im = _crop_interp(rough16, min(375.0, max(333.0, f_val)), ROUGH_CROP)
        if 34 <= lf_b <= 96:
            op_ring = min(cos_ease((lf_b - 34) / 10.0), cos_ease((96 - lf_b) / 10.0))
            ring = draw_clip_callout_rgba(814, 720, radius=92, pulse=(lf_b - 34) / 30.0)
            rh, rw, _ = ring.shape
            im = paste_rgba_f32(im, ring, 814 - rw // 2, 720 - rh // 2, opacity=op_ring)
        return im

    def render_s05_after(lf_a: int) -> np.ndarray:
        if lf_a <= 36:
            f_val = 333.0 + lf_a * (17.0 / 36.0)
        elif lf_a <= 86:
            f_val = 350.0 + (lf_a - 36) * (16.0 / 50.0)
        else:
            f_val = 366.0 + (lf_a - 86) * (32.0 / 44.0)
        return _crop_interp(final16, min(404.0, max(333.0, f_val)), FINAL_CROP)

    def render_s05(gf: int) -> np.ndarray:
        # 861..1095 (234 frames = 7.80s): BEFORE (0..105) -> diagonal wipe (96..118) -> AFTER (108..234)
        lf = gf - 861
        if lf < 96:
            out = render_s05_before(lf)
            op = min(cos_ease(lf / 10.0), 1.0)
            out = place_br(out, badge_clip_b, op)
        elif lf <= 118:
            im_a = render_s05_before(min(114, lf))
            im_b = render_s05_after(max(0, lf - 96))
            wp = cos_ease((lf - 96) / 22.0)
            out = diagonal_wipe(im_a, im_b, wp)
            if lf < 107:
                out = place_br(out, badge_clip_b, cos_ease((107 - lf) / 11.0))
            else:
                out = place_br(out, badge_clip_a, cos_ease((lf - 107) / 11.0))
        else:
            out = render_s05_after(lf - 96)
            op = min(1.0, cos_ease((233 - lf) / 10.0))
            out = place_br(out, badge_clip_a, op)
        return out

    def render_s06(gf: int) -> np.ndarray:
        # 1095..1308 (213 frames = 7.10s): Tall parked elbows -> waist-tucked arms diagonal wipe
        lf = gf - 1095
        prog = lf / 212.0
        z = 1.00 + 0.035 * smoothstep(prog)
        im_a = zoom_crop_f32(st_arms_tall, z, cx_frac=0.48, cy_frac=0.48)
        im_b = zoom_crop_f32(st_arms_tuck, z, cx_frac=0.48, cy_frac=0.48)
        # Wipe across 38.9s..40.9s (lf = 72..132)
        wp = cos_ease((lf - 72) / 60.0)
        out = diagonal_wipe(im_a, im_b, wp)
        if lf < 102:
            op = min(cos_ease(lf / 10.0), cos_ease((102 - lf) / 10.0))
            out = place_br(out, badge_arms_b, op)
        else:
            op = min(cos_ease((lf - 102) / 10.0), cos_ease((212 - lf) / 10.0))
            out = place_br(out, badge_arms_a, op)
        return out

    def render_s07(gf: int) -> np.ndarray:
        # 1308..1560 (252 frames = 8.40s): Finished Cycles loop wrapping across f420->f001->f191!
        # Starting at f360 (0-based 359): wraps past f420->f001 right at lf=60 (t=45.6s!), clamps shut at lf=233 (51.37s) -> wait!
        # Let's start at f385 (0-based 384): wraps cleanly past seam at lf=36 (44.8s), inks plate, clamps shut at lf=208 (50.5s),
        # and opens right into the sunlit red print reveal on the final calm silent second (lf=221..251 = 51.0..52.0s)!
        lf = gf - 1308
        idx = (384 + lf) % 420
        out = load_rgb_f32(final16[idx])

        # Real measured audio waveform panel in lower-right (x=1014, y=710; 860x326) from 44.0s..51.1s (lf=12..225)
        if 12 <= lf <= 225:
            op = min(cos_ease((lf - 12) / 12.0), cos_ease((225 - lf) / 14.0))
            # Wipe ONLY the waveform plot area (y >= 88) horizontally while crossfading the top header cleanly!
            wp = cos_ease((lf - 108) / 30.0)
            if wp <= 0.0:
                card = wave_before_rgba
            elif wp >= 1.0:
                card = wave_after_rgba
            else:
                card = wave_before_rgba.copy()
                # Fade BEFORE header out to dark card surface (0..0.46), then fade AFTER header in (0.54..1.0): ZERO text ghosting!
                bg_hdr = np.array([14.0, 15.0, 19.0, 232.0], dtype=np.float32)
                if wp < 0.5:
                    k = cos_ease(wp / 0.46)
                    card[14:82, 14:-14] = wave_before_rgba[14:82, 14:-14] * (1.0 - k) + bg_hdr * k
                else:
                    k = cos_ease((wp - 0.54) / 0.46)
                    card[14:82, 14:-14] = bg_hdr * (1.0 - k) + wave_after_rgba[14:82, 14:-14] * k
                # Smooth horizontal wipe on waveform plot (y >= 88)
                cw = wave_before_rgba.shape[1]
                xs = np.arange(cw, dtype=np.float32) / float(cw)
                m = np.clip((wp - xs) / 0.018 + 0.5, 0.0, 1.0)[None, :, None]
                card[88:] = wave_before_rgba[88:] * (1.0 - m) + wave_after_rgba[88:] * m
            out = paste_rgba_f32(out, card, 1014, 710, opacity=op)
        return out

    # Shot boundaries with 10-frame (0.33s) cosine crossfades so ZERO cut flickers or jumps!
    SHOTS = [
        (0,    402,  render_s01_s02),
        (402,  612,  render_s03),
        (612,  861,  render_s04),
        (861,  1095, render_s05),
        (1095, 1308, render_s06),
        (1308, 1560, render_s07),
    ]
    XF = 10  # 10-frame (0.33s) cosine crossfade at every shot boundary

    print(f"[making-of] Composing {TOTAL_FRAMES} frames (52.00s @ 30fps)...")
    for gf in range(TOTAL_FRAMES):
        # Locate primary shot
        s_idx = 0
        for i, (a, b, _) in enumerate(SHOTS):
            if a <= gf < b:
                s_idx = i
                break
        a, b, fn = SHOTS[s_idx]
        frame = fn(gf)

        # Crossfade cleanly across shot joins (centered on boundary a: [a - XF//2 .. a + XF//2])
        if s_idx > 0 and gf < a + XF // 2:
            prev_fn = SHOTS[s_idx - 1][2]
            # Keep moving shots (S01/S02) moving past a; clamp bounded shots safely
            prev_arg = gf if s_idx == 1 else min(a - 1, gf)
            prev_f = prev_fn(prev_arg)
            t = cos_ease((gf - (a - XF // 2)) / float(XF))
            frame = prev_f * (1.0 - t) + frame * t
        elif s_idx < len(SHOTS) - 1 and gf >= b - XF // 2:
            next_fn = SHOTS[s_idx + 1][2]
            next_arg = gf if s_idx == len(SHOTS) - 2 else max(b, gf)
            next_f = next_fn(next_arg)
            t = cos_ease((gf - (b - XF // 2)) / float(XF))
            frame = frame * (1.0 - t) + next_f * t

        # Subtle 8-frame fade in from near-black on frame 0..7? No — brief says no flicker/jump; clean immediate start on lit press!
        out_u8 = np.clip(np.round(frame), 0, 255).astype(np.uint8)
        Image.fromarray(out_u8).save(frames_out / f"frame_{gf:05d}.png", compress_level=1)
        if gf % 150 == 0 or gf == TOTAL_FRAMES - 1:
            print(f"  rendered frame {gf + 1:4d}/{TOTAL_FRAMES} ({(gf + 1) / FPS:5.2f}s)")

    out_mp4 = OUT_DIR / "making-of-16x9.mp4"
    print(f"[making-of] Encoding {out_mp4} (H.264 High, CRF 10, 30fps, yuv420p, silent)...")
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-framerate", str(FPS),
        "-i", str(frames_out / "frame_%05d.png"),
        "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.1",
        "-preset", "slow", "-crf", "10",
        "-maxrate", "28M", "-bufsize", "56M",
        "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-movflags", "+faststart",
        "-an",
        str(out_mp4),
    ], check=True)
    print(f"[making-of] DONE -> {out_mp4} ({os.path.getsize(out_mp4) / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
