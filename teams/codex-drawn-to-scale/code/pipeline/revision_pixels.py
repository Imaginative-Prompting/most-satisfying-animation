"""Compare pixels in the actual original and replacement landscape renders."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def read_rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert('RGB'))


def compare(old, new, proof, projection, out):
    new_rows = [json.loads(line) for line in (new/'frame-times.jsonl').read_text().splitlines()]
    outputs = {row['frame'] for row in new_rows if row['frame'] <= 720 and row['frame'] % 2}
    expected = set(proof['delivered_frames_excluded']) & set(range(1, 721, 2))
    if outputs != expected:
        raise ValueError(f'Incomplete replacement interval, missing {sorted(expected - outputs)}')
    local = {float(row['source']): row for row in csv.DictReader(projection.open())}
    samples = (209, 239, 257)
    sheet = Image.new('RGB', (360 * len(samples), 2 * 245), (25, 27, 29))
    draw = ImageDraw.Draw(sheet)
    per_frame = []
    for n in sorted(outputs):
        name = f'frame-{n:04}.png'
        before, after = read_rgb(old/name), read_rgb(new/name)
        delta = np.abs(before.astype(np.int16) - after)
        per_frame.append({'output': n, 'source': (n+1)/2, 'exact_pixels_percent': round(float(np.mean(np.all(delta==0, axis=2))*100), 5),
                          'mean_abs_RGB_levels': round(float(delta.mean()), 5), 'max_abs_RGB_levels': int(delta.max()),
                          'pixels_with_any_channel_over_4_levels_percent': round(float(np.mean(delta.max(axis=2)>4)*100), 5)})
        source = (n+1)/2
        if source not in samples:
            continue
        point = local[source]
        x, y = round(float(point['apex_x'])), round(float(point['apex_y']))
        for row, (label, photo) in enumerate((('Original', before), ('Corrected', after))):
            left = max(0, min(photo.shape[1]-360, x-180))
            top = max(0, min(photo.shape[0]-215, y-80))
            position = (samples.index(source)*360, row*245)
            sheet.paste(Image.fromarray(photo[top:top+215, left:left+360]), position)
            draw.text((position[0]+8, position[1]+221), f'{label}, source {int(source)}', fill=(229,231,229))
    out.mkdir(parents=True, exist_ok=True)
    sheet.save(out/'native-revision-crops.png')
    result = {'first_and_last_cross_version': [per_frame[0], per_frame[-1]], 'changed_outputs': per_frame,
              'method': 'Unchanged pixels use exact equal 8-bit RGB values. The crops show original and revised camera pixels at native display size.'}
    (out/'native-revision-pixels.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('old','new','proof','projection','out'):
        p.add_argument('--'+name, type=Path, required=True)
    a=p.parse_args()
    compare(a.old, a.new, json.loads(a.proof.read_text()), a.projection, a.out)
