#!/usr/bin/env python3
"""Measure apparent edge motion directly from decoded video, in pixels at 960 px width.

Each frame step is the mean of local median displacement magnitudes in the
outer 12.5% of each edge, divided into 16 non-overlapping sectors. Only sectors
with at least three bidirectionally consistent optical-flow tracks contribute.
The four edges get equal weight when observed. A sustained direction reversal
requires the coherent edge field to turn through at least 110 degrees between
adjacent quarter-second windows, with at least 0.65 px/frame on each side.
Pass --wrap only for a complete loop; a single-station proof has an open end.
"""
import argparse
import csv
import json
from pathlib import Path
import sys

import cv2
import numpy as np


WIDTH=480
REPORT_WIDTH=960
cv2.setNumThreads(1)


def gray(frame):
    aspect=frame.shape[0]/frame.shape[1]
    return cv2.resize(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),(WIDTH,round(WIDTH*aspect)),interpolation=cv2.INTER_AREA)


def sectors(image):
    h,w=image.shape
    mx,my=round(w*.125),round(h*.125)
    for edge in range(4):
        for j in range(4):
            if edge<2:
                x0,x1=(0,mx) if edge==0 else (w-mx,w)
                y0,y1=round(j*h/4),round((j+1)*h/4)
            else:
                x0,x1=mx+round(j*(w-2*mx)/4),mx+round((j+1)*(w-2*mx)/4)
                y0,y1=(0,my) if edge==2 else (h-my,h)
            yield x0,y0,x1,y1


def track_sectors(a,b,boxes):
    starts=[];groups=[]
    for i,(x0,y0,x1,y1) in enumerate(boxes):
        points=cv2.goodFeaturesToTrack(a[y0:y1,x0:x1],24,.008,4,blockSize=5)
        if points is not None:
            starts.append(points.reshape(-1,2)+np.array([x0,y0],np.float32))
            groups.extend([i]*len(points))
    grouped=np.full((len(boxes),2),np.nan)
    magnitudes=np.full(len(boxes),np.nan)
    if starts:
        p=np.concatenate(starts)
        args=dict(winSize=(21,21),maxLevel=4,criteria=(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,30,.015))
        q,status,error=cv2.calcOpticalFlowPyrLK(a,b,p,None,**args)
        back,back_status,_=cv2.calcOpticalFlowPyrLK(b,a,q,None,**args)
        good=(status[:,0]>0)&(back_status[:,0]>0)&(np.linalg.norm(p-back,axis=1)<.85)&(error[:,0]<32)
        good&=(q[:,0]>=0)&(q[:,1]>=0)&(q[:,0]<b.shape[1])&(q[:,1]<b.shape[0])
        groups=np.asarray(groups)
        for i in np.unique(groups[good]):
            delta=(q-p)[good&(groups==i)]*(REPORT_WIDTH/WIDTH)
            if len(delta)>=3:
                grouped[i]=np.median(delta,axis=0)
                magnitudes[i]=np.median(np.linalg.norm(delta,axis=1))
    return magnitudes,grouped


def measure(a,b,boxes):
    magnitudes,grouped=track_sectors(a,b,boxes)
    # At a fast push or occlusion, old features leave the picture. Features
    # entering at the same edges can still measure their step by tracking
    # backward. Keep the independently observed direction and coverage.
    if np.isfinite(magnitudes).sum()<6:
        rev,back=track_sectors(b,a,boxes)
        missing=~np.isfinite(magnitudes)&np.isfinite(rev)
        magnitudes[missing]=rev[missing]
        grouped[missing]=-back[missing]
    finite=np.isfinite(magnitudes)
    edges=[]
    for edge in range(4):
        m=magnitudes[4*edge:4*edge+4]
        if np.isfinite(m).any():edges.append(np.nanmean(m))
    return float(np.mean(edges)) if edges else None,grouped,int(finite.sum())


