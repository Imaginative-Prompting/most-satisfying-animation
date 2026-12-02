"""Show the same release and impact from each actual candidate camera."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
here=Path(__file__).resolve().parent;prior=here.parent/'waiting-stop-review'
f=lambda n,b=False:ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial'+(' Bold' if b else '')+'.ttf',n)
w,h=1776,1200;s=Image.new('RGB',(w,h),'#f2eee5');d=ImageDraw.Draw(s);ink='#293a39'
d.text((36,25),'Seeing the return from two cameras',font=f(34,True),fill=ink)
d.text((36,76),'Production candidate 04 and the locked bridge, photographed at the start of release and the moment the hook seats.',font=f(19),fill='#596a62')
cols=[(35,'Landscape',186,'Release begins'),(558,'Landscape',209,'Hook seats'),(1100,'Portrait',186,'Release begins'),(1430,'Portrait',209,'Hook seats')]
for x,fmt,fr,title in cols:d.text((x,125),f'{fmt}   /   {title}   /   {fr}',font=f(18,True),fill=ink)
for label,top in [('Tracked candidate 04',174),('Stable bridge',676)]:
 d.text((35,top),label,font=f(23,True),fill=ink)
 for x,fmt,fr,_ in cols:
  p=(prior/f'Camera_{fmt}-{fr:03}.png') if label.startswith('Tracked') else (here/'stills'/f'Bridge_{fmt}-{fr:03}.png')
  im=Image.open(p).convert('RGB');im.thumbnail((510,420) if fmt=='Landscape' else (300,420),Image.Resampling.LANCZOS)
  s.paste(im,(x,top+35))
 d.line((35,top+465,w-35,top+465),fill='#b9c0b4',width=1)
d.text((35,1165),'Measurements and the complete six-pose sequences accompany this plate.',font=f(16),fill='#53665d');s.save(here/'release-impact-comparison.jpg',quality=94,subsampling=0,optimize=True)
