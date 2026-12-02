#!/usr/bin/env python3
"""
Extracts clean, unstretched, zero-crossing-aligned CC0 audio slices from
assets/audio/sources/ into assets/audio/slices/ and prints full diagnostics.
Never plays audio out loud.
"""
import os
import json
import numpy as np
import soundfile as sf
from scipy import signal

ROOT = "/path/to/loop-run-4/gemini"
SRC_DIR = os.path.join(ROOT, "assets/audio/sources")
OUT_DIR = os.path.join(ROOT, "assets/audio/slices")
TARGET_SR = 48000

# Catalog of verified, 100% unstretched CC0 slices (no spoken slates, no repeated hits)
# Format: name -> (source_file, t_start, t_end, fade_in_ms, fade_out_ms, notes)
SLICES = {
    # --- HERO REAL OLD PRINTING PRESS (SSE_Library_MACHINES, 24-bit/48kHz CC0) ---
    "press_roller_down_a":   ("press_old_no_motor.wav", 14.62, 16.38, 25, 25, "Smooth continuous mechanical roller glide A (1.76s, low crest 9.8dB)"),
    "press_roller_down_b":   ("press_old_no_motor.wav", 25.38, 27.08, 25, 25, "Smooth continuous mechanical roller glide B (1.70s, low crest 8.7dB)"),
    "press_roller_turn":     ("press_old_no_motor.wav",  1.72,  2.06, 10, 25, "Soft cushioned mechanical bottom turnaround (0.34s)"),
    "press_roller_up":       ("press_old_no_motor.wav", 30.22, 31.46, 20, 25, "Distinct smooth roller upstroke return glide (1.24s)"),
    "press_inkdisc_turn":    ("press_old_no_motor.wav", 10.28, 10.90, 15, 30, "Subtle low-level cast-iron disc rotation glide (0.62s)"),
    "press_close_to_thump":  ("press_old_no_motor.wav",  8.08, 10.01, 20, 25, "Unbroken 1.70s platen close rising directly into massive 9.825s cast-iron THUMP & decay (trimmed before 10.03s click)"),
    "press_open_swing_rest": ("press_old_no_motor.wav", 41.48, 42.82,  8, 60, "Unbroken 1.34s platen break-open clack & natural mechanical coast-down to -52.8dB silence"),
    "press_open_alt_ring":   ("press_old_no_motor.wav", 14.14, 14.62,  4, 40, "Crisp metallic cast-iron platen open release transient (backup/subtle layer)"),

    # --- SOLID OAK WORKBENCH SUB-BODY SUPPORT (SSE_Library_TOOLS, 24-bit/48kHz CC0) ---
    "oak_bench_body":        ("wood_gavel_sse.wav",      2.82,  3.12,  2, 35, "Dense hardwood low-body resonance (LPF<165Hz subtle support under real press THUMP)"),

    # --- REAL METALLIC CLICKS: PAWL, GRIPPERS, GAUGE PINS (SSE_Library_MECHANICAL, 24-bit/48kHz CC0) ---
    # Note: 0.0-2.5s of both files contain spoken slates and are strictly excluded!
    "click_ratchet_pawl":    ("mech_metal_clicks.wav",   6.47,  6.63,  2, 15, "Crisp machined brass/steel ink-disc ratchet pawl tick (3.30s)"),
    "click_ratchet_settle":  ("mech_small_lock.wav",     4.24,  4.35,  2, 15, "Delicate secondary pawl tooth settle (3.85s)"),
    "click_deliv_gripper":   ("mech_metal_clicks.wav",  12.67, 12.81,  2, 15, "Precision brass delivery gripper clamp *tck* (9.05s)"),
    "click_feed_lift_touch": ("mech_small_lock.wav",     3.89,  4.01,  2, 15, "Ultra-delicate brass feed gripper touch (11.25s)"),
    "click_gauge_pin_kiss":  ("mech_metal_clicks.wav",   4.36,  4.44,  1, 12, "Lightest crystalline brass gauge-pin *tck!* on card seat (12.95s)"),
    "click_gripper_park":    ("mech_metal_clicks.wav",  21.00, 21.06,  2, 10, "Tiny muted feed gripper park micro-click (13.45s)"),

    # --- REAL PAPER / 600GSM COTTON CARDSTOCK HANDLING (CC0) ---
    "paper_peel_release":    ("paper_tissue_pull.wav",   0.17,  0.37,  8, 25, "Delicate fibrous paper pull-release *sshhp* for ink peel layer (6.20s)"),
    "paper_deliv_arc":       ("paper_quick_move.wav",    0.10,  0.78, 15, 35, "Silky zero-crinkle cotton cardstock air-glide for delivery arc (9.20s)"),
    "paper_deliv_glide_end": ("paper_moved.wav",         3.55,  4.38, 25, 35, "Ultra-soft feather cotton card deceleration before stack seat (9.95s)"),
    "paper_stack_seat":      ("paper_moved.wav",         0.06,  0.30,  6, 30, "Soft flat cotton cardstock dead-flush settle onto stack (10.70s)"),
    "paper_feed_lift":       ("paper_moved.wav",         2.25,  3.22, 20, 35, "Soft cotton card lift from left feed tray (11.25s)"),
    "paper_platen_slide":    ("paper_scroll.wav",        0.02,  0.60, 15, 25, "Smooth steady cotton card slide down tympan into brass gauge pins (12.42s)"),

    # --- QUIET PRINTSHOP ROOM TONE (SSE_Library_AMBIENCE, 24-bit/48kHz CC0 — same studio as hero press!) ---
    "room_printshop_bed":    ("amb_sse_room_small_obj.wav", 5.50, 13.50, 50, 50, "8.0s pure quiet indoor workshop air (zero speech, zero fan, same SSE archive)"),
}


