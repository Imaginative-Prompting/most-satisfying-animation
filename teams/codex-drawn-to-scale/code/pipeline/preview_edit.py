"""Compare the two travel lenses at identical instants, with frame-accurate audio."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

from encode import TO_709
from ledger import GPU,WHO


HERE=Path(__file__).resolve().parent
FPS=60


def still(folder,frame):
    with Image.open(folder/f"frame-{frame:04}.png") as im:
        return im.convert("RGB")


def sheet(folder,output,portrait):
    frames=[1,231,347,369,371,387,399,415,417,429,571,720]
    cols=6 if portrait else 4
    tw,th=(171,304) if portrait else (368,207)
    gap,margin,row_label=8,12,25
    w=margin*2+cols*tw+(cols-1)*gap
    h=margin*2+(len(frames)//cols)*(th+row_label)+(len(frames)//cols-1)*gap
    result=Image.new("RGB",(w,h),"#171d20")
    draw=ImageDraw.Draw(result);font=ImageFont.load_default(size=15)
    for i,n in enumerate(frames):
        im=still(folder,n);im.thumbnail((tw,th),Image.Resampling.LANCZOS)
        x=margin+(i%cols)*(tw+gap);y=margin+(i//cols)*(th+row_label+gap)
        result.paste(im,(x,y));source=(n-1)/2+1
        draw.text((x+1,y+th+3),f"Source frame {source:g}",font=font,fill="#edf2f0")
    result.save(output,quality=94)


def film(wide,tall,mix,indices,dest):
    # Inputs are 960×540 and 540×960 at the selected 50% preview setting.
    ww,hh=(960,540);pw=304;gutter=12;strip=32;width=ww+pw+gutter
    start_sample=(indices[0]-1)*48000//FPS
    frames=len(indices)
    audio_filter=f"atrim=start_sample={start_sample}:end_sample={start_sample+frames*48000//FPS},asetpts=N/SR/TB"
    cmd=["ffmpeg","-v","error","-nostdin","-y","-filter_threads","1","-f","rawvideo","-pix_fmt","rgb24",
         "-s",f"{width}x{hh+strip}","-r",str(FPS),"-i","pipe:0","-stream_loop","1","-i",str(mix),
         "-map","0:v","-map","1:a","-vf",TO_709,"-af",audio_filter,"-c:v","libx264","-threads","5",
         "-preset","fast","-crf","14","-pix_fmt","yuv420p","-colorspace","bt709","-color_trc","bt709",
         "-color_primaries","bt709","-color_range","tv","-c:a","aac","-b:a","320k","-t",f"{frames/FPS:.10f}",
         "-movflags","+faststart+write_colr",str(dest)]
    font=ImageFont.load_default(size=17)
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for n in indices:
            out=Image.new("RGB",(width,hh+strip),"#171d20")
            a=still(wide,n);a=a.resize((ww,hh),Image.Resampling.LANCZOS)
            b=still(tall,n);b=b.resize((pw,hh),Image.Resampling.LANCZOS)
            out.paste(a,(0,0));out.paste(b,(ww+gutter,0))
            d=ImageDraw.Draw(out);d.text((8,hh+5),f"Landscape    ·    source frame {(n-1)/2+1:g}",font=font,fill="#f1f3ef")
            d.text((ww+gutter+6,hh+5),"Portrait",font=font,fill="#f1f3ef")
            proc.stdin.write(out.tobytes())
    finally:
        proc.stdin.close()
    if proc.wait()!=0:raise RuntimeError(f"ffmpeg did not produce {dest}")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("wide","tall","audio","output"):p.add_argument(name,type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    if os.getenv("GPU_WHO")!=WHO:
        cmd=[sys.executable,str(GPU),"run","--who",WHO,"--kind","render","--label","paired motion and sound preview encode",
             "--",sys.executable,str(Path(__file__).resolve()),*sys.argv[1:]]
        sys.exit(subprocess.call(cmd))
    sheet(a.wide,a.output/"contact-wide.jpg",False);sheet(a.tall,a.output/"contact-tall.jpg",True)
    film(a.wide,a.tall,a.audio,list(range(347,430)),a.output/"spring-return-60p.mp4")
    film(a.wide,a.tall,a.audio,list(range(713,721))+list(range(1,10)),a.output/"moving-seam-60p.mp4")
