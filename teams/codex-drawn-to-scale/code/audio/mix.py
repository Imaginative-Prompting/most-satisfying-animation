"""Assemble Drawn to Scale from real recordings, aligned at 48 kHz and 30 fps."""
import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d
from scipy.signal import butter, resample_poly, sosfilt, sosfiltfilt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SR = 48_000
FPS = 30
DURATION = 12
LENGTH = DURATION * SR
FRAME_SAMPLES = SR // FPS
SOURCES = HERE / 'sources'
TAPE = '467207-thunderquads.mp3'
DRAW = '495668-aunrea.mp3'
PAPER = '650360-ches-bar.mp3'
ROOM = '744447-callmethefoo.mp3'


def gain(db):
    return 10 ** (db / 20)


def rms_level(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-15)


def decode(name, start, end):
    cmd = ['ffmpeg', '-v', 'error', '-i', str(SOURCES / name), '-ss', str(start),
           '-t', str(end - start), '-ar', str(SR), '-ac', '2', '-f', 'f32le', '-']
    return np.frombuffer(subprocess.check_output(cmd), '<f4').reshape(-1, 2).astype(float)


def fade(x, attack, release):
    x = x.copy()
    for reverse, seconds in [(False, attack), (True, release)]:
        n = min(round(seconds * SR), len(x))
        if n == 0:
            continue
        shape = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n)))[:, None]
        if reverse:
            x[-n:] *= shape[::-1]
        else:
            x[:n] *= shape
    return x


def near(x, bias=0.055):
    # The mouth of the tape is a compact source in both camera framings.
    mid = x.mean(axis=1)
    side = (x[:, 0] - x[:, 1]) * 0.17
    return np.column_stack(((mid + side) * (1 - bias), (mid - side) * (1 + bias)))


def fit_rms(x, db):
    return x * gain(db - rms_level(x))


def join_recordings(ranges, overlap=0.095):
    n = round(overlap * SR)
    result = near(decode(*ranges[0]))
    result = fit_rms(result, -25.0)
    angle = np.linspace(0, np.pi / 2, n)[:, None]
    for spec in ranges[1:]:
        next_clip = fit_rms(near(decode(*spec)), -25.0)
        transition = result[-n:] * np.cos(angle) + next_clip[:n] * np.sin(angle)
        result = np.vstack([result[:-n], transition, next_clip[n:]])
    return result


def place(loop, clip, sample):
    # A stroke beginning before the end goes across the boundary sample-for-sample.
    start = sample % len(loop)
    first = min(len(clip), len(loop) - start)
    loop[start:start + first] += clip[:first]
    if first < len(clip):
        loop[:len(clip) - first] += clip[first:]


def frame(number):
    return (number - 1) * FRAME_SAMPLES


def room_loop():
    # The room's crossfade is 3 seconds away from the file boundary.
    cross = round(1.2 * SR)
    source = decode(ROOM, 31, 31 + DURATION + cross / SR)
    window = np.linspace(0, np.pi / 2, cross)[:, None]
    transition = source[-cross:] * np.cos(window) + source[:cross] * np.sin(window)
    cycle = np.vstack((transition, source[cross:LENGTH]))
    return fit_rms(np.roll(cycle, 3 * SR, axis=0), -39.5)


def rough_edit():
    loop = room_loop()
    first_len = frame(45) + LENGTH - frame(309)
    phrase_one = join_recordings([
        (DRAW, 8.31, 9.07), (DRAW, 16.19, 16.89),
        (TAPE, 4.67, 5.69), (DRAW, 17.90, 18.65), (TAPE, 9.70, 10.12),
    ])
    phrase_one = fade(phrase_one[:first_len], 0.19, 0.24)
    place(loop, phrase_one, frame(309))

    second_len = frame(116) - frame(54)
    phrase_two = join_recordings([
        (TAPE, 0.54, 1.42), (DRAW, 22.53, 23.02), (TAPE, 4.72, 5.69),
    ])
    place(loop, fade(phrase_two[:second_len], 0.18, 0.28) * gain(-0.5), frame(54))

    guided_len = frame(186) - frame(155)
    guided = fade(near(decode(DRAW, 10.42, 11.46))[:guided_len], 0.18, 0.13)
    place(loop, fit_rms(guided, -28.0), frame(155))

    original_peak = 11.51975
    release = near(decode(TAPE, 10.750, 12.13))
    destination = frame(209) + round(0.003 * SR) - round((original_peak - 10.750) * SR)
    place(loop, fade(release, 0.008, 0.05) * gain(1), destination)

    point = near(decode(PAPER, 0.060, 0.162))
    place(loop, fit_rms(fade(point, 0.002, 0.043), -36.0), frame(286))
    return loop