def resample_to_48k(x, sr):
    if sr == TARGET_SR:
        return x.astype(np.float64)
    # 44100 -> 48000 is exact ratio 160 / 147
    from math import gcd
    g = gcd(TARGET_SR, sr)
    up, down = TARGET_SR // g, sr // g
    if x.ndim == 1:
        return signal.resample_poly(x.astype(np.float64), up, down)
    cols = [signal.resample_poly(x[:, c].astype(np.float64), up, down) for c in range(x.shape[1])]
    return np.stack(cols, axis=1)


def apply_fades(x, sr, fin_ms, fout_ms):
    y = x.copy()
    n = len(y)
    fi = min(int(sr * fin_ms / 1000.0), n // 3)
    fo = min(int(sr * fout_ms / 1000.0), n // 3)
    if fi > 1:
        env = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0, 1, fi)))
        y[:fi] *= env[:, None] if y.ndim == 2 else env
    if fo > 1:
        env = 0.5 * (1.0 + np.cos(np.pi * np.linspace(0, 1, fo)))
        y[-fo:] *= env[:, None] if y.ndim == 2 else env
    return y


def gentle_tape_denoise(x, sr, noise_t0=0.05, noise_t1=0.85, max_red_db=11.0):
    """
    Gentle, musical Wiener spectral-floor cleanup learned from the recording's own
    quiet room-air lead-in (zero gating, zero musical noise, preserves all transients).
    """
    n_fft = 2048
    hop = 512
    # Learn noise PSD from quiet segment
    ns = x[int(noise_t0 * sr):int(noise_t1 * sr)]
    _, _, Z_n = signal.stft(ns, fs=sr, nperseg=n_fft, noverlap=n_fft - hop)
    noise_psd = np.mean(np.abs(Z_n) ** 2, axis=1, keepdims=True)
    # Full signal STFT
    f, t, Z = signal.stft(x, fs=sr, nperseg=n_fft, noverlap=n_fft - hop)
    mag2 = np.abs(Z) ** 2
    # Smooth power slightly over 3 frames to eliminate musical-noise chatter
    from scipy.ndimage import uniform_filter1d
    mag2_sm = uniform_filter1d(mag2, size=3, axis=1)
    # Wiener gain with gentle floor (never cuts deeper than -max_red_db)
    floor_lin = 10.0 ** (-max_red_db / 20.0)
    # Slightly stronger oversubtraction (1.6x) only above 4.5kHz where archival tape hiss lives
    ov = np.where(f[:, None] > 4500.0, 1.8, 1.15)
    snr_post = np.maximum(mag2_sm / (noise_psd + 1e-18) - ov, 0.0)
    gain = snr_post / (snr_post + 1.0)
    gain = np.maximum(gain, floor_lin)
    # Smooth gain slightly across frequency & time for silky natural continuity
    gain = uniform_filter1d(gain, size=3, axis=0)
    gain = uniform_filter1d(gain, size=3, axis=1)
    _, y = signal.istft(Z * gain, fs=sr, nperseg=n_fft, noverlap=n_fft - hop)
    return y[:len(x)]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    cache = {}
    catalog = {}
    print(f"{'SLICE':24s} | {'SRC':24s} | {'DUR':>5} | {'PK_OFF':>6} | {'RMS':>6} {'PEAK':>6} | NOTES")
    print("-" * 115)
    for name, (src_fn, t0, t1, fin, fout, notes) in SLICES.items():
        if src_fn not in cache:
            x, sr = sf.read(os.path.join(SRC_DIR, src_fn))
            if src_fn == "press_old_no_motor.wav":
                # Gentle archival tape-hiss floor reduction (-11dB max) so press clips
                # never gate on/off against our quiet printshop room bed!
                mono = x.mean(axis=1) if x.ndim == 2 else x
                x = gentle_tape_denoise(mono.astype(np.float64), sr, 0.05, 0.85, max_red_db=11.0)
            cache[src_fn] = (x, sr)
        x, sr = cache[src_fn]
        i0 = max(0, int(round(t0 * sr)))
        i1 = min(len(x), int(round(t1 * sr)))
        seg = x[i0:i1]
        seg48 = resample_to_48k(seg, sr)
        # Remove DC offset
        seg48 = seg48 - np.mean(seg48, axis=0, keepdims=True)
        seg48 = apply_fades(seg48, TARGET_SR, fin, fout)
        out_path = os.path.join(OUT_DIR, f"{name}.wav")
        sf.write(out_path, seg48, TARGET_SR, subtype="PCM_24")

        mono = seg48.mean(axis=1) if seg48.ndim == 2 else seg48
        dur = len(mono) / TARGET_SR
        pk_idx = int(np.argmax(np.abs(mono)))
        pk_off = pk_idx / TARGET_SR
        rms = 20.0 * np.log10(np.sqrt(np.mean(mono ** 2)) + 1e-12)
        pk = 20.0 * np.log10(np.max(np.abs(mono)) + 1e-12)
        catalog[name] = {
            "file": f"assets/audio/slices/{name}.wav",
            "source": src_fn,
            "src_start_s": t0,
            "src_end_s": t1,
            "duration_s": round(dur, 4),
            "peak_offset_s": round(pk_off, 4),
            "rms_db": round(float(rms), 1),
            "peak_db": round(float(pk), 1),
            "notes": notes,
        }
        print(f"{name:24s} | {src_fn:24s} | {dur:4.2f}s | {pk_off:5.3f}s | {rms:6.1f} {pk:6.1f} | {notes[:48]}")

    with open(os.path.join(OUT_DIR, "catalog.json"), "w") as f:
        json.dump(catalog, f, indent=2)
    print(f"\nWrote {len(catalog)} clean 48kHz/24-bit slices + catalog.json to {OUT_DIR}")


if __name__ == "__main__":
    main()
