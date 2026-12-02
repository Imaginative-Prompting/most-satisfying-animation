"""Measure neighboring frames either side of the loop point shown in the final shot."""
import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageChops, ImageStat

from assemble import ROOT, SIZE, Shot, display_filter
from rebuild_film import plate_catalogue


def differences(images):
    return [[round(x, 3) for x in ImageStat.Stat(ImageChops.difference(a,b)).mean]
            for a,b in zip(images, images[1:])]


def examine(cut):
    rows=cut['shots']
    last_group=rows[-1]['group']
    first=next(i for i,row in enumerate(rows) if row['group']==last_group)
    first_frame=sum(row['frames'] for row in rows[:first])
    catalogue=plate_catalogue()
    native=[]
    for row in rows[first:]:
        manifest=catalogue[row['source']]
        start=manifest['frame']
        step=manifest.get('frame_step',1)
        period=manifest['source_period']
        native.extend(1+(start+i*step-1)%period for i in range(row['frames']))
    if native!=list(range(316,361))+list(range(1,146)):
        raise ValueError('The closing camera failed to cross the native loop as specified')
    join=native.index(1)
    local=range(join-2,join+2)
    indices=[first_frame+i for i in local]
    expression='+'.join(f'eq(n,{i})' for i in indices)
    vf=f"select='{expression}',"+display_filter(cut.get('transfer','iec61966-2-1'))
    buffer=subprocess.check_output(['ffmpeg','-v','error','-nostdin','-filter_threads','1',
        '-i',str(ROOT/cut['output']),'-vf',vf,'-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-'])
    bytes_per_frame=SIZE[0]*SIZE[1]*3
    if len(buffer)!=len(indices)*bytes_per_frame: raise ValueError('The decoder skipped a seam frame')
    decoded=[Image.frombytes('RGB',SIZE,buffer[i:i+bytes_per_frame]) for i in range(0,len(buffer),bytes_per_frame)]
    source=[Shot(rows[first]).image(i) for i in local]
    source_deltas=differences(source)
    decoded_deltas=differences(decoded)
    for actual,expected in zip(decoded_deltas,source_deltas):
        if max(abs(a-b) for a,b in zip(actual,expected))>1.0:
            raise ValueError('The compression changes the motion at the shown loop point')
    return dict(file=cut['output'],native_frame_pairs=[[359,360],[360,1],[1,2]],
                encoded_frame_indices=indices,source_mean_absolute_rgb_changes=source_deltas,
                decoded_mean_absolute_rgb_changes=decoded_deltas,source_extent=[316,360,1,145])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cut',type=Path)
    parser.add_argument('--report',type=Path)
    options=parser.parse_args()
    data=examine(json.loads(options.cut.read_text()))
    value=json.dumps(data,indent=2)
    if options.report:options.report.write_text(value+'\n')
    print(value)
