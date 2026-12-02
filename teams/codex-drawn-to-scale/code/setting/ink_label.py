"""Tiny original label for the model maker's India ink bottle."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import numpy as np
rng=np.random.default_rng(317)
w,h=640,324;base=np.array([147,138,109.0]);gr=rng.normal(0,2.0,(h,w,1));im=Image.fromarray(np.uint8(np.clip(base+gr,0,255)));d=ImageDraw.Draw(im)
f='/System/Library/Fonts/Supplemental/Arial Narrow.ttf';bold=f.replace('.ttf',' Bold.ttf');serif='/System/Library/Fonts/Supplemental/Baskerville.ttc'
ink=(62,62,48);faint=(89,89,68);d.rectangle((17,16,w-18,h-17),outline=faint,width=3);d.line((38,76,w-38,76),fill=faint,width=2)
d.text((w/2,49),'W A T E R P R O O F',font=ImageFont.truetype(f,29),fill=ink,anchor='mm');d.text((w/2,145),'DRAWING',font=ImageFont.truetype(bold,69),fill=ink,anchor='mm');d.text((w/2,218),'INK',font=ImageFont.truetype(bold,84),fill=ink,anchor='mm');d.text((w/2,278),'No.  3     ·     BLACK',font=ImageFont.truetype(f,27),fill=ink,anchor='mm');im.save(Path(__file__).resolve().parent/'ink-bottle-label.jpg',quality=93)
