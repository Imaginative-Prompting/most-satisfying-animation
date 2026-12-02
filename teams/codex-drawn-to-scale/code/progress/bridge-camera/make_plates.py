"""Arrange the camera tests from actual queued Blender frames. No image interpolation."""
from pathlib import Path
import argparse
from PIL import Image,ImageDraw,ImageFont
here=Path(__file__).resolve().parent;root=here.parents[1]
args=argparse.ArgumentParser();args.add_argument('--reference',type=Path,help='folder containing Camera_Landscape-170.png and matching candidate 04 stills');opts=args.parse_args()
fonts=Path('/System/Library/Fonts/Supplemental');font=lambda n,b=False:ImageFont.truetype(str(fonts/('Arial Bold.ttf' if b else 'Arial.ttf')),n)
frames=[170,186,198,204,209,226]
labels=['Preparing the span','Release begins','Crossing the plan','Closing distance','Hook seated','Settling in close']
for fmt in ('Landscape','Portrait'):
 images=[here/'stills'/f'Bridge_{fmt}-{f:03}.png' for f in frames]
 if not all(p.is_file() for p in images):continue
 reference=[opts.reference/f'Camera_{fmt}-{f:03}.png' for f in frames] if opts.reference else [root/'pipeline'/'renders'/('final-proxy-'+fmt.lower())/f'frame-{f:04}.png' for f in frames]
 compare=all(p.is_file() for p in reference)
 tracks=[('Bridge camera',images)]+([('Tracked camera 04',reference)] if compare else [])
 iw,ih=(320,180) if fmt=='Landscape' else (208,370)
 gutter=9;margin=24;top=88;row_height=ih+58;W=2*margin+6*iw+5*gutter;H=top+len(tracks)*row_height+47
 sheet=Image.new('RGB',(W,H),'#f1eee4');d=ImageDraw.Draw(sheet)
 d.text((margin,15),'The spring return in '+fmt.lower(),font=font(30,True),fill='#273638')
 d.text((margin,58),'Frames 170 to 226 at the same source times in the actual scene.',font=font(17),fill='#53615f')
 for k,(title,items) in enumerate(tracks):
  yy=top+k*row_height;d.text((margin,yy),title,font=font(18,True),fill='#263536')
  for i,(f,imgpath) in enumerate(zip(frames,items)):
   x=margin+(iw+gutter)*i;yyimg=yy+27;photo=Image.open(imgpath).convert('RGB');photo=photo.resize((iw,ih),Image.Resampling.LANCZOS);sheet.paste(photo,(x,yyimg));d.text((x,yyimg+ih+6),f'{f}  {labels[i]}',font=font(14),fill='#344340')
 d.text((margin,H-31),'The held view lets the case wait in place as the loose end moves through the image.',font=font(16),fill='#4d5f59')
 file=here/f'{"comparison" if compare else "bridge"}-{fmt.lower()}.jpg';sheet.save(file,quality=94,subsampling=0,optimize=True);print(file)
