"""Make a proof sheet of the decoded picture when each spoken line starts."""
from io import BytesIO
from pathlib import Path
import re
import subprocess

from PIL import Image, ImageDraw, ImageFont
from assemble import display_filter

HERE = Path(__file__).resolve().parent
FILM = HERE.parent / 'timelapse-16x9.mp4'
VOICE = HERE.parent / 'VO.md'
SIZE = (406, 228)


def sample(time, transfer, film):
    # Seek just ahead of the previous frame to avoid rounding past the last PTS.
    seek_time = max(0, (round(time * 30) - .01) / 30)
    data = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-filter_threads', '1', '-ss', f'{seek_time:.6f}', '-i', str(film),
        '-frames:v', '1', '-vf', display_filter(transfer)+f',scale={SIZE[0]}:{SIZE[1]}',
        '-c:v', 'png', '-f', 'image2pipe', '-'
    ])
    return Image.open(BytesIO(data)).convert('RGB')


def make_sheet(film=FILM, destination=HERE/'plates/voice-cue-proof.jpg'):
    transfer = subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=color_transfer','-of','csv=p=0',str(film)],text=True).strip()
    lines = []
    word_count = 0
    for line in VOICE.read_text().splitlines():
        found = re.fullmatch(r'(\d+\.\d+)\s+(.+)', line)
        if found:
            words = found[2].split()
            if len(words) > 9:
                label = ' '.join(words[:9]) + '…'
            else:
                label = found[2]
            lines.append((float(found[1]), label))
            word_count += len(words)
    duration = float(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(film)
    ]))
    if lines[0][0] < 1 or lines[-1][0] > duration - 1 or word_count / duration > 2.2:
        raise ValueError('Voice timings or word allowance exceed the brief')
    closing_join=duration-(190-45)/30
    lines += [(closing_join, 'The picture as source frame one returns.'), (duration - 1/30, 'Last held reading.')]
    w, h = SIZE
    cell_h = h + 29
    columns=4 if len(lines)%4==0 else 3
    sheet = Image.new('RGB', (columns*w, ((len(lines)+columns-1)//columns)*cell_h), '#172025')
    painter = ImageDraw.Draw(sheet)
    face = ImageFont.truetype('/System/Library/Fonts/HelveticaNeue.ttc', 13)
    for index, (time, label) in enumerate(lines):
        x, y = index % columns*w, index//columns*cell_h
        sheet.paste(sample(time,transfer,film), (x, y))
        painter.text((x + 7, y + h + 6), f'{time:05.2f}  {label}', font=face, fill='#f1ece1')
    sheet.save(destination,quality=92)
    print(f'{word_count} spoken words, {len(lines)-2} cues, {duration:.3f} seconds, '
          f'{word_count/duration:.3f} words per film second.')


if __name__ == '__main__':
    make_sheet()
