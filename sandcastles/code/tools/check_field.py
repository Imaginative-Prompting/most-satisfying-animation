#!/usr/bin/env python3
"""Audit the cached sand field against real grid heights, landed streams and brush poses.

Per frame, a newly higher cell must meet an arrival footprint, the swept brush,
or a cell occupied on the preceding frame (8-neighbourhood). Connected front
propagation and genuinely detached new islands are counted separately. A
second test finds first floor contact in the PC2 trickle-point trajectories.
Rendered copies can extend below those points; raw field heights can also lie
below the marble after the render mesh's vertical offset.
All volumes use equivalent loose station units cubed. Floor volume is integrated
from h; packed volume is independently inverted from fill_d and the mold's
geometry. The PC2 spray is a visual sample and is never treated as equal-mass.
"""
import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode=True
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import common as C
import brush as B


class FieldGrid:
    """The height grid faces the pour direction. The spray and brush use station axes."""
    def __init__(self, data, require_scene_match=True):
        self.angle = float(data.get('grid_phi', 0.))
        theta = float(data.get('theta', 0.))
        if require_scene_match and not math.isclose(theta, C.THETA, abs_tol=1.e-7):
            raise ValueError(f'Cache nesting is {math.degrees(theta):g} degrees; set LOOP_THETA_DEG to match.')
        c, s = math.cos(self.angle), math.sin(self.angle)
        self.rotation = np.array([[c, -s], [s, c]])
        self.offset = np.array([float(data.get('grid_ox', 0.)), float(data.get('grid_oy', 0.))])

    def from_station(self, xy):
        return xy @ self.rotation + self.offset

    def to_station(self, xy):
        return (xy-self.offset) @ self.rotation.T


def read_pc2(path,frames,kinds):
    with path.open('rb') as stream:
        header=struct.unpack('<12siiffi',stream.read(32))
    expected=(b'POINTCACHE2\0',1,len(kinds),float(frames[0]),1.,len(frames))
    if header!=expected or path.stat().st_size!=32+len(frames)*len(kinds)*12:
        raise ValueError(f'{path} does not match the field time base or point count.')
    return np.memmap(path,mode='r',dtype='<f4',offset=32,shape=(len(frames),len(kinds),3))


def sweep_mask(last,now,previous,grid_x,grid_y,zfloor,dx,head_length,head_width):
    x,y,z,heading,tilt=last
    delta=now-last
    delta[3]=(delta[3]+np.pi)%(2*np.pi)-np.pi
    along=head_length/2+.5*dx
    across=head_width/2+2*dx
    reach=np.hypot(along,across)
    n=max(1,int(np.ceil((np.linalg.norm(delta[:2])+reach*abs(delta[3]))/dx)))
    out=np.zeros(previous.shape,dtype=bool)
    if min(z,now[2])>zfloor+previous.max()+dx:return out
    # Allow half a cell for rasterisation and 1.5 cells of rolling front.
    left=max(0,int(np.floor((min(x,now[0])-reach-grid_x[0])/dx))-2)
    right=min(len(grid_x),int(np.ceil((max(x,now[0])+reach-grid_x[0])/dx))+3)
    low=max(0,int(np.floor((min(y,now[1])-reach-grid_y[0])/dx))-2)
    high=min(len(grid_y),int(np.ceil((max(y,now[1])+reach-grid_y[0])/dx))+3)
    if left>=right or low>=high:return out
    gx=grid_x[None,left:right];gy=grid_y[low:high,None]
    for frac in np.linspace(0,1,n+1):
        px,py,pz,yaw,tilt=last+delta*frac
        u=(gx-px)*np.cos(yaw)+(gy-py)*np.sin(yaw)
        v=-(gx-px)*np.sin(yaw)+(gy-py)*np.cos(yaw)
        out[low:high,left:right]|=(abs(u)<=along)&(abs(v)<=across)&(pz<=zfloor+previous[low:high,left:right]+dx)
    return out


