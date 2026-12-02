"""Make a labeled overview while retaining every clean Blender source image."""
import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def sheet(paths,output):
    with Image.open(paths[0]) as image:
        landscape = image.width > image.height
    thumb_size = (540,304) if landscape else (200,356)
    columns = min(3 if landscape else 5, len(paths))
    gap, margin, label_height = 8, 12, 28
    tw,th = thumb_size
    rows = math.ceil(len(paths)/columns)
    canvas = Image.new("RGB",(2*margin+columns*tw+(columns-1)*gap,2*margin+rows*(th+label_height)+(rows-1)*gap),"#151b1f")
    draw = ImageDraw.Draw(canvas)
    font=ImageFont.load_default(size=16)
    for i,path in enumerate(paths):
        col,row=i%columns,i//columns
        x,y=margin+col*(tw+gap), margin+row*(th+gap+label_height)
        with Image.open(path) as image:
            image.thumbnail(thumb_size,Image.Resampling.LANCZOS)
            canvas.paste(image.convert("RGB"),(x,y))
        frame=int(path.stem.split("-")[-1])
        draw.text((x+1,y+th+3),f"Frame {frame}",font=font,fill="#e7ece9")
    canvas.save(output)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("frames",nargs="+",type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    sheet(a.frames,a.out)
