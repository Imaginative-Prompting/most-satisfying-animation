#!/usr/bin/env python3
"""
Silent audio verification tool (NEVER plays audio out loud).
Measures:
  - Duration, sample rate, channels
  - Integrated LUFS & True Peak (dBTP) via ffmpeg ebur128
  - Loop seam boundary check (end-to-start click/discontinuity analysis)
  - Optional waveform + spectrogram PNG export for visual inspection

Usage:
  python3 scripts/check_audio.py loop.wav [--plot progress/audio-check.png]
  python3 scripts/check_audio.py loop-16x9.mp4
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import wave
import numpy as np


def measure_ebur128(path):
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", path,
        "-filter_complex", "ebur128=peak=true", "-f", "null", "-"
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    txt = res.stderr
    lufs = None
    tp = None
    lra = None
    m_i = re.findall(r"I:\s+(-?\d+\.?\d*)\s+LUFS", txt)
    if m_i:
        lufs = float(m_i[-1])
    m_tp = re.findall(r"Peak:\s+(-?\d+\.?\d*)\s+dBFS", txt)
    if m_tp:
        tp = float(m_tp[-1])
    m_lra = re.findall(r"LRA:\s+(\d+\.?\d*)\s+LU", txt)
    if m_lra:
        lra = float(m_lra[-1])
    return lufs, tp, lra


def decode_to_float_pcm(path):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", path, "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", tmp_path],
            check=True,
        )
        with wave.open(tmp_path, "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            n = wf.getnframes()
            raw = wf.readframes(n)
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        data = data.reshape(-1, ch)
        return sr, data
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("path")
    p.add_argument("--plot", help="Optional PNG path for spectrogram")
    args = p.parse_args()

    lufs, tp, lra = measure_ebur128(args.path)
    sr, data = decode_to_float_pcm(args.path)
    dur = len(data) / sr

    # Seam continuity: compare last sample to first sample & last 50ms RMS vs first 50ms RMS
    jump = float(np.max(np.abs(data[-1] - data[0])))
    win = int(sr * 0.05)
    rms_start = float(np.sqrt(np.mean(data[:win] ** 2)))
    rms_end = float(np.sqrt(np.mean(data[-win:] ** 2)))
    rms_ratio_db = 20.0 * np.log10((rms_end + 1e-7) / (rms_start + 1e-7))

    print(f"File:       {args.path}")
    print(f"Duration:   {dur:.4f} s  ({len(data)} samples @ {sr} Hz, {data.shape[1]} ch)")
    print(f"Integrated: {lufs} LUFS  (target ~ -16.0 LUFS)")
    print(f"True Peak:  {tp} dBTP    (limit < -1.5 dBTP)")
    print(f"LRA:        {lra} LU")
    print(f"Seam jump:  {jump:.5f} (max abs sample diff end->start; <0.01 is click-free)")
    print(f"Seam RMS:   start={rms_start:.5f}, end={rms_end:.5f} ({rms_ratio_db:+.2f} dB diff)")

    if args.plot:
        os.makedirs(os.path.dirname(os.path.abspath(args.plot)), exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", args.path,
            "-lavfi", "showspectrumpic=s=1600x600:legend=1:scale=log", args.plot
        ], check=True)
        print(f"Spectrogram saved: {args.plot}")

    ok = True
    if lufs is not None and not (-18.0 <= lufs <= -14.0):
        print("WARN: Integrated loudness outside [-18, -14] LUFS!")
        ok = False
    if tp is not None and tp > -1.5:
        print("WARN: True peak exceeds -1.5 dBTP!")
        ok = False
    if jump > 0.02:
        print("WARN: Potential click at loop seam!")
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
