"""Compare framing through the fast return against the steel eye's actual animated path."""
import sys, os, math
from pathlib import Path
import bpy
from mathutils import Vector
root=Path(__file__).resolve().parents[1];sys.path[:0]=[str(root),str(root/'hero')]
from cinematography import WIDE,interpolate
from motion import state,move

def camera_view(fmt,loc,aim,lens,p):
    rot=(aim-loc).to_track_quat('-Z','Y')
    v=rot.inverted()@(p-loc)
    a,b=(1920,1080) if fmt=='Landscape' else (1080,1920)
    screen=lens/36*max(a,b)
    return (.5+v.x/-v.z*screen/a,.5-v.y/-v.z*screen/b)

def trial(fmt,entry,arrival,pull,narrow,start=174,stop=216):
    op,far,seat=WIDE[fmt];coords=[]
    for f in range(start,stop+1):
        t=move(f,entry,arrival)
        pos,aim,lens,ap,focus=[interpolate(a,b,t) for a,b in zip(far,seat)]
        bell=4*t*(1-t)
        pos.y-=pull*bell
        lens*=1-narrow*bell
        eye=state(f)[2]
        x,y=camera_view(fmt,pos,aim,lens,Vector((eye,-.16,.107)))
        coords.append((f,x,y))
    return coords
if __name__=='__main__':
 for fmt in WIDE:
  for entry,arrival,pull,narrow in [(174,211,0,0),(180,216,.4,.18),(181,219,.45,.12),(182,217,.2,.12),(182,214,.25,.08),(183,216,.25,.1),(184,216,.25,.1),(182,214,.5,.18),(184,216,.5,.18)]:
   tr=trial(fmt,entry,arrival,pull,narrow)
   print('TRACK',fmt,entry,arrival,pull,narrow, 'min',round(min(x[1] for x in tr),3),'max',round(max(x[1] for x in tr),3),' /', ' '.join(f'{f}={x:.2f}' for f,x,y in tr if f in (182,186,190,194,198,202,206,209,211,214)))
