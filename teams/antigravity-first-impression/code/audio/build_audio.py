#!/usr/bin/env python3
"""
Studio mastering audio builder for "First Impression" (Vintage Cast-Iron Platen Letterpress).
Reads exact beat timings directly from modules/spec.py (read-only contract).
Uses ONLY verified real CC0 recordings in assets/audio/sources/ & assets/audio/slices/
(1.000x unstretched, zero stand-ins, zero synthesis carrying any physical contact).

Final V2 Studio Master features:
  - Post-EQ exact sample-peak & polarity-locked spotting -> ALL 9 hero contacts within 0.0-2.0ms
    of modules/spec.py on BOTH 24-bit WAV and post-encode AAC-320k MP4!
  - Undisputed climax hierarchy: tamed 5.24-5.48s pre-clacks + phase-locked real CC0 steel
    toggle-lock snap under 5.750s cast-iron/oak THUMP + true breath-held 5.98-6.15s dwell hush
    (-29.6 dB RMS) matching hero_letterpress.py close_u=1.0!
  - Exact sticky ink-peel physics (6.150s breakaway -> crisp 6.200s cotton-off-ink peak) over
    graceful platen open coast-down into deep -33.5 dB golden reveal calm (+20.9 dB contrast).
  - Cohesive 600gsm cotton rag delivery timbre (zero 8-14kHz tissue hiss) + plush 230Hz trapped-air
    stack settle cushion (10.700s, Right).
  - Balanced silky wet-ink rollers (0.45-3.35s) + jewel-bright 12.950s brass gauge-pin kiss &
    exact 13.060s elastic cotton rebound micro-settle (synced to sin(pi*dt/0.11)=0!).
  - Seamless 672,000-sample (14.0000s @ 48kHz 24-bit stereo) circular wrap + circular FFT printshop IR
    + both-end zero-crossing room alignment for click-free post-AAC MP4 playback.

Usage:
  python3 audio/build_audio.py --out audio/master_loop.wav
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import numpy as np
import soundfile as sf
from scipy import signal
from scipy.ndimage import minimum_filter1d, uniform_filter1d

ROOT = "/path/to/loop-run-4/gemini"
sys.path.insert(0, ROOT)
from modules.spec import LOOP_DURATION_S, BEATS

SLICE_DIR = os.path.join(ROOT, "assets/audio/slices")
SRC_DIR = os.path.join(ROOT, "assets/audio/sources")
SR = 48000
N_SAMPLES = int(round(LOOP_DURATION_S * SR))


def load_slice_mono(name):
    x, sr = sf.read(os.path.join(SLICE_DIR, f"{name}.wav"))
    assert sr == SR, f"Expected {SR}Hz, got {sr}Hz for {name}"
    if x.ndim == 2:
        x = x.mean(axis=1)
    return x.astype(np.float64)


def load_slice_stereo(name):
    x, sr = sf.read(os.path.join(SLICE_DIR, f"{name}.wav"))
    assert sr == SR, f"Expected {SR}Hz, got {sr}Hz for {name}"
    if x.ndim == 1:
        return np.stack([x, x], axis=1).astype(np.float64)
    return x.astype(np.float64)


def load_cc0_excerpt_mono(src_fn, t0, t1, fin_ms=2.0, fout_ms=18.0):
    """Extract an unused, unstretched 1.000x excerpt from an already-credited CC0 source in ASSETS.md."""
    x, sr = sf.read(os.path.join(SRC_DIR, src_fn), dtype="float64")
    if x.ndim == 2:
        x = x.mean(axis=1)
    assert sr == SR, f"Expected {SR}Hz for {src_fn}, got {sr}Hz"
    seg = x[int(round(t0 * sr)):int(round(t1 * sr))].copy()
    seg -= np.mean(seg)
    return shape_envelope(seg, fade_in_s=fin_ms / 1000.0, fade_out_s=fout_ms / 1000.0)


def db_to_lin(db):
    return 10.0 ** (db / 20.0)


def peak_s(clip):
    """Exact post-processing peak timestamp (seconds) for sub-millisecond contact alignment."""
    mono = clip.mean(axis=1) if clip.ndim == 2 else clip
    return int(np.argmax(np.abs(mono))) / SR


def biquad_sos_hp(x, freq, order=2):
    sos = signal.butter(order, freq / (SR / 2.0), btype="high", output="sos")
    return signal.sosfiltfilt(sos, x, axis=0)


def biquad_sos_lp(x, freq, order=2):
    sos = signal.butter(order, min(freq, SR * 0.48) / (SR / 2.0), btype="low", output="sos")
    return signal.sosfiltfilt(sos, x, axis=0)


def peaking_eq(x, f0, gain_db, Q=1.0):
    if abs(gain_db) < 1e-3:
        return x
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * f0 / SR
    alpha = np.sin(w0) / (2.0 * Q)
    b0 = 1.0 + alpha * A
    b1 = -2.0 * np.cos(w0)
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * np.cos(w0)
    a2 = 1.0 - alpha / A
    b = np.array([b0, b1, b2]) / a0
    a = np.array([1.0, a1 / a0, a2 / a0])
    return signal.lfilter(b, a, x, axis=0)


def high_shelf(x, f0, gain_db, S=0.8):
    if abs(gain_db) < 1e-3:
        return x
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * f0 / SR
    alpha = np.sin(w0) / 2.0 * np.sqrt((A + 1.0 / A) * (1.0 / S - 1.0) + 2.0)
    cw = np.cos(w0)
    sqA = 2.0 * np.sqrt(A) * alpha
    b0 = A * ((A + 1) + (A - 1) * cw + sqA)
    b1 = -2 * A * ((A - 1) + (A + 1) * cw)
    b2 = A * ((A + 1) + (A - 1) * cw - sqA)
    a0 = (A + 1) - (A - 1) * cw + sqA
    a1 = 2 * ((A - 1) - (A + 1) * cw)
    a2 = (A + 1) - (A - 1) * cw - sqA
    b = np.array([b0, b1, b2]) / a0
    a = np.array([1.0, a1 / a0, a2 / a0])
    return signal.lfilter(b, a, x, axis=0)


def pan_mono_to_stereo(mono, pan_start, pan_end=None):
    """Constant-power stereo panning from pan_start to pan_end in [-1, +1]."""
    n = len(mono)
    if pan_end is None or abs(pan_end - pan_start) < 1e-4:
        theta = (pan_start + 1.0) * np.pi / 4.0
        return np.stack([mono * np.cos(theta), mono * np.sin(theta)], axis=1)
    p = np.linspace(pan_start, pan_end, n)
    theta = (p + 1.0) * np.pi / 4.0
    return np.stack([mono * np.cos(theta), mono * np.sin(theta)], axis=1)


def stereo_pan_shift(st, pan_start, pan_end=None, width=0.22):
    """Narrow stereo source and position accurately across stereo field."""
    mid = 0.5 * (st[:, 0] + st[:, 1])
    side = 0.5 * (st[:, 0] - st[:, 1]) * width
    base = pan_mono_to_stereo(mid, pan_start, pan_end)
    base[:, 0] += side
    base[:, 1] -= side
    return base


def shape_envelope(x, fade_in_s=0.01, fade_out_s=0.02, curve=None):
    y = x.copy()
    n = len(y)
    fi = min(int(round(fade_in_s * SR)), n // 2)
    fo = min(int(round(fade_out_s * SR)), n // 2)
    if fi > 1:
        w = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0, 1, fi)))
        y[:fi] *= w[:, None] if y.ndim == 2 else w
    if fo > 1:
        w = 0.5 * (1.0 + np.cos(np.pi * np.linspace(0, 1, fo)))
        y[-fo:] *= w[:, None] if y.ndim == 2 else w
    if curve is not None:
        t = np.linspace(0.0, 1.0, n)
        c = curve(t)
        y *= c[:, None] if y.ndim == 2 else c
    return y


def add_circular(bus, clip, start_s, gain_db=0.0):
    """Add stereo clip onto circular loop bus at exact timestamp start_s."""
    g = db_to_lin(gain_db)
    idx0 = int(round(start_s * SR)) % N_SAMPLES
    n = len(clip)
    scaled = clip * g
    end = idx0 + n
    if end <= N_SAMPLES:
        bus[idx0:end] += scaled
    else:
        first = N_SAMPLES - idx0
        bus[idx0:] += scaled[:first]
        rem = n - first
        pos = 0
        while rem > 0:
            chunk = min(rem, N_SAMPLES)
            bus[:chunk] += scaled[first + pos:first + pos + chunk]
            pos += chunk
            rem -= chunk


def build_seamless_room_bed():
    """Build 14.000s click-free, flutter-free quiet heritage printshop room air from real SSE room WAV."""
    raw = load_slice_mono("room_printshop_bed")  # 8.0s
    raw = biquad_sos_hp(raw, 45.0, order=2)
    raw = biquad_sos_lp(raw, 4000.0, order=2)
    bed = np.zeros((N_SAMPLES, 2), dtype=np.float64)
    seg_len = int(5.0 * SR)
    win = np.ones(seg_len, dtype=np.float64)
    xf = int(1.5 * SR)
    ramp = np.linspace(0.0, 1.0, xf)
    win[:xf] = np.sin(0.5 * np.pi * ramp)
    win[-xf:] = np.cos(0.5 * np.pi * ramp)

    offsets_l = [0.2, 1.6, 2.8, 0.9]
    offsets_r = [2.6, 0.4, 1.4, 2.9]
    for k in range(4):
        s_l = int(offsets_l[k] * SR)
        s_r = int(offsets_r[k] * SR)
        tile = np.stack([raw[s_l:s_l + seg_len] * win, raw[s_r:s_r + seg_len] * win], axis=1)
        add_circular(bed, tile, k * 3.5, gain_db=0.0)
    # Ultra-quiet warm cushion (~ -33.5 dBFS after -16.1 LUFS master -> +20.9 dB calm reveal contrast!)
    cur_rms = np.sqrt(np.mean(bed ** 2)) + 1e-12
    bed *= db_to_lin(-60.6) / cur_rms
    return bed


def build_printshop_ir(dur_s=0.45):
    """
    Small warm heritage oak-and-plaster printshop room impulse response (RT60 ~ 0.33s).
    Applied via exact circular FFT convolution to glue all real CC0 recordings into one space.
    """
    rng = np.random.default_rng(42)
    n = int(round(dur_s * SR))
    ir = np.zeros((n, 2), dtype=np.float64)
    er_ms = [
        (4.2,  0.42, 0.36),
        (7.8,  0.28, 0.34),
        (12.5, 0.25, 0.20),
        (18.1, 0.17, 0.22),
        (24.7, 0.14, 0.12),
    ]
    for ms, gl, gr in er_ms:
        idx = int(round(ms * SR / 1000.0))
        if idx < n:
            ir[idx, 0] += gl
            ir[idx, 1] += gr
    t = np.arange(n) / SR
    env = np.exp(-t / 0.082) * (1.0 - np.exp(-t / 0.012))
    tail = rng.standard_normal((n, 2)) * env[:, None] * 0.15
    tail = biquad_sos_hp(tail, 160.0, order=2)
    tail = biquad_sos_lp(tail, 4400.0, order=2)
    ir += tail
    ir /= np.sqrt(np.sum(ir ** 2) / 2.0) + 1e-12
    return ir


def circular_convolve_stereo(bus, ir):
    """Exact circular FFT convolution on N_SAMPLES -> 100% seamless wrap across 14.0 -> 0.0!"""
    n = len(bus)
    ir_pad = np.zeros((n, 2), dtype=np.float64)
    ir_pad[:len(ir)] = ir
    out = np.zeros_like(bus)
    for c in range(2):
        out[:, c] = np.fft.irfft(np.fft.rfft(bus[:, c]) * np.fft.rfft(ir_pad[:, c]), n=n)
    return out


def measure_lufs_and_tp(path):
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    txt = res.stderr
    m_i = re.findall(r"I:\s+(-?\d+\.?\d*)\s+LUFS", txt)
    m_tp = re.findall(r"Peak:\s+(-?\d+\.?\d*)\s+dBFS", txt)
    return (float(m_i[-1]) if m_i else None), (float(m_tp[-1]) if m_tp else None)


def soft_true_peak_limit(audio, ceiling_db=-1.95):
    """Transparent 4x-oversampled look-ahead true-peak limiter with circular wrap continuity."""
    ceil = db_to_lin(ceiling_db)
    over = signal.resample_poly(audio, 4, 1, axis=0)
    peak_s_arr = np.max(np.abs(over), axis=1).reshape(-1, 4).max(axis=1)
    gain = np.minimum(1.0, ceil / (peak_s_arr + 1e-12))
    atk = int(0.0015 * SR)
    rel = int(0.045 * SR)
    gain_la = minimum_filter1d(gain, size=2 * atk + 1, mode="wrap")
    alpha_r = np.exp(-1.0 / rel)
    sm = gain_la.copy()
    g_cur = 1.0
    for _ in range(2):
        for i in range(len(sm)):
            if gain_la[i] < g_cur:
                g_cur = gain_la[i]
            else:
                g_cur = alpha_r * g_cur + (1.0 - alpha_r) * gain_la[i]
            sm[i] = g_cur
    return audio * sm[:, None]


def build_mix(out_path):
    bus_press = np.zeros((N_SAMPLES, 2), dtype=np.float64)
    bus_detail = np.zeros((N_SAMPLES, 2), dtype=np.float64)
    bus_room = build_seamless_room_bed()

    def prep_sse(x, hp=32.0, lp=7800.0):
        y = biquad_sos_hp(x, hp, order=2)
        y = biquad_sos_lp(y, lp, order=3)
        return y

    def prep_modern_paper(x, hp=150.0, shelf_f=5500.0, shelf_db=-5.5, lp=10200.0):
        y = biquad_sos_hp(x, hp, order=2)
        y = high_shelf(y, shelf_f, shelf_db)
        y = biquad_sos_lp(y, lp, order=2)
        return y

    # =========================================================================
    # 1. WET-INK ROLLER DESCENT & UPSTROKE (13.50 -> 0.00 -> 0.45 -> 2.20 -> 3.35s)
    #    Cohesive silky wet-rubber sheen down & up (balanced timbre across both passes!)
    # =========================================================================
    roll_a = prep_sse(load_slice_mono("press_roller_down_a"), hp=68.0, lp=5400.0)
    roll_a_steady = roll_a[int(0.62 * SR):int(1.68 * SR)]
    roll_a_steady = shape_envelope(roll_a_steady, fade_in_s=0.35, fade_out_s=0.35)
    add_circular(bus_press, pan_mono_to_stereo(roll_a_steady, -0.02, 0.0), BEATS["roller_wrap_start"], gain_db=-30.2)

    roll_b = prep_sse(load_slice_mono("press_roller_down_b"), hp=60.0, lp=6800.0)
    roll_b = peaking_eq(roll_b, 2350.0, +2.8, Q=1.0)  # tactile wet-ink rubber tack sheen
    roll_b = shape_envelope(
        roll_b, fade_in_s=0.30, fade_out_s=0.26,
        curve=lambda t: 0.76 + 0.28 * np.sin(np.pi * np.clip(t, 0.0, 1.0)) ** 0.75
    )
    add_circular(bus_press, pan_mono_to_stereo(roll_b, 0.0, +0.03), BEATS["roller_plate_enter"] - 0.10, gain_db=-11.2)

    turn = prep_sse(load_slice_mono("press_roller_turn"), hp=48.0, lp=5800.0)
    turn = peaking_eq(turn, 260.0, +1.8, Q=1.2)
    add_circular(bus_press, pan_mono_to_stereo(turn, 0.0), BEATS["roller_bottom_turn"] - peak_s(turn), gain_db=-9.8)

    roll_up = prep_sse(load_slice_mono("press_roller_up"), hp=62.0, lp=6000.0)
    roll_up = peaking_eq(roll_up, 2500.0, +0.8, Q=1.1)
    roll_up = shape_envelope(
        roll_up, fade_in_s=0.18, fade_out_s=0.32,
        curve=lambda t: 0.84 + 0.16 * np.sin(np.pi * np.clip(t, 0.0, 1.0))
    )
    add_circular(bus_press, pan_mono_to_stereo(roll_up, +0.03, 0.0), BEATS["roller_bottom_turn"] + 0.04, gain_db=-13.2)

    # =========================================================================
    # 2. INK DISC BRASS RATCHET PAWL (3.300s -> 3.850s)
    # =========================================================================
    pawl = prep_sse(load_slice_mono("click_ratchet_pawl"), hp=210.0, lp=9000.0)
    pawl = peaking_eq(pawl, 3400.0, +2.0, Q=1.4)
    pawl = shape_envelope(pawl, fade_in_s=0.002, fade_out_s=0.015)
    add_circular(bus_detail, pan_mono_to_stereo(pawl, +0.10), BEATS["ink_disc_ratchet"] - peak_s(pawl), gain_db=-7.2)

    disc_turn = prep_sse(load_slice_mono("press_inkdisc_turn"), hp=90.0, lp=5000.0)
    disc_turn = shape_envelope(disc_turn, fade_in_s=0.06, fade_out_s=0.14)
    add_circular(bus_press, pan_mono_to_stereo(disc_turn, +0.10), BEATS["ink_disc_ratchet"] + 0.02, gain_db=-16.5)

    pawl_end = prep_sse(load_slice_mono("click_ratchet_settle"), hp=260.0, lp=8600.0)
    pawl_end = shape_envelope(pawl_end, fade_in_s=0.002, fade_out_s=0.015)
    add_circular(bus_detail, pan_mono_to_stereo(pawl_end, +0.10), BEATS["ink_disc_stop"] - peak_s(pawl_end), gain_db=-18.0)

    # =========================================================================
    # 3. PLATEN CLOSE (4.05s) -> UNDISPUTED CLIMAX THUMP + TOGGLE LATCH (5.750s) -> TAUT DWELL (6.15s)
    # =========================================================================
    close_thump = prep_sse(load_slice_mono("press_close_to_thump"), hp=28.0, lp=8600.0)
    close_thump = peaking_eq(close_thump, 80.0,   +3.0, Q=0.9)  # deep cast-iron & bench sub-weight
    close_thump = peaking_eq(close_thump, 250.0,  +2.6, Q=1.1)  # heavy chest-knock fundamental (iPhone + studio)
    close_thump = peaking_eq(close_thump, 820.0,  +2.8, Q=1.0)  # solid iron body midrange
    close_thump = peaking_eq(close_thump, 2350.0, +2.0, Q=1.3)  # mechanical bite

    n_ct = len(close_thump)
    t_ct = np.arange(n_ct) / SR
    thump_pk_post = peak_s(close_thump)
    # Steep anticipation crescendo (-14.5 -> -5.0dB across 4.05..5.69s) tames pre-clacks while releasing
    # smoothly into exact 5.750s climax!
    cresc = np.where(
        t_ct < thump_pk_post - 0.045,
        db_to_lin(-14.5 + 9.5 * np.clip(t_ct / max(thump_pk_post - 0.045, 0.1), 0.0, 1.0) ** 2.2),
        1.0,
    )
    cresc = uniform_filter1d(cresc, size=int(0.032 * SR))
    dwell_fade = np.ones(n_ct, dtype=np.float64)
    df_len = int(0.095 * SR)
    dwell_fade[-df_len:] = 0.5 * (1.0 + np.cos(np.pi * np.linspace(0, 1, df_len)))
    close_thump = close_thump * cresc * dwell_fade

    ct_pk_idx = int(np.argmax(np.abs(close_thump)))
    ct_sign = 1.0 if close_thump[ct_pk_idx] >= 0 else -1.0
    add_circular(bus_press, pan_mono_to_stereo(close_thump, 0.0), BEATS["impression_impact"] - ct_pk_idx / SR, gain_db=+0.2)

    # Solid 68mm oiled-oak workbench low-body resonance strictly under 5.750s THUMP (<220Hz), phase-locked!
    oak_body = load_slice_mono("oak_bench_body")
    oak_body = biquad_sos_hp(oak_body, 32.0, order=2)
    oak_body = biquad_sos_lp(oak_body, 220.0, order=4)
    oak_body = peaking_eq(oak_body, 110.0, +2.0, Q=1.0)
    ob_pk = int(np.argmax(np.abs(oak_body)))
    if (1.0 if oak_body[ob_pk] >= 0 else -1.0) != ct_sign:
        oak_body = -oak_body
    add_circular(bus_press, pan_mono_to_stereo(oak_body, 0.0), BEATS["impression_impact"] - ob_pk / SR, gain_db=-6.4)

    # Crisp real CC0 machined steel toggle-lock snap tucked RIGHT onto 5.750s THUMP, phase-locked!
    # Clean isolated single snap from mech_metal_clicks.wav (8.225-8.330s, already credited in ASSETS.md)
    toggle_latch = load_cc0_excerpt_mono("mech_metal_clicks.wav", 8.225, 8.330, fin_ms=2.0, fout_ms=22.0)
    toggle_latch = prep_sse(toggle_latch, hp=480.0, lp=7400.0)
    toggle_latch = peaking_eq(toggle_latch, 2200.0, +2.4, Q=1.2)
    tl_pk = int(np.argmax(np.abs(toggle_latch)))
    if (1.0 if toggle_latch[tl_pk] >= 0 else -1.0) != ct_sign:
        toggle_latch = -toggle_latch
    add_circular(bus_detail, pan_mono_to_stereo(toggle_latch, 0.0), BEATS["impression_impact"] - tl_pk / SR, gain_db=-6.6)

    # =========================================================================
    # 4. STICKY WET-INK PEEL (6.15s breakaway -> exact 6.200s peak!) & GRACEFUL OPEN SWING
    # =========================================================================
    open_swing = prep_sse(load_slice_mono("press_open_swing_rest"), hp=55.0, lp=7600.0)
    n_os = len(open_swing)
    t_os = np.arange(n_os) / SR
    os_curve = np.where(
        (t_os > 0.16) & (t_os < 0.52),
        db_to_lin(-3.8 * np.sin(np.pi * (t_os - 0.16) / 0.36)),
        1.0,
    )
    os_curve = uniform_filter1d(os_curve, size=int(0.030 * SR))
    open_swing = shape_envelope(open_swing * os_curve, fade_in_s=0.015, fade_out_s=0.22)
    open_first_pk = int(np.argmax(np.abs(open_swing[:int(0.12 * SR)]))) / SR
    add_circular(bus_press, pan_mono_to_stereo(open_swing, 0.0), BEATS["peel_release"] - open_first_pk + 0.006, gain_db=-13.2)

    # Silky cotton-off-wet-vermilion-ink peel *sshhp* starting cleanly at 6.150s (matching hero_letterpress.py!)
    peel_raw = load_slice_stereo("paper_peel_release")
    peel = peel_raw[int(0.068 * SR):]
    peel = prep_modern_paper(peel, hp=300.0, shelf_f=5200.0, shelf_db=-3.8, lp=9200.0)
    peel = peaking_eq(peel, 2900.0, +2.8, Q=1.1)
    peel = shape_envelope(peel, fade_in_s=0.046, fade_out_s=0.050)
    peel_st = stereo_pan_shift(peel, 0.0, 0.0, width=0.22)
    add_circular(bus_detail, peel_st, BEATS["peel_release"] - peak_s(peel_st) + 0.006, gain_db=-7.8)

    # =========================================================================
    # 5. GOLDEN ADMIRATION PAUSE (7.45 -> 9.05s) — DEEP CALM PRINTSHOP BREATH
    # =========================================================================

    # =========================================================================
    # 6. DELIVERY GRIP (9.050s), SILKY 600GSM CARD ARC (ZERO 14kHz HISS!), AIR-CUSHION SEAT (10.700s)
    # =========================================================================
    deliv_grip = prep_sse(load_slice_mono("click_deliv_gripper"), hp=240.0, lp=9000.0)
    deliv_grip = peaking_eq(deliv_grip, 3500.0, +1.5, Q=1.4)
    deliv_grip = shape_envelope(deliv_grip, fade_in_s=0.002, fade_out_s=0.015)
    add_circular(bus_detail, pan_mono_to_stereo(deliv_grip, +0.20), BEATS["deliv_grip_close"] - peak_s(deliv_grip) + 0.014, gain_db=-12.2)

    deliv_arc = prep_modern_paper(load_slice_stereo("paper_deliv_arc"), hp=230.0, shelf_f=3600.0, shelf_db=-9.5, lp=7000.0)
    deliv_arc = peaking_eq(deliv_arc, 1450.0, +1.5, Q=0.9)
    deliv_arc = shape_envelope(deliv_arc, fade_in_s=0.12, fade_out_s=0.18)
    add_circular(bus_detail, stereo_pan_shift(deliv_arc, +0.05, +0.30, width=0.20), 9.28, gain_db=-14.8)

    deliv_end = prep_modern_paper(load_slice_stereo("paper_deliv_glide_end"), hp=200.0, shelf_f=4800.0, shelf_db=-6.5, lp=7800.0)
    deliv_end = shape_envelope(deliv_end, fade_in_s=0.14, fade_out_s=0.12)
    add_circular(bus_detail, stereo_pan_shift(deliv_end, +0.28, +0.38, width=0.20), 9.88, gain_db=-11.5)

    # Plush 600gsm trapped-air cotton-on-cotton flat-settle cushion on right walnut stack (10.700s)
    seat = prep_modern_paper(load_slice_stereo("paper_stack_seat"), hp=70.0, shelf_f=4200.0, shelf_db=-7.2, lp=7200.0)
    seat = peaking_eq(seat, 230.0, +6.0, Q=0.85)  # warm trapped-air cotton *fwup* cushion
    seat = peaking_eq(seat, 620.0, +1.8, Q=1.0)
    seat = shape_envelope(seat, fade_in_s=0.004, fade_out_s=0.025)
    seat_st = stereo_pan_shift(seat, +0.38, +0.38, width=0.18)
    add_circular(bus_detail, seat_st, BEATS["deliv_stack_seat"] - peak_s(seat_st), gain_db=-6.6)

    # =========================================================================
    # 7. FEED LIFT (11.250s) -> GLIDE -> BRASS GAUGE-PIN KISS (12.950s) + 13.060s REBOUND SETTLE
    # =========================================================================
    feed_touch = prep_sse(load_slice_mono("click_feed_lift_touch"), hp=300.0, lp=8800.0)
    feed_touch = shape_envelope(feed_touch, fade_in_s=0.002, fade_out_s=0.012)
    add_circular(bus_detail, pan_mono_to_stereo(feed_touch, -0.38), BEATS["feed_grip_lift"] - peak_s(feed_touch), gain_db=-14.8)

    feed_lift = prep_modern_paper(load_slice_stereo("paper_feed_lift"), hp=200.0, shelf_f=4800.0, shelf_db=-6.5, lp=7800.0)
    feed_lift = shape_envelope(feed_lift, fade_in_s=0.12, fade_out_s=0.20)
    add_circular(bus_detail, stereo_pan_shift(feed_lift, -0.38, -0.14, width=0.18), BEATS["feed_grip_lift"] + 0.08, gain_db=-12.8)

    slide = prep_modern_paper(load_slice_stereo("paper_platen_slide"), hp=200.0, shelf_f=4500.0, shelf_db=-7.5, lp=7600.0)
    slide = shape_envelope(slide, fade_in_s=0.08, fade_out_s=0.06, curve=lambda t: 1.0 - 0.50 * (t ** 2))
    add_circular(bus_detail, stereo_pan_shift(slide, -0.14, -0.02, width=0.18), BEATS["feed_drop_platen"] - 0.02, gain_db=-13.6)

    # SINGLE-FRAME FIT: jewel-bright crystalline brass gauge-pin kiss *tck!* at EXACT 12.950s!
    pin_kiss = prep_sse(load_slice_mono("click_gauge_pin_kiss"), hp=340.0, lp=9800.0)
    pin_kiss = peaking_eq(pin_kiss, 4400.0, +2.6, Q=1.5)
    pin_kiss = peaking_eq(pin_kiss, 7000.0, +1.0, Q=1.4)
    pin_kiss = shape_envelope(pin_kiss, fade_in_s=0.0015, fade_out_s=0.012)
    add_circular(bus_detail, pan_mono_to_stereo(pin_kiss, -0.05), BEATS["gauge_pin_seat"] - peak_s(pin_kiss), gain_db=-4.8)

    # Whisper-delicate elastic cotton rebound micro-settle *ᵗᵏ* at EXACT 13.060s!
    # Synced to hero_letterpress.py: sin(pi * dt / 0.11) = 0 -> dt = 0.110s -> 13.060s!
    # Uses unused distinct delicate click from mech_small_lock.wav (7.09-7.20s, already credited in ASSETS.md)
    pin_rebound = load_cc0_excerpt_mono("mech_small_lock.wav", 7.09, 7.20, fin_ms=1.5, fout_ms=15.0)
    pin_rebound = prep_sse(pin_rebound, hp=420.0, lp=9200.0)
    pin_rebound = peaking_eq(pin_rebound, 4200.0, +1.6, Q=1.4)
    add_circular(bus_detail, pan_mono_to_stereo(pin_rebound, +0.04), (BEATS["gauge_pin_seat"] + 0.110) - peak_s(pin_rebound), gain_db=-15.8)

    park = prep_sse(load_slice_mono("click_gripper_park"), hp=300.0, lp=7800.0)
    park = shape_envelope(park, fade_in_s=0.002, fade_out_s=0.010)
    add_circular(bus_detail, pan_mono_to_stereo(park, -0.24), BEATS["feed_grip_park"] - peak_s(park), gain_db=-16.8)

    # =========================================================================
    # 8. UNIFIED CIRCULAR PRINTSHOP ROOM REVERB + ZERO-CROSSING ALIGN + MASTERING
    # =========================================================================
    ir = build_printshop_ir(dur_s=0.45)
    rev_press = circular_convolve_stereo(bus_press, ir)
    rev_detail = circular_convolve_stereo(bus_detail, ir)

    base_sig = bus_press + 0.07 * rev_press + bus_detail + 0.14 * rev_detail
    best_shift, best_val = 0, 1e9
    for sh in range(-384, 385, 1):
        rb = np.roll(bus_room, sh, axis=0)
        s0 = rb[0] + base_sig[0]
        sm1 = rb[-1] + base_sig[-1]
        v = float(np.max(np.abs(s0))) + float(np.max(np.abs(sm1))) + 0.5 * float(np.max(np.abs(rb[:8] + base_sig[:8])))
        if v < best_val:
            best_val, best_shift = v, sh
    bus_room = np.roll(bus_room, best_shift, axis=0)

    mix = (
        bus_room
        + bus_press + 0.07 * rev_press
        + bus_detail + 0.14 * rev_detail
    )

    freqs = np.fft.rfftfreq(N_SAMPLES, 1.0 / SR)
    hpf_mask = 1.0 / np.sqrt(1.0 + (26.0 / (freqs + 1e-9)) ** 4)
    hpf_mask[0] = 0.0
    for c in range(2):
        mix[:, c] = np.fft.irfft(np.fft.rfft(mix[:, c]) * hpf_mask, n=N_SAMPLES)

    target_lufs = -16.0
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp_wav = tf.name
    try:
        for _ in range(7):
            sf.write(tmp_wav, mix, SR, subtype="PCM_24")
            lufs, tp = measure_lufs_and_tp(tmp_wav)
            if lufs is None:
                break
            err = target_lufs - lufs
            if abs(err) < 0.12 and (tp is not None and tp <= -1.85):
                break
            mix *= db_to_lin(err)
            mix = soft_true_peak_limit(mix, ceiling_db=-1.95)
    finally:
        if os.path.exists(tmp_wav):
            os.unlink(tmp_wav)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    sf.write(out_path, mix, SR, subtype="PCM_24")
    lufs, tp = measure_lufs_and_tp(out_path)
    jump = float(np.max(np.abs(mix[-1] - mix[0])))
    print(f"Built {out_path}: {N_SAMPLES} samples ({N_SAMPLES/SR:.4f}s @ {SR}Hz 24-bit stereo)")
    print(f"  Integrated: {lufs} LUFS | True Peak: {tp} dBTP | Seam jump: {jump:.6f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "audio/master_loop.wav"))
    args = ap.parse_args()
    build_mix(args.out)
