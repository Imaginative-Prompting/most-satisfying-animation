"""Extract actual decoded frames to a marked contact sheet for silent visual review."""
from pathlib import Path
import sys
import subprocess
from PIL import Image,ImageDraw,ImageFont
from io import BytesIO
from fractions import Fraction
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from encode import FROM_709

def sheet(movie, frames, out, cols, size):
    movie=Path(movie); out=Path(out)
    cadence=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=avg_frame_rate','-of','csv=p=0',str(movie)],text=True).strip()
    fps=float(Fraction(cadence))
    rows=(len(frames)+cols-1)//cols
    width,height=size
    picture=Image.new('RGB',(cols*(width+12)+12,rows*(height+34)+12),'#151b1f')
    draw=ImageDraw.Draw(picture)
    for index,frame in enumerate(frames):
        cmd=['ffmpeg','-hide_banner','-loglevel','error','-ss',str((frame-1)/fps),'-i',str(movie),'-frames:v','1','-an','-filter_threads','1','-vf',FROM_709,'-f','image2pipe','-vcodec','png','-']
        result=subprocess.run(cmd,capture_output=True,check=True)
        im=Image.open(BytesIO(result.stdout));im.thumbnail(size)
        x=12+(index%cols)*(width+12);y=12+(index//cols)*(height+34)
        picture.paste(im,(x,y));draw.text((x+2,y+height+4),f'{frame:03d}    {(frame-1)/fps:.2f}s',fill='#d3d7d8')
    picture.save(out,quality=92)


if __name__=='__main__':
    frames=[1,42,100,116,155,182,186,194,202,208,209,210,228,252,286,308,337,360]
    sheet('rough/loop-16x9.mp4',frames,'progress/rough-review-wide.jpg',3,(350,197))
    sheet('rough/loop-9x16.mp4',frames,'progress/rough-review-tall.jpg',6,(155,276))
