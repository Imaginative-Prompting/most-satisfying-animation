"""Edit the Blender frames according to a short frame-accurate cut list.

Run python3 timelapse/assemble.py timelapse/<edition>.json. Inputs are relative to
the entry folder. A source can be a still or a directory of sequential JPEGs.
Film labels and editorial camera moves belong only to the making-of.
"""
import argparse
from array import array
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pipeline'))
from encode import TO_709, FROM_709
from ledger import WHO, ledger, clock_line

SIZE = (1920, 1080)
FPS = 30
FONT = '/System/Library/Fonts/HelveticaNeue.ttc'
MONO = '/System/Library/Fonts/SFNSMono.ttf'


def display_filter(transfer):
    if transfer == 'bt709':
        return FROM_709
    if transfer == 'iec61966-2-1':
        return 'scale=in_color_matrix=bt709:out_range=full,format=rgb24'
    raise ValueError(f'Unrecognized transfer {transfer}')


@lru_cache(maxsize=8)
def load_image(path):
    with Image.open(path) as image:
        return image.convert('RGB')


def sequence_index(spec, index, count, length):
    if spec.get('stretch',False):
        return round((length-1)*index/max(1,count-1))
    return min(length-1,index+spec.get('start',0))


class Source:
    def __init__(self, spec, size=SIZE):
        self.spec = {"source": spec} if isinstance(spec, str) else spec
        path = ROOT / self.spec['source']
        self.files = sorted(path.glob('*.jpg')) if path.is_dir() else [path]
        if not self.files or any(not f.is_file() for f in self.files):
            raise FileNotFoundError(path)
        self.size = size

    def at(self, index, count):
        idx = sequence_index(self.spec,index,count,len(self.files))
        image = load_image(self.files[idx])
        if 'crop' in self.spec:
            width,height=image.size
            x0,y0,x1,y1=self.spec['crop']
            box=(round(x0*width),round(y0*height),round(x1*width),round(y1*height))
            image=image.crop(box)
        # Preserve pixel geometry when source and delivery proportions match.
        if image.size != self.size:
            image = ImageOps.fit(image, self.size, method=Image.Resampling.LANCZOS,
                                 centering=tuple(self.spec.get('center', (.5,.5))))
        if 'push' in self.spec:
            first, end = self.spec['push']
            u = index / max(1, count - 1)
            zoom = first + (end - first) * u
            width, height = self.size
            dx, dy = width * (1 - 1/zoom), height * (1 - 1/zoom)
            fx, fy = self.spec.get('focus', (.5,.5))
            box = (dx*fx, dy*fy, width - dx*(1-fx), height - dy*(1-fy))
            image = image.resize(self.size, resample=Image.Resampling.BICUBIC, box=box)
        return image


def font(path, size, index=0):
    return ImageFont.truetype(path, size, index=index)


@lru_cache(maxsize=64)
def caption_art(clock, caption):
    margin = 66
    # A restrained two-line caption in the bottom left identifies the working view.
    timer = font(MONO, 18)
    title = font(FONT, 35)
    glyph_w = max(timer.getlength(clock), title.getlength(caption))
    w = math.ceil(glyph_w) + 2 * margin + 60
    h = 188
    layer = Image.new('RGBA', (w,h))
    shade = Image.new('RGBA',(w,h))
    shade_pixels = shade.load()
    for y in range(h):
        for x in range(w):
            left = max(0, min(1, (w - x) / 126))
            down = min(1, y / 100)
            shade_pixels[x,y] = (8,16,18,int(155 * left * down))
    layer.alpha_composite(shade)
    painter = ImageDraw.Draw(layer)
    painter.text((margin,51), clock, font=timer, fill=(218,228,224,255),
                 stroke_width=0)
    painter.text((margin,80), caption, font=title, fill=(251,249,241,255))
    return layer


