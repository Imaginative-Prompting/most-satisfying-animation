#!/usr/bin/env python3
"""Show every frame starting in [second, second+1) at phone width, left to right.

The default is one continuous row. --columns N wraps that row without dropping
frames. Numbered directory images use their actual frame numbers at --fps (30
by default); specify --frame-step for a deliberately sparse draft. Labels give
the file or decoded frame and its presentation time. PNGs are saved under
scratch/astra/phone-sheets unless --out is supplied.
"""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess

from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]


def sort_key(path):
    return [int(s) if s.isdigit() else s.lower() for s in re.split(r'(\d+)',path.name)]


def images(directory,start,fps,step,station_seconds):
    paths=sorted((p for p in directory.iterdir() if p.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.tif','.tiff')),key=sort_key)
    if not paths:raise ValueError('The directory contains no supported images.')
    segments=[re.fullmatch(r'seg(\d+)_(\d+)',p.stem) for p in paths]
    numbers=[re.search(r'(\d+)$',p.stem) for p in paths]
    if all(segments):
        first_segment=min(int(s[1]) for s in segments)
        numbers=[(int(s[1])-first_segment)*round(station_seconds*fps)+int(s[2]) for s in segments]
    elif all(numbers):
        numbers=[int(s[1]) for s in numbers]
    else:
        numbers=[i*step for i in range(len(paths))]
    indexed=dict(zip(numbers,paths))
    if len(indexed)!=len(paths):raise ValueError('The directory contains duplicate frame numbers.')
    first,stop=math.ceil(start*fps),math.ceil((start+1)*fps)
    first+=(min(numbers)-first)%step
    for i in range(first,stop,step):
        if i not in indexed:raise ValueError(f'Frame {i} is missing in {directory}.')
        path=indexed[i]
        with Image.open(path) as image:yield image.convert('RGB'),path.stem,float(i/fps)


def movie(path,start,width):
    details=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_frames',
         '-show_streams','-show_entries','frame=best_effort_timestamp,pkt_duration:stream=width,height,time_base,duration_ts,start_pts,color_transfer',
         '-of','json',path]))
    stream=details['streams'][0]
    tb=Fraction(stream['time_base'])
    frames=details['frames']
    t0=int(frames[0]['best_effort_timestamp'])
    times=[(int(f['best_effort_timestamp'])-t0)*tb for f in frames]
    ids=[i for i,t in enumerate(times) if start<=t<start+1]
    end=(int(stream.get('start_pts',t0))-t0+int(stream['duration_ts']))*tb if 'duration_ts' in stream else times[-1]+(times[-1]-times[-2])
    if end<start+1 or not ids:raise ValueError('The requested second extends beyond the video.')
    height=round(width*stream['height']/stream['width'])
    filters=[f'select=between(n\\,{ids[0]}\\,{ids[-1]})']
    if stream.get('color_transfer')=='bt709':
        filters+=['colorspace=ispace=bt709:itrc=bt709:iprimaries=bt709:irange=tv:space=bt709:trc=srgb:primaries=bt709:range=tv:format=yuv444p12',
                  f'scale={width}:{height}:flags=lanczos:in_color_matrix=bt709:in_range=limited:out_range=full']
    else:filters.append(f'scale={width}:{height}:flags=lanczos')
    command=['ffmpeg','-v','error','-nostdin','-threads','2','-i',path,'-an','-vf',','.join(filters),'-fps_mode','passthrough',
             '-frames:v',str(len(ids)),'-f','rawvideo','-pix_fmt','rgb24','pipe:1']
    with subprocess.Popen(command,stdout=subprocess.PIPE) as proc:
        for i in ids:
            data=proc.stdout.read(width*height*3)
            if len(data)!=width*height*3:raise ValueError(f'Missing decoded frame {i}.')
            yield Image.frombytes('RGB',(width,height),data),f'f{i}',float(times[i])
        if proc.wait():raise ValueError('Video decoder failed.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path);p.add_argument('second',type=Fraction)
    p.add_argument('--w',type=int,default=480);p.add_argument('--out','--output',type=Path)
    p.add_argument('--columns',type=int,help='wrap after N frames')
    p.add_argument('--fps',type=Fraction,default=Fraction(30),help='frame-directory rate')
    p.add_argument('--station-seconds',type=Fraction,default=Fraction(8),help='duration for directories with segK_FFFF frames from multiple stations')
    p.add_argument('--frame-step',type=int,default=1,help='distance between numbered directory images')
    a=p.parse_args()
    if a.second<0 or a.w<1 or a.fps<=0 or a.station_seconds<=0 or a.frame_step<1 or (a.columns is not None and a.columns<1):
        p.error('Use a nonnegative start time and positive dimensions/rate/step.')
    seq=images(a.input,a.second,a.fps,a.frame_step,a.station_seconds) if a.input.is_dir() else movie(a.input,a.second,a.w)
    cells=[]
    for img,label,t in seq:
        h=round(img.height*a.w/img.width)
        if img.size!=(a.w,h):img=img.resize((a.w,h),Image.Resampling.LANCZOS)
        if cells and img.size!=cells[0][0].size:p.error('The frame dimensions change within this second.')
        cells.append((img,label,t))
    if not cells:p.error('No frames in the requested second.')
    cols=min(len(cells),a.columns or len(cells));cell_h=cells[0][0].height+20
    sheet=Image.new('RGB',(cols*a.w,math.ceil(len(cells)/cols)*cell_h),(25,25,25))
    draw=ImageDraw.Draw(sheet)
    for j,(img,label,t) in enumerate(cells):
        x,y=(j%cols)*a.w,(j//cols)*cell_h
        sheet.paste(img,(x,y));draw.text((x+5,y+img.height+3),f'{label}    {t:.3f} s',fill=(235,235,235))
    target=a.out or ROOT/'scratch/astra/phone-sheets'/f'{a.input.stem}-{float(a.second):g}s-{a.w}px.png'
    target.parent.mkdir(parents=True,exist_ok=True);sheet.save(target)
    print(f'{target}: {len(cells)} consecutive input frames, {a.w} px per frame, sheet {sheet.width}×{sheet.height}.')


if __name__=='__main__':main()
