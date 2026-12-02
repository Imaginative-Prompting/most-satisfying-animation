"""Inspect single-picture brightness changes throughout a completed loop."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from encode import FROM_709, media_info
from pair_check import digest


def track(image, neighbor, points):
    settings = dict(winSize=(15,15), maxLevel=3)
    candidate, valid, _ = cv2.calcOpticalFlowPyrLK(image, neighbor, points, None, **settings)
    back, returned, _ = cv2.calcOpticalFlowPyrLK(neighbor, image, candidate, None, **settings)
    h,w = image.shape
    x,y = candidate[:,0,0],candidate[:,0,1]
    good = valid[:,0].astype(bool) & returned[:,0].astype(bool)
    good &= np.linalg.norm(points[:,0]-back[:,0],axis=1) < .3
    good &= (x>3) & (x<w-3) & (y>3) & (y<h-3)
    return candidate,good


def luminance(image, points):
    return cv2.remap(image, points[:,:,0], points[:,:,1], cv2.INTER_LINEAR)[:,0]


def audit(movie, output):
    video = next(v for v in media_info(movie)['streams'] if v['codec_type']=='video')
    w,h = video['width']//6,video['height']//6
    cmd = ['ffmpeg','-v','error','-threads','2','-i',str(movie),'-map','0:v:0',
           '-filter_threads','1','-vf',FROM_709+f',scale={w}:{h}:flags=area,format=rgb24',
           '-f','rawvideo','-pix_fmt','rgb24','-']
    rgb=np.frombuffer(subprocess.check_output(cmd),dtype=np.uint8).reshape(-1,h,w,3)
    if len(rgb)!=720:
        raise ValueError('Expected all 720 native movie pictures')
    gray=[cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY) for frame in rgb]
    soft=[cv2.GaussianBlur(frame.astype(np.float32),(5,5),.85) for frame in gray]
    rows=[]
    for i,frame in enumerate(gray):
        before=(i-1)%len(gray)
        after=(i+1)%len(gray)
        pts=cv2.goodFeaturesToTrack(frame,300,.018,5,blockSize=5)
        p0,ok0=track(frame,gray[before],pts)
        p2,ok2=track(frame,gray[after],pts)
        ok=ok0 & ok2
        center=luminance(soft[i],pts)[ok]
        expected=(luminance(soft[before],p0)[ok]+luminance(soft[after],p2)[ok])/2
        residual=center-expected
        rows.append(dict(frame=i+1,tracks=int(ok.sum()),
                         median_signed=round(float(np.median(residual)),4),
                         median_absolute=round(float(np.median(abs(residual))),4),
                         p95_absolute=round(float(np.percentile(abs(residual),95)),4)))
    # Inspect isolated exposures and local brightness changes. Include neighboring
    # pictures so fast real motion can be distinguished from a one-frame flash.
    selected=[]
    for key in ('median_signed','p95_absolute'):
        for row in sorted(rows,key=lambda r:abs(r[key]),reverse=True):
            f=row['frame']
            if all(min((f-other)%720,(other-f)%720)>8 for other in selected):
                selected.append(f)
                break
    if 1 not in selected:selected.append(1)
    output.mkdir(parents=True,exist_ok=True)
    sheet=Image.new('RGB',(3*(w+9)+9,len(selected)*(h+41)+8),'#20282b')
    draw=ImageDraw.Draw(sheet)
    for j,f in enumerate(selected):
        for k,n in enumerate((f-1,f,f+1)):
            index=(n-1)%720
            x=9+k*(w+9)
            y=8+j*(h+41)
            sheet.paste(Image.fromarray(rgb[index]),(x,y))
            draw.text((x,y+h+4),f'Picture {index+1}',fill='#e7e3da',font_size=16)
    sheet.save(output/'viewed-triplets.jpg',quality=96)
    summary=dict(movie=str(movie),sha256=digest(movie),pictures=len(rows),thumbnail=[w,h],
                 method='At every picture, track up to 300 corners one picture backward and forward. Compare smoothed luma with the average of the two tracked neighbors. Retain tracks with under 0.3 thumbnail pixel round-trip error. Values use an 8-bit display scale.',
                 minimum_tracks=min(r['tracks'] for r in rows),
                 maximum_absolute_frame_median=max(abs(r['median_signed']) for r in rows),
                 typical_median_absolute=round(float(np.median([r['median_absolute'] for r in rows])),4),
                 maximum_p95_absolute=max(r['p95_absolute'] for r in rows),
                 seam=rows[0],reviewed_frames=selected)
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('movie',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    cv2.setNumThreads(2)
    audit(a.movie,a.output)
