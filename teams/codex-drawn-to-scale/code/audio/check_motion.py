"""Compare the measured tape and paper sounds with the animated action.

Pass one or more WAV, M4A or MP4 files. The Blender animation uses one-based
frames, and the two draws use fifth-order easing. No audio is played.
"""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.signal import butter, correlate, sosfilt
from scipy.stats import spearmanr

from mix import DRAW, FPS, FRAME_SAMPLES, LENGTH, SR, TAPE, decode, frame, near, stroke_speed


def db(value):
    return 20 * np.log10(np.maximum(np.abs(value), 1e-15))


def programme(path):
    args = ['ffmpeg', '-v', 'error', '-i', str(path), '-map', '0:a:0',
            '-ar', str(SR), '-ac', '2', '-f', 'f32le', '-']
    audio = np.frombuffer(subprocess.check_output(args), '<f4').reshape(-1, 2)
    if len(audio) < LENGTH:
        raise ValueError(f'{path} decoded to fewer than {LENGTH} samples.')
    # AAC decoders may include an unused tail from the final transform block.
    return audio[:LENGTH].astype(float)


def band(signal, lo, hi):
    return sosfilt(butter(3, [lo, hi], fs=SR, btype='bandpass', output='sos'), signal)


def frame_rms(signal):
    return np.sqrt(np.mean(signal.reshape(-1, FRAME_SAMPLES) ** 2, axis=1))


def draw_match(levels, start, frame_count, warp=0):
    index = (np.arange(frame_count) + start - 1) % (FPS * 12)
    phase = (np.arange(frame_count) + .5) / frame_count
    speed = stroke_speed(phase, warp)
    return float(spearmanr(levels[index], speed).statistic)


def run(path, native_anchor_ms, seam_source_seconds, measured=False):
    signal = programme(path)
    mono = signal.mean(axis=1)
    full = band(mono, 120, 15_000)
    phone = db(frame_rms(band(mono, 400, 5_000)))
    floor = np.median(phone[232:277])

    center = frame(209)
    samples_per_ms = SR // 1000
    nearby = full[center - 20 * samples_per_ms:center + 45 * samples_per_ms]
    rms_ms = np.sqrt(np.mean(nearby.reshape(-1, samples_per_ms) ** 2, axis=1))
    strike = np.flatnonzero(db(rms_ms) > -19)
    first_attack = int(strike[0]) - 20 if len(strike) else None

    # Compare the captured spring waveform to the delivered closure itself.
    raw = near(decode(TAPE, 10.750, 12.13)).mean(axis=1)
    raw_peak = round((11.51975 - 10.750) * SR)
    master_peak = center + round(native_anchor_ms * samples_per_ms)
    before = round(.012 * SR)
    after = round(.095 * SR)
    source_window = raw[raw_peak - before:raw_peak + after]
    master_window = mono[master_peak - before:master_peak + after]
    correlation = np.corrcoef(source_window, master_window)[0, 1]

    report = {
        'file': str(path),
        'tested_motion': '61/39 with early peak' if measured else '46.8/53.2',
        'draw_one_level_vs_speed_rank_correlation': round(draw_match(frame_rms(full), 309, 96, .115 if measured else 0), 4),
        'draw_two_level_vs_speed_rank_correlation': round(draw_match(frame_rms(full), 49, 67), 4),
        'first_strike_millisecond_past_frame_209_at_minus_19_dbfs': first_attack,
        'source_to_picture_closure_waveform_correlation': round(float(correlation), 4),
        '400_to_5000_hz_closure_above_room_db': round(float(phone[208] - floor), 2),
        '400_to_5000_hz_paper_contact_above_room_db': round(float(phone[285] - floor), 2),
        '400_to_5000_hz_room_dbfs': round(float(floor), 2),
    }
    if seam_source_seconds is not None:
        # The C edit divides this genuine take at the film boundary. Compare both
        # sides together with the corresponding continuous 200 ms of original tape.
        native_seam = decode(DRAW, seam_source_seconds - .1, seam_source_seconds + .1).mean(axis=1)
        half = SR // 10
        wrapped = np.r_[mono[-half:], mono[:half]]
        alignment = correlate(wrapped, native_seam, mode='full', method='fft')
        lag = int(np.argmax(alignment) - (len(native_seam) - 1))
        report['seam_source_seconds_in_aunrea_recording'] = round(seam_source_seconds, 8)
        report['seam_lag_from_continuous_original_samples'] = lag
        report['seam_waveform_correlation_to_continuous_original'] = round(float(np.corrcoef(wrapped, native_seam)[0, 1]), 4)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', nargs='+', type=Path)
    parser.add_argument('--native-peak-ms', type=float, default=11.5,
                        help='The mapped native maximum falls this far inside frame 209.')
    parser.add_argument('--seam-source-seconds', type=float, default=None,
                        help='For the final edit, supply 8.583333333 for the continuous original tape at the file boundary.')
    stroke = parser.add_mutually_exclusive_group()
    stroke.add_argument('--measured', dest='measured', action='store_true',
                        help='Check the final 61/39 stroke with its earlier speed peak (default).')
    stroke.add_argument('--original-stroke', dest='measured', action='store_false',
                        help='Check the earlier 46.8/53.2 stroke.')
    parser.set_defaults(measured=True)
    args = parser.parse_args()
    print(json.dumps([run(path, args.native_peak_ms, args.seam_source_seconds, args.measured) for path in args.files], indent=2))
