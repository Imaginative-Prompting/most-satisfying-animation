from pathlib import Path
import sys,math
root=Path(__file__).resolve().parents[1];sys.path[:0]=[str(root),str(root/'hero')]
import bpy,numpy as np
from mathutils import Vector
from return_track import camera_view
from cinematography import WIDE
from motion import CLOSED,CASE_SHIFT
fmt='Portrait'
pos,aim,lens,ap,focus=WIDE[fmt][2];pos=Vector(pos);aim=Vector(aim)
eye=Vector((CLOSED,-.16,.107))
pts=[Vector((1.30+.22*math.cos(i*.05)+CASE_SHIFT,-.446,.51+.22*math.sin(i*.05))) for i in range(128)]
for want in [.34,.38,.40]:
 def res(a):
  aim.x=a[0];l=a[1]
  return np.array([camera_view(fmt,pos,aim,l,eye)[0]-want,max(camera_view(fmt,pos,aim,l,p)[0] for p in pts)-.88])
 a=np.array([1.18,48.0])
 for i in range(7):
  err=res(a);d=np.column_stack([(res(a+np.eye(2)[k]*.01)-err)/.01 for k in range(2)]);a-=np.linalg.solve(d,err)
 res(a)
 print('SOLUTION',want,tuple(a),camera_view(fmt,pos,aim,a[1],eye))