class RecordingStrip:
    def __init__(self, spec, count):
        self.first = spec['first_frame']
        self.count = count
        self.strike = spec.get('contact_frame', 209)
        self.audio_fps = spec.get('source_fps', 30)
        rate = 12000
        command = ['ffmpeg','-nostdin','-v','error','-i',str(ROOT / spec['wav']),
                   '-map','0:a:0','-ac','1','-ar',str(rate),'-f','f32le','-']
        samples = array('f')
        samples.frombytes(subprocess.check_output(command))
        self.wave_x, self.end_x = 480, 1850
        self.wave_y = 105
        self.height = 165
        self.art = Image.new('RGBA',(SIZE[0],self.height))
        d = ImageDraw.Draw(self.art)
        for y in range(self.height):
            alpha = round(200 * min(1, y / 52))
            d.line((0,y,SIZE[0],y),fill=(12,25,28,alpha))
        self.muted = Image.new('RGBA',self.art.size)
        self.live = Image.new('RGBA',self.art.size)
        muted = ImageDraw.Draw(self.muted)
        live = ImageDraw.Draw(self.live)
        source_offset = spec.get('source_offset', 0.0)
        lo = round(((self.first-1)/self.audio_fps + source_offset)*rate)
        hi = round(((self.first-1+count)/self.audio_fps + source_offset)*rate)
        clip_lo, clip_hi = (round(t*rate) for t in spec.get('take', (0, len(samples)/rate)))
        span = self.end_x-self.wave_x
        for k in range(span):
            a = lo + (hi-lo)*k//span
            b = lo + (hi-lo)*(k+1)//span
            if b <= clip_lo or a >= clip_hi:
                continue
            segment = samples[max(0,a,clip_lo):min(max(a+1,b),clip_hi)]
            if not segment:
                continue
            upper = self.wave_y - max(segment)*60
            lower = self.wave_y - min(segment)*60
            x = self.wave_x+k
            muted.line((x, upper, x, lower),fill=(118,154,158,255),width=1)
            live.line((x, upper, x, lower),fill=(230,190,117,255),width=1)
        d.line((self.wave_x,self.wave_y,self.end_x,self.wave_y),fill=(115,143,143,175))
        self.art.alpha_composite(self.muted)
        contact_x = self.wave_x + round((self.strike-self.first)/count*span)
        for y in range(64,144,8):
            d.line((contact_x,y,contact_x,y+3),fill=(233,200,142,240))
        d.text((contact_x+8,43),'Hook seats',font=font(FONT,21),fill=(247,230,192,255))
        d.text((66,91),spec.get('label','Recorded tape measure'),font=font(FONT,30),fill=(247,246,236,255))
        self.frame_font = font(MONO,20)

    def over(self, picture, index):
        strip = self.art.copy()
        x = self.wave_x + round(index/self.count*(self.end_x-self.wave_x))
        if x > self.wave_x:
            strip.alpha_composite(self.live.crop((self.wave_x,0,x,self.height)),(self.wave_x,0))
        d = ImageDraw.Draw(strip)
        d.line((x,64,x,143),fill=(244,246,238,255),width=2)
        d.text((66,56),f'Frame {self.first+index}',font=self.frame_font,
               fill=(202,220,217,255))
        result = picture.copy()
        result.paste(strip,(0,SIZE[1]-self.height),strip)
        return result


