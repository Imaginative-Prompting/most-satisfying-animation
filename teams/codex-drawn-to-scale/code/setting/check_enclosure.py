"""Look through the actual near-rail lenses, checking their previously open right edge."""
from pathlib import Path
import bpy
from mathutils import Vector
s=bpy.context.scene
filepath=Path(__file__).resolve().parents[1]/'progress/lens-room-study.blend'
with bpy.data.libraries.load(str(filepath),link=False) as (a,b):b.objects=['Rail_Close_Landscape','Rail_Close_Portrait']
for cam in b.objects:s.collection.objects.link(cam)
bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
for cam in b.objects:
    s.render.resolution_x,s.render.resolution_y=(1080,1920) if 'Portrait' in cam.name else (1920,1080)
    ur,lr,ll,ul=cam.data.view_frame(scene=s);found=[]
    for u,v in [(u,v) for u in (.80,.87,.93,.98,.999) for v in (.80,.90,.95,.98,.999)]:
        ray=cam.matrix_world.to_3x3()@ll.lerp(lr,u).lerp(ul.lerp(ur,u),v);ok,p,n,idx,obj,mat=s.ray_cast(dg,cam.location,ray.normalized(),distance=95)
        found.append(obj.name if ok else 'OPEN WORLD')
    print('ENCLOSURE',cam.name,len(found),'rays, objects',sorted(set(found)));assert 'OPEN WORLD' not in found