def reversals(vectors,fps,wrap=False):
    width=max(2,round(.25*fps))
    threshold=np.cos(np.deg2rad(110.))
    length=len(vectors)
    if wrap and length>=2*width:
        vectors=np.concatenate([vectors[-width:],vectors,vectors[:width]])
        stop=width+length
    else:
        wrap=False
        stop=length-width+1
    candidates=[]
    for i in range(width,stop):
        windows=[vectors[i-width:i],vectors[i:i+width]]
        av=[]
        for w in windows:
            count=np.isfinite(w[:,:,0]).sum(axis=0)
            v=np.nansum(w,axis=0)/np.maximum(1,count)[:,None]
            v[count<.6*width]=np.nan
            av.append(v)
        a,b=av
        supported=np.isfinite(a[:,0])&np.isfinite(b[:,0])
        if supported.sum()<4:continue
        a,b=a[supported],b[supported]
        # Each contributing sector has equal influence on the field direction.
        ea=np.mean(np.sum(a*a,axis=1)); eb=np.mean(np.sum(b*b,axis=1))
        if min(ea,eb)<.65**2:continue
        cosine=float(np.mean(np.sum(a*b,axis=1))/np.sqrt(ea*eb))
        if cosine<=threshold:candidates.append((i-width if wrap else i,cosine))
    peaks=[]
    last=None
    for frame,cosine in candidates:
        if last is None or frame-last>width:
            peaks.append((frame,cosine))
        elif cosine<peaks[-1][1]:
            peaks[-1]=(frame,cosine)
        last=frame
    if wrap and len(peaks)>1 and length-candidates[-1][0]+candidates[0][0]<=width:
        if peaks[0][1]<=peaks[-1][1]:peaks.pop()
        else:peaks.pop(0)
    return [f for f,_ in peaks]


def summarize(rows,vectors,fps,wrap=False):
    valid=[r['px_960'] for r in rows if r['px_960'] is not None]
    if not valid:raise ValueError('No frame step had enough trackable edge texture.')
    stats=np.array([np.mean(valid),np.percentile(valid,95),np.max(valid)])
    reverse=[rows[i]['from_frame'] for i in reversals(vectors,fps,wrap)]
    return dict(steps=len(rows),measured=len(valid),sparse_steps=sum(r['sectors']<4 for r in rows),
                mean_px=float(stats[0]),p95_px=float(stats[1]),
                max_px=float(stats[2]),pct_halfwidth=(stats/480*100).tolist(),reversals=len(reverse),
                reversal_frames=reverse,min_sectors=min(r['sectors'] for r in rows),median_sectors=float(np.median([r['sectors'] for r in rows])))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('movie',type=Path);p.add_argument('--station-seconds',type=float,default=8.)
    p.add_argument('--wrap',action='store_true');p.add_argument('--json',type=Path);p.add_argument('--csv',type=Path)
    a=p.parse_args()
    cap=cv2.VideoCapture(str(a.movie))
    fps=cap.get(cv2.CAP_PROP_FPS)
    ok,frame=cap.read()
    if not ok or fps<=0 or a.station_seconds<=0:p.error('A readable movie and positive station duration are required.')
    first=previous=gray(frame);boxes=list(sectors(first))
    seg=round(fps*a.station_seconds)
    if seg<1:p.error('Station shorter than one frame.')
    rows=[];vectors=[]
    while True:
        ok,frame=cap.read()
        if not ok and not a.wrap:break
        current=gray(frame) if ok else first
        px,v,n=measure(previous,current,boxes)
        i=len(rows)
        rows.append(dict(from_frame=i,to_frame=i+1 if ok else 0,time_s=i/fps,station=i//seg,px_960=px,
                         pct_halfwidth=None if px is None else px/480*100,sectors=n))
        vectors.append(v)
        if not ok:break
        previous=current
    cap.release()
    if not rows:p.error('At least two frames are required.')
    vectors=np.array(vectors)
    regions=[(f'station {i//seg}',i,min(i+seg,len(rows))) for i in range(0,len(rows),seg)]
    regions.append(('whole file',0,len(rows)))
    sums={name:summarize(rows[start:end],vectors[start:end],fps,a.wrap and name=='whole file') for name,start,end in regions}
    print(a.movie)
    print('range         mean_px   p95_px   max_px     mean/p95/max % half-width     reversals  measured')
    for name,s in sums.items():
        pct='/'.join(f'{v:.2f}' for v in s['pct_halfwidth'])
        print(f"{name:12} {s['mean_px']:8.2f} {s['p95_px']:8.2f} {s['max_px']:8.2f}   {pct:>24} {s['reversals']:10}  {s['measured']}/{s['steps']}")
    if a.csv:
        with a.csv.open('w',newline='') as out:
            w=csv.DictWriter(out,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    if a.json:
        a.json.write_text(json.dumps(dict(movie=str(a.movie),fps=fps,wrap=a.wrap,station_seconds=a.station_seconds,
                            summary=sums,frames=rows),indent=2,allow_nan=False)+'\n')


if __name__=='__main__':main()
