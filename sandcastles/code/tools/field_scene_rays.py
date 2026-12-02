"""Probe a baked pour at 480-pixel camera centres against the evaluated cup and court.

blender -b BAKE -t 2 --python-exit-code 1 -P tools/field_scene_rays.py -- CACHE OUTPUT
No image or render engine is involved. Checks geometric visibility of opaque surfaces.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from field_pixel_rays import first_inner_vertex

UP = Vector((0.,0.,1.))
DOWN = -UP


def measured_crossings(dg, scene, station, cache, sidecar, boundary, zfloor):
    """Intersect the actual plastic; measure the release line against the court's vertical bore."""
    court=scene.objects['court_L0'].evaluated_get(dg)
    mold=scene.objects['mold_L1'].evaluated_get(dg)
    court_to_station=station.matrix_world.inverted() @ court.matrix_world
    station_to_mold=mold.matrix_world.inverted() @ station.matrix_world
    down=(station_to_mold.to_3x3() @ DOWN).normalized()
    with np.load(sidecar,allow_pickle=False) as sc, np.load(cache,allow_pickle=False) as field:
        if not np.array_equal(np.sort(sc['point_index']),np.flatnonzero(field['kind']==2)):
            raise ValueError('The curtain sidecar has different point identities.')
        incoming=np.stack([sc['point_x_cross'],sc['point_y_cross']],axis=-1)
        emitted=np.stack([sc['x_emit'],sc['y_emit']],axis=-1) if 'x_emit' in sc else None
    outside=[]
    for i,(x,y) in enumerate(incoming):
        origin=station_to_mold @ Vector((x,y,zfloor+.05))
        hit,point,_,face=mold.ray_cast(origin,down)
        if not hit or max(mold.data.polygons[face].vertices)<boundary:
            outside.append(i)
    result=dict(count=len(incoming),outside_baked_aperture=len(outside),first_outside=outside[:5])
    if emitted is not None:
        # The top edges of the pocket's vertical inner walls lie below the floor bevel.
        co=np.asarray([tuple(court_to_station @ v.co) for v in court.data.vertices])
        edges=np.asarray([e.vertices[:] for e in court.data.edges])
        vertical=edges[(np.linalg.norm(co[edges[:,0],:2]-co[edges[:,1],:2],axis=1)<1.e-6)
                       &(abs(co[edges[:,0],2]-co[edges[:,1],2])>.02)]
        if not len(vertical): raise ValueError('No vertical pocket walls in the baked court')
        top=vertical[np.arange(len(vertical)),np.argmax(co[vertical,2],axis=1)]
        segments=co[edges[np.isin(edges,top).all(axis=1)],:2]
        dist=np.full(len(emitted),np.inf)
        for a,b in segments:
            u=np.clip((emitted-a)@(b-a)/np.sum((b-a)**2),0,1)
            dist=np.minimum(dist,np.linalg.norm(emitted-(a+u[:,None]*(b-a)),axis=1))
        if not np.isfinite(dist).all():raise ValueError('No upper pocket-wall edges found')
        result.update(emissions=len(dist),max_distance_from_baked_lip=float(dist.max()))
    return result


def pour_bounds(camera, station, dg, corners, dims, phone):
    """Project the bounds of all curtain points, including parked and resting points."""
    projection = camera.calc_matrix_camera(dg,x=dims[0],y=dims[1]) @ camera.matrix_world.inverted() @ station.matrix_world
    p = np.column_stack((corners,np.ones(len(corners)))) @ np.asarray(projection).T
    if np.all(p[:,3]<=0):
        return np.zeros(2,int),np.zeros(2,int)
    if np.any(p[:,3]<=0):
        return np.zeros(2,int),np.asarray(phone)
    uv = (p[:,:2]/p[:,3,None]*[1.,-1.]+1)*np.asarray(phone)/2
    low = np.maximum(0,np.floor(uv.min(axis=0)-2).astype(int))
    high = np.minimum(phone,np.ceil(uv.max(axis=0)+2).astype(int))
    return low, high


