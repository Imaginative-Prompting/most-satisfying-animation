"""Measure what the evaluated sculpture loses against the published field and next cast.

blender -b BAKE.blend -t 2 --python-exit-code 1 -P tools/check_crumble.py -- \
    cache/crumble_0.json OUTPUT.json [--field cache/sandf_0_TAG.npz]

Supply --silhouette DIR to export the before/after geometry and camera projection
at selected frames for phone-width silhouette measurements.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def mesh_arrays(mesh):
    mesh.calc_loop_triangles()
    xyz = np.empty(len(mesh.vertices)*3, dtype=np.float32)
    indices = np.empty(len(mesh.loop_triangles)*3, dtype=np.int32)
    mesh.vertices.foreach_get('co', xyz)
    mesh.loop_triangles.foreach_get('vertices', indices)
    return xyz.reshape(-1,3).astype(float), indices.reshape(-1,3)


def closed_volume(xyz, faces):
    # Integrate z over the oriented XY projection of every rendered triangle.
    # Also integrate independently along x and y to detect open surface errors.
    a,b,c = xyz[faces].transpose(1,0,2)
    area_vectors = .5*np.cross(b-a,c-a)
    flux = np.sum(area_vectors*((a+b+c)/3.),axis=0)
    if flux.min()*flux.max()<=0 or np.ptp(flux)>1.e-7*abs(flux.mean()):
        raise ValueError(f'Axis volume integrals disagree: {flux}')
    return abs(flux[2])


def station_scale(obj, root):
    m = np.asarray(obj.matrix_world,dtype=float)[:3,:3]
    common = np.asarray(root.matrix_world,dtype=float)[:3,:3]
    return abs(np.linalg.det(np.linalg.solve(common,m)))


def compare(frames, lost, emitted, star):
    target = emitted[-1]
    diff = lost-emitted
    worst_lead, worst_deficit = int(np.argmax(diff)), int(np.argmin(diff))
    marks = {}
    # Compare crossing time at the same absolute physical volume on each curve.
    for p in range(1,100):
        volume = p/100.*min(target,lost[-1])
        def crossing(curve):
            j = int(np.flatnonzero(curve>=volume)[0])
            return float(frames[j] if j==0 else np.interp(volume,curve[j-1:j+1],frames[j-1:j+1]))
        marks[p] = crossing(lost)-crossing(emitted)
    immediate = frames[lost+star*1.e-5<emitted]
    dif = np.diff(lost)
    timing = {}
    for gap in (0,1,2):
        i = np.arange(len(frames))
        mesh_ahead = lost-emitted[np.minimum(len(i)-1,i+gap)]
        stream_ahead = emitted-lost[np.minimum(len(i)-1,i+gap)]
        a, b = int(np.argmax(mesh_ahead)), int(np.argmax(stream_ahead))
        timing[gap] = dict(mesh_ahead_frame=int(frames[a]),mesh_ahead_pct_cast=100*max(0.,mesh_ahead[a])/star,
                           stream_ahead_frame=int(frames[b]),stream_ahead_pct_cast=100*max(0.,stream_ahead[b])/star)
    return dict(missing_packed=lost[-1],shed_packed=target,star_packed=star,
                loss_minus_stock_pct_star=(lost[-1]-target)/star*100,
                worst_deficit=dict(frame=int(frames[worst_deficit]),pct_star=diff[worst_deficit]/star*100),
                worst_lead=dict(frame=int(frames[worst_lead]),pct_star=diff[worst_lead]/star*100),
                emission_ahead_frames=immediate.tolist(),
                first_loss_frame=int(frames[np.flatnonzero(lost>star*1.e-5)[0]]) if np.any(lost>star*1.e-5) else None,
                first_emission_frame=int(frames[np.flatnonzero(emitted>star*1.e-5)[0]]),
                largest_mesh_lead_frames=max(0.,-min(marks.values())),largest_mesh_lag_frames=max(0.,max(marks.values())),
                largest_one_frame_recovery_pct_star=-min(0.,float(dif.min()))/star*100,
                residual_with_frame_allowance=timing,
                crossings_frames={str(p):round(marks[p],3) for p in (1,10,25,50,75,90,99)})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('spec',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--field',type=Path)
    p.add_argument('--silhouette',type=Path)
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    spec = json.loads(args.spec.read_text())
    table = np.array(spec['per_frame']['rows'])
    station = int(spec['station'])
    scene = bpy.context.scene
    castle = scene.objects['sculpt_L0']
    level = castle.parent
    fill = scene.objects[f'SandFill_{station}']
    scene.frame_set(0)
    star_xyz, star_tri = mesh_arrays(fill.data)
    star = closed_volume(star_xyz, star_tri)*station_scale(fill,level)
    frames = np.arange(0,int(round(8*scene.render.fps)),dtype=int)
    frameset = {44,55,60,68,76,84,96,112,170,204}
    if args.silhouette:
        args.silhouette.mkdir(parents=True,exist_ok=True)
    volumes, poses, contacts = [], [], []
    group = next((m.node_group for m in castle.modifiers if m.type=='NODES' and 'crumble' in m.node_group.name.lower()),None)
    for f in frames:
        scene.frame_set(int(f))
        dg = bpy.context.evaluated_depsgraph_get()
        obj = castle.evaluated_get(dg)
        xyz, tri = mesh_arrays(obj.data)
        # The castle is a rigid unit-scale object relative to its station.
        # Its quaternion includes a small seating tilt that changes no volume.
        scale = np.prod(np.abs(np.asarray(obj.scale,dtype=float)))
        if abs(scale-1.)>1.e-6:
            raise ValueError('Unexpected sculpture scale')
        volumes.append(closed_volume(xyz,tri)*scale)
        poses.append({n:float(group.nodes[n].outputs[0].default_value) for n in ('g','sag') if group and n in group.nodes})
        if f==0:
            whole = xyz.copy()
            full_topology = tri.copy()
        src = [np.interp(f,table[:,0],table[:,i]) for i in (3,4,5)]
        point = obj.matrix_world.inverted() @ (level.matrix_world @ Vector(src))
        found, near, normal, _ = obj.closest_point_on_mesh(point)
        contact = dict(surface_distance=(point-near).length if found else None)
        if found:
            contact['signed_distance'] = (point-near).dot(normal)
        changed = np.max(abs(whole-xyz),axis=1)>1.e-6
        affected = tri[changed[tri].any(axis=1)]
        if len(affected):
            ids, flat = np.unique(affected.ravel(),return_inverse=True)
            surface = BVHTree.FromPolygons(xyz[ids].tolist(),flat.reshape(-1,3).tolist(),all_triangles=True)
            _,_,_,distance = surface.find_nearest(point)
            contact['distance_to_changed_sculpture_face'] = distance
        contacts.append(contact)
        if args.silhouette and f in frameset:
            if not np.array_equal(full_topology,tri):
                # Re-tessellation of a non-planar quad is allowed as it crumbles.
                if len(whole)!=len(xyz): raise ValueError('Changing castle vertex indices')
            projection = {}
            for shape, dims in [('16x9',(960,540)),('9x16',(540,960))]:
                cam = scene.objects['CAM'+shape].evaluated_get(dg)
                proj = cam.calc_matrix_camera(dg,x=dims[0],y=dims[1],scale_x=1.,scale_y=1.)
                projection[shape] = np.asarray(proj @ cam.matrix_world.inverted() @ obj.matrix_world)
            np.savez_compressed(args.silhouette/f'frame-{f}.npz',whole=whole,now=xyz,
                                whole_tri=full_topology,now_tri=tri,**projection)
    lost = volumes[0]-np.asarray(volumes)
    planned = np.interp(frames,table[:,0],table[:,1])*spec['packed_volume_target']
    report = dict(scene=bpy.data.filepath,spec=str(args.spec),station=station,unit='packed station units cubed',
                  pre_crumble_volume=volumes[0],planned=compare(frames,lost,planned,star))
    if args.field:
        with np.load(args.field,allow_pickle=False) as cache:
            idx = np.searchsorted(cache['frames'],frames)
            if not np.array_equal(cache['frames'][idx],frames): raise ValueError('Cache is missing a displayed frame')
            real = cache['vol_shed_cum'][idx]/float(cache['bulk'])
            report.update(field=str(args.field),solver_cast=float(cache['v_cast']),bulk=float(cache['bulk']),
                          actual=compare(frames,lost,real,star))
        attached = next(m for m in scene.objects['SAND_SPRAY'].modifiers if m.type=='MESH_CACHE')
        expected = args.field.with_name(args.field.stem+'_spray.pc2')
        if not Path(bpy.path.abspath(attached.filepath)).samefile(expected):
            raise ValueError('The scene and field use different spray caches')
    else:
        real = [None]*len(frames)
    release_end = int(np.ceil(spec['times']['crumble'][1]*scene.render.fps))
    report['post_crumble_range_pct_star'] = float(np.ptp(lost[frames>=release_end])/star*100.)
    report['frames'] = [dict(frame=int(f),lost=float(x),planned=float(y),emitted=z,baked_pose=pose,source_contact=contact)
                        for f,x,y,z,pose,contact in zip(frames,lost,planned,real,poses,contacts)]
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print('CRUMBLE',json.dumps({k:v for k,v in report.items() if k!='frames'}),flush=True)


if __name__=='__main__':
    main()
