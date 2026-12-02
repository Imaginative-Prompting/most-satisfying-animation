"""Check the saved alternative at each delivered half-frame against production 04."""
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
import bpy,math,json
out=Path(__file__).resolve().parent;s=bpy.context.scene;report={}
for fmt,(width,height) in {'Landscape':(1920,1080),'Portrait':(1080,1920)}.items():
 s.render.resolution_x,s.render.resolution_y=width,height
 old=s.objects['Camera_'+fmt];new=s.objects['Bridge_'+fmt];eye=s.objects['Raised punched eye'];mouth=s.objects['Lower end stop • hook impacts here'];dg=bpy.context.evaluated_depsgraph_get();ends_max=0.;extent=[1.,0.,1.,0.];samples={};centres=[]
 for half in range(721):
  frame=1+half*.5;s.frame_set(int(frame),subframe=frame%1)
  if frame<=145 or frame>=241:
   m1,m2=old.matrix_world,new.matrix_world
   ends_max=max(ends_max,max(abs(m1[i][j]-m2[i][j]) for i in range(4) for j in range(4)),abs(old.data.lens-new.data.lens),abs(old.data.dof.focus_distance-new.data.dof.focus_distance),abs(old.data.dof.aperture_fstop-new.data.dof.aperture_fstop))
  if not 145<=frame<=241:continue
  obj=eye.evaluated_get(dg);geo=obj.to_mesh();pts=[world_to_camera_view(s,new,obj.matrix_world@v.co) for v in geo.vertices];obj.to_mesh_clear()
  bounds=(min(q.x for q in pts),max(q.x for q in pts),min(1-q.y for q in pts),max(1-q.y for q in pts));extent=[min(extent[0],bounds[0]),max(extent[1],bounds[1]),min(extent[2],bounds[2]),max(extent[3],bounds[3])]
  if 186<=frame<=209:
   loc=world_to_camera_view(s,new,mouth.matrix_world.translation);centres.append((frame,loc.x*width,(1-loc.y)*height))
  if frame in (145,170,183,186,198,204,209,216,226,238,241):samples[str(frame)]={'eye_box':[round(q,5) for q in bounds],'position':[round(v,6) for v in new.matrix_world.translation],'lens':round(new.data.lens,5)}
 report[fmt]={'half_frame_error_outside_change':ends_max,'verified_half_frames_outside':sum(1 for n in range(721) if 1+n*.5<=145 or 1+n*.5>=241),'eye_extent_f145_to_f241':extent,'fixed_mouth_displacement_f186_to209_px':round(math.dist(centres[0][1:],centres[-1][1:]),3),'fixed_mouth_max_displacement_f186_to204_px':round(max(math.dist(centres[0][1:],c[1:]) for c in centres if c[0]<=204),3),'poses':samples}
 print('BRIDGE VERIFIED',fmt,{k:v for k,v in report[fmt].items() if k!='poses'})
 assert ends_max<.0001 and extent[0]>0 and extent[1]<1 and extent[2]>0 and extent[3]<1
(out/'motion-check.json').write_text(json.dumps(report,indent=2)+'\n')