def visible_rays(scene, shape, dg, station, mold, court, spray, corners, boundary, zfloor,early=False):
    dims = (960,540) if shape=='16x9' else (540,960)
    phone = (480,round(480*dims[1]/dims[0]))
    scene.render.resolution_x,scene.render.resolution_y = dims
    camera = scene.objects['CAM'+shape].evaluated_get(dg)
    origin = camera.matrix_world.translation
    view = camera.data.view_frame(scene=scene)
    left,right = min(p.x for p in view),max(p.x for p in view)
    bottom,top = min(p.y for p in view),max(p.y for p in view)
    low,high = pour_bounds(camera,station,dg,corners,dims,phone)
    if early:
        mold_low,mold_high=pour_bounds(camera,mold,dg,np.asarray(mold.bound_box),dims,phone)
        low,high=np.maximum(low,mold_low),np.minimum(high,mold_high)
    inv_station = station.matrix_world.inverted()
    inv_mold = mold.matrix_world.inverted()
    to_court = court.matrix_world.inverted() @ station.matrix_world
    up_court = (to_court.to_3x3() @ UP).normalized()
    from_court = inv_station @ court.matrix_world
    mold_source = inv_mold @ origin
    camera_rotation = camera.matrix_world.to_3x3()
    mold_rotation = inv_mold.to_3x3()
    witnesses = {}
    counts = dict(pixels=0, grains=0,below_rim=0,lip_buried=0,plastic_buried=0,exterior_overlay=0,early_mold_speck=0)
    if early and mold.hide_render:
        return dict(**counts,witnesses=witnesses)
    for y in range(int(low[1]),int(high[1])):
        v = top-(top-bottom)*(y+.5)/phone[1]
        for x in range(int(low[0]),int(high[0])):
            u = left+(right-left)*(x+.5)/phone[0]
            ray = (camera_rotation @ Vector((u,v,view[0].z))).normalized()
            counts['pixels'] += 1
            hit,world,_,idx,obj,_ = scene.ray_cast(dg,origin,ray)
            if not hit or obj.name!=spray.name:
                continue
            counts['grains'] += 1
            pos = inv_station @ world
            if early:
                ok,at,_,_=mold.ray_cast(mold_source,(mold_rotation @ ray).normalized())
                if ok and (mold.matrix_world@at-origin).length>(world-origin).length:
                    counts['early_mold_speck']+=1
                    witnesses.setdefault('early_mold_speck',dict(pixel=[x,y],station_xyz=list(pos)))
                continue
            if pos.z>=zfloor-.0001:
                continue
            counts['below_rim'] += 1
            local = inv_mold @ world
            flags = []
            # Use the beveled upper court and actual inner-wall mesh. A grain
            # hanging over the empty pocket is allowed. A grain inside a solid
            # or apparently attached to its outer wall is recorded separately.
            ok,at,_,_ = court.ray_cast(to_court @ Vector((pos.x,pos.y,zfloor+.1)),-up_court)
            if ok and (from_court @ at).z>pos.z+.0001:
                flags.append('lip_buried')
            ok,at,_,face = mold.ray_cast(Vector((local.x,local.y,-1.)),UP)
            if ok and local.z>at.z+.0008:
                flags.append('plastic_buried')
            ok,at,_,face = mold.ray_cast(mold_source,(mold_rotation @ ray).normalized())
            if (ok and local.z>.05 and at.z>.05 and max(mold.data.polygons[face].vertices)<boundary
                    and (mold.matrix_world @ at-origin).length>(world-origin).length):
                flags.append('exterior_overlay')
            for flag in flags:
                counts[flag] += 1
                if flag not in witnesses:
                    vi = spray.data.polygons[idx].vertices[0]
                    witnesses[flag] = dict(pixel=[x,y],station_xyz=list(pos),kind=int(spray.data.attributes['kind'].data[vi].value))
    return dict(**counts, witnesses=witnesses)