def window_room():
    # Distant outside sound gives the open studio window a position in the room.
    cross = round(1.4 * SR)
    source = decode('129442-jmbphilmes.mp3', 468, 468 + DURATION + cross / SR)
    source = sosfiltfilt(butter(2, 42, fs=SR, btype='highpass', output='sos'), source, axis=0)
    angle = np.linspace(0, np.pi / 2, cross)[:, None]
    join = source[-cross:] * np.cos(angle) + source[:cross] * np.sin(angle)
    return fit_rms(np.roll(np.vstack((join, source[cross:LENGTH])), 3 * SR, axis=0), -44)


def stroke_speed(phase, warp=0):
    # The derivative of Blender's quintic ease, relative to its original peak.
    location = phase + warp * np.sin(np.pi * phase)
    change = 1 + warp * np.pi * np.cos(np.pi * phase)
    return 16 * location ** 2 * (1 - location) ** 2 * change


def close_presence(clip, start_sample):
    # Only direct instrument sound follows this ride. The diffuse room stays put.
    time = (np.arange(len(clip)) + start_sample) / SR
    levels = np.interp(time, [3.8, 5.13, 6.17, 6.94, 7.40, 8.0],
                       [0, .42, .60, 1.15, 1.0, 0])
    return clip * gain(levels)[:, None]


def under_tension(clip, length, target_db, gentler=False, warp=0, distance_ratio=1):
    # Level the fader over long phrases while keeping the sound of individual teeth
    # and the steel's fine chatter. The amplitude follows the animation's travel.
    clip = clip[:length].copy()
    if len(clip) != length:
        raise ValueError('A steel passage ends before its moving blade.')
    block = 40
    padded = np.pad(clip, ((0, (-len(clip)) % block), (0, 0)), mode='edge')
    power = np.mean(padded.reshape(-1, block, 2) ** 2, axis=(1, 2))
    wide = gaussian_filter1d(power, 65, mode='nearest')
    original_db = 10 * np.log10(wide + 1e-14)
    amount, limit = (.76, 6.5) if gentler else (.58, 5)
    correction = np.clip((-25.0 - original_db) * amount, -limit, limit)
    interpolated = np.interp(np.arange(len(clip)), (np.arange(len(wide)) + .5) * block, correction)
    clip *= gain(interpolated)[:, None]
    u = np.linspace(0, 1, len(clip))
    exponent = .62 if gentler else .52
    speed = (stroke_speed(u, warp) * distance_ratio) ** exponent
    if gentler:
        upper = sosfilt(butter(1, 5800, fs=SR, btype='highpass', output='sos'), clip, axis=0)
        clip += (gain(-1.65) - 1) * upper
    clip = fit_rms(clip, target_db) * speed[:, None]
    return clip


