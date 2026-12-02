"""Original wax-pencil correction on the working cyanotype and a shallow paper crease."""
from pathlib import Path
import argparse,math,random
import numpy as np
from PIL import Image,ImageDraw
HERE=Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--measured',action='store_true');measured=parser.parse_args().measured
source='lake-pavilion-cyanotype-measured.jpg' if measured else 'lake-pavilion-cyanotype-witness.jpg'
im=Image.open(HERE/source).convert('RGB');w,h=im.size
x0,x1,y0,y1=-4.34,3.10,-2.30,1.96;s=w/(x1-x0)
layer=Image.new('RGBA',im.size);draw=ImageDraw.Draw(layer);rng=random.Random(563)

def at(x,y):return ((x-x0)*s,(y1-y)*s)
def hand(points,weight=.0048,opacity=.68):
    for (x,y),(xx,yy) in zip(points,points[1:]):
        n=max(1,round(math.hypot(x-xx,y-yy)/.012));past=at(x,y)
        for i in range(1,n+1):
            t=i/n;d=.0015*math.sin(math.pi*t);p=at(x+(xx-x)*t+rng.uniform(-d,d),y+(yy-y)*t+rng.uniform(-d,d));alpha=round(255*opacity*rng.uniform(.67,1.0));draw.line([past,p],fill=(192,183,150,alpha),width=max(1,round(weight*s)));past=p
# A joinery correction from the service core, just below the working lane.
hand([(.052+.064*math.cos(math.radians(t)),-.85+.04*math.sin(math.radians(t))) for t in range(20,345,9)],.0045,.62)
hand([(.10,-.86),(.27,-.97),(.84,-.97)],.0035,.61)
hand([(.088,-.861),(.15,-.876),(.124,-.897)],.004,.72)
# A carpenter's half-lap cut, plotted freehand beside its leader.
for pts in [[(.88,-1.04),(.88,-.92),(1.0,-.92),(1.0,-.84),(1.19,-.84)],[(.904,-1.04),(.904,-.94),(1.023,-.94),(1.023,-.867),(1.19,-.867)]]:hand(pts,.0045,.72)
for i in range(4):hand([(.94+i*.016,-.921),(.951+i*.016,-.939)],.0024,.44)
# Single-stroke hand lettering instead of a typeface.
chars={'R':[[(0,0),(0,1),(.65,1),(.88,.82),(.78,.58),(0,.53)],[(.42,.53),(.92,0)]],'E':[[(.89,1),(0,1),(0,0),(.86,0)],[(0,.51),(.67,.51)]],'B':[[(0,0),(0,1),(.57,1),(.78,.84),(.72,.67),(0,.53),(.59,.53),(.84,.38),(.77,.1),(.58,0),(0,0)]],'A':[[(0,0),(.4,1),(.86,0)],[(.19,.46),(.67,.46)]],'T':[[(0,1),(1,1)],[(.5,1),(.48,0)]],'3':[[(.04,.82),(.25,1),(.66,.98),(.83,.80),(.73,.63),(.42,.51),(.75,.48),(.86,.27),(.71,.07),(.29,0),(0,.12)]]}
for n,c in enumerate('REBATE 3'):
    if c==' ':continue
    x=.86+n*.052;y=-1.125+.0021*math.sin(n*1.37);sx=.038;sy=.055
    for stroke in chars[c]:hand([(x+u*sx+.005*v,y+v*sy) for u,v in stroke],.0033,.70)
im.paste(layer,mask=layer.getchannel('A'));im.save(HERE/('lake-pavilion-field-measured.jpg' if measured else 'lake-pavilion-field-correction.jpg'),quality=96,subsampling=0,optimize=True)
# Height field for a shallow, short crease at the free front left margin. The
# photographed working image stays free of baked shadows as the lighting changes.
ww,hh=1860,1065;y,x=np.mgrid[0:hh,0:ww];xx=x0+x/ww*(x1-x0);yy=y1-y/hh*(y1-y0)
a=np.array([-3.58,-2.201]);b=np.array([-2.43,-1.970]);dd=b-a;length=np.linalg.norm(dd);vx,vy=dd/length;t=((xx-a[0])*vx+(yy-a[1])*vy)/length;dist=(-(xx-a[0])*vy+(yy-a[1])*vx)+.007*np.sin(t*5.1)
end=np.clip(t/.14,0,1)*np.clip((1-t)/.24,0,1);edge=.30*np.exp(-(dist/.014)**2)*end-.16*np.exp(-((dist-.034)/.045)**2)*end
rngnp=np.random.default_rng(315);noise=rngnp.normal(0,.0028,(hh,ww));height=np.uint8(np.clip((.5+edge+noise)*255,0,255));Image.fromarray(height).save(HERE/'paper-crease-height.png',optimize=True)
