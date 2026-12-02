#!/usr/bin/env python3
"""
Comprehensive silent audio & post-encode MP4 QA verification suite for "First Impression".
NEVER plays sound out loud.

Checks:
  1. Stream metadata & video/audio duration lock (ffprobe)
  2. Post-decode EBU R128 loudness (-16.0 LUFS target), True Peak (< -1.5 dBTP), LRA
  3. 2x-looped seam continuity under BOTH:
       (a) Raw ffmpeg concat ([0:a][1:a]concat) — catches AAC trailing zero-padding dropouts!
       (b) Exact 14.000s NLE/YouTube edit-list trim (atrim=0:14) — catches MDCT clicks!
  4. Stereo balance, L/R phase correlation, and spatial imaging (Feed=Left, Press=Center, Delivery=Right)
  5. Per-beat transient timing alignment against modules/spec.py BEATS (ms & 30/60fps frame error)
  6. Optional zoomed 2x-seam spectrogram PNG & full-loop spectrogram PNG export.

Usage:
  # Verify an already-muxed MP4 directly:
  python3 audio/verify_audio_full.py loop-16x9.mp4 --plot-dir audio/analysis/

  # Verify a WAV + automatically test-mux it via audio/mux_seamless_mp4.py and audit the resulting MP4!
  python3 audio/verify_audio_full.py audio/rough_loop.wav --test-mp4 --plot-dir audio/analysis/
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import numpy as np
import soundfile as sf

ROOT = "/path/to/loop-run-4/gemini"
sys.path.insert(0, ROOT)
from modules.spec import LOOP_DURATION_S, BEATS

KEY_TRANSIENT_BEATS = [
    ("roller_bottom_turn", 0.0,  "C"),
    ("ink_disc_ratchet",   +0.1, "C/R"),
    ("ink_disc_stop",      +0.1, "C/R"),
    ("impression_impact",  0.0,  "C"),
    ("peel_release",       0.0,  "C"),
    ("deliv_grip_close",   +0.2, "R"),
    ("deliv_stack_seat",   +0.3, "R"),
    ("feed_grip_lift",     -0.3, "L"),
    ("gauge_pin_seat",     0.0,  "C"),
]


def measure_ebur128(path):
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    txt = res.stderr
    m_i = re.findall(r"I:\s+(-?\d+\.?\d*)\s+LUFS", txt)
    m_tp = re.findall(r"Peak:\s+(-?\d+\.?\d*)\s+dBFS", txt)
    m_lra = re.findall(r"LRA:\s+(\d+\.?\d*)\s+LU", txt)
    return (
        float(m_i[-1]) if m_i else None,
        float(m_tp[-1]) if m_tp else None,
        float(m_lra[-1]) if m_lra else None,
    )


def decode_wav(path, sr=48000):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp = tf.name
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", path, "-ac", "2", "-ar", str(sr), "-c:a", "pcm_s24le", tmp],
            check=True,
        )
        data, out_sr = sf.read(tmp)
        return out_sr, data.astype(np.float64)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def concat_2x(path, trimmed=False, sr=48000):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp = tf.name
    try:
        if trimmed:
            flt = (
                f"[0:a]atrim=0:{LOOP_DURATION_S},asetpts=PTS-STARTPTS[a0];"
                f"[1:a]atrim=0:{LOOP_DURATION_S},asetpts=PTS-STARTPTS[a1];"
                f"[a0][a1]concat=n=2:v=0:a=1[a]"
            )
        else:
            flt = "[0:a][1:a]concat=n=2:v=0:a=1[a]"
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", path, "-i", path,
                "-filter_complex", flt, "-map", "[a]",
                "-ac", "2", "-ar", str(sr), "-c:a", "pcm_s24le", tmp,
            ],
            check=True,
        )
        data, out_sr = sf.read(tmp)
        return out_sr, data.astype(np.float64)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def analyze_seam(arr, sr, boundary_idx):
    j = float(np.max(np.abs(arr[boundary_idx] - arr[boundary_idx - 1])))
    w5 = int(round(sr * 0.005))  # 5ms blocks to expose any AAC silence dropout
    rms_5ms = []
    for k in range(-6, 6):
        seg = arr[boundary_idx + k * w5:boundary_idx + (k + 1) * w5]
        rms_5ms.append(float(20.0 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12)))
    dip_db = min(rms_5ms) - float(np.median(rms_5ms))
    w50 = int(round(sr * 0.050))
    rms_pre = float(np.sqrt(np.mean(arr[boundary_idx - w50:boundary_idx] ** 2)))
    rms_post = float(np.sqrt(np.mean(arr[boundary_idx:boundary_idx + w50] ** 2)))
    rms_diff_db = float(20.0 * np.log10((rms_post + 1e-9) / (rms_pre + 1e-9)))
    return {
        "seam_jump": j,
        "min_5ms_dip_db": dip_db,
        "rms_50ms_diff_db": rms_diff_db,
        "rms_5ms_profile": [round(v, 1) for v in rms_5ms],
    }


def verify_file(path, label, plot_dir=None):
    print(f"\n==================== AUDIO QA: {label} ====================")
    print(f"File: {path}")
    # 1. ffprobe stream info
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(pr.stdout)
    streams = info.get("streams", [])
    v_dur = None
    a_dur = None
    for st in streams:
        ct = st.get("codec_type")
        dur = float(st.get("duration", info["format"].get("duration", 0)))
        if ct == "video":
            v_dur = dur
            print(f"  Video: {st.get('codec_name')} {st.get('width')}x{st.get('height')} dur={dur:.6f}s br={int(st.get('bit_rate', 0))//1000}kbps")
        elif ct == "audio":
            a_dur = dur
            print(f"  Audio: {st.get('codec_name')} {st.get('sample_rate')}Hz {st.get('channels')}ch dur={dur:.6f}s br={int(st.get('bit_rate', 0))//1000}kbps")

    # 2. EBU R128 loudness
    lufs, tp, lra = measure_ebur128(path)
    sr, data = decode_wav(path, sr=48000)
    dur_dec = len(data) / sr
    dc_offset = float(np.max(np.abs(np.mean(data, axis=0))))

    # Stereo correlation & overall L/R balance
    rms_l = float(np.sqrt(np.mean(data[:, 0] ** 2))) + 1e-12
    rms_r = float(np.sqrt(np.mean(data[:, 1] ** 2))) + 1e-12
    lr_diff_db = float(20.0 * np.log10(rms_r / rms_l))
    corr = float(np.corrcoef(data[:, 0], data[:, 1])[0, 1])

    print(f"  Loudness:  Integrated={lufs:.2f} LUFS (target -16.0) | TruePeak={tp:.2f} dBTP (limit <-1.5) | LRA={lra:.1f} LU")
    print(f"  Decoded:   {len(data)} samples ({dur_dec:.5f}s @ {sr}Hz) | DC={dc_offset:.6f} | L/R={lr_diff_db:+.2f}dB | PhaseCorr={corr:+.3f}")

    # 3. 2x-Looped Seam Continuity (Raw concat AND 14.000s elst-trim concat)
    _, d2_raw = concat_2x(path, trimmed=False, sr=sr)
    _, d2_trim = concat_2x(path, trimmed=True, sr=sr)
    s_raw = analyze_seam(d2_raw, sr, len(d2_raw) // 2)
    s_trim = analyze_seam(d2_trim, sr, len(d2_trim) // 2)

    print(f"  Seam 2x RAW : jump={s_raw['seam_jump']:.5f} | min_5ms_dip={s_raw['min_5ms_dip_db']:+.1f}dB | 50ms_diff={s_raw['rms_50ms_diff_db']:+.2f}dB")
    print(f"    5ms profile: {s_raw['rms_5ms_profile']}")
    print(f"  Seam 2x TRIM: jump={s_trim['seam_jump']:.5f} | min_5ms_dip={s_trim['min_5ms_dip_db']:+.1f}dB | 50ms_diff={s_trim['rms_50ms_diff_db']:+.2f}dB")

    # 4. Per-beat transient alignment & spatial pan check
    mono = data.mean(axis=1)
    print("\n  Beat Transient Alignment & Stereo Imaging:")
    worst_err_ms = 0.0
    for name, exp_pan, pan_lbl in KEY_TRANSIENT_BEATS:
        t = BEATS[name]
        i0 = int(max(0, (t - 0.045) * sr))
        i1 = int(min(len(mono), (t + 0.045) * sr))
        seg = mono[i0:i1]
        pk_i = i0 + int(np.argmax(np.abs(seg)))
        pk_t = pk_i / sr
        err_ms = (pk_t - t) * 1000.0
        worst_err_ms = max(worst_err_ms, abs(err_ms))
        pk_db = 20.0 * np.log10(abs(mono[pk_i]) + 1e-12)
        rl = float(np.sqrt(np.mean(data[i0:i1, 0] ** 2))) + 1e-12
        rr = float(np.sqrt(np.mean(data[i0:i1, 1] ** 2))) + 1e-12
        rl_db = 20.0 * np.log10(rr / rl)
        pan_ok = "OK"
        if pan_lbl == "R" and rl_db < 0.5:
            pan_ok = "PAN_CHECK"
        elif pan_lbl == "L" and rl_db > -0.5:
            pan_ok = "PAN_CHECK"
        print(f"    {name:20s} @ {t:5.2f}s | pk@{pk_t:6.3f}s ({err_ms:+5.1f}ms / {err_ms/16.67:+.2f}f@60) | pk={pk_db:5.1f}dB | R/L={rl_db:+5.1f}dB ({pan_lbl}:{pan_ok})")

    # 5. Studio vs iPhone-Speaker Translation Audit (220Hz-12kHz phone-speaker band!)
    from scipy import signal as sig
    sos_phone = sig.butter(4, [220.0 / (sr / 2.0), 12000.0 / (sr / 2.0)], btype="band", output="sos")
    phone = sig.sosfiltfilt(sos_phone, mono)
    def win_rms_pk(arr, t0, t1):
        s = arr[int(t0 * sr):int(t1 * sr)]
        return float(20 * np.log10(np.sqrt(np.mean(s ** 2)) + 1e-12)), float(20 * np.log10(np.max(np.abs(s)) + 1e-12))
    imp_f_r, imp_f_p = win_rms_pk(mono, 5.72, 5.95)
    imp_p_r, imp_p_p = win_rms_pk(phone, 5.72, 5.95)
    peel_p_r, peel_p_p = win_rms_pk(phone, 6.18, 6.40)
    pause_f_r, _ = win_rms_pk(mono, 7.60, 8.90)
    pin_p_r, pin_p_p = win_rms_pk(phone, 12.92, 13.02)
    print("\n  Studio vs iPhone-Speaker Translation (220Hz-12kHz):")
    print(f"    5.75s THUMP  : Full rms={imp_f_r:5.1f}dB pk={imp_f_p:5.1f}dB | Phone rms={imp_p_r:5.1f}dB pk={imp_p_p:5.1f}dB (punch retention: {imp_p_r - imp_f_r:+.1f}dB)")
    print(f"    6.20s PEEL   : Phone rms={peel_p_r:5.1f}dB pk={peel_p_p:5.1f}dB | 12.95s PIN KISS: Phone pk={pin_p_p:5.1f}dB")
    print(f"    7.6-8.9 PAUSE: Full rms={pause_f_r:5.1f}dB (Climax-to-Pause calm contrast: {imp_f_r - pause_f_r:+.1f}dB)")

    # Optional zoomed seam spectrogram export
    if plot_dir:
        os.makedirs(plot_dir, exist_ok=True)
        safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", label)
        seam_mid = len(d2_raw) // 2
        seg_s = d2_raw[seam_mid - int(1.5 * sr):seam_mid + int(1.5 * sr)]
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            sw = tf.name
        try:
            sf.write(sw, seg_s, sr, subtype="PCM_24")
            png_path = os.path.join(plot_dir, f"verify_seam_{safe}.png")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", sw,
                    "-lavfi", "showspectrumpic=s=1200x380:legend=1:scale=log:drange=100",
                    png_path,
                ],
                check=True,
            )
            print(f"  Seam spectrogram saved (seam @ 1.50s): {png_path}")
        finally:
            if os.path.exists(sw):
                os.unlink(sw)

    # Strict pass/fail gates
    fails = []
    if lufs is None or not (-17.5 <= lufs <= -14.5):
        fails.append(f"Integrated LUFS {lufs} outside [-17.5, -14.5]")
    if tp is None or tp > -1.5:
        fails.append(f"True Peak {tp} exceeds -1.5 dBTP")
    if s_raw["min_5ms_dip_db"] < -12.0:
        fails.append(f"RAW 2x seam has silence dropout ({s_raw['min_5ms_dip_db']:+.1f} dB)!")
    if s_trim["min_5ms_dip_db"] < -12.0:
        fails.append(f"TRIM 2x seam has silence dropout ({s_trim['min_5ms_dip_db']:+.1f} dB)!")
    if s_raw["seam_jump"] > 0.025:
        fails.append(f"RAW 2x seam jump {s_raw['seam_jump']:.5f} > 0.025")
    if s_trim["seam_jump"] > 0.025:
        fails.append(f"TRIM 2x seam jump {s_trim['seam_jump']:.5f} > 0.025")
    if abs(dur_dec - LOOP_DURATION_S) > 0.005:
        fails.append(f"Duration drift {dur_dec:.5f}s vs {LOOP_DURATION_S:.5f}s (> 5ms!)")
    if v_dur is not None and a_dur is not None and abs(v_dur - a_dur) > 0.005:
        fails.append(f"A/V duration mismatch: video={v_dur:.5f}s audio={a_dur:.5f}s")
    if worst_err_ms > 15.0:
        fails.append(f"Worst transient timing error {worst_err_ms:.1f}ms > 15ms")
    if corr < 0.3:
        fails.append(f"Stereo phase correlation too low ({corr:.3f})")

    if fails:
        print("\n  STATUS: FAIL")
        for fl in fails:
            print(f"    - {fl}")
        return False
    print("\n  STATUS: PASS (ALL GATES GREEN!)")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="Path to .wav or .mp4 file to verify")
    ap.add_argument("--test-mp4", action="store_true", help="If input is WAV, also test-mux seamless MP4 AAC-320k and verify post-encode!")
    ap.add_argument("--plot-dir", default=None, help="Directory to export zoomed 2x-seam spectrogram PNGs")
    args = ap.parse_args()

    ok = verify_file(args.input, os.path.basename(args.input), plot_dir=args.plot_dir)

    if args.test_mp4 and args.input.lower().endswith(".wav"):
        from audio.mux_seamless_mp4 import mux_seamless
        with tempfile.TemporaryDirectory() as td:
            blank = os.path.join(td, "blank_14s.mp4")
            muxed = os.path.join(td, "test_muxed_aac320k.mp4")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", f"color=c=black:s=320x180:r=30:d={LOOP_DURATION_S}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", blank,
                ],
                check=True,
            )
            mux_seamless(blank, args.input, muxed, bitrate="320k")
            ok_mp4 = verify_file(muxed, "post_encode_MP4_AAC320k", plot_dir=args.plot_dir)
            ok = ok and ok_mp4

    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
