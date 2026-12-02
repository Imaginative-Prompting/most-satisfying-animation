"""Trace the single castle stream from its actual moving points to the floor drift.

python3 tools/check_crumble_path.py CACHE.npz cache/crumble_0.json --out REPORT.json
Distances are in the source station's coordinates. The source check compares the
first moving sample to the entire interval since the last parked sample.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from scipy import ndimage

from check_field import FieldGrid, read_pc2
from common import SCULPT_POS


def source_arc(spec):
    published=spec.get('source')
    if isinstance(published,dict) and published.get('kind')=='line':
        return published['az_deg']
    if 'wedge' in spec:
        return spec['tooth']['az_deg']
    return None


def source_distance(points,start,end,spec):
    arc=source_arc(spec)
    if arc is not None:
        # The wedge sheds along a circular arc spanning the width of a tooth.
        # The table contains the arc's middle, not a point-sized outlet.
        centre=np.asarray(SCULPT_POS[:2])
        delta=points[:,:2]-centre
        az=np.arctan2(delta[:,1],delta[:,0])
        lo,hi=np.radians(arc)
        mid=(lo+hi)/2
        az=mid+np.angle(np.exp(1j*(az-mid)))
        az=np.clip(az,lo,hi)
        published=spec.get('source')
        height_band=published.get('z_range') if isinstance(published,dict) else None
        if height_band is not None:
            # The newer domes emit across a height band on a changing,
            # noncylindrical rib. Its radius comes from the baked sculpture,
            # and cannot be reconstructed from the source table's midpoint.
            # Measure azimuth and height here, then the normal gap on the bake.
            radial_dir=np.column_stack((np.cos(az),np.sin(az)))
            radial_distance=np.maximum((delta*radial_dir).sum(axis=1),0.)
            face_xy=centre+radial_distance[:,None]*radial_dir
            bounds=np.asarray(height_band)+SCULPT_POS[2]
            face_z=np.clip(points[:,2],*bounds)
            return np.linalg.norm(points-np.column_stack((face_xy,face_z)),axis=1)
        radii=[np.linalg.norm(p[:2]-centre) for p in (start,end)]
        radial=np.column_stack((np.cos(az),np.sin(az)))
        a=np.column_stack((centre+radii[0]*radial,np.full(len(points),start[2])))
        b=np.column_stack((centre+radii[1]*radial,np.full(len(points),end[2])))
    else:
        a=np.broadcast_to(start,points.shape)
        b=np.broadcast_to(end,points.shape)
    line=b-a
    part=np.einsum('ij,ij->i',points-a,line)/np.maximum(np.einsum('ij,ij->i',line,line),1.e-15)
    return np.linalg.norm(points-(a+np.clip(part,0.,1.)[:,None]*line),axis=1)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('spec',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    spec=json.loads(a.spec.read_text())
    events=json.loads(a.cache.with_name(a.cache.stem+'_events.json').read_text())
    table=np.asarray(spec['per_frame']['rows'])
    fps=int(events['fps'])
    with np.load(a.cache,allow_pickle=False) as source:
        frames=source['frames']
        field=source['h']
        kinds=source['kind']
        parcels=source['parcels']
        grid=FieldGrid(source)
        landing_xy=grid.to_station(parcels[:,1:3])
        gx=float(source['x0'])+float(source['dx'])*np.arange(field.shape[2])
        gy=float(source['y0'])+float(source['dx'])*np.arange(field.shape[1])
        stock=float(source['vol_shed_cum'][-1])
    if len(events['trickles'])!=1 or not len(parcels):
        raise ValueError('This check requires one published stream with landed parcels')
    path=a.cache.with_name(a.cache.stem+'_spray.pc2')
    positions=read_pc2(path,frames,kinds)
    ids=np.flatnonzero(kinds==0)
    original=positions[0,ids].astype(float)
    pending=np.ones(len(ids),bool)
    birth=np.full(len(ids),-1,int)
    errors=np.zeros(len(ids))
    for i,f in enumerate(frames[1:],start=1):
        if not pending.any():break
        current=positions[i,ids]
        moving=np.max(abs(current-original),axis=1)>.0002
        new=moving&pending
        if not new.any():continue
        start=np.array([np.interp(f-1,table[:,0],table[:,j]) for j in (3,4,5)])
        end=np.array([np.interp(f,table[:,0],table[:,j]) for j in (3,4,5)])
        errors[new]=source_distance(current[new],start,end,spec)
        birth[new]=int(f)
        pending[new]=False
    brush_first=min(s['f0'] for s in events['strokes'] if s['name']!='level')
    # A single fall can generate more than one local maximum. Count genuinely
    # disconnected islands of positive floor height separately with volume.
    islands=[]
    for i in np.flatnonzero((frames>=0)&(frames<brush_first)):
        h=field[i]
        labels,n=ndimage.label(h>0,structure=np.ones((3,3),bool))
        amounts=np.sort(np.bincount(labels.ravel(),weights=h.ravel(),minlength=n+1)[1:])[::-1]
        islands.append(dict(frame=int(frames[i]),islands=n,secondary_pct=float(amounts[1:].sum()/max(h.sum(),1.e-15)*100)))
    weight=parcels[:,4]
    centre=np.average(landing_xy,axis=0,weights=weight)
    target=np.asarray(spec['landing']['xy_station'])
    delta=np.linalg.norm(landing_xy-target,axis=1)
    first_raw=int(frames[np.flatnonzero(np.any(field>0,axis=(1,2)))[0]])
    i=np.searchsorted(frames,brush_first)-1
    h=field[i]
    row,col=np.nonzero(h>0)
    occupied=grid.to_station(np.column_stack((gx[col],gy[row])))
    raw_reach=float(np.linalg.norm(occupied-target,axis=1).max()) if len(row) else None
    active=~pending
    if not active.any():raise ValueError('No tracked point ever leaves its parked position')
    peak=int(np.argmax(errors))
    geometry='published source arc' if source_arc(spec) is not None else 'corner outlet'
    if isinstance(spec.get('source'),dict) and spec['source'].get('z_range') is not None:
        geometry='angular and height limits only; surface-normal gap requires the evaluated sculpture'
    result=dict(cache=str(a.cache),source_spec=str(a.spec),source_geometry=geometry,point_count=len(ids),
                moving_count=int(active.sum()),never_moved=int(pending.sum()),
                first_motion_frame=int(birth[active].min()),last_birth_frame=int(birth[active].max()),
                first_position_distance_p50_p95_max=np.percentile(errors[active],[50,95,100]).tolist(),
                worst_origin=dict(point_index=int(ids[peak]),frame=int(birth[peak]),distance=float(errors[peak])),
                first_raw_floor_frame=first_raw,first_deposit_frame=int(parcels[:,0].min()),
                first_brush_frame=int(brush_first),max_before_brush_islands=max(r['islands'] for r in islands),
                worst_secondary_pile=max(islands,key=lambda v:v['secondary_pct']),
                first_floor_support_max_radius_at_brush=raw_reach,
                mass_weighted_landing_xy=centre.tolist(),planned_landing_xy=target.tolist(),
                centroid_offset=float(np.linalg.norm(centre-target)),furthest_parcel_offset=float(delta.max()),
                deposits_vs_stock_pct=float(weight.sum()/stock*100),before_brush=islands)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='before_brush'},indent=2))


if __name__=='__main__':
    main()