def refined_edit(gentler=False, native_passages=False, measured=False):
    loop = window_room()

    first_ranges = [
        (DRAW, 0.85, 1.52), (DRAW, 6.32, 6.98), (DRAW, 8.33, 9.08),
        (DRAW, 16.19, 16.92), (DRAW, 17.90, 18.63), (DRAW, 22.55, 22.94),
    ]
    if native_passages:
        first_ranges = [first_ranges[i] for i in (4, 5, 1, 2, 0, 3)]
    first = join_recordings(first_ranges, overlap=.10)
    first_length = LENGTH - frame(309) + frame(45)
    first = under_tension(first, first_length, -25.5, gentler,
                          warp=.115 if measured else 0,
                          distance_ratio=.61 / .468 if measured else 1)
    place(loop, first, frame(309))

    if native_passages:
        # These cuts join the middle of each movement. The recording's quiet
        # starts and stops belong at the two ends of the pictured stroke.
        second = join_recordings([
            (TAPE, 9.33, 10.00), (TAPE, 4.70, 5.46),
            (TAPE, .545, 1.25), (DRAW, 14.73, 15.20),
        ], overlap=.11)
    else:
        second = join_recordings([
            (TAPE, 4.605, 5.67), (TAPE, .575, 1.395), (TAPE, 9.45, 10.145),
        ], overlap=.12)
    second = under_tension(second, frame(116) - frame(49), -23.5, gentler,
                           distance_ratio=.39 / .532 if measured else 1)
    place(loop, second, frame(49))

    guided = near(decode(DRAW, 10.42, 11.47))[:frame(186) - frame(155)]
    guide_position = np.linspace(0, 1, len(guided))
    guide_speed = (16 * guide_position ** 2 * (1 - guide_position) ** 2) ** .48
    guided = fit_rms(guided, -30.5) * guide_speed[:, None]
    place(loop, close_presence(guided, frame(155)) if measured else guided, frame(155))

    native_peak = 11.51975
    release_start = 10.750
    release = near(decode(TAPE, release_start, 12.13))
    # The first discrete crest precedes the waveform maximum by about eleven ms.
    target_peak = frame(209) + round(.0115 * SR)
    destination = target_peak - round((native_peak - release_start) * SR)
    position = np.arange(len(release)) / SR + release_start
    strike_gain = -1.0 if gentler else 1.5
    spring_gain = np.interp(position, [release_start, 11.40, 11.485, 12.13], [4.5, 4.5, strike_gain, strike_gain])
    release = fade(release, .006, .045) * gain(spring_gain)[:, None]
    place(loop, close_presence(release, destination) if measured else release, destination)

    # A light, separate point touch at the start of a drawn circle on paper.
    point = near(decode(PAPER, .899, .962))
    place(loop, fit_rms(fade(point, .002, .026), -34.0), frame(286))
    return loop


def limit_peaks(x, ceiling=-2.4):
    # Millisecond gain envelope, linked in stereo, with a two-millisecond lookahead.
    step = 24
    oversampled = resample_poly(x, 4, 1, axis=0, window=('kaiser', 8), padtype='wrap')
    blocks = np.max(np.abs(oversampled.reshape(-1, step * 4, 2)), axis=(1, 2))
    attenuation = np.maximum(0, 20 * np.log10(blocks + 1e-12) - ceiling)
    envelope = np.maximum.reduce((attenuation, np.roll(attenuation, 1), np.roll(attenuation, -1)))
    for offset in range(1, 9):
        envelope = np.maximum(envelope, np.roll(attenuation, -offset) * (1 - offset / 9))
    for offset in range(1, 137):
        envelope = np.maximum(envelope, np.roll(attenuation, offset) * np.exp(-offset / 31))
    # Interpolate without moving the audio samples.
    knots = np.arange(len(blocks) + 1) * step
    samples = np.arange(len(x))
    smooth = np.interp(samples, knots, np.r_[envelope, envelope[0]])
    result = x * gain(-smooth)[:, None]
    # Rescale the whole programme only if an inter-block peak escaped the envelope.
    return result * min(1.0, gain(ceiling) / np.max(np.abs(result)))


def measure(x):
    cmd = ['ffmpeg', '-hide_banner', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-',
           '-af', 'loudnorm=I=-16:TP=-1.7:LRA=11:print_format=json', '-f', 'null', '-']
    process = subprocess.run(cmd, input=x.astype('<f4').tobytes(), capture_output=True, check=True)
    result = re.search(r'\{\s*"input_i".*?\}', process.stderr.decode(), re.S)
    return json.loads(result.group(0))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', choices=['rough', 'refined', 'gentle', 'native', 'measured'], default='measured')
    parser.add_argument('--output', type=Path, default=ROOT / 'loop.wav')
    args = parser.parse_args()
    if args.version == 'rough':
        mix = rough_edit()
    else:
        mix = refined_edit(gentler=args.version in ('gentle', 'native', 'measured'),
                           native_passages=args.version in ('native', 'measured'),
                           measured=args.version == 'measured')
    pre = measure(mix)
    boost = -16.15 - float(pre['input_i'])
    for _ in range(6):
        mastered = limit_peaks(mix * gain(boost))
        stats = measure(mastered)
        error = -16.15 - float(stats['input_i'])
        if abs(error) < 0.08:
            break
        boost += error
    sf.write(args.output, mastered, SR, subtype='PCM_24')
    print(json.dumps({'seconds': len(mastered) / SR, 'channels': 2, 'unmastered': pre,
                      'master_gain_dB': boost, 'master': stats, 'path': str(args.output)}, indent=2))


if __name__ == '__main__':
    main()