def mark_discs(mask,xy,radius,gx,gy,dx):
    # The gain is measured at cell centres. Half the diagonal allows a cell
    # whose area touches a footprint even if its centre lies just outside.
    for (x,y),rad in zip(xy,radius):
        rad+=dx/np.sqrt(2)
        i0,i1=np.searchsorted(gx,[x-rad,x+rad],side='left');i1=min(i1+1,len(gx))
        j0,j1=np.searchsorted(gy,[y-rad,y+rad],side='left');j1=min(j1+1,len(gy))
        if i0<i1 and j0<j1:
            mask[j0:j1,i0:i1]|=(gy[j0:j1,None]-y)**2+(gx[None,i0:i1]-x)**2<=rad*rad


def surface_before(xyz,surface,gx,gy,dx):
    ij=np.array([(xyz[:,1]-gy[0])/dx,(xyz[:,0]-gx[0])/dx])
    return ndimage.map_coordinates(surface,ij,order=1,mode='constant',cval=0.,prefilter=False)


def landings(pc2,kinds,heights,sources,frames,gx,gy,dx,zfloor,grid,reach=0.):
    ids=np.flatnonzero(kinds==0)
    if not len(ids):return [([],[]) for _ in frames]
    orig=pc2[0,ids]
    source_id=cKDTree(sources[:,:3]).query(orig)[1]
    lodged=np.zeros(len(ids),bool)
    seen_falling=np.zeros(len(ids),bool)
    arrived=[(np.empty((0,2)),np.empty(0))]
    prev=orig
    prev_xy=grid.from_station(prev[:,:2])
    for i in range(1,len(frames)):
        current=pc2[i,ids]
        current_xy=grid.from_station(current[:,:2])
        # Test against the previous bed so that freshly appearing height
        # cannot manufacture its own visual evidence of a landing.
        previous_above=prev[:,2]-zfloor-surface_before(prev_xy,heights[i-1],gx,gy,dx)
        current_above=current[:,2]-zfloor-surface_before(current_xy,heights[i-1],gx,gy,dx)
        fall=(current[:,2]<prev[:,2]-1.e-7)&(previous_above>=-1.e-6)
        hit=(~lodged)&seen_falling&fall&(current_above<=reach+1.e-6)
        frac=np.clip((previous_above[hit]-reach)/np.maximum(1.e-10,previous_above[hit]-current_above[hit]),0,1)
        xy=prev_xy[hit]+frac[:,None]*(current_xy[hit]-prev_xy[hit])
        arrived.append((xy,sources[source_id[hit],7]))
        lodged|=hit
        seen_falling|=fall&(current_above>reach+1.e-6)
        prev=current
        prev_xy=current_xy
    return arrived


def unsupported(gain,previous,allowed):
    neighbour=ndimage.maximum_filter(previous.astype(np.uint8),size=3,mode='constant')>0
    possible=allowed|neighbour
    missing=gain&~possible
    if not missing.any():return missing,missing
    labels,count=ndimage.label(gain,structure=np.ones((3,3),bool))
    anchored=np.zeros(count+1,bool)
    anchored[labels[gain&possible]]=True
    return missing,gain&~anchored[labels]


def source_schedule(sources,frames,fps,zfloor,station):
    """Independently integrate the published four-substep trickle law."""
    import sand_sim
    wall=sand_sim.HMap(station)
    tick=np.arange(frames[0]*4,(frames[-1]+1)*4)
    t=tick/(4*fps)
    emitted=np.zeros(len(t))
    records=[]
    for x,y,z,az,t0,t1,volume,patch in sources:
        active=(t>=t0)&(t<t1)
        at=t[active]
        u=np.clip((at-t0)/(t1-t0),0,1)
        v=np.clip((at+1/(4*fps)-t0)/(t1-t0),0,1)
        dv=volume*(v*v*(3-2*v)-u*u*(3-2*u))
        emitted[active]+=dv
        fall=np.sqrt(2*max(z-zfloor,.01)/3.2)
        land=np.ceil((at+fall)*fps*4-1.e-9).astype(int)//4
        foot=wall.foot_radius(az,.004)+.012
        fx=C.SCULPT_POS[0]+foot*np.cos(az);fy=C.SCULPT_POS[1]+foot*np.sin(az)
        support=2.5*(.012+.5*patch)
        records.extend((int(f),fx,fy,support,m) for f,m in zip(land,dv) if m>0)
    return np.cumsum(emitted.reshape(-1,4).sum(axis=1)),np.array(records,dtype=float).reshape(-1,5)


