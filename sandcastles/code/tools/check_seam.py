#!/usr/bin/env python3
"""Measure the decoded presentation, including the last-to-first picture and audio.

    python3 tools/check_seam.py loop-16x9.mp4 --audio loop.wav
    python3 tools/check_seam.py candidate-16x9.mp4 --fps 60 --audio loop.wav

The contact at frame zero can be louder than the preceding frame. Sample-step
comparisons use the local waveform and the PCM master to distinguish that contact
from a new click, delay or cropped transient introduced by encoding.

At each video keyframe, the checker compares the native RGB step with the mean
of the five preceding and five following steps, wrapping around frame zero.
A deviation greater than 15 percent produces a hard warning and exit status 2.
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.signal import correlate, correlation_lags

from encode import ROOT, probe, seconds


def audio_decode(path):
    buffer = subprocess.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path),
                                      '-map', '0:a:0', '-ar', '48000', '-ac', '2',
                                      '-c:a', 'pcm_f32le', '-f', 'f32le', 'pipe:1'])
    return np.frombuffer(buffer, dtype='<f4').reshape(-1, 2)


def measure_loudness(samples):
    run = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-f', 'f32le', '-ar', '48000', '-ac', '2',
                          '-i', 'pipe:0', '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json',
                          '-f', 'null', '-'], input=samples.astype('<f4').tobytes(),
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True)
    log = run.stderr.decode()
    values = json.loads(log[log.rindex('{'):log.rindex('}')+1])
    return float(values['input_i']), float(values['input_tp'])


def align(reference, decoded):
    # High-pass cheaply so wind/DC cannot force an ambiguous maximum.
    x = np.diff(reference.mean(axis=1), prepend=0)
    y = np.diff(decoded.mean(axis=1), prepend=0)
    if min(np.linalg.norm(x), np.linalg.norm(y)) < 1e-7:
        return {'offset_samples': None, 'correlation': None}
    lag = correlation_lags(len(y), len(x))
    corr = correlate(y, x, method='fft')
    near = np.abs(lag) <= 2048
    i = np.argmax(corr[near])
    return {'offset_samples': int(lag[near][i]),
            'correlation': round(float(corr[near][i] / (np.linalg.norm(x)*np.linalg.norm(y))), 4)}


def db_abs(x):
    return round(float(20*np.log10(max(1e-12, float(np.max(np.abs(x)))))), 2)


def inspect_audio(path, track, duration, reference):
    expected = int(duration * 48000)
    raw = audio_decode(path)
    if len(raw) < expected or seconds(track) != duration:
        raise ValueError('decoded audio does not cover the declared presentation interval')
    samples = raw[:expected]  # AAC-LC emits complete 1024-sample packets, including the final packet padding.
    lufs, peak = measure_loudness(samples)
    seam = samples[0] - samples[-1]
    nearby = np.diff(np.concatenate([samples[-960:], samples[:960]]), axis=0)
    report = dict(presented_samples=expected, trailing_decoder_padding=len(raw)-expected,
                  integrated_lufs=lufs, true_peak_dbtp=peak,
                  seam_step_dbfs=db_abs(seam), local_p99_step_dbfs=db_abs(np.percentile(np.abs(nearby), 99)))
    warnings = []
    if len(raw) != expected:
        warnings.append(f'A raw decoder presents {len(raw)-expected} trailing samples after the loop.')
    if not (-17 <= lufs <= -15) or peak >= -1.5:
        warnings.append('Decoded audio falls outside the loudness/true-peak target.')
    if report['seam_step_dbfs'] > max(-42,report['local_p99_step_dbfs']+6):
        warnings.append('The sample step across the loop is unusually large relative to the surrounding recording.')
    if reference:
        master = audio_decode(reference)
        if len(master) != expected:
            raise ValueError('PCM reference has the wrong sample count')
        report['master_seam_step_dbfs'] = db_abs(master[0] - master[-1])
        report['added_seam_step_dbfs'] = db_abs(seam - (master[0]-master[-1]))
        if report['added_seam_step_dbfs'] > max(-42, report['local_p99_step_dbfs'] + 3):
            warnings.append('The encoder introduced an unusually large sample step at the wrap.')
        report['start_alignment'] = align(master[:24000], samples[:24000])
        report['end_alignment'] = align(master[-24000:], samples[-24000:])
        snr = float(np.sum(master.astype(float)**2) / max(1e-16, np.sum((master-samples).astype(float)**2)))
        report['master_to_codec_snr_db'] = round(float(10*np.log10(snr)), 2)
        for where in ('start_alignment', 'end_alignment'):
            a = report[where]
            if a['offset_samples'] is not None and (abs(a['offset_samples']) > 1 or a['correlation'] < .65):
                warnings.append(f'{where} differs from the PCM master.')
    return report, warnings


def inspect_picture(path, video, n, seg):
    count = n * seg
    if int(video['nb_frames']) != count:
        raise ValueError(f'expected {count} video frames')
    # Decode each station boundary and its neighbouring frames in presentation order.
    radius = 5
    selected = [i for i in range(count) if i % seg < radius or i % seg >= seg-radius]
    filt = f"select='lt(mod(n,{seg}),{radius})+gte(mod(n,{seg}),{seg-radius})',scale=480:-2:flags=area,format=rgb24"
    data = subprocess.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-an',
                                    '-vf', filt, '-fps_mode', 'passthrough', '-pix_fmt', 'rgb24',
                                    '-f', 'rawvideo', 'pipe:1'])
    rows = len(data) // (len(selected)*480*3)
    frames = np.frombuffer(data, dtype='u1').reshape(len(selected), rows, 480, 3)
    views = dict(zip(selected, frames))

    def difference(a, b):
        delta = np.abs(views[a].astype(np.int16)-views[b])
        return float(delta.mean()), float((delta.max(axis=2)>8).mean())
    reports = []
    flashes = []
    for k in range(n):
        start = k*seg
        left = (start-1) % count
        jump, changed = difference(left, start)
        nearby = [difference((start+i-1)%count, (start+i)%count)[0]
                  for i in range(1-radius, radius) if i != 0]
        m = float(np.median(nearby))
        # A flash in the last or first frame produces two equally large jumps.
        # Looking only at the largest neighbouring step would hide that defect.
        prior = (start-2)%count
        after = (start+1)%count
        flash = None
        if jump > 1.2:
            if difference(start,after)[0] > .72*jump and difference(left,after)[0] < .48*jump:
                flash = start
            elif difference(prior,left)[0] > .72*jump and difference(prior,start)[0] < .48*jump:
                flash = left
        if flash is not None:
            flashes.append(f'Frame {flash} changes sharply and returns at station {k}.')
        signed = views[start].astype(np.int16)-views[left]
        luma_step = np.dot(signed.mean(axis=(0,1)),[.2126,.7152,.0722])
        reports.append(dict(station=k, previous_frame=left, next_frame=start,
                            mean_rgb_change=round(jump, 4), nearby_median=round(m, 4),
                            mean_luma_step=round(float(luma_step),4), possible_flash_frame=flash,
                            nearby_max=round(max(nearby), 4), changed_pixel_fraction=round(changed, 5),
                            ratio_to_nearby=round(jump/m, 3) if m>0 else None))
    seam = reports[0]
    other = [r['mean_rgb_change'] for r in reports[1:]]
    warnings = flashes
    if seam['possible_flash_frame'] is None:
        if seam['mean_rgb_change'] > max(1.2, 2*seam['nearby_max']):
            warnings.append('The final frame to first frame changes more than every sampled neighbouring frame.')
        elif seam['mean_rgb_change'] > max(1.2, 2*np.median(other), 3*seam['nearby_median']):
            warnings.append('The loop closure changes more than a typical neighbouring frame and the other station landings.')
    return {'analysis_size': [480, rows], 'mean_rgb_units': '8-bit code values', 'station_boundaries': reports}, warnings


def inspect_keyframes(path, video):
    """Measure native-resolution RGB steps across every sync sample, including the wrap."""
    packet_data = subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_packets',
        '-show_entries', 'packet=pts,flags', '-of', 'json', str(path),
    ])
    packets = sorted(json.loads(packet_data)['packets'], key=lambda p: int(p['pts']))
    count = int(video['nb_frames'])
    if len(packets) != count:
        raise ValueError('Video packet count differs from the presentation frame count.')
    keys = [i for i, packet in enumerate(packets) if 'K' in packet['flags']]
    if not keys or keys[0] != 0:
        raise ValueError('The first presented frame is not a sync sample.')
    radius = 5
    selected = sorted({(key + delta) % count for key in keys for delta in range(-radius-1, radius+1)})
    runs = []
    for frame in selected:
        if runs and runs[-1][1] == frame-1:
            runs[-1][1] = frame
        else:
            runs.append([frame, frame])
    command = ['ffmpeg', '-nostdin', '-v', 'error', '-threads', '4', '-i', str(path), '-map', '0:v:0']
    if len(selected) != count:
        select = '+'.join(f'between(n,{first},{last})' for first, last in runs)
        command += ['-vf', f"select='{select}'"]
    command += ['-fps_mode', 'passthrough', '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1']
    width, height = video['width'], video['height']
    byte_count = width * height * 3
    steps = {}

    def difference(a, b):
        delta = np.subtract(a, b, dtype=np.int16)
        return float(np.abs(delta, out=delta).mean())

    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        previous = first_frame = None
        previous_index = -2
        for frame in selected:
            block = process.stdout.read(byte_count)
            if len(block) != byte_count:
                raise ValueError(f'Incomplete native RGB decode at frame {frame}.')
            pixels = np.frombuffer(block, dtype=np.uint8)
            if frame == 0:
                first_frame = pixels
            if frame == previous_index+1:
                steps[frame] = difference(pixels, previous)
            previous, previous_index = pixels, frame
        steps[0] = difference(first_frame, previous)
        if process.wait():
            raise RuntimeError('Native RGB decode failed.')

    rows, warnings = [], []
    for key in keys:
        before = [steps[(key-d) % count] for d in range(radius, 0, -1)]
        after = [steps[(key+d) % count] for d in range(1, radius+1)]
        mean = float(np.mean(before+after))
        step = steps[key]
        ratio = step / mean if mean else None
        rows.append(dict(frame=key, previous_frame=(key-1) % count, step=step, before=before,
                         after=after, neighbour_mean=mean, ratio=ratio))
        if abs(step-mean) > .15*mean:
            label = 'Wrap' if key == 0 else 'Keyframe'
            factor = f'{ratio:.3f}×' if ratio is not None else 'nonzero against stationary frames'
            warnings.append(f'{label} {(key-1)%count} → {key} is {factor} the neighbouring mean RGB step.')
    return dict(size=[width, height], neighbours_each_side=radius, tolerance=.15, keys=rows), warnings


def export_wrap(path, target, duration, fps):
    """Four-second witness made from the presented last and first two seconds."""
    if target.suffix.lower() != '.mov' or target.resolve() == path.resolve():
        raise ValueError('--wrap needs a separate .mov path for its PCM audio track')
    target.parent.mkdir(exist_ok=True, parents=True)
    total_frames = int(duration*fps)
    span = 2
    graph = (
        f'[0:v]split[vt][vh];[vt]trim=start_frame={total_frames-span*fps}:end_frame={total_frames},setpts=PTS-STARTPTS[v1];'
        f'[vh]trim=end_frame={span*fps},setpts=PTS-STARTPTS[v2];[v1][v2]concat=n=2:v=1:a=0[v];'
        f'[0:a]asplit[at][ah];[at]atrim=start_sample={int(duration*48000)-span*48000}:end_sample={int(duration*48000)},asetpts=PTS-STARTPTS[a1];'
        f'[ah]atrim=end_sample={span*48000},asetpts=PTS-STARTPTS[a2];[a1][a2]concat=n=2:v=0:a=1[a]'
    )
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.wrap-') as tmp:
        witness = Path(tmp)/'wrap.mov'
        subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-i', str(path),
                        '-filter_complex', graph, '-map', '[v]', '-map', '[a]', '-c:v', 'libx264',
                        '-threads:v', '4', '-crf', '16', '-preset', 'veryfast', '-c:a', 'pcm_s24le',
                        '-movflags', '+faststart', str(witness)], check=True)
        tracks = probe(witness)['streams']
        if any(seconds(s) != 2*span for s in tracks) or int(tracks[0]['nb_frames']) != 2*span*fps:
            raise ValueError('wrap witness length differs from the decoded source intervals')
        witness.replace(target)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('video', type=Path)
    p.add_argument('--audio', type=Path, default=ROOT/'loop.wav')
    p.add_argument('--fps', type=int, choices=(30, 60), help='require this rate (default: detect from the video)')
    p.add_argument('--json', type=Path, help='also save the measurement report')
    p.add_argument('--wrap', type=Path, help='export a four-second tail-to-head witness as a .mov with PCM audio')
    args = p.parse_args()
    timing = json.loads((ROOT/'timing.json').read_text())
    duration = Fraction(str(timing['loop_seconds']))
    tracks = probe(args.video)['streams']
    video = next(s for s in tracks if s['codec_type']=='video')
    audio = next(s for s in tracks if s['codec_type']=='audio')
    rate = Fraction(video['avg_frame_rate'])
    if rate not in (30, 60) or (args.fps is not None and rate != args.fps):
        raise ValueError(f'unexpected video frame rate {rate}')
    fps = int(rate)
    n, seg = len(timing['stations']), round(timing['seconds_per_station']*fps)
    if any(int(s['start_pts']) != 0 or seconds(s) != duration for s in (video,audio)):
        raise ValueError('A/V presentation intervals differ from the planned loop')
    if Fraction(video['r_frame_rate']) != fps or audio['sample_rate'] != '48000' or audio['channels'] != 2:
        raise ValueError('Unexpected video sampling rate or audio format')
    picture, visual_warnings = inspect_picture(args.video, video, n, seg)
    picture['native_keyframes'], key_warnings = inspect_keyframes(args.video, video)
    mix, audio_warnings = inspect_audio(args.video, audio, duration, args.audio)
    hard = list(key_warnings)
    if mix['trailing_decoder_padding']:
        hard.extend(w for w in audio_warnings if w.startswith('A raw decoder presents '))
    report = {'file': str(args.video), 'frames': n*seg, 'fps': fps,
              'size': [video['width'],video['height']], 'seconds': float(duration),
              'video_mbit_s': round(int(video['bit_rate'])/1e6, 3), 'audio_kbit_s': round(int(audio['bit_rate'])/1e3, 2),
              'picture': picture, 'audio': mix, 'warnings': visual_warnings+audio_warnings+key_warnings,
              'hard_warnings': hard}
    if args.wrap:
        export_wrap(args.video, args.wrap, duration, fps)
        report['wrap_witness'] = str(args.wrap)
    formatted = json.dumps(report, indent=2)
    if args.json:
        args.json.write_text(formatted+'\n')
    print(formatted)
    if hard:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
