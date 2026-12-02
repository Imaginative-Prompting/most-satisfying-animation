#!/usr/bin/env python3
"""Encode the Blender segment PNGs/JPEGs and the sample-accurate stereo master.

    python3 tools/encode.py renders/final/16x9 loop-16x9.mp4
    python3 tools/encode.py renders/final60/16x9 candidate-16x9.mp4 --fps 60
    python3 tools/encode.py renders/loop/9x16 progress/rough-9x16.mp4 --frame-step 2 --long-side 960

The revision's 30 fps stations use seg0_0000 through seg4_0239. Counts and
duration come from timing.json. The original 60 fps trial used a flat numbered
sequence in playback order. It was retired
after review found alternating motion blur in the rendered in-betweens. A rough
frame step holds each supplied 30 fps source frame for the requested number of frames.
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def probe(path):
    return json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path),
    ]))


def seconds(stream):
    return int(stream['duration_ts']) * Fraction(stream['time_base'])


def list_frames(folder, station_count, frames_per_station, step, numbered=False):
    if step < 1 or frames_per_station % step:
        raise ValueError('frame step must divide the number of frames in a station')
    if numbered:
        if step != 1:
            raise ValueError('the numbered 60 fps sequence requires every frame')
        stems = [f'f{i:06d}' for i in range(station_count * frames_per_station)]
    else:
        stems = [f'seg{k}_{f:04d}' for k in range(station_count)
                 for f in range(0, frames_per_station, step)]
    valid = {'.png', '.jpg', '.jpeg'}
    # A rough can share its folder with the final pass. The odd frames may
    # already exist or still be arriving while we encode the even frames.
    skipped = set()
    if step > 1 and not numbered:
        skipped = {f'seg{k}_{f:04d}' for k in range(station_count)
                   for f in range(frames_per_station) if f % step}
    found = {}
    for path in folder.iterdir():
        if path.is_file() and path.suffix.lower() in valid and path.stem not in skipped:
            if path.stem in found:
                raise ValueError(f'two images share frame name {path.stem!r}')
            found[path.stem] = path
    missing, extra = sorted(set(stems)-found.keys()), sorted(found.keys()-set(stems))
    if missing or extra:
        raise ValueError(f'{len(missing)} missing frames {missing[:4]}, {len(extra)} unexpected frames {extra[:4]}')
    frames = [found[s] for s in stems]
    with Image.open(frames[0]) as frame:
        size, codec = frame.size, frame.format
    if codec not in ('JPEG', 'PNG') or any(x % 2 for x in size):
        raise ValueError(f'need an even-sized PNG or JPEG, got {codec} {size}')
    for path in frames[1:]:
        with Image.open(path) as frame:
            if frame.size != size or frame.format != codec:
                raise ValueError(f'frame dimensions or encoding changed at {path}')
    return frames, size, {'PNG': 'png', 'JPEG': 'mjpeg'}[codec]


def validate_audio_master(path, duration):
    tracks = probe(path)['streams']
    if len(tracks) != 1:
        raise ValueError('expected one PCM stereo track in the master')
    audio = tracks[0]
    if (audio['codec_type'] != 'audio' or not audio['codec_name'].startswith('pcm_')
            or audio['channels'] != 2 or audio['sample_rate'] != '48000' or seconds(audio) != duration):
        raise ValueError(f'expected a {duration}s 48 kHz stereo PCM master at {path}')


def validate_output(path, size, frame_count, fps, duration):
    streams = probe(path)['streams']
    video = next(s for s in streams if s['codec_type'] == 'video')
    audio = next(s for s in streams if s['codec_type'] == 'audio')
    if ((video['width'], video['height']) != size or int(video['nb_frames']) != frame_count
            or Fraction(video['avg_frame_rate']) != fps or video['pix_fmt'] != 'yuv420p'
            or video['codec_name'] != 'h264' or int(video['bit_rate']) < 15_000_000
            or video.get('color_range') != 'tv' or video.get('color_space') != 'bt709'
            or video.get('color_primaries') != 'bt709' or video.get('color_transfer') != 'bt709'):
        raise ValueError('encoded video failed the size, frame, codec, or bitrate check')
    if (audio['codec_name'] != 'aac' or int(audio['bit_rate']) < 319_500 or int(audio['channels']) != 2
            or audio['sample_rate'] != '48000' or int(audio['start_pts']) != 0
            or int(video['start_pts']) != 0 or seconds(audio) != duration or seconds(video) != duration):
        raise ValueError('encoded tracks differ in presentation start, end or audio format')


def gapless_audio_filter(input_index, samples):
    """Place the end of the real waveform exactly on an AAC-LC packet boundary."""
    # AudioToolbox AAC-LC has 2112 priming samples and 1024 samples per packet.
    # Prepend the matching piece of the loop tail, giving it negative PTS.
    # The MP4 edit discards it. Both sample-aware players and raw-packet
    # FFmpeg decoders then finish on the same last actual sample.
    preroll = -(samples + 2112) % 1024
    source = f'[{input_index}:a]'
    if not preroll:
        return source+'anull[gapless]'
    return (source+'asplit[body][before];'
            f'[before]atrim=start_sample={samples-preroll},asetpts=PTS-STARTPTS[tail];'
            f'[tail][body]concat=n=2:v=0:a=1,asettb=1/48000,asetpts=N-{preroll}[gapless]')


def delivery_video_options(fps, station_frames, stations):
    """Keep quantization consistent across the loop and every closed GOP."""
    count = station_frames * stations
    # Put one interior random-access point halfway through each station.
    # Starting the interior GOPs there keeps the mold landings in continuous prediction.
    keys = [0] + [k*station_frames + station_frames//2 for k in range(stations)]
    # Protect both sides of each reset. The outer bands ease the quantizer back toward
    # normal rate control. At the loop boundary the final pictures protect the first IDR.
    bands = [(-22, -17, 10), (-16, -11, 6), (-10, -8, 3), (-7, 6, 0),
             (7, 9, 3), (10, 15, 6), (16, 21, 10)]
    zones = []
    for key in [*keys, count]:
        for left, right, quantizer in bands:
            start, end = max(0, key+left), min(count-1, key+right)
            if start <= end:
                zones.append(f'{start},{end},q={quantizer}')
    settings = 'force-cfr=1:ipratio=1:pbratio=1:aq-mode=0:scenecut=0:open-gop=0:zones=' + '/'.join(zones)
    # Refresh the final tenth of a second at 60 fps. The last frame then meets
    # the opening IDR with the same independent picture coding on both sides.
    sync_frames = keys + (list(range(count-6, count)) if fps == 60 else [])
    return ['-b:v', '64M' if fps == 60 else '32M', '-g', str(count), '-bf', '0',
            '-x264-params', settings, '-force_key_frames', ','.join(str(key/fps) for key in sync_frames),
            '-forced-idr', '1']


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('frames', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--audio', type=Path, default=ROOT/'loop.wav')
    parser.add_argument('--frame-step', type=int, default=1)
    parser.add_argument('--long-side', type=int, help='resize a preview to this many pixels along its long side')
    parser.add_argument('--fps', type=int, choices=(30, 60), help='30 for station segments, 60 for a flat numbered sequence')
    args = parser.parse_args()
    timing = json.loads((ROOT/'timing.json').read_text())
    fps = args.fps or int(timing['fps'])
    duration = Fraction(str(timing['loop_seconds']))
    n = len(timing['stations'])
    seg = round(fps * timing['seconds_per_station'])
    frames, size, codec = list_frames(args.frames, n, seg, args.frame_step, numbered=fps == 60)
    expected_size = {'loop-16x9.mp4': (1920, 1080), 'loop-9x16.mp4': (1080, 1920)}.get(args.output.name)
    if expected_size and (size != expected_size or args.frame_step != 1 or args.long_side):
        raise ValueError(f'{args.output.name} requires native {expected_size} frames at {fps} fps')
    output_size = size
    if args.long_side is not None:
        if not 2 <= args.long_side <= max(size) or args.long_side % 2:
            parser.error('--long-side must be an even pixel count within the source image')
        output_size = tuple(max(2, 2*round(v*args.long_side/(2*max(size)))) for v in size)
    native = output_size == size and size in ((1920, 1080), (1080, 1920)) and args.frame_step == 1
    if native:
        video_options = delivery_video_options(fps, seg, n)
    else:
        video_options = ['-b:v', '18M', '-minrate:v', '18M', '-maxrate:v', '18M', '-bufsize:v', '18M',
                         '-x264-params', 'nal-hrd=cbr:force-cfr=1', '-g', str(2*fps)]
    validate_audio_master(args.audio, duration)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent, prefix='.encode-') as tmp:
        target = Path(tmp)/'encoded.mp4'
        # First matrix RGB into 12-bit limited-range BT.709 YUV at full chroma resolution.
        # Convert the sRGB transfer, then quantize and subsample to 8-bit 4:2:0.
        # A single filter thread gives error-diffusion dithering a deterministic scan order.
        filters = (f'fps={fps},scale=out_color_matrix=bt709:in_range=full:out_range=limited,format=yuv444p12le,'
                   'colorspace=ispace=bt709:itrc=srgb:iprimaries=bt709:irange=tv:all=bt709:'
                   'range=tv:format=yuv420p:dither=fsb,setsar=1')
        if output_size != size:
            filters = f'scale={output_size[0]}:{output_size[1]}:flags=lanczos,format=rgb24,' + filters
        # AudioToolbox CBR holds the requested bitrate even during the quiet holds.
        # Keep the encoder's priming edit and trim its final packet to the PCM clock.
        samples = int(duration*48000)
        audio_trim = f"noise=drop='gte(pts,{samples})',setts=duration='min(DURATION,{samples}-PTS)'"
        command = [
            'ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-filter_threads', '1', '-f', 'image2pipe',
            '-framerate', str(Fraction(fps, args.frame_step)), '-c:v', codec, '-i', 'pipe:0',
            '-i', str(args.audio), '-filter_complex_threads', '1', '-filter_complex', gapless_audio_filter(1,samples),
            '-map', '0:v:0', '-map', '[gapless]', '-vf', filters,
            '-c:v', 'libx264', '-threads:v', '4', '-preset', 'fast',
            '-profile:v', 'high', *video_options,
            '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
            '-c:a', 'aac_at', '-aac_at_mode', 'cbr', '-aac_at_quality', '2', '-b:a', '320k',
            '-bsf:a', audio_trim, '-ar', '48000', '-video_track_timescale', '90000',
            '-movie_timescale', '48000', '-use_editlist', '1', '-movflags', '+faststart', str(target),
        ]
        # Stream images in their verified order; ffmpeg sees no changing input filenames or gaps.
        with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
            try:
                for path in frames:
                    with path.open('rb') as source:
                        shutil.copyfileobj(source, process.stdin)
                process.stdin.close()
            except BrokenPipeError:
                pass
            if process.wait():
                raise RuntimeError('ffmpeg encode failed')
        validate_output(target, output_size, n*seg, fps, duration)
        target.replace(args.output)
    print(f'{args.output}  {output_size[0]}x{output_size[1]}  {n*seg} frames  {fps} fps  {float(duration):.3f}s')


if __name__ == '__main__':
    main()
