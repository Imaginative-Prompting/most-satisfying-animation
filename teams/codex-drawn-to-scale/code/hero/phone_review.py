"""View the real decoded Short at phone size with its right and lower controls marked."""
import argparse
from pathlib import Path
import subprocess
import sys
from io import BytesIO
from fractions import Fraction
from PIL import Image,ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from encode import FROM_709

p=argparse.ArgumentParser(description=__doc__);p.add_argument('movie',type=Path);p.add_argument('output',type=Path)
args=p.parse_args()
fps=Fraction(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=avg_frame_rate','-of','csv=p=0',str(args.movie)],text=True).strip())
source_frames=[1,116,178,186,196,205,209,286]
w,h=180,320;gap=8
result=Image.new('RGB',(4*(w+gap)+gap,2*(h+31)+gap),'#202429')
draw=ImageDraw.Draw(result)
for i,frame in enumerate(source_frames):
    t=(frame-1)/30
    data=subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',str(args.movie),'-frames:v','1','-an','-filter_threads','1','-vf',FROM_709,'-f','image2pipe','-vcodec','png','-'])
    im=Image.open(BytesIO(data)).convert('RGBA').resize((w,h),Image.Resampling.LANCZOS)
    overlay=Image.new('RGBA',(w,h))
    mask=ImageDraw.Draw(overlay)
    mask.rectangle((0,.8*h,w,h),fill=(8,12,17,116))
    mask.rectangle((.86*w,0,w,.8*h),fill=(8,12,17,85))
    mask.line((0,.8*h,w,.8*h),fill=(227,212,184,139))
    mask.line((.86*w,0,.86*w,.8*h),fill=(227,212,184,100))
    x=gap+(i%4)*(w+gap);y=gap+(i//4)*(h+31)
    result.paste(Image.alpha_composite(im,overlay).convert('RGB'),(x,y))
    draw.text((x,y+h+5),f'{t:.2f} s    frame {int(round(float(fps)*t))+1}', fill='#d0d3d7')
args.output.parent.mkdir(parents=True,exist_ok=True)
result.save(args.output,quality=94)
