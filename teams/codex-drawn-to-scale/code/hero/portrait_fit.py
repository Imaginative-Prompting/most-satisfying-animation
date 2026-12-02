"""Frame the two witnesses and keep the return mouth inside the Short's action area."""
import math,sys,json
from pathlib import Path
import numpy as np
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'hero'))
from studio import camera,point
sc=bpy.context.scene;sc.frame_set(116);sc.render.resolution_x=1080;sc.render.resolution_y=1920;sc.render.resolution_percentage=100
eye=bpy.data.objects['Terminal • follows the loose end'].matrix_world.translation.x
far=Vector((-2.28,-.16,0));idx=Vector((eye+3.05,-.16,.124))
goals=np.array([.148,.694,.294])
for name,ang,z in [('Lake',48,4.50),('Diagonal',40.0,5.70),('NearFront',58,4.2),('DownTable',16,3.65)]:
 r=8.62;t=math.radians(ang);pos=(-r*math.cos(t),-r*math.sin(t),z)
 ob=camera('Fit'+name+'_Portrait',pos,(.1,.15,.66),42,.7)
 def residual(prm):
  tx,tz,l=prm;point(ob,(tx,.15,tz));ob.data.lens=l;bpy.context.view_layer.update()
  a=world_to_camera_view(sc,ob,far);b=world_to_camera_view(sc,ob,idx)
  return np.array([a.x,b.x,a.y])-goals
 prm=np.array([.1,.66,42.])
 for step in range(6):
  e=residual(prm);jac=np.column_stack([(residual(prm+np.eye(3)[k]*.015)-e)/.015 for k in range(3)])
  prm-=np.linalg.solve(jac,e)
 residual(prm);ob.data.dof.focus_distance=(ob.location-Vector((-.22,-.16,.44))).length
 print('FIT',name,tuple(round(q,4) for q in pos),tuple(round(q,4) for q in prm),flush=True)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(root/'progress'/'portrait-fit.blend'),compress=True)
