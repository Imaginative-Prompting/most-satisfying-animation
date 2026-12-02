"""Try a lens which settles before the impact while keeping the free eye in view."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1];sys.path[:0]=[str(root),str(root/'hero')]
from return_track import camera_view
from cinematography import WIDE,interpolate
from motion import move,state
from mathutils import Vector

def cross(fmt,f,variant):
    far,seat=WIDE[fmt][1:];start,end,pull,open_lens,bias,linger=variant
    t=move(f,start,end);gaze=move(f,start+linger,end)
    pos,aim,mm,ap,focus=[interpolate(a,b,t) for a,b in zip(far,seat)]
    bell=4*t*(1-t);pos.y-=pull*bell;mm*=1-open_lens*bell
    aim=interpolate(far[1],seat[1],gaze);aim.x-=bias*4*gaze*(1-gaze)
    return pos,aim,mm,ap,focus
if __name__=='__main__':
 p,t,l,a,m=WIDE['Portrait'][2]
 WIDE['Portrait'][2]=(p,(1.051283,-.18,.34),39.643,a,m)
 for fmt in WIDE:
  for variant in [(176,210,.45,.2,.25,2),(180,209,.8,.32,.4,2),(177,210,.95,.29,.45,2),(179,210,.7,.25,.38,3),(178,210,.95,.35,.62,3.5),(178,211,1.2,.30,.40,4),(178,211,1.3,.33,.7,4.6),(176,207,1.1,.3,.6,5),(178,208,1.4,.38,.6,7),(178,211,1.3,.36,.42,5)]:
   coords=[]
   for f in range(175,213):
    pos,aim,mm,*_=cross(fmt,f,variant);eye=state(f)[2]
    coords.append((f,*camera_view(fmt,pos,aim,mm,Vector((eye,-.16,.107)))))
   print('SWEEP',fmt,variant,round(min(s[1] for s in coords),2),round(max(s[1] for s in coords),2),' '.join(f'{f}:{x:.2f}' for f,x,y in coords if f in (186,191,196,202,205,207,209)))
