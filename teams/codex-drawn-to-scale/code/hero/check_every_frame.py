"""Compare every decoded picture to its own native Blender plate and its neighbors."""
import argparse
import csv
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from encode import FROM_709, media_info
from pair_check import digest


def difference(a, b):
    return float(np.mean(np.abs(a.astype(np.int16) - b.astype(np.int16))))


def compare(movie, plates, out):
    movie_sha = digest(movie)
    stream = next(s for s in media_info(movie)['streams'] if s['codec_type'] == 'video')
    width, height = stream['width'], stream['height']
    fps = Fraction(stream['avg_frame_rate'])
    count = int(stream['nb_frames'])
    if fps not in (30, 60) or width % 40 or height % 40:
        raise ValueError('Expected a native 1080p loop at 30 or 60 frames per second')
    stride = 60 // int(fps)
    thumb_size = (width // 12, height // 12)
    command = ['ffmpeg', '-v', 'error', '-threads', '2', '-i', str(movie),
               '-map', '0:v:0', '-an', '-filter_threads', '1', '-vf', FROM_709,
               '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    rows, source_thumbs, movie_thumbs = [], [], []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as ffmpeg:
        try:
            for index in range(count):
                data = ffmpeg.stdout.read(width * height * 3)
                if len(data) != width * height * 3:
                    raise ValueError(f'Decoder ended before picture {index + 1}')
                decoded = Image.frombytes('RGB', (width, height), data)
                source_number = 1 + index * stride
                with Image.open(plates / f'frame-{source_number:04d}.png') as source_file:
                    source = source_file.convert('RGB')
                if source.size != decoded.size:
                    raise ValueError(f'Incorrect original dimensions at {source_number}')
                delta = np.abs(np.asarray(decoded).astype(np.int16) - np.asarray(source))
                tile_means = delta.reshape(height // 40, 40, width // 40, 40, 3).mean(axis=(1, 3, 4))
                tile_y, tile_x = np.unravel_index(np.argmax(tile_means), tile_means.shape)
                rows.append(dict(picture=index + 1, plate=source_number,
                                 mean_absolute_rgb=round(float(delta.mean()), 4),
                                 worst_tile_rgb=round(float(tile_means[tile_y, tile_x]), 4),
                                 tile_x=int(tile_x * 40), tile_y=int(tile_y * 40)))
                source_thumbs.append(np.asarray(source.resize(thumb_size, Image.Resampling.BOX)))
                movie_thumbs.append(np.asarray(decoded.resize(thumb_size, Image.Resampling.BOX)))
            if ffmpeg.stdout.read(1) or ffmpeg.wait():
                raise ValueError('Unexpected decoder length or exit code')
        finally:
            if ffmpeg.poll() is None:
                ffmpeg.kill()

    # The preceding and following source pictures are also candidates at the seam.
    # A near-tie on a quiet hold is recorded separately from a large discrepancy.
    for i, row in enumerate(rows):
        own = difference(movie_thumbs[i], source_thumbs[i])
        before = difference(movie_thumbs[i], source_thumbs[(i - 1) % count])
        after = difference(movie_thumbs[i], source_thumbs[(i + 1) % count])
        row.update(own_thumbnail_error=round(own, 4),
                   previous_thumbnail_error=round(before, 4),
                   following_thumbnail_error=round(after, 4),
                   own_advantage=round(min(before, after) - own, 4))
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'frame-comparisons.csv').open('w') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    errors = [r['mean_absolute_rgb'] for r in rows]
    if digest(movie) != movie_sha:
        raise ValueError('The movie changed during the comparison')
    summary = dict(movie=str(movie), sha256=movie_sha, plates=str(plates), pictures=count, fps=int(fps),
                   color='Full-range sRGB, absolute channel errors on a scale of 0 to 255.',
                   median_full_frame_error=round(float(np.median(errors)), 4),
                   worst_full_frame=max(rows, key=lambda r: r['mean_absolute_rgb']),
                   worst_40_pixel_tile=max(rows, key=lambda r: r['worst_tile_rgb']),
                   nearest_neighbor_margin=min(r['own_advantage'] for r in rows),
                   neighbors_better_by_more_than_one_rgb_unit=
                   [r['picture'] for r in rows if r['own_advantage'] < -1.0])
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('movie', type=Path)
    parser.add_argument('plates', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    compare(args.movie, args.plates, args.out)
