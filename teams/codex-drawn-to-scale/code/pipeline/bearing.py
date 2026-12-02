"""Find a true bearing between the actual conical point and the hinged pull eye.

The eye is free to translate along world X. For each overlapping patch of the
needle and left inside wall viewed along X, both surfaces are affine planes in
(Y,Z). The first contact is the smallest difference in their X coordinates.
A linear function on two overlapping projected triangles reaches its minimum
at either an included vertex or an edge intersection, so those fifteen tests
per candidate triangle pair are sufficient.
"""
from functools import lru_cache
import math
from pathlib import Path

import numpy as np


@lru_cache(maxsize=1)
def profiles():
    path=Path(__file__).with_name("bearing-meshes.npz")
    with np.load(path) as data:
        pv,pf,rv,rf=(data[key].astype(np.float64 if key.endswith("_v") else np.int32) for key in ("point_v","point_f","eye_v","eye_f"))
    # Only the left half of the eye bears against the needle during an
    # outward pull. The right half has the opposite physical contact.
    rf=rf[rv[rf][:,:,0].mean(axis=1)<0]
    return pv,pf,rv,rf


def cross2(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def _contained_x(points,triangles):
    # Return the triangle's X value at these projected (Y,Z) sampling points.
    u=triangles[:,1]-triangles[:,0];v=triangles[:,2]-triangles[:,0]
    d=points[:,:,1:]-triangles[:,None,0,1:]
    denom=cross2(u[:,1:],v[:,1:])[:,None]
    alpha=cross2(d,v[:,None,1:])/denom
    beta=cross2(u[:,None,1:],d)/denom
    good=(alpha>=-1e-9)&(beta>=-1e-9)&(alpha+beta<=1+1e-9)
    x=triangles[:,None,0,0]+alpha*u[:,None,0]+beta*v[:,None,0]
    return x,good


def _min_difference(p,r):
    # Only left-facing needle surface and right-facing eye surface can bear
    # under an outward pull. They also have nondegenerate (Y,Z) projections.
    p=p[np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])[:,0]<-1e-12]
    r=r[np.cross(r[:,1]-r[:,0],r[:,2]-r[:,0])[:,0]>1e-12]
    pl,ph=p[:,:,1:].min(axis=1),p[:,:,1:].max(axis=1)
    rl,rh=r[:,:,1:].min(axis=1),r[:,:,1:].max(axis=1)
    hit=(pl[:,None,0]<=rh[None,:,0]+1e-10)&(ph[:,None,0]>=rl[None,:,0]-1e-10)&(pl[:,None,1]<=rh[None,:,1]+1e-10)&(ph[:,None,1]>=rl[None,:,1]-1e-10)
    pi,ri=np.where(hit)
    if not len(pi):return None
    pa,ra=p[pi],r[ri]
    rx,inside=_contained_x(pa,ra)
    best=np.min(np.where(inside,pa[:,:,0]-rx,np.inf))
    px,inside=_contained_x(ra,pa)
    best=min(best,np.min(np.where(inside,px-ra[:,:,0],np.inf)))
    # Broadcast the three edges of each triangle against the other's three.
    pe=np.roll(pa,-1,axis=1)-pa
    re=np.roll(ra,-1,axis=1)-ra
    d=ra[:,None,:,:]-pa[:,:,None,:]
    u=pe[:,:,None,1:];v=re[:,None,:,1:]
    denom=cross2(u,v)
    safe=np.where(abs(denom)>1e-15,denom,np.nan)
    t=cross2(d[:,:,:,1:],v)/safe
    w=cross2(d[:,:,:,1:],u)/safe
    valid=(t>=-1e-9)&(t<=1+1e-9)&(w>=-1e-9)&(w<=1+1e-9)
    diff=pa[:,:,None,0]+t*pe[:,:,None,0]-ra[:,None,:,0]-w*re[:,None,:,0]
    best=min(best,np.min(np.where(valid,diff,np.inf)))
    return float(best) if np.isfinite(best) else None


@lru_cache(maxsize=96)
def _eye_triangles(angle,origin_y):
    _,_,v,f=profiles()
    c,s=math.cos(angle),math.sin(angle)
    rot=np.array([[c,0,s],[0,1,0],[-s,0,c]])
    pin=np.array([.096,0,.107])
    out=(v-pin)@rot.T+pin+np.array([0,origin_y,0])
    return out[f]


def carrier_at_bearing(foot,pivot,ring_angle,origin_y=-.16):
    """Carrier X at first physical contact; None if the point is above the eye."""
    v,f,_,_=profiles()
    foot=np.asarray(foot,dtype=np.float64)
    pivot=np.asarray(pivot,dtype=np.float64)
    z=pivot-foot
    z/=np.linalg.norm(z)
    x=np.array([z[2],0,-z[0]])
    x/=np.linalg.norm(x)
    y=np.cross(z,x)
    world=v@np.stack((x,y,z))+foot
    return _min_difference(world[f],_eye_triangles(float(ring_angle),origin_y))


def solve_foot(eye,guess,geometry,lift,datum_lift,angle):
    """Refine the existing analytic foot guess while the point is in the eye.

    geometry(x,lift,datum_lift) must return the two foot positions and hinge.
    Use the original guide position when the lifted point no longer touches.
    """
    x=float(guess)
    old_x=old_error=None
    for _ in range(6):
        left,_,pivot=geometry(x,lift,datum_lift)
        fit=carrier_at_bearing(left,pivot,angle)
        if fit is None:return float(guess)
        error=fit-eye
        if abs(error)<2e-7:return x
        slope=(error-old_error)/(x-old_x) if old_x is not None and abs(x-old_x)>1e-10 else 1.0
        old_x,old_error=x,error
        x-=error/(slope if .4<abs(slope)<2.5 else 1.0)
    return x


@lru_cache(maxsize=1)
def _stop_profiles():
    with np.load(Path(__file__).with_name("bearing-meshes.npz")) as data:
        shoe=data["shoe_v"].astype(np.float64)
        faces=data["shoe_f"].astype(np.int32)
        rail=data["rail_v"].astype(np.float64)[data["rail_f"].astype(np.int32)]
    return shoe,faces,rail


@lru_cache(maxsize=96)
def stop_carrier_x(tilt,origin_y=-.16):
    """The greatest carrier X before the tilted shoe touches the actual rail."""
    shoe,faces,rail=_stop_profiles()
    c,s=math.cos(tilt),math.sin(tilt)
    rot=np.array([[c,0,s],[0,1,0],[-s,0,c]])
    posed=shoe@rot.T+np.array([0,origin_y,0])
    return _min_difference(rail,posed[faces])
