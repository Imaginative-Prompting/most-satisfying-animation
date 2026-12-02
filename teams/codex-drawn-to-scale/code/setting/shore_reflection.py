"""An original broken reflection for the small modelled boathouse."""
from pathlib import Path
import numpy as np
from PIL import Image,ImageFilter
HERE=Path(__file__).resolve().parent
w,h=640,196;x0,x1,z0,z1=1.06,3.24,-1.34,-.829
y,x=np.mgrid[0:h,0:w];xx=x0+(x+.5)/w*(x1-x0);zz=z1-(y+.5)/h*(z1-z0)
d=-.838-zz;dx=.024*np.sin(165*d+.65)+.025*np.sin(71*d)+.012*np.sin(285*d+2.4);wx=xx-dx
mask=np.zeros((h,w),np.float32)
for xpos in (1.42,1.76,2.15,2.50,2.77):mask=np.maximum(mask,((abs(wx-xpos)<.012)&(d>=0)&(d<.13)).astype(float)*.52)
mask=np.maximum(mask,((wx>1.26)&(wx<3.07)&(d>.094)&(d<.119)).astype(float)*.85)
mask=np.maximum(mask,((wx>1.365)&(wx<2.637)&(d>.100)&(d<.309)).astype(float)*.83)
mask=np.maximum(mask,((wx>1.299)&(wx<2.701)&(d>.302)&(d<.406)).astype(float)*.82)
for j in range(8):
    xm=1.440+.1534*j;mask*=np.where((abs(wx-xm)<.035)&(d>.215)&(d<.266),.43,1.)
# Wind breaks up only the little reflected silhouette and leaves the edges soft.
breaks=.52+.29*np.sin(202*d+.82*np.sin(xx*12))+.15*np.sin(409*d+xx*3.1);fade=np.exp(-np.maximum(d,0)/.59);alpha=np.uint8(np.clip(.53*mask*breaks*fade*255,0,255));alpha=Image.fromarray(alpha).filter(ImageFilter.GaussianBlur(1.25))
img=Image.new('RGBA',(w,h),(58,73,74,0));img.putalpha(alpha);img.save(HERE/'boathouse-reflection.png',optimize=True)