def curtain_crossings(pc2,kinds,frames,fps,mold,zfloor):
    """Where tracked curtain points actually cross the plane of the waiting mold."""
    ids=np.flatnonzero(kinds==2)
    last=int(np.searchsorted(frames,C.EV['flip0']*fps,side='left'))-1
    last=min(max(last,0),len(frames)-1)
    prev=pc2[0,ids]
    done=np.zeros(len(ids),bool)
    rows=[]
    hit_count=plastic_count=0
    for i in range(1,last+1):
        cur=pc2[i,ids]
        crossed=(~done)&(prev[:,2]>=zfloor)&(cur[:,2]<zfloor)&(cur[:,2]<prev[:,2])
        if crossed.any():
            a=prev[crossed];b=cur[crossed]
            frac=(zfloor-a[:,2])/(b[:,2]-a[:,2])
            xy=a[:,:2]+(b[:,:2]-a[:,:2])*frac[:,None]
            opening=mold._cav_h(xy[:,0],xy[:,1])>.0004
            over_plastic=mold.support(xy[:,0],xy[:,1])
            n=int(opening.sum());hit_count+=n;plastic_count+=int(over_plastic.sum())
            rows.append(dict(frame=int(frames[i]),observed=int(len(xy)),over_opening=n,
                             over_mold_including_flange=int(over_plastic.sum())))
            done|=crossed
        prev=cur
    final=mold._cav_h(prev[:,0],prev[:,1])>.0004 if len(ids) else np.array([],bool)
    return dict(point_count=len(ids),distinct_downward_crossings=int(done.sum()),over_opening=hit_count,
                over_mold_including_flange=plastic_count,no_sampled_downward_crossing=int((~done).sum()),
                before_flip_frame=int(frames[last]),before_flip_over_opening=int(final.sum()),by_frame=rows)


def shutter_chords(pc2,frames,fps,zfloor,mold,ledger,half_width):
    """Probe the drawn shutter interval, including both endpoints, at 1/32-frame spacing."""
    ids=ledger['point_index']
    crosses=ledger['point_t_cross']
    lands=ledger['point_t_land']
    fractions=np.unique(np.r_[np.arange(33)/32.,half_width,1.-half_width])
    fractions=fractions[np.minimum(fractions,1-fractions)<=half_width+1.e-10]
    deepest=np.zeros(len(ids))
    worst_times=np.zeros(len(ids))
    for j,frame in enumerate(frames[:-1]):
        selected=np.flatnonzero((crosses<=(frame+1)/fps)&(lands>=frame/fps))
        if not len(selected):continue
        start=pc2[j,ids[selected]].astype(float)
        travel=pc2[j+1,ids[selected]]-start
        for u in fractions:
            t=(frame+u)/fps
            active=(crosses[selected]<=t)&(t<=lands[selected])
            if not np.any(active):continue
            indices=selected[active]
            p=start[active]+u*travel[active]
            depth=zfloor-mold._cav_h(p[:,0],p[:,1])-p[:,2]
            higher=depth>deepest[indices]
            deepest[indices[higher]]=depth[higher]
            worst_times[indices[higher]]=frame+u
    bad=np.flatnonzero(deepest>.0001)
    return dict(half_width_frames=half_width,sample_spacing_frames=1/32,tolerance=.0001,
                count=len(bad),witnesses=[dict(point=int(ids[i]),frame=float(worst_times[i]),depth=float(deepest[i]))
                                      for i in bad[np.argsort(-deepest[bad])][:20]])