def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--frames',nargs=2,type=int,metavar=('FIRST','LAST'))
    p.add_argument('--curtain-sidecar',type=Path)
    p.add_argument('--field-report',type=Path,help='also trace the shutter witnesses found by check_field.py')
    p.add_argument('--shutter-report',type=Path,help='also trace the tracked centres after they settle')
    p.add_argument('--witnesses-only',action='store_true',help='trace only the times recorded in the supplied reports')
    p.add_argument('--before-release',action='store_true',help='check the source mold for projected grains before shedding')
    p.add_argument('--exposure-offsets',nargs='+',type=float,default=[0.])
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    scene=bpy.context.scene
    for name,suffix in [('SAND_FIELD','_surf.pc2'),('SAND_SPRAY','_spray.pc2')]:
        mod=next(m for m in scene.objects[name].modifiers if m.type=='MESH_CACHE')
        if not Path(bpy.path.abspath(mod.filepath)).samefile(args.cache.with_name(args.cache.stem+suffix)):
            raise ValueError(f'{name} cache pin differs from scene')
    with np.load(args.cache,allow_pickle=False) as d:
        frames=d['frames']
        kinds=d['kind']
        zfloor=float(d['z_floor'])
        theta=float(d.get('theta',0.))
        airborne=d['vol_air_curtain']>0
    pc=np.memmap(args.cache.with_name(args.cache.stem+'_spray.pc2'),dtype='<f4',offset=32,mode='r',shape=(len(frames),len(kinds),3))
    events=json.loads(args.cache.with_name(args.cache.stem+'_events.json').read_text())
    first,last=args.frames or (int(frames[np.flatnonzero(airborne)[0]])-1,max(s['f1'] for s in events['strokes'] if s['name']=='level'))
    if args.before_release:
        first,last=args.frames or (0,math.ceil(min(s['t0'] for s in events['trickles'])*events['fps'])-1)
    scene.frame_set(first)
    station=scene.objects['SAND_SPRAY'].parent
    child=scene.objects['mold_L1'].parent
    pose=station.matrix_world.inverted() @ child.matrix_world
    angle=math.atan2(pose[1][0],pose[0][0])
    if abs(angle-theta)>1.e-5:
        raise ValueError(f'Baked pocket yaw {angle} differs from cache {theta}')
    if any(abs(s)>=1 for s in args.exposure_offsets):
        raise ValueError('Use subframe offsets strictly between -1 and +1')
    boundary=first_inner_vertex(scene.objects['mold_L1'].data)
    geometry=measured_crossings(bpy.context.evaluated_depsgraph_get(),scene,station,args.cache,args.curtain_sidecar,boundary,zfloor) if args.curtain_sidecar else None
    rows=[]
    flags=np.array([[x,y,z] for x in (0,1) for y in (0,1) for z in (0,1)],bool)
    ids=np.flatnonzero(kinds==2)
    times={f:set() if args.witnesses_only else set(args.exposure_offsets) for f in range(first,last+1)}
    witnesses=[]
    if args.field_report:
        analytic=json.loads(args.field_report.read_text()).get('analytic_curtain')
        witnesses.extend((analytic or {}).get('shutter_chords',{}).get('witnesses',[]))
    if args.shutter_report:
        witnesses.extend(json.loads(args.shutter_report.read_text())['witnesses'])
    for witness in witnesses:
        t=witness['frame']
        nearest=round(t)
        if nearest in times:times[nearest].add(round(t-nearest,9))
    if not any(times.values()):p.error('The selected reports contain no witnesses in this interval.')
    for f,offsets in times.items():
        for offset in sorted(offsets):
            t=f+offset
            floor=math.floor(t)
            frac=t-floor
            scene.frame_set(floor,subframe=frac)
            dg=bpy.context.evaluated_depsgraph_get()
            root=station.evaluated_get(dg)
            spray=scene.objects['SAND_SPRAY'].evaluated_get(dg)
            mold=scene.objects['mold_L0' if args.before_release else 'mold_L1'].evaluated_get(dg)
            court=scene.objects['court_L0'].evaluated_get(dg)
            j=int(np.searchsorted(frames,floor))
            # Before release include all three spray families, also the parked
            # brush-front and curtain points. Bound them separately to avoid
            # tracing the entire empty floor between them.
            batches=[np.flatnonzero(kinds==kind) for kind in np.unique(kinds)] if args.before_release else [ids]
            row=dict(frame=t)
            for shape in ('16x9','9x16'):
                for batch in batches:
                    raw=pc[j,batch]*(1-frac)+pc[j+1,batch]*frac
                    corners=np.where(flags,raw.max(axis=0)+.010,raw.min(axis=0)-.010)
                    counts=visible_rays(scene,shape,dg,root,mold,court,spray,corners,boundary,zfloor,args.before_release)
                    if shape not in row:
                        row[shape]=counts
                    else:
                        for key,value in counts.items():
                            if key=='witnesses':row[shape][key].update(value)
                            else:row[shape][key]+=value
            rows.append(row)
    sums={shape:{k:sum(r[shape][k] for r in rows) for k in rows[0][shape] if k!='witnesses'} for shape in ('16x9','9x16')}
    output=dict(scene=bpy.data.filepath,cache=str(args.cache),nesting_degrees=math.degrees(angle),frames=[first,last],exposure_offsets=args.exposure_offsets,totals=sums,baked_crossings=geometry,by_frame=rows)
    args.output.write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps(sums))
    return 2 if (geometry and geometry['outside_baked_aperture']) or any(r[k] for r in sums.values() for k in ('lip_buried','plastic_buried','exterior_overlay','early_mold_speck')) else 0


if __name__=='__main__':
    sys.exit(run())