class Shot:
    def __init__(self, row):
        self.row = row
        self.count = int(row['frames'])
        if self.count < 1:
            raise ValueError(row)
        self.formats = 'landscape' in row and 'portrait' in row
        if self.formats:
            self.left = Source(row['landscape'], (1184,666))
            self.right = Source(row['portrait'], (522,928))
            self.mount = Image.new('RGB', SIZE, (27,40,43))
            painter = ImageDraw.Draw(self.mount)
            painter.text((62,151), 'Landscape', font=font(FONT,27), fill=(235,235,224))
            painter.text((1338,27), 'Portrait', font=font(FONT,27), fill=(235,235,224))
        elif 'right' in row:
            self.split = row.get('split', 1040)
            self.left = Source(row['left'], (self.split-2, SIZE[1]))
            self.right = Source(row['right'], (SIZE[0]-self.split-2,SIZE[1]))
        else:
            self.left = Source(row)
            self.right = None
        self.pair_captions = ([caption_art('', label) for label in row['pair_captions']]
                              if 'pair_captions' in row else None)
        self.recording = RecordingStrip(row['wave'], self.count) if 'wave' in row else None
        self.caption = (caption_art(row.get('clock',''),row['caption'])
                        if 'caption' in row else None)

    def image(self, idx):
        base = self.left.at(idx, self.count)
        if self.formats:
            result = self.mount.copy()
            result.paste(base, (62,207))
            result.paste(self.right.at(idx,self.count), (1338,76))
        elif self.right:
            result = Image.new('RGB', SIZE, (20,34,35))
            result.paste(base,(0,0))
            result.paste(self.right.at(idx,self.count),(self.split+2,0))
            if self.pair_captions:
                for x, art in zip((0, self.split+2), self.pair_captions):
                    result.paste(art, (x,SIZE[1]-art.height),art)
        else:
            result = base
        if self.caption:
            result = result.copy()
            result.paste(self.caption, (0,SIZE[1]-self.caption.height), self.caption)
        if self.recording:
            result = self.recording.over(result,idx)
        return result


def assemble(plan):
    rows = [Shot(row) for row in plan['shots']]
    output = ROOT / plan['output']
    output.parent.mkdir(exist_ok=True, parents=True)
    temp = output.with_name(output.stem + '.building.mp4')
    transfer = plan.get('transfer', 'iec61966-2-1')
    if transfer == 'bt709':
        color_filter = TO_709
        transfer_code = 1
    elif transfer == 'iec61966-2-1':
        color_filter = ('scale=in_range=full:out_range=limited:out_color_matrix=bt709,'
                        'format=yuv420p,setparams=range=limited:color_primaries=bt709:'
                        'color_trc=iec61966-2-1:colorspace=bt709')
        transfer_code = 13
    else:
        raise ValueError(f'Unrecognized transfer {transfer}')
    deadline = None
    if os.environ.get('GPU_WHO')==WHO and os.environ.get('GPU_LABEL','').startswith('timelapse'):
        remaining=min(900-ledger()['seconds']['timelapse'],clock_line('Deadline')-time.time())-4
        if remaining<=0:
            raise TimeoutError('The timelapse queue allowance is exhausted')
        deadline=time.monotonic()+remaining
    command = [
        'ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-filter_threads','1',
        '-f','rawvideo','-pix_fmt','rgb24','-video_size','1920x1080','-r',str(FPS),
        '-i','pipe:0','-an',
        '-vf',color_filter,
        '-c:v','libx264','-preset','veryfast','-crf',str(plan.get('crf',16)),
        '-threads','6','-g','60','-color_range','tv','-color_primaries','bt709',
        '-color_trc',transfer,'-colorspace','bt709',
        '-bsf:v',f'h264_metadata=colour_primaries=1:transfer_characteristics={transfer_code}:matrix_coefficients=1',
        '-movflags','+faststart+write_colr',str(temp),
    ]
    last = None
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        try:
            for shot in rows:
                prior = last
                dissolve = min(shot.count, int(shot.row.get('dissolve', 0)))
                for idx in range(shot.count):
                    if deadline is not None and idx%15==0 and time.monotonic()>deadline:
                        raise TimeoutError('The timelapse encode reached the remaining queue allowance')
                    picture = shot.image(idx)
                    if prior is not None and idx < dissolve:
                        amount = (idx+1)/(dissolve+1)
                        picture = Image.blend(prior, picture, amount)
                    encoder.stdin.write(picture.tobytes())
                    last = picture
            encoder.stdin.close()
            status=encoder.wait(timeout=max(.01,deadline-time.monotonic()) if deadline is not None else None)
        except BaseException:
            encoder.kill()
            raise
        if status != 0:
            raise RuntimeError(f'Encoder failed for {output}')
    temp.replace(output)
    frames = sum(s.count for s in rows)
    print(f'{output.name}: {frames} frames, {frames/FPS:.3f} seconds, {len(rows)} shots')


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('plan', type=Path)
    plan = json.loads(args.parse_args().plan.read_text())
    assemble(plan)
