"""Make a readable comparison of measured screen coordinates without a renderer."""
from pathlib import Path
import csv,json,math
from PIL import Image,ImageDraw,ImageFont
here=Path(__file__).resolve().parent
rows=list(csv.DictReader((here/'tracks.csv').open()));rows={(int(r['frame']),r['format'],r['camera']):r for r in rows}
W,H=1440,650;im=Image.new('RGB',(W,H),'#f5f1e7');d=ImageDraw.Draw(im)
fonts=Path('/System/Library/Fonts/Supplemental');face=lambda n,b=False:ImageFont.truetype(str(fonts/('Arial Bold.ttf' if b else 'Arial.ttf')),n)
ink='#263537';d.text((50,36),'The spring crosses the image while the case waits',font=face(36,True),fill=ink)
d.text((51,90),'Horizontal screen position, measured from the rendered ring and stop meshes at each source frame.',font=face(20),fill='#4c5b59')
colors={'eye':'#a25a19','mouth':'#28646b'}
def dashed(points,color):
 for (xx,yy),(x,y) in zip(points[::2],points[1::2]):d.line((xx,yy,x,y),fill=color,width=3)
for j,fmt in enumerate(('Landscape','Portrait')):
 left=72+710*j;right=left+620;top=201;bottom=507
 def X(f):return left+(f-145)/(241-145)*(right-left)
 def Y(v):return bottom-v/1.8*(bottom-top)
 d.text((left,146),fmt,font=face(25,True),fill=ink)
 d.rectangle((left,top,right,bottom),fill='#eeeae1');d.rectangle((left,Y(1),right,bottom),fill='#fdfaf2')
 d.rectangle((X(186),top,X(209),bottom),fill='#e0e8db');d.rectangle((X(186),Y(1),X(209),bottom),fill='#e8f0e3')
 for v in (0,.5,1,1.5):
  yy=Y(v);d.line((left,yy,right,yy),fill='#b9c3b9' if v==1 else '#d5d8cf',width=2);d.text((left-9,yy),str(int(100*v))+'%',font=face(14),fill='#4f5e5a',anchor='rm')
 for f in (145,165,186,198,209,225,241):
  xx=X(f);d.line((xx,bottom,xx,bottom+5),fill=ink,width=1);d.text((xx,bottom+15),str(f),anchor='mt',font=face(15),fill=ink)
 for key in ('eye','mouth'):
  for kind in ('tracked','bridge'):
   pts=[]
   for f in range(145,242):
    r=rows[(f,fmt,kind)];v=.5*(float(r[key+'_left'])+float(r[key+'_right']));pts.append((X(f),Y(v)))
   c=colors[key]
   if kind=='tracked':dashed(pts,c)
   else:d.line(pts,fill=c,width=5,joint='curve')
 d.text((X(197.5),top+10),'spring return',font=face(14,True),fill='#435646',anchor='mt')
 d.text((left+7,top+9),'beyond right edge',font=face(13),fill='#74807a')
 d.text(((left+right)/2,bottom+44),'Source frame',font=face(16),fill='#475650',anchor='mt')
for x,lab,col in [(86,'Moving eye',colors['eye']),(323,'Fixed case mouth',colors['mouth'])]:
 d.line((x,601,x+48,601),fill=col,width=5);d.text((x+61,601),lab,font=face(18),fill=ink,anchor='lm')
d.line((650,601,709,601),fill=ink,width=5);d.text((724,601),'Stable bridge',font=face(18),fill=ink,anchor='lm');
for x in range(950,1010,13):d.line((x,601,x+8,601),fill=ink,width=3)
d.text((1027,601),'Tracked camera 04',font=face(18),fill=ink,anchor='lm')
im.save(here/'camera-curves.png',optimize=True)