def funnel_checks(data,heights,gx,gy,dx,frames,stock,rail_height=None):
    """Measure the field against the two physical rail faces inside the funnel's length."""
    lip=float(data.get('funnel_y0',C.POCKET_BACK+.006))
    length=float(data.get('funnel_length',C.FUNNEL_LEN))
    throat=float(data.get('funnel_throat',C.FUNNEL_THROAT))
    mouth=float(data.get('funnel_mouth',C.FUNNEL_MOUTH))
    thickness=float(data.get('rail_thickness',C.RAIL_T))
    height=float(data.get('rail_height',C.RAIL_H) if rail_height is None else rail_height)
    if height<0 or min(length,throat,mouth,thickness)<=0:raise ValueError('Invalid funnel dimensions.')
    if height==0:
        return dict(rail_height=0.,physical_rails=False)
    slope=(mouth-throat)/length
    y=gy[:,None]
    span=y<=lip+length+1.e-9
    half=throat+np.clip((y-lip)/length,0,1)*(mouth-throat)
    lateral=(abs(gx[None,:])-half)/np.hypot(1,slope)
    exterior=span&(lateral>thickness/2+1.e-9)
    rail=(y>=lip-.004)&span&(abs(lateral)<=thickness/2)
    raw=heights[:,exterior]
    spill=raw.sum(axis=1,dtype=float)*dx**2
    overlap=heights[:,rail].max(axis=1,initial=0)
    k=int(np.argmax(spill))
    return dict(throat_halfwidth=throat,mouth_halfwidth=mouth,lip_y=lip,length=length,rail_thickness=thickness,
                rail_height=height,physical_rails=True,frames_with_exterior_height=int((raw.max(axis=1,initial=0)>0).sum()),
                max_exterior_height=float(raw.max(initial=0)),max_exterior_volume_pct=float(100*spill[k]/stock),
                max_exterior_frame=int(frames[k]),max_height_over_rail_footprint=float(overlap.max(initial=0)))


