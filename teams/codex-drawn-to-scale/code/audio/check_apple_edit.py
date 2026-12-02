"""Read two copies of each movie in an Apple editing timeline, without output to a device."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from scipy.signal import butter, correlate, sosfilt

from mix import DRAW, LENGTH, SR, TAPE, decode, frame, measure, near, room_loop, window_room


def rms_db(signal):
    return round(float(10 * np.log10(np.mean(np.square(signal, dtype=float)) + 1e-30)), 3)


def correlation(first, second):
    return round(float(np.corrcoef(first.ravel(), second.ravel())[0, 1]), 6)


def seam_match(seam, native):
    mono = seam.mean(axis=1)
    cross = correlate(mono, native, mode='full', method='fft')
    return {
        'source_lag_samples': int(np.argmax(cross) - len(native) + 1),
        'source_mono_correlation': correlation(mono, native),
    }


def read_audio(path, scan):
    blocks = np.asarray(scan['pcm_blocks'])
    audio = np.fromfile(path, dtype='<f4').reshape(-1, 2)
    start = scan.get('start', 0)
    if blocks[0, 0] != start or blocks[-1, 0] + blocks[-1, 1] != start + scan['duration']:
        raise ValueError(f'{path.stem} did not cover the presented interval')
    gaps = np.diff(blocks[:, 0]) - blocks[:-1, 1]
    if np.any(gaps):
        raise ValueError(f'{path.stem} has gaps or overlaps of {gaps[gaps != 0].tolist()} samples')
    if len(audio) != scan['duration'] or not np.isfinite(audio).all():
        raise ValueError(f'{path.stem} has invalid PCM length or samples')
    return audio


def room_tail(signal, room):
    # The return and its decay ended. The intended point contact at 9.500 s is excluded.
    result = []
    for start, end in ((7.58, 9.50), (9.61, 10.26)):
        a, b = round(start * SR), round(end * SR)
        pcm, original = signal[a:b], room[a:b]
        gain = np.sum(pcm * original) / np.sum(original * original)
        # Compare the decoded stereo tail directly with the actual credited room recording.
        # Separate speech-presence-band energy helps detect a short intruding tick.
        phone = sosfilt(butter(3, [400, 5000], fs=SR, btype='bandpass', output='sos'), pcm, axis=0)
        phone = phone[480:]  # exclude the filter's start-up
        size = SR // 100
        windows = phone[:len(phone) // size * size].reshape(-1, size, 2)
        levels = 10 * np.log10(np.mean(windows**2, axis=(1, 2)) + 1e-30)
        residual = pcm - gain * original
        blocks = residual[:len(residual) // size * size].reshape(-1, size, 2)
        residual_levels = 10 * np.log10(np.mean(blocks**2, axis=(1, 2)) + 1e-30)
        peak = int(np.argmax(levels))
        result.append({
            'seconds': [start, end], 'room_source_stereo_correlation': correlation(pcm, original),
            'unexplained_rms_dbfs_after_matching_source_gain': rms_db(residual),
            'loudest_10ms_unexplained_rms_dbfs': round(float(np.max(residual_levels)), 2),
            '400_to_5000_hz_10ms_median_dbfs': round(float(np.median(levels)), 2),
            '400_to_5000_hz_10ms_maximum_dbfs': round(float(levels[peak]), 2),
            'maximum_start_seconds': round(start + .01 + peak * .01, 3),
        })
    return result


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def master_alignment(source_path, pcm, frame_length, room):
    audio, rate = sf.read(source_path, dtype='float32', always_2d=True)
    if rate != SR or audio.shape != pcm.shape:
        raise ValueError(f'{source_path} does not match the movie audio format')
    strike = frame(209)
    span = slice(strike - SR // 2, strike + SR // 2)
    native = audio[span].mean(axis=1)
    match = seam_match(pcm[span], native)
    anchor = strike - SR // 30
    peak = anchor + int(np.argmax(np.max(np.abs(pcm[anchor:strike + SR // 15]), axis=1)))
    native_snap = near(decode(TAPE, 10.750, 12.130)).mean(axis=1)
    native_peak = round((11.51975 - 10.750) * SR)
    before_peak, after_peak = round(.012 * SR), round(.095 * SR)
    snap = seam_match(pcm[peak - before_peak:peak + after_peak],
                      native_snap[native_peak - before_peak:native_peak + after_peak])
    primary_frame = strike // frame_length + 1
    case = sosfilt(butter(3, [120, 15000], fs=SR, btype='bandpass', output='sos'),
                   pcm.mean(axis=1))
    case_ms = case[strike - 960:strike + 2160].reshape(-1, 48)
    crossed = np.flatnonzero(10 * np.log10(np.mean(case_ms**2, axis=1) + 1e-30) > -19)
    # Subtract only the known, continuously running room to identify the first paper sound.
    point = frame(286)
    before = slice(point - 12000, point - 480)
    room_gain = np.sum(pcm[before] * room[before]) / np.sum(room[before]**2)
    band = butter(3, [400, 5000], fs=SR, btype='bandpass', output='sos')
    paper = sosfilt(band, pcm[point - 960:point + 4800] -
                    room_gain * room[point - 960:point + 4800], axis=0)[960:]
    air = sosfilt(band, room_gain * room[point - 960:point + 4800], axis=0)[960:]
    paper_ms = np.mean(paper.reshape(-1, 48, 2)**2, axis=(1, 2))
    air_ms = np.mean(air.reshape(-1, 48, 2)**2, axis=(1, 2))
    first_six_db = np.flatnonzero(paper_ms > 10**.6 * air_ms)
    levels = measure(pcm)
    return {
        'reference_file': str(source_path), 'reference_sha256': digest(source_path),
        'source_to_native_decoded_whole_program_stereo_correlation': correlation(audio, pcm),
        'source_to_native_decoded_one_second_around_strike': match,
        'thunderquads_original_to_apple_decoded_107ms_around_strike': snap,
        'apple_decoded_integrated_lufs': float(levels['input_i']),
        'apple_decoded_true_peak_dbtp': float(levels['input_tp']),
        'apple_decoded_loudness_range_lu': float(levels['input_lra']),
        'case_contact_picture_frame': primary_frame,
        'case_onset_ms_into_contact_frame_at_minus_19_dbfs': int(crossed[0]) - 20 if len(crossed) else None,
        'case_peak_picture_frame': int(peak // frame_length + 1),
        'case_peak_ms_after_picture_contact': round((peak - strike) / SR * 1000, 4),
        'point_contact_picture_frame': point // frame_length + 1,
        'point_first_ms_6db_above_recorded_room_in_400_to_5000hz': int(first_six_db[0]) if len(first_six_db) else None,
        'point_sound_above_room_db_in_contact_frame': round(rms_db(paper[:frame_length]) - rms_db(air[:frame_length]), 2),
    }


def check(path, probe, work, rough, source_wav, approved_packets):
    input_digest = digest(path)
    native = json.loads(subprocess.check_output([str(probe), str(path), str(work)]))
    source, repeated = native['single'], native['composition']
    if source['duration'] != LENGTH or repeated['duration'] != LENGTH * 2:
        raise ValueError(f'{path} has unexpected presented duration')
    expected_segments = [[False, 0, LENGTH], [False, LENGTH, LENGTH]]
    for track_type, segments in native['segments'].items():
        if segments != expected_segments:
            raise ValueError(f'{path} {track_type} contains a spacing error: {segments}')
    single = read_audio(work / 'single.pcm', source)
    two = read_audio(work / 'double.pcm', repeated)
    moved = read_audio(work / 'moved.pcm', native['moved'])
    frames = sorted(source['video_pts_duration'])
    repeat_frames = sorted(repeated['video_pts_duration'])
    frame_count = len(frames)
    if not frame_count or LENGTH % frame_count:
        raise ValueError(f'{path} has unexpected video sample count {frame_count}')
    frame_length = LENGTH // frame_count
    for i, (pts, duration, _) in enumerate(frames):
        if pts != i * frame_length or duration != frame_length:
            raise ValueError(f'{path} has a video timing discontinuity at frame {i + 1}')
    expected = frames + [[pts + LENGTH, duration, digest] for pts, duration, digest in frames]
    if repeat_frames != expected:
        raise ValueError(f'{path} composition has changed video presentation timing, sample count or payload')

    recording, centre = (TAPE, 5.133333333) if rough else (DRAW, 8.583333333)
    half = SR // 10
    seam = two[LENGTH - half:LENGTH + half]
    reference = near(decode(recording, centre - .1, centre + .1)).mean(axis=1)
    # Distinguish independent AAC transform-block reconstruction from changes to movie timing.
    isolated = np.concatenate((single[-half:], single[:half]))
    steps = np.abs(np.diff(seam.mean(axis=1)))
    crossing = steps[half - 1]
    source_sections = {}
    for label, a, b in [('200ms', 0, 2 * half), ('16ms_before_cut', half - 768, half),
                        ('16ms_after_cut', half, half + 768)]:
        source_sections[label] = seam_match(seam[a:b], reference[a:b])
    compare_starts = []
    for seconds in (.016, .100):
        duration = round(seconds * SR)
        second = two[LENGTH:LENGTH + duration]
        first = single[:duration]
        compare_starts.append({
            'seconds_after_edit': seconds, 'stereo_correlation_with_independent_decode': correlation(second, first),
            'rms_change_db': round(rms_db(second) - rms_db(first), 3),
            'rms_difference_dbfs': rms_db(second - first),
        })
    room = room_loop() if rough else window_room()
    report = {
        'file': str(path), 'sha256': input_digest,
        'apple_os': native['macOS'], 'source_lap_seconds': LENGTH / SR,
        'single_and_composition_pcm_frames': [len(single), len(two)],
        'audio_segments_in_48000_hz_ticks': native['segments']['soun'],
        'video_segments_in_48000_hz_ticks': native['segments']['vide'],
        'timeline_audio_gap_or_overlap_samples': 0,
        'video_frames_single_and_composition': [frame_count, len(repeat_frames)],
        'video_frame_duration_in_48000_hz_ticks': frame_length,
        'video_pts_around_actual_cut_seconds': [round(row[0] / SR, 8)
            for row in repeat_frames[frame_count - 3:frame_count + 3]],
        'every_composed_picture_sample_and_presentation_time_matches_single_lap': True,
        'reference_recording': recording, 'native_recording_time_on_edit_seconds': centre,
        'original_source_at_the_actual_apple_edit': source_sections,
        'relocated_edit_seconds': native['moved']['cut'] / SR,
        'relocated_edit_vs_continuous_original': seam_match(moved, reference),
        'relocated_edit_vs_12_second_edit_stereo_correlation': correlation(moved, seam),
        'isolated_decode_wrapped_200ms': seam_match(isolated, reference),
        'real_edit_vs_isolated_decode_200ms_stereo_correlation': correlation(seam, isolated),
        'lap_one_vs_isolated_maximum_sample_difference': float(np.max(np.abs(single - two[:LENGTH]))),
        'lap_two_vs_isolated_start': compare_starts,
        'cut_sample_step_percentile_among_adjacent_200ms_of_real_edit':
            round(float(np.mean(steps <= crossing) * 100), 2),
        'most_consecutive_stereo_near_zero_samples_in_200ms_at_minus_90_dbfs':
            longest_run(np.max(np.abs(seam), axis=1) < 10**(-90/20)),
        'quiet_tail': room_tail(two[LENGTH:], room),
    }
    if source_wav:
        report['source_and_level_alignment'] = master_alignment(source_wav, single, frame_length, room)
    if approved_packets:
        packets = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path),
                                          '-map', '0:a:0', '-c', 'copy', '-f', 'adts', 'pipe:1'])
        actual = hashlib.sha256(packets).hexdigest()
        if actual != approved_packets:
            raise ValueError(f'{path} AAC packet SHA-256 is {actual}, expected {approved_packets}')
        report['aac_adts_packet_sha256'] = actual
        report['aac_adts_packet_bytes'] = len(packets)
    if digest(path) != input_digest:
        raise ValueError(f'{path} changed during the Apple editing test')
    return report


def longest_run(mask):
    edges = np.diff(np.r_[False, mask, False].astype(int))
    spans = np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)
    return int(np.max(spans, initial=0))


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('movies', nargs='+', type=Path)
    args.add_argument('--rough', action='store_true', help='Use the earlier rough tape and room sources.')
    args.add_argument('--source-wav', type=Path, help='Compare the master WAV to native decoded PCM and measure the contact and levels.')
    args.add_argument('--expected-aac-sha256', help='Verify the SHA-256 of the copied AAC packets including their ADTS framing.')
    args.add_argument('--report', type=Path, help='Write results as JSON.')
    args = args.parse_args()
    source = Path(__file__).with_name('apple_timeline.m')
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        probe = work / 'apple_timeline'
        sdk = subprocess.check_output(['xcrun', '--sdk', 'macosx', '--show-sdk-path'], text=True).strip()
        subprocess.run(['xcrun', '--sdk', 'macosx', 'clang', '-isysroot', sdk, '-fobjc-arc',
                        '-Wno-deprecated-declarations', '-Werror', '-framework', 'AVFoundation',
                        '-framework', 'CoreMedia', '-framework', 'Foundation', str(source), '-o', str(probe)], check=True)
        reports = [check(path, probe, work, args.rough, args.source_wav, args.expected_aac_sha256)
                   for path in args.movies]
    encoded = json.dumps(reports, indent=2) + '\n'
    if args.report:
        args.report.write_text(encoded)
    else:
        print(encoded, end='')


if __name__ == '__main__':
    main()
