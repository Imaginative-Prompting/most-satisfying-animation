"""Show identical render samples side by side, including unscaled detail crops."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw,ImageFont


def compare(folder,out):
    rows=json.loads((folder/"benchmark.json").read_text())
    stats={(r["shot"],r["samples"]):r for r in rows}
    out.mkdir(parents=True,exist_ok=True)
    sample_values=sorted({r["samples"] for r in rows})
    if len(sample_values)!=3:raise ValueError("Expected three sample settings")
    production=min(sample_values)>=64
    shot_specs=[("macro",417 if production else 416,[(802,533,1186,757) if production else (850,570,1234,794),(1370,172,1754,396) if production else (1195,180,1579,404),(380,210,764,434)]),
                ("wide",232,[(125,1120,509,1344),(550,615,934,839),(0,680,384,904)])]
    for shot,f,boxes in shot_specs:
        tw,th=384,224;gap=9;margin=12;lab=28;overview_h=240
        canvas=Image.new("RGB",(tw*3+gap*2+margin*2,margin*2+lab+overview_h+len(boxes)*(th+lab)),"#171d20")
        draw=ImageDraw.Draw(canvas);font=ImageFont.load_default(size=17)
        for i,spp in enumerate(sample_values):
            x=margin+i*(tw+gap);y=margin
            im=Image.open(folder/f"{shot}-{spp}"/f"frame-{f:04}.png").convert("RGB")
            secs=stats[(shot,spp)]["warm_mean_seconds"]
            draw.text((x+2,y+2),f"{spp} samples   ·   {secs:.2f} s/frame",font=font,fill="#f4f2ee")
            y+=lab
            context=im.copy();context.thumbnail((tw,overview_h),Image.Resampling.LANCZOS)
            canvas.paste(context,(x+(tw-context.width)//2,y))
            y+=overview_h
            for title,box in zip(("Tool / scale at actual pixels","Metal finish at actual pixels","Defocused room at actual pixels"),boxes):
                draw.text((x+2,y+4),title,font=font,fill="#bac6c4");y+=lab
                canvas.paste(im.crop(box),(x,y));y+=th
        canvas.save(out/f"cycles-{shot}-samples.jpg",quality=96)
    for shot in ("wide","macro"):
        f=232 if shot=="wide" else (417 if production else 416)
        im={n:np.asarray(Image.open(folder/f"{shot}-{n}"/f"frame-{f:04}.png").convert("RGB")).astype(np.int16) for n in sample_values}
        for k in sample_values[:-1]:
            diff=np.abs(im[k]-im[sample_values[-1]])
            print(shot,k,"to",sample_values[-1],"mean/95th/99th 8-bit difference",round(float(diff.mean()),4),np.percentile(diff,[95,99]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();compare(a.source,a.output)