def audit(path,height_eps,volume_tolerance,spray_radius=0.,brush_size=None,check_funnel=False,rail_height=None,crumble_spec=None,curtain_sidecar=None,half_shutter=.2):
    # The shared scene can link the NPZ and point cache from separate directories.
    path=path.absolute()
    pc2_path=path.with_name(path.stem+'_spray.pc2')
    def stamp():
        return [(p.stat().st_size,p.stat().st_mtime_ns) for p in (path,pc2_path)]
    initial_stamp=stamp()
    with np.load(path,allow_pickle=False) as loaded:
        data={k:loaded[k] for k in loaded.files}
    frames=data['frames'];h=data['h'];brush=data['brush'].astype(float)
    grid=FieldGrid(data)
    brush[:,:2]=grid.from_station(brush[:,:2])
    brush[:,3]-=grid.angle
    if brush_size is None:
        brush_size=(float(data.get('head_length',B.HEAD_L)),float(data.get('head_width',B.HEAD_W)))
    if not all(np.isfinite(v) and v>0 for v in brush_size):raise ValueError('Invalid brush dimensions.')
    n,ny,nx=h.shape
    if not (len(frames)==n and np.all(np.diff(frames)==1) and brush.shape==(n,5)
            and np.isfinite(h).all() and np.isfinite(brush).all() and np.all(h>=0)):
        raise ValueError('Invalid grid, brush or frame sampling.')
    sources=data['sources'].astype(float);kinds=data['kind']
    if sources.ndim!=2 or sources.shape[1]!=8 or np.any(sources[:,5]<=sources[:,4]) or np.any(sources[:,6:]<0):
        raise ValueError('Invalid source windows, radii or volumes.')
    dx=float(data['dx']);gx=float(data['x0'])+dx*np.arange(nx);gy=float(data['y0'])+dx*np.arange(ny)
    fps=float(data.get('fps',C.FPS));zfloor=float(data['z_floor']);bulk=float(data['bulk'])
    if dx<=0 or bulk<=0:raise ValueError('Grid pitch and loose/packed ratio must be positive.')
    xyz=read_pc2(pc2_path,frames,kinds)
    hits=landings(xyz,kinds,h,sources,frames,gx,gy,dx,zfloor,grid)
    footprint_hits=landings(xyz,kinds,h,sources,frames,gx,gy,dx,zfloor,grid,spray_radius) if spray_radius else hits
    # Early caches omitted parcel footprints; reconstruct those from the
    # emission law. The ornamental spray is checked separately in both cases.
    station=int(path.stem.split('_')[1])
    parcel_key=next((key for key in ('parcels','landing_parcels') if key in data),None)
    if crumble_spec:
        spec=json.loads(Path(crumble_spec).read_text())
        if int(spec['station'])!=station or not parcel_key:
            raise ValueError('The crumble spec must match the station and have exported landing parcels.')
        progression=np.asarray(spec['per_frame']['rows'],dtype=float)
        # Each cache frame includes four substeps ending at the next frame.
        # Read the specified loss curve without rounding its substep onset
        # through the float32 source table.
        predicted_shed=sources[:,6].sum()*np.interp(frames+1,progression[:,0],progression[:,1])
        parcels=data[parcel_key]
    else:
        predicted_shed,predicted_parcels=source_schedule(sources,frames,fps,zfloor,station)
        parcels=data[parcel_key] if parcel_key else predicted_parcels
        if not parcel_key:
            parcels[:,1:3]=grid.from_station(parcels[:,1:3])
    if (parcels.ndim!=2 or parcels.shape[1]!=5 or not np.isfinite(parcels).all()
            or np.any(parcels[:,3:]<0) or np.any(parcels[:,0]!=np.floor(parcels[:,0]))):
        raise ValueError('landing_parcels needs frame,x,y,support_radius,volume columns.')
    floor=np.sum(h,axis=(1,2),dtype=float)*dx**2
    def series(key):
        v=np.asarray(data[key],dtype=float)
        if v.shape!=(n,) or not np.isfinite(v).all():raise ValueError(f'Invalid {key} time series.')
        return v
    shed=series('vol_shed_cum');air_trickle=series('vol_air_trickle');air_curtain=series('vol_air_curtain')
    packed=series('vol_cup_packed');mound=series('vol_mound_loose')
    cup=packed*bulk+mound
    budget=max(float(sources[:,6].sum()),float(shed.max()),1.e-12)
    tol=volume_tolerance*budget
    import sand_sim
    mold=sand_sim.Ground(station)
    crossings=curtain_crossings(xyz,kinds,frames,fps,mold,zfloor)
    analytic=None
    if curtain_sidecar:
        with np.load(curtain_sidecar,allow_pickle=False) as sc:
            if not np.array_equal(np.sort(sc['point_index']),np.flatnonzero(kinds==2)):
                raise ValueError('Curtain point identities disagree with the field.')
            if abs(float(sc.get('theta',0.))-C.THETA)>1.e-7:
                raise ValueError('Curtain sidecar and station use different nesting angles.')
            x,y=sc['point_x_cross'],sc['point_y_cross']
            inside=mold.support(x,y)&(mold._cav_h(x,y)>.0004)
            analytic=dict(count=int(len(inside)),outside=int((~inside).sum()),source=str(curtain_sidecar))
            analytic['shutter_chords']=shutter_chords(xyz,frames,fps,zfloor,mold,sc,half_shutter)
    geometric_packed=np.array([mold.vol_below(zfloor-d/C.SCALE) for d in data['fill_d']])
    balance=shed-floor-air_trickle-air_curtain-cup
    geometry_balance=shed-floor-air_trickle-air_curtain-geometric_packed*bulk-mound
    lip=series('vol_tipping_at_lip') if 'vol_tipping_at_lip' in data else np.zeros(n)
    first=lambda condition:int(frames[np.flatnonzero(condition)[0]]) if np.any(condition) else None
    physical_start=first(shed-air_trickle>max(1.e-15,budget*1.e-10))
    centre_start=first([len(xy)>0 for xy,rad in hits])
    visual_start=first([len(xy)>0 for xy,rad in footprint_hits]);floor_start=first(floor>0)
    rows=[]
    for i,f in enumerate(frames):
        prior=h[i-1] if i else np.zeros_like(h[0])
        delta=h[i].astype(float)-prior
        gain=(delta>height_eps)&(h[i]>height_eps)
        brush_mask=sweep_mask(brush[max(0,i-1)],brush[i],prior,gx,gy,zfloor,dx,*brush_size)
        xy,radii=footprint_hits[i]
        visible=brush_mask.copy()
        mark_discs(visible,xy,radii,gx,gy,dx)
        deposits=parcels[parcels[:,0]==f]
        mask=brush_mask.copy()
        mark_discs(mask,deposits[:,1:3],deposits[:,3],gx,gy,dx)
        missing,islands=unsupported(gain,prior>height_eps,mask)
        visual_missing=unsupported(gain,prior>height_eps,visible)[0]
        mass=lambda where:float(np.sum(delta,where=where)*dx**2)
        bad=np.argwhere(missing)
        witness=None
        if len(bad):
            j,l=bad[np.argmax(delta[missing])]
            witness=[*grid.to_station(np.array([gx[l],gy[j]])).tolist(),float(delta[j,l])]
        rows.append(dict(frame=int(f),floor=float(floor[i]),air=float(air_trickle[i]+air_curtain[i]),mold=float(cup[i]),
                         lip_counter=float(lip[i]),
                         shed=float(shed[i]),residual=float(balance[i]),geometry_residual=float(geometry_balance[i]),
                         ground_contacts=len(xy),gaining_cells=int(gain.sum()),unsupported_cells=int(missing.sum()),
                         unsupported_gain=mass(missing),detached_gain=mass(islands),detached_cells=int(islands.sum()),
                         visible_unsupported_gain=mass(visual_missing),witness_xy_dh=witness))
    def peak(v):
        i=int(np.argmax(np.abs(v)))
        return dict(frame=int(frames[i]),error=float(v[i]),pct_stock=float(v[i]/budget*100))
    pre_visual=frames<visual_start if visual_start is not None else np.ones(len(frames),dtype=bool)
    issues=[]
    if floor_start is not None and (visual_start is None or floor_start<visual_start):
        issues.append(f'Raw floor height starts on f{floor_start}; a tracked PC2 trickle reaches the prior bed on f{visual_start} at the chosen radius.')
    if floor_start is not None and (physical_start is None or floor_start<physical_start):
        issues.append(f'Floor sand precedes the first parcel arrival on f{physical_start}.')
    if any(r['unsupported_cells'] for r in rows):
        issues.append('Some cell gains have no same-frame landing, brush contact, or occupied prior neighbour.')
    if analytic and analytic['outside']:
        issues.append('Some analytic curtain crossings fall outside the mold opening.')
    if analytic and analytic['shutter_chords']['count']:
        issues.append('Some interpolated point paths enter the cavity floor during the sampled shutter. Check the camera rays for visibility.')
    if crossings['over_opening']<crossings['distinct_downward_crossings'] and not analytic:
        issues.append('Some straight chords between stored curtain samples cross outside the mold opening. Check the release ledger and actual exposure separately.')
    if max(abs(balance))>tol or max(abs(geometry_balance))>tol:
        issues.append('Shed volume differs from integrated floor, in-flight and mold volume.')
        if max(abs(balance-lip))<=tol and lip.max()>tol:
            issues.append('The missing volume is in the tipping-at-lip counter, outside the three measured components.')
    if max(abs(series('vol_field')-floor))>tol:issues.append('Archived floor volume disagrees with integrated heights.')
    if max(abs(series('vol_poured_cum')-cup))>tol:issues.append('Archived mold arrivals disagree with packed plus mound volume.')
    if any(np.min(v)<-tol for v in (shed,air_trickle,air_curtain,packed,mound)) or np.min(np.diff(shed))<-tol:
        issues.append('Negative component volume or decreasing cumulative shed volume.')
    arrival=np.cumsum([parcels[parcels[:,0]==f,4].sum() for f in frames])
    if max(abs(arrival-(shed-air_trickle)))>tol:issues.append('Cumulative parcel landings disagree with shed minus airborne trickles.')
    if max(abs(predicted_shed-shed))>tol:issues.append('Cumulative shed disagrees with the source emission windows and volumes.')
    last_shortfall=float(shed[-1]-sources[:,6].sum())
    funnel=funnel_checks(data,h,gx,gy,dx,frames,budget,rail_height) if check_funnel else None
    if funnel and funnel['physical_rails'] and funnel['frames_with_exterior_height']:
        issues.append('Some floor-sand cell centres lie outside the outer face of a funnel rail.')
    if funnel and funnel['physical_rails'] and funnel['max_height_over_rail_footprint']>funnel['rail_height']:
        issues.append('Sand over the rail footprint rises above the brass.')
    if stamp()!=initial_stamp:raise ValueError('The field or its point cache changed during the audit.')
    return dict(cache=str(path),source_mode='exported parcel footprints' if parcel_key else 'reconstructed source parcel footprints',
                height_epsilon=height_eps,relative_volume_tolerance=volume_tolerance,stock=budget,brush_size=list(brush_size),
                first_floor_frame=floor_start,first_physical_landing_frame=physical_start,first_spray_centre_frame=centre_start,
                spray_radius=spray_radius,first_spray_contact_frame=visual_start,
                floor_before_spray_pct_stock=float(floor[pre_visual].max(initial=0.)/budget*100),
                max_floor_height_before_spray=float(h[pre_visual].max(initial=0.)),
                mass_worst=peak(balance),geometric_mass_worst=peak(geometry_balance),floor_ledger_worst=peak(series('vol_field')-floor),
                peak_lip_counter=peak(lip),mass_with_lip_counter_worst=peak(balance-lip),
                mold_ledger_worst=peak(series('vol_poured_cum')-cup),source_emission_worst=peak(predicted_shed-shed),
                parcel_landing_worst=peak(arrival-(shed-air_trickle)),
                final_shed_vs_sources=dict(frame=int(frames[-1]),error=last_shortfall,pct_stock=100*last_shortfall/budget),
                unsupported_gain_pct_stock=sum(r['unsupported_gain'] for r in rows)/budget*100,
                detached_gain_pct_stock=sum(r['detached_gain'] for r in rows)/budget*100,
                worst_origin_frame=max(rows,key=lambda r:r['unsupported_gain'])['frame'],funnel=funnel,
                curtain=crossings,analytic_curtain=analytic,warnings=issues,frames=rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path);p.add_argument('--json',type=Path)
    p.add_argument('--height-eps',type=float,default=0.,help='height change in station units (default checks every positive cell)')
    p.add_argument('--volume-tolerance',type=float,default=1.e-5,help='fraction of total shed stock (default 0.001 percent)')
    p.add_argument('--spray-radius',type=float,default=0.,help='vertical reach of visible trickle specks in station units; default checks centre contact')
    p.add_argument('--brush-size',nargs=2,type=float,metavar=('LENGTH','WIDTH'),
                   help='historical head dimensions when missing from cache; default uses brush.py')
    p.add_argument('--funnel',action='store_true',help='test the field on and beyond the two brass rails')
    p.add_argument('--rail-height',type=float,help='physical rail height for an older bake without embedded dimensions')
    p.add_argument('--crumble-spec',type=Path,help='per-frame castle loss contract for a single-source crumble')
    p.add_argument('--curtain-sidecar',type=Path,help='exact analytic crossings in station coordinates')
    p.add_argument('--half-shutter',type=float,default=.2,help='half width of the centered shutter in frames')
    a=p.parse_args()
    if min(a.height_eps,a.volume_tolerance,a.spray_radius)<0:p.error('Tolerances and spray radius cannot be negative.')
    if not 0<=a.half_shutter<=.5:p.error('The centered half shutter must lie in [0,.5].')
    r=audit(a.cache,a.height_eps,a.volume_tolerance,a.spray_radius,a.brush_size,a.funnel,a.rail_height,a.crumble_spec,a.curtain_sidecar,a.half_shutter)
    if a.json:a.json.write_text(json.dumps(r,indent=2,allow_nan=False)+'\n')
    summary={k:v for k,v in r.items() if k!='frames'}
    summary['curtain']={k:v for k,v in r['curtain'].items() if k!='by_frame'}
    print(json.dumps(summary,indent=2))
    raise SystemExit(2 if r['warnings'] else 0)


if __name__=='__main__':main()
