"""Line up authentic proxy frames from all three camera moves at the same instants."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
root=Path(__file__).resolve().parents[1];p=root/'pipeline/renders';out=root/'progress'
frames=(186,191,196,201,205,209)
families=(('final-proxy','Tight tracking camera'),('bridge-proxy','Camera holds the whole movement'),('partial-proxy','Chosen camera, traveling part of the distance'))
for shape,w,h in [('landscape',245,138),('portrait',138,245)]:
    canvas=Image.new('RGB',(6*w+7*7,3*(h+34)+27),(241,236,224))
    draw=ImageDraw.Draw(canvas)
    for j,f in enumerate(frames):
        draw.text((7+j*(w+7),4),f'Frame {f}',fill='#183139')
    for i,(prefix,label) in enumerate(families):
        y=21+i*(h+34);draw.text((7,y),label,fill='#183139')
        for j,f in enumerate(frames):
            image=Image.open(p/(prefix+'-'+shape)/f'frame-{f:04d}.png').convert('RGB')
            image.thumbnail((w,h),Image.Resampling.LANCZOS);canvas.paste(image,(7+j*(w+7),y+18))
    canvas.save(out/f'return-choice-{shape}.jpg',quality=94)
