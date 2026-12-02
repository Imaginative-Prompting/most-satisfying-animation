"""Project in-memory proposed free-swing lifts using the actual rigid steel point."""
import csv,json,sys
from pathlib import Path
import bpy,numpy as np
from mathutils import Vector
from mathutils.geometry import convex_hull_2d
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'hero'),str(ROOT)]
from camera_motion import CAMERAS,local_anchors,image_point
from projected_clearance import signed_gap
from contact import geometry,foot_position
from motion import move,CLOSED,FAR,ring_angle
from dividers import orient

s=bpy.context.scene;s.frame_set(1);anchor=local_anchors(s)['datum'];base=s.objects['Divider / datum point'];needle=s.objects['Hardened steel point.001'];parent_local=(base.matrix_world.inverted()@needle.matrix_world)@Vector(anchor[:3]);guard=s.objects['Upper rolled guard'];co=np.array([v.co[:] for v in guard.data.vertices]);local=np.c_[co,np.ones(len(co))]
frames=np.arange(186,231.5,.5);views={k:[] for k in CAMERAS};poses=[]
for f in frames:
 s.frame_set(int(f),subframe=f%1);g=bpy.context.evaluated_depsgraph_get();q=(f-309)%360
 lift=.235*move(q,226,243)*(1-move(q,312,337));rbase=.235*move(q,237,253)*(1-move(q,312,337));x=s.objects['Divider / traveling point'].matrix_world.translation.x
 poses.append((q,lift,rbase,x));
 for sh,size in CAMERAS.items():
  c=s.objects['Camera_'+sh.capitalize()].evaluated_get(g);mat=np.asarray(c.calc_matrix_camera(g,x=size[0],y=size[1]))@np.linalg.inv(np.asarray(c.matrix_world));quad=local@(mat@np.asarray(guard.matrix_world)).T;xy=(quad[:,:2]/quad[:,3,None]*np.array([1,-1])+1)*np.array(size)/2;hull=xy[list(convex_hull_2d([Vector(pt) for pt in xy]))];views[sh].append((mat,hull))

def candidate(height,start,end,exact=False):
 out={k:[] for k in CAMERAS}
 for i,(q,lift,rb,x) in enumerate(poses):
  rr=rb+height*3.05/200*move(q,start+51,end+51)*(1-move(q,270,282));
  if exact:
   free=CLOSED+(FAR-CLOSED)*.93;start_x=foot_position(free,.235*move(237,226,243),0,ring_angle(237));home=foot_position(CLOSED,lift,rr,0);x=start_x+(home-start_x)*move(q,249,315)
  left,right,pivot=geometry(x,lift,rr);world=np.array(right+orient(right,pivot)@parent_local)
  for sh,size in CAMERAS.items():
   matrix,hull=views[sh][i];out[sh].append(signed_gap(hull,image_point(matrix,world,size)))
 return {k:np.array(v) for k,v in out.items()}

report=[]
for start,end in [(188,201),(187,200),(187,199),(186.5,200),(186,199),(187,198)]:
 for h in np.arange(4.5,7.51,.1):
  gaps=candidate(h,start,end);summary={'start':start,'end':end,'height_mm':round(float(h),2)}
  for sh,g in gaps.items():
   c=(frames>=196)&(frames<=204.5); seat=(frames>=205)&(frames<=219);summary[sh+'_approach']=round(float(g[c].min()),3);summary[sh+'_early_frame']=float(frames[c][np.argmin(g[c])]);summary[sh+'_hold_min']=round(float(g[seat].min()),3)
  report.append(summary)
folder=ROOT/'pipeline/review/production-clearance';(folder/'lift-options.json').write_text(json.dumps(report,indent=2)+'\n')
for start,end in [(188,201),(187,200),(187,199),(186.5,200),(186,199),(187,198)]:
 candidates=[r for r in report if r['start']==start and r['end']==end and min(r['landscape_approach'],r['portrait_approach'])>=2 and min(r['landscape_hold_min'],r['portrait_hold_min'])>=10]
 print('CHOICE',start,end,candidates[0] if candidates else None)
if any(min(r['landscape_approach'],r['portrait_approach'])>=2 and min(r['landscape_hold_min'],r['portrait_hold_min'])>=10 for r in report):
 good=[r for r in report if min(r['landscape_approach'],r['portrait_approach'])>=2 and min(r['landscape_hold_min'],r['portrait_hold_min'])>=10];best=min(good,key=lambda r:(r['height_mm'],abs(r['start']-188)+abs(r['end']-201)));g=candidate(best['height_mm'],best['start'],best['end'],True);details={'chosen':best,'exact':{s:{str(f):round(float(z),3) for f,z in zip(frames,v)} for s,v in g.items()}};(folder/'lift-choice.json').write_text(json.dumps(details,indent=2)+'\n');print('EXACT',best)
