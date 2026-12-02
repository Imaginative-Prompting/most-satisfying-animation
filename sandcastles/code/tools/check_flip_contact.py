"""Measure the outgoing mold's lower rim above its receiving court in both baked camera views.

blender -b SCENE -t 1 --python-exit-code 1 -P tools/check_flip_contact.py -- K OUTPUT.json
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

arguments=argparse.ArgumentParser(description=__doc__)
arguments.add_argument('station',type=int)
arguments.add_argument('output',type=Path)
arguments.add_argument('--touch-frame',type=float,default=233.4,help='impact time of the published pose curve')
args=arguments.parse_args(sys.argv[sys.argv.index('--')+1:])
scene=bpy.context.scene
bake=Path(bpy.data.filepath)
samples=[]
times=sorted(set(range(228,241)) | {233+i/20 for i in range(21)} | {args.touch_frame})
for time in times:
    first=math.floor(time)
    scene.frame_set(first,subframe=time-first)
    deps=bpy.context.evaluated_depsgraph_get()
    ob=scene.objects['mold_L1'].evaluated_get(deps)
    floor=scene.objects['court_L1'].evaluated_get(deps)
    transform=np.array(floor.matrix_world.inverted() @ ob.matrix_world)
    vertices=np.empty((len(ob.data.vertices),3),np.float32)
    ob.data.vertices.foreach_get('co',vertices.ravel())
    coords=vertices@transform[:3,:3].T+transform[:3,3]
    at=coords[coords[:,2].argmin()]
    ok,floor_point,normal,_=floor.ray_cast(Vector((at[0],at[1],at[2]+2)),Vector((0,0,-1)))
    assert ok and normal.z>.99
    rim=vertices[:,2]<=vertices[:,2].min()+1e-5
    near_xy=[at[0],at[1],floor_point.z]
    px={}; floor_anchors={};rim_box={}; lateral=[]
    for shape,w,h in [('16x9',960,540),('9x16',540,960)]:
        camera=scene.objects['CAM'+shape].evaluated_get(deps)
        ray=(ob.matrix_world.translation-camera.matrix_world.translation).normalized()
        right=camera.matrix_world.to_3x3().col[0].normalized()
        lateral.append(ray.dot(right))
        projection=np.array(camera.calc_matrix_camera(deps,x=w,y=h)@camera.matrix_world.inverted()@floor.matrix_world)
        xy=np.array([at,near_xy])@projection[:,:3].T+projection[:,3]
        xy=xy[:,:2]/xy[:,3,None]*[240,240*h/w]
        px[shape]=np.linalg.norm(xy[0]-xy[1]).item()
        def project(points):
            pts=points@projection[:,:3].T+projection[:,3]
            return np.column_stack(((1+pts[:,0]/pts[:,3])*240,(1-pts[:,1]/pts[:,3])*240*h/w))
        rise=float(floor_point.z)
        floor_mark=np.array([[-.65,.764,rise],[.65,.764,rise],[.65,2.064,rise],[-.65,2.064,rise]])
        floor_anchors[shape]=project(floor_mark).round(5).tolist()
        screen=project(coords)
        rim_box[shape]=[*screen.min(0).tolist(),*screen.max(0).tolist()]
    samples.append(dict(frame=time,lowest_gap=float(at[2]-floor_point.z),
                        highest_rim_gap=float(coords[rim,2].max()-floor_point.z),
                        pan=float(np.clip(.65*np.mean(lateral),-.42,.42)),projected_gap_px_480=px,floor_registration=floor_anchors,mold_box=rim_box))
whole=[s for s in samples if s['frame']==int(s['frame'])]
first_seen=next(s for s in whole if max(s['projected_gap_px_480'].values())<=.5)
# Find the closest opposite-rim approach before the small rebound, then the
# first sustained level frame. The latter can sit fractions of a micron above.
second=next((s for i,s in enumerate(whole[1:-1],1)
             if s['frame']>first_seen['frame'] and s['highest_rim_gap']<whole[i-1]['highest_rim_gap']
             and s['highest_rim_gap']<whole[i+1]['highest_rim_gap']),None)
flat=next(s for i,s in enumerate(whole) if s['frame']>=first_seen['frame']
          and max(t['highest_rim_gap'] for t in whole[i:])<.0001)
report=dict(station=args.station,receiving_station=(args.station+1)%5,scene=str(bake.relative_to(Path.cwd())),
            scene_sha256=hashlib.sha256(bake.read_bytes()).hexdigest(),
            pan_at_impact=next(r['pan'] for r in samples if r['frame']==args.touch_frame),
            first_touch_frame=args.touch_frame,first_touch_basis='published continuous pose curve',
            first_whole_frame_touch_visible=first_seen['frame'],
            subpixel_first_both_views=next(s['frame'] for s in samples if max(s['projected_gap_px_480'].values())<=.5),
            second_edge_frame=second['frame'] if second else None,flat_from=flat['frame'],samples=samples)
args.output.parent.mkdir(parents=True,exist_ok=True)
args.output.write_text(json.dumps(report,indent=2)+'\n')
print('FLIP_CONTACT', {k:v for k,v in report.items() if k!='samples'}, flush=True)
