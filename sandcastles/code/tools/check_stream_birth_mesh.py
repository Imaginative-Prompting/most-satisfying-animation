"""Measure every newly drawn stream speck against the evaluated sculpture.

blender -b SCENE.blend --python-exit-code 1 -P tools/check_stream_birth_mesh.py -- SPEC.json OUTPUT.json

All distances are sculpture-local. Screen distances use each baked camera at a
480-pixel picture width. The closest surface can be invisible behind the stream,
so the screen distance measures geometric separation, not an empty pixel gap.
"""
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

spec_file=Path(sys.argv[-2])
out=Path(sys.argv[-1])
scene=bpy.context.scene
spray=scene.objects['SAND_SPRAY']
sculpture=scene.objects['sculpt_L0']
spec=json.loads(spec_file.read_text())
first,last=spec['times']['crumble']
buf=family=born=None
observations=[]
fps=scene.render.fps/scene.render.fps_base
for frame in range(int(first*fps)-1,int(np.ceil(last*fps))+2):
    scene.frame_set(frame)
    dg=bpy.context.evaluated_depsgraph_get()
    obj=spray.evaluated_get(dg)
    mesh=obj.data
    if buf is None:
        edges=np.empty((len(mesh.edges),2),np.int32)
        mesh.edges.foreach_get('vertices',edges.ravel())
        connected={0}
        while True:
            before=len(connected)
            for a,b in edges[:256]:
                if a in connected or b in connected:connected.update((a,b))
            if len(connected)==before:break
        size=len(connected)
        assert connected==set(range(size)) and np.all(edges[:,0]//size==edges[:,1]//size)
        def attr(name):
            data=np.empty(len(mesh.vertices),np.float32)
            mesh.attributes[name].data.foreach_get('value',data)
            groups=data.reshape(-1,size)
            assert np.all(groups==groups[:,:1])
            return groups[:,0]
        family,born=attr('kind'),attr('tbeg')
        buf=np.empty((len(mesh.vertices),3),np.float32)
    ids=np.flatnonzero((family==0)&(born==frame))
    if not len(ids):continue
    mesh.vertices.foreach_get('co',buf.ravel())
    grains=buf.reshape(-1,size,3)[ids]
    visible=np.ptp(grains,axis=1).max(axis=1)>0.000001
    centres=grains[visible].mean(axis=1)
    sculpt=sculpture.evaluated_get(dg)
    xf=np.array(sculpt.matrix_world.inverted()@obj.matrix_world)
    points=centres@xf[:3,:3].T+xf[:3,3]
    # Four realized specks may represent one sim grain. Keep every realized and
    # drawn centre, measuring the normal gap and apparent gap at phone size.
    closest=[]
    for p in points:
        hit,loc,normal,index=sculpt.closest_point_on_mesh(Vector(p))
        assert hit
        closest.append(loc[:])
    nearest=np.asarray(closest,dtype=float)
    if not len(nearest):continue
    delta=np.linalg.norm(nearest-points,axis=1)
    pixels=[]
    for shape,w,h in [('16x9',960,540),('9x16',540,960)]:
        cam=scene.objects['CAM'+shape].evaluated_get(dg)
        proj=np.array(cam.calc_matrix_camera(dg,x=w,y=h)@cam.matrix_world.inverted()@sculpt.matrix_world)
        def screen(v):
            v=v@proj[:,:3].T+proj[:,3]
            return v[:,:2]/v[:,3,None]*[240,240*h/w]
        pixels.append(np.linalg.norm(screen(points)-screen(nearest),axis=1))
    observations.append(np.column_stack((np.full(len(points),frame),points[:,2],delta,*pixels)))
rows=np.vstack(observations)
peak=rows[np.argmax(rows[:,2])]
result={'scene':bpy.data.filepath,'height_band':spec['source']['z_range'],
        'method':'All non-collapsed realized kind-0 specks on their first moving frame; nearest point on the evaluated sculpt_L0 in its own coordinates, and the projected centre-to-surface gap at 480 px width.',
        'count':len(rows),'frame_span':[int(rows[:,0].min()),int(rows[:,0].max())],
        'sculpture_local_z_p0_p50_p100':np.percentile(rows[:,1],[0,50,100]).tolist(),
        'distance_p50_p95_max':np.percentile(rows[:,2],[50,95,100]).tolist(),
        'phone_gap_p50_p95_max':{s:np.percentile(rows[:,j],[50,95,100]).tolist() for s,j in [('16x9',3),('9x16',4)]},
        'worst_frame':int(peak[0])}
out.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result),flush=True)
