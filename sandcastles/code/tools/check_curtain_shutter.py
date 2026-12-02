"""Independently trace rendered shutter intervals in the stored curtain PC2, after launch."""
import argparse
import json
from pathlib import Path

import numpy as np
from check_field import read_pc2, FieldGrid
from sand_sim import Ground
import common as C

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('cache',type=Path)
p.add_argument('output',type=Path)
p.add_argument('--steps',type=int,default=100,help='subdivisions of EACH 0.2-frame half shutter')
p.add_argument('--half-shutter',type=float,default=.2,help='half width of the centered exposure in frames')
args=p.parse_args()
if args.steps<1 or not 0<=args.half_shutter<=.5:
    p.error('Use a positive subdivision count and a centered half shutter in [0,.5].')
with np.load(args.cache) as d:
    FieldGrid(d)
    frames=d['frames']
    kinds=d['kind']
    zfloor=float(d['z_floor'])
    g=read_pc2(args.cache.with_name(args.cache.stem+'_spray.pc2'),frames,kinds)
ids=np.flatnonzero(kinds==2)
mold=Ground(int(args.cache.stem.split('_')[1]))
launched=np.zeros(len(ids),bool)
deepest=np.zeros(len(ids))
times=np.zeros(len(ids))
rim_out=np.zeros(len(ids),bool)
zless=np.zeros(len(ids))
tested=0
fractions=np.unique(np.r_[np.linspace(0,args.half_shutter,args.steps+1),np.linspace(1-args.half_shutter,1,args.steps+1)])
prev=g[0,ids].astype(float)
for j,f in enumerate(frames[:-1]):
    if f>=C.EV['flip0']*C.FPS:break
    new=g[j+1,ids].astype(float)
    launched|=prev[:,2]>zfloor
    active=launched&(np.max(abs(new-prev),axis=1)>1.e-7)&(np.minimum(prev[:,2],new[:,2])<=zfloor)
    indices=np.flatnonzero(active)
    if len(indices):
        a=prev[indices];v=new[indices]-a
        # Cast points already settled in XY once, at the lower of their two endpoint heights.
        steady=(abs(v[:,:2]).max(axis=1)<1.e-10)
        for fixed in (True,False):
            use=steady if fixed else ~steady
            if not np.any(use):continue
            idx=indices[use];lo=a[use];dv=v[use]
            for u in ([0.,1.] if fixed else fractions):
                pos=lo+u*dv
                below=pos[:,2]<zfloor
                if not below.any():continue
                q=pos[below];ii=idx[below]
                depth=mold._cav_h(q[:,0],q[:,1]);pen=zfloor-depth-q[:,2]
                through=(depth<=.0004)|~mold.support(q[:,0],q[:,1])
                rim_out[ii[through]]=True
                zless[ii[through]]=np.maximum(zless[ii[through]],zfloor-q[through,2])
                better=pen>deepest[ii]
                deepest[ii[better]]=pen[better];times[ii[better]]=f+u
                tested+=len(ii)
    prev=new
hit=np.flatnonzero(deepest>.0001)
result=dict(cache=str(args.cache),tested=tested,launched=int(launched.sum()),steps_per_half=args.steps,half_width=args.half_shutter,over_plastic=int(rim_out.sum()),deepest_below_rim_outside=float(zless.max()),floor_hits=len(hit),deepest=float(deepest.max()),witnesses=[dict(point=int(ids[i]),frame=float(times[i]),depth=float(deepest[i])) for i in hit[np.argsort(-deepest[hit])][:12]])
args.output.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
