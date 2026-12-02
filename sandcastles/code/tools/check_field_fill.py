"""Integrate the baked cut solid and sheet, including sand above the rim, against field arrivals."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT))
import common as C
from tools.check_drawn_fill import ORIGIN, STEP, bins, measure


def above_plane(sheet):
    """Exact integral of positive elevation above the rim over linear triangles."""
    a,b,c=sheet.transpose(1,0,2)
    area=.5*abs((b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0]))
    h=np.sort(-sheet[:,:,2],axis=1)
    low,mid,high=h.T
    vals=np.zeros(len(sheet))
    positive=low>=0
    vals[positive]=h[positive].mean(axis=1)
    one=(mid<=0)&(high>0)&~positive
    vals[one]=high[one]**3/(3*(high[one]-low[one])*(high[one]-mid[one]))
    two=(low<0)&(mid>0)
    vals[two]=h[two].mean(axis=1)+(-low[two])**3/(3*(mid[two]-low[two])*(high[two]-low[two]))
    return float(np.dot(area,vals))

def emission_crossings(cache, sidecar=None):
    path=sidecar or cache.with_name(cache.stem+'_curtain.npz')
    if not path.exists():return None
    with np.load(path,allow_pickle=False) as source:
        if 'point_t_cross' not in source:return None
        emitted=source['t_emit'];vol=source['volume'];group=source['point_emit'];cross=source['point_t_cross']
        first=np.full(len(vol),np.inf);last=np.full(len(vol),-np.inf)
        np.minimum.at(first,group,cross);np.maximum.at(last,group,cross)
        unmapped=~np.isfinite(first)
        # Unrepresented emissions can cross at any time after release. They
        # increase the upper bound only and contribute nothing to the estimate.
        first[unmapped]=emitted[unmapped]
        last[unmapped]=np.inf
        if np.any(cross < emitted[group]-1.e-7) or np.any(last<first):
            raise ValueError('Invalid crossing intervals.')
        weight=vol[group]/np.bincount(group,minlength=len(vol))[group]
        return vol,first,last,cross,weight,float(vol[unmapped].sum()/vol.sum())


def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('scene',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--reuse',action='store_true',help='read meshes already exported from this exact bake')
    p.add_argument('--retimed',action='store_true',help='allow the baked display depth to trail the solver')
    p.add_argument('--from-frame',type=int,default=150)
    p.add_argument('--to-frame',type=int,default=212)
    p.add_argument('--curtain-sidecar',type=Path,help='explicit matching emission/point ledger')
    a=p.parse_args()
    folder=a.folder
    folder.mkdir(parents=True,exist_ok=True)
    station=int(json.loads(a.cache.with_name(a.cache.stem+'_events.json').read_text())['station'])
    if not a.reuse:
        subprocess.run(['blender','-b',a.scene,'-t','2','--python-exit-code','1','-P',ROOT/'tools/export_fill_mesh.py',
                        '--',str(station),folder,'--frames',*map(str,range(a.from_frame,a.to_frame+1))],check=True)
    with np.load(a.cache,allow_pickle=False) as data:
        frame_index={int(f):i for i,f in enumerate(data['frames'])}
        poured=data['vol_poured_cum']
        airborne=data['vol_air_curtain']
        available=data['vol_cup_packed']+data['vol_mound_loose']
        bulk=float(data['bulk'])
        fill_d=data['fill_d']
    static=np.load(folder/'static.npz')
    full=float(static['full_volume'])
    cast=np.ascontiguousarray(static['cast'],dtype=float)
    inner=np.ascontiguousarray(static['inner'],dtype=float)
    rim=cast.copy()
    rim[:,:,2]=0
    cast_index=bins(cast)
    inner_index=bins(inner)
    crossings=emission_crossings(a.cache,a.curtain_sidecar)
    by_mesh={}
    rows=[]
    for item in json.loads((folder/'frames.json').read_text()):
        f=item['frame'];i=frame_index[f]
        if not a.retimed and abs(item['depth']-fill_d[i])>.00002:
            raise ValueError(f'f{f}: fill depth in bake differs from selected cache')
        name=item['sheet']
        if name not in by_mesh:
            sheet=np.load(folder/name).astype(float)
            cut=item['cut_volume']
            above=0.;drawn=cut;inner_drawn=cut;lift=0.
            if len(sheet):
                if sheet[:,:,2].max()>item['cut_depth']+1e-6:
                    raise ValueError(f'f{f}: surface crosses the cut cap')
                lower=ORIGIN+STEP*np.floor((sheet[:,:,:2].mean(axis=1)-ORIGIN)/STEP)
                if (sheet[:,:,:2]<lower[:,None,:]-1e-6).any() or (sheet[:,:,:2]>lower[:,None,:]+STEP+1e-6).any():
                    raise ValueError('Surface triangles do not match the reference aperture grid.')
                ca=measure(sheet,cast,*cast_index,item['cut_depth'])
                inn=measure(sheet,inner,*inner_index,item['cut_depth'])
                above=above_plane(sheet)
                above_cast=measure(sheet,rim,*cast_index,item['cut_depth'])[1] if above else 0.
                drawn=cut+ca[1]-ca[2]+max(0.,above-above_cast)
                inner_drawn=cut+inn[1]-ca[2]
                lift=max(0.,float(-sheet[:,:,2].min()))
            by_mesh[name]=(drawn,inner_drawn,above,lift)
        drawn,inner_drawn,above,lift=by_mesh[name]
        # The clearance between the actual cast and plastic is air. The cast
        # computation counts the full above-rim sheet, even outside the cast
        # footprint. The inner result also fills the intentional clearance.
        factor=C.SCALE**3
        dest=100/full
        absolute=drawn/factor
        rec=dict(frame=f,drawn_pct=drawn*dest,cut_pct=item['cut_volume']*dest,clearance_filled_pct=inner_drawn*dest,
                         above_rim_pct=above*dest,above_rim_mold_units=lift,
                         available_geom_pct=available[i]*factor*dest,landed_loose_pct=poured[i]*factor*dest,
                         left_lip_loose_pct=(poured[i]+airborne[i])*factor*dest,
                         gap_to_assigned_geom_pts=(absolute-available[i])*factor*dest,
                         gap_to_landed_loose_pts=(absolute-poured[i])*factor*dest,
                         gap_to_left_lip_loose_pts=(absolute-poured[i]-airborne[i])*factor*dest,
                         # Packed below the rim and loose above gives an upper
                         # mass requirement when some of the lower heap is loose.
                         packed_below_loose_above_gap_pts=((drawn-above)*bulk+above-poured[i]*factor)*dest)
        if crossings is not None:
            v,first,last,actual,wt,_=crossings
            lo=v[last<=f/C.FPS].sum()*factor*dest
            hi=v[first<=f/C.FPS].sum()*factor*dest
            estimate=wt[actual<=f/C.FPS].sum()*factor*dest
            rec.update(crossed_lower_pct=lo,crossed_upper_pct=hi,crossed_estimate_pct=estimate,
                       draw_minus_crossed_lower_pts=rec['drawn_pct']-lo,
                       draw_minus_crossed_upper_pts=rec['drawn_pct']-hi,
                       draw_minus_crossed_estimate_pts=rec['drawn_pct']-estimate,
                       mass_minus_crossed_lower_pts=rec['drawn_pct']+(bulk-1)*rec['cut_pct']-lo)
        rows.append(rec)
    keys=('gap_to_assigned_geom_pts','gap_to_landed_loose_pts','gap_to_left_lip_loose_pts',
          'packed_below_loose_above_gap_pts','above_rim_pct','above_rim_mold_units')
    if crossings is not None:
        keys+=('draw_minus_crossed_lower_pts','draw_minus_crossed_estimate_pts','draw_minus_crossed_upper_pts',
               'mass_minus_crossed_lower_pts')
    worst={k:{'frame':r['frame'],'value':r[k]} for k in keys for r in [max(rows,key=lambda row:row[k])]}
    positive=[row for row in rows if row['drawn_pct']>1.e-8]
    tightest=max(positive,key=lambda row:row['gap_to_landed_loose_pts']) if positive else None
    margin=None if tightest is None else dict(frame=tightest['frame'],cast_points=-tightest['gap_to_landed_loose_pts'])
    report=dict(cache=str(a.cache),scene=str(a.scene),frames_checked=len(rows),full_cast_local_volume=full,
                closest_nonempty_margin=margin,
                unsampled_emission_volume_share=crossings[-1] if crossings is not None else None,
                worst=worst,frames=rows)
    (folder/'drawn-field.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(worst,indent=2))


if __name__=='__main__':run()
