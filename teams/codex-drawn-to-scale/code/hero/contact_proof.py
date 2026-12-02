"""Show the last travel and the real encoded case sound on one time axis."""
import argparse
import io
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from encode import FROM_709

FRAMES = (411, 413, 415, 417, 419)
RATE = 60
SAMPLES = 48000


def extract(movie, picture):
    command = ['ffmpeg', '-v', 'error', '-threads', '2', '-i', str(movie),
               '-an', '-frames:v', '1', '-filter_threads', '1',
               '-vf', f"select='eq(n,{picture - 1})',"+FROM_709,
               '-f', 'image2pipe', '-vcodec', 'png', '-']
    return Image.open(io.BytesIO(subprocess.check_output(command))).convert('RGB')


def proof(wide, tall, output):
    width, column, margin = 1300, 252, 20
    canvas = Image.new('RGB', (width, 555), '#1c272b')
    draw = ImageDraw.Draw(canvas)
    ink, light, accent = '#eee8d9', '#b7c7c8', '#f4b46a'
    draw.text((margin, 13), 'The hook reaches the rail', fill=ink, font_size=27)
    for index, picture in enumerate(FRAMES):
        x = margin + index * column
        offset = (picture - 417) / RATE * 1000
        draw.text((x, 55), f'Picture {picture}     {offset:+.0f} ms',
                  fill=accent if picture == 417 else light, font_size=16)
        for movie, box, y, display in (
                (wide, (905, 449, 1515, 749), 81, (244, 120)),
                (tall, (485, 820, 811, 1050), 210, (244, 172))):
            im = extract(movie, picture).crop(box).resize(display, Image.Resampling.LANCZOS)
            canvas.paste(im, (x, y))

    command = ['ffmpeg', '-v', 'error', '-i', str(wide), '-map', '0:a:0',
               '-ac', '2', '-ar', str(SAMPLES), '-f', 'f32le', '-']
    audio = np.frombuffer(subprocess.check_output(command), dtype='<f4').reshape(-1, 2)
    # A column spans two delivered frames. The corresponding picture time falls
    # at its center; the fourth center is the contact at 6.9333 seconds.
    first_sample = round((FRAMES[0] - 2) * SAMPLES / RATE)
    last_sample = first_sample + len(FRAMES) * 2 * SAMPLES // RATE
    edges = np.linspace(first_sample, last_sample, len(FRAMES) * column + 1, dtype=int)
    draw.text((margin, 401), 'Left channel of the recorded tape, decoded from the movie', fill=light, font_size=16)
    center, amplitude = 472, 49
    draw.line((margin, center, width-margin, center), fill='#556569')
    for i, (a, b) in enumerate(zip(edges[:-1], edges[1:])):
        block = audio[a:b, 0]
        draw.line((margin+i, center-amplitude*float(block.max()),
                   margin+i, center-amplitude*float(block.min())), fill=ink)
    contact = margin + 3 * column + column // 2
    draw.line((contact, 428, contact, 517), fill=accent, width=2)
    draw.text((margin, 524), 'The orange line marks the start of picture 417. The recorded strike begins about one millisecond later.',
              fill=accent, font_size=16)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output, quality=96)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('landscape', type=Path)
    parser.add_argument('portrait', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    proof(args.landscape, args.portrait, args.output)
