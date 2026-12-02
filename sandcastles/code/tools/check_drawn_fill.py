"""Integrate the actual packed-solid and surface-sheet union in a baked station.

python3 tools/check_drawn_fill.py K TAG --scene scratch/r6/segK.blend --json OUT
In mold-local coordinates, z measures depth below the rim. All three mesh
profiles are piecewise-linear height fields. Each overlap of two XY-projected
triangles is a convex polygon. Clip at the height crossing and integrate
the resulting linear height difference exactly, including at the sheet edge.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from numba import njit

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import common as C
from tools.check_fill import analyze

N=200
ORIGIN=-.75
STEP=1.5/N


@njit(cache=True)
def bin_at(x):
    return min(N-1,max(0,int(np.floor((x-ORIGIN)/STEP))))


@njit(cache=True)
def bins(tri):
    counts=np.zeros(N*N,dtype=np.int64)
    for pass_id in range(2):
        if pass_id:
            starts=np.zeros(len(counts)+1,dtype=np.int64)
            starts[1:]=np.cumsum(counts)
            cursor=starts[:-1].copy()
            faces=np.empty(starts[-1],dtype=np.int32)
        for i,t in enumerate(tri):
            for y in range(bin_at(t[:,1].min()),bin_at(t[:,1].max())+1):
                for x in range(bin_at(t[:,0].min()),bin_at(t[:,0].max())+1):
                    cell=y*N+x
                    if pass_id:
                        faces[cursor[cell]]=i
                        cursor[cell]+=1
                    else:counts[cell]+=1
    return starts,faces


@njit(cache=True)
def clip(source,n,target,ax,ay,bias):
    # Keep points for which ax*x + ay*y + bias >= 0.
    out=0
    for i in range(n):
        prev=(i+n-1)%n
        x,y=source[i]
        u,v=source[prev]
        h=ax*x+ay*y+bias
        g=ax*u+ay*v+bias
        if (h>=0)!=(g>=0):
            t=g/(g-h)
            target[out,0]=u+t*(x-u)
            target[out,1]=v+t*(y-v)
            out+=1
        if h>=0:
            target[out,0]=x
            target[out,1]=y
            out+=1
    return out


@njit(cache=True)
def plane(t):
    x,y,z=t[0]
    dx,dy,dz=t[1]-t[0]
    ex,ey,ez=t[2]-t[0]
    det=dx*ey-dy*ex
    a=(dz*ey-dy*ez)/det
    b=(dx*ez-dz*ex)/det
    return a,b,z-a*x-b*y


@njit(cache=True)
def integral(points,n,a,b,c):
    area=val=0.
    for i in range(1,n-1):
        x,y=points[0]
        u,v=points[i]
        p,q=points[i+1]
        w=abs((u-x)*(q-y)-(v-y)*(p-x))*.5
        area+=w
        val+=w*(a*(x+u+p)/3+b*(y+v+q)/3+c)
    return area,val


@njit(cache=True)
def measure(sheet,base,starts,faces,cap):
    area=under=solid_overlap=intrude_area=0.
    excursion=-1e20
    witness_x=witness_y=0.
    s=np.empty((12,2)); work=np.empty_like(s); clipped=np.empty_like(s)
    for leaf in sheet:
        # The evaluated grid triangles are subdivisions of one original XY
        # cell. The centroid chooses that cell without ambiguous rim rounding.
        cell=bin_at(leaf[:,1].mean())*N+bin_at(leaf[:,0].mean())
        la,lb,lc=plane(leaf)
        for idx in faces[starts[cell]:starts[cell+1]]:
            t=base[idx]
            n=3
            for j in range(3):
                s[j,0]=leaf[j,0]
                s[j,1]=leaf[j,1]
            for j in range(3):
                x,y=t[j,:2]
                u,v=t[(j+1)%3,:2]
                n=clip(s,n,work,y-v,u-x,x*v-u*y)
                temp=s
                s=work
                work=temp
                if n<3:break
            if n<3:continue
            ar,_=integral(s,n,0.,0.,1.)
            if ar<1.e-17:continue
            area+=ar
            ba,bb,bc=plane(t)
            a,b,c=ba-la,bb-lb,bc-lc
            usable=clip(s,n,clipped,a,b,c)
            positive,volume=integral(clipped,usable,a,b,c)
            intrude_area+=ar-positive
            under+=volume
            # The cut sits below the whole open sheet (asserted by the caller).
            in_solid=clip(s,n,clipped,ba,bb,bc-cap)
            _,overlap=integral(clipped,in_solid,ba,bb,bc-cap)
            solid_overlap+=overlap
            for j in range(n):
                x,y=s[j]
                penetration=-(a*x+b*y+c)
                if penetration>excursion:
                    excursion=penetration
                    witness_x,witness_y=x,y
    return area,under,solid_overlap,intrude_area,excursion,witness_x,witness_y


def measure_station(folder,k,tag,arrival_report):
    static=np.load(folder/'static.npz')
    cavity=float(static['full_volume'])
    base={name:np.ascontiguousarray(static[name],dtype=float) for name in ('cast','inner','outer')}
    index={name:bins(t) for name,t in base.items()}
    if arrival_report:
        d=json.loads(arrival_report.read_text())
        assert d['summary']['tag']==tag and d['summary']['station']==k
        arrival,grid=d['fill_frames'],d['fill']['full_cavity_station_units_cubed']
    else:
        arrival,details=analyze(k,tag)
        grid=details['full_cavity_station_units_cubed']
    frames=json.loads((folder/'frames.json').read_text())
    results={}
    rows=[]
    for item in frames:
        name=item['sheet']
        if name not in results:
            sheet=np.load(folder/name).astype(float)
            cut=item['cut_volume']
            snap=dict(cut_pct=100*cut/cavity,sheet_triangles=len(sheet),cast_union_pct=100*cut/cavity,
                      cavity_union_pct=100*cut/cavity,rim_min=None,outer_missing_area=0.,outer_penetration=None,
                      inner_penetration=None,inner_missing_area=0.)
            if len(sheet):
                if sheet[:,:,2].max()>item['cut_depth']+1.e-6:
                    raise ValueError('Surface crosses the solid cap; need the general two-plane overlap.')
                # Domain tiling is checked because the integration hashes one
                # grid cell per face. This flags future retopology immediately.
                if np.ptp(sheet[:,:,:2],axis=1).max()>STEP+1.e-6:
                    raise ValueError('Surface spans multiple grid cells.')
                lower=ORIGIN+STEP*np.floor((sheet[:,:,:2].mean(axis=1)-ORIGIN)/STEP)
                if (sheet[:,:,:2]<lower[:,None,:]-1.e-6).any() or (sheet[:,:,:2]>lower[:,None,:]+STEP+1.e-6).any():
                    raise ValueError('Surface triangles do not match the aperture grid.')
                a,b,c=sheet.transpose(1,0,2)
                projected=.5*abs((b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])).sum()
                got={key:measure(sheet,t,*index[key],item['cut_depth']) for key,t in base.items()}
                ca,inn,outer=[got[key] for key in ('cast','inner','outer')]
                snap.update(rim_min=float(sheet[:,:,2].min()),sheet_area=projected,
                            cast_union_pct=100*(cut+ca[1]-ca[2])/cavity,
                            cavity_union_pct=100*(cut+inn[1]-ca[2])/cavity,
                            outer_missing_area=max(0.,projected-outer[0]),outer_penetration=outer[4],
                            inner_missing_area=max(0.,projected-inn[0]),inner_penetration=inn[4],
                            outer_witness=outer[5:],inner_witness=inn[5:],inner_intrusion_area=inn[3])
            results[name]=snap
        f=item['frame']
        # Convert the earlier grid-normalized grain volumes back to physical
        # volume, then to percent of this actual full watertight cast mesh.
        factor=grid*C.SCALE**3/cavity
        crossed={key:arrival[f][key]*factor for key in ('centre_volume_pct','overlap_volume_pct','max_drawn_contact_volume_pct')}
        rows.append(dict(frame=f,**crossed,**results[name]))
    return dict(station=k,tag=tag,frame_count=len(rows),full_cast_volume_local=cavity,frames=rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('station',type=int);p.add_argument('tag');p.add_argument('--scene',type=Path,required=True)
    p.add_argument('--frames',type=int,nargs='+',default=range(168,207));p.add_argument('--exported',type=Path)
    p.add_argument('--arrival-report',type=Path);p.add_argument('--json',type=Path,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder=a.exported or Path(tmp)
        if not a.exported:
            subprocess.run(['blender','-b',a.scene,'--threads','2','--python-exit-code','1','-P',
                            ROOT/'tools/export_fill_mesh.py','--',str(a.station),folder,'--frames',*map(str,a.frames)],check=True)
        out=measure_station(folder,a.station,a.tag,a.arrival_report)
        out['scene']=str(a.scene)
        a.json.write_text(json.dumps(out,indent=2)+'\n')
        worst=max(out['frames'],key=lambda r:r['cavity_union_pct']-r['centre_volume_pct'])
        print(a.station,worst['frame'],worst['cavity_union_pct']-worst['centre_volume_pct'])


if __name__=='__main__':main()
