"""Draw an original cyanotype working sheet in desk coordinates. No outside artwork."""
from pathlib import Path
import math
import argparse
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter

HERE=Path(__file__).resolve().parent
X0,X1,Y0,Y1=-4.34,3.10,-2.30,1.96
S=500
W=int(round((X1-X0)*S));H=int(round((Y1-Y0)*S))
parser=argparse.ArgumentParser()
parser.add_argument("--deep",action="store_true",help="Reduced wash and deeper Prussian blue after the first camera test")
parser.add_argument("--witness",action="store_true",help="Add a second witness for the fixed divider point")
parser.add_argument("--measured",action="store_true",help="Correct the dimension and scale bar to fifty times the plotted tape span")
args=parser.parse_args()
MEASURED=args.measured
WITNESS=args.witness or MEASURED
DEEP=args.deep or WITNESS
RNG=np.random.default_rng(1957)


def texture():
    # Slow uneven sensitising wash, short-scale pulp and narrow processing borders.
    little=Image.fromarray(RNG.integers(10,245,size=(10,18),dtype=np.uint8)).resize((W,H),Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(38))
    medium=Image.fromarray(RNG.integers(10,245,size=(58,101),dtype=np.uint8)).resize((W,H),Image.Resampling.BICUBIC)
    cloud=(np.asarray(little,dtype=np.float32)-128)*.09+(np.asarray(medium,dtype=np.float32)-128)*.025
    grain=RNG.normal(0,1.45,size=(H,W)).astype(np.float32)
    yy,xx=np.ogrid[:H,:W];edge=np.minimum(np.minimum(xx,W-xx-1),np.minimum(yy,H-yy-1));chem=2*np.exp(-edge/20)-3*np.exp(-((edge-9)/2.8)**2)
    val=cloud*(.39 if DEEP else 1)+grain*(.72 if DEEP else 1)+chem
    arr=np.empty((H,W,3),dtype=np.uint8)
    for c,(base,gain) in enumerate([(22,.66),(53,.83),(74,.96)] if DEEP else [(42,.70),(72,.87),(87,.96)]):arr[:,:,c]=np.clip(base+val*gain,0,255)
    return Image.fromarray(arr)

image=texture();d=ImageDraw.Draw(image);INK=(163,184,178);MID=(127,155,153);FAINT=(85,117,125);STRONG=(187,201,185)

def at(x,y): return ((x-X0)*S,(Y1-y)*S)

def line(path,weight=.003,color=MID):d.line([at(*p) for p in path],fill=color,width=max(1,round(weight*S)),joint='curve')
def rect(x0,y0,x1,y1,w=.003,c=MID):line([(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)],w,c)
def fill(x0,y0,x1,y1,c):d.rectangle([at(x0,y1),at(x1,y0)],fill=c)
def circ(x,y,r,w=.003,c=MID):d.ellipse([at(x-r,y+r),at(x+r,y-r)],outline=c,width=max(1,round(w*S)))
def text(x,y,words,size=.046,color=MID,bold=False,anchor='lm',tracking=0):
    path='/System/Library/Fonts/Supplemental/Arial Narrow'+(' Bold' if bold else '')+'.ttf';font=ImageFont.truetype(path,round(size*S))
    if not tracking:
        d.text(at(x,y),words,font=font,fill=color,anchor=anchor)
        return
    px,py=at(x,y)
    for letter in words:
        d.text((px,py),letter,font=font,fill=color,anchor=anchor);px+=font.getlength(letter)+tracking*S

def dim(x0,x1,y,word):
    mid=(x0+x1)/2
    line([(x0,y),(x1,y)],.003,MID)
    for x in (x0,x1):
        line([(x,y-.055),(x,y+.07)],.003,MID);line([(x-.025,y-.03),(x+.025,y+.03)],.009,INK)
    text(mid,y+.043,word,.058,INK,anchor='mm')

def dashed(x0,y0,x1,y1,step=.09):
    length=math.hypot(x1-x0,y1-y0);n=max(1,round(length/step));dx=(x1-x0)/n;dy=(y1-y0)/n
    for i in range(n):line([(x0+i*dx,y0+i*dy),(x0+(i+.57)*dx,y0+(i+.57)*dy)],.002,FAINT)

def arc(cx,cy,r,a0,a1):
    line([(cx+r*math.cos(math.radians(a0+(a1-a0)*i/19)),cy+r*math.sin(math.radians(a0+(a1-a0)*i/19))) for i in range(20)],.0027,MID)

# A double-trimmed original working sheet with successive revision guides.
rect(X0+.092,Y0+.093,X1-.092,Y1-.093,.005,MID);rect(X0+.12,Y0+.122,X1-.12,Y1-.122,.0025,FAINT)
for x in np.arange(X0+.35,X1-.18,.5):line([(x,Y0+.093),(x,Y0+.11)],.002,MID)
for y in np.arange(Y0+.28,Y1-.12,.5):line([(X0+.092,y),(X0+.108,y)],.002,MID)

# A ground floor plan of a long, stepped pavilion. Its primary column axes actually match the hook and aperture.
a,b=-2.28,.77
# Terrace outer edge and six front risers, shallower at each end.
rect(a-.16,-1.65,b+.14,-.54,.004,INK)
for k in range(5):
    y=-1.65-.033*k;line([(a+.43,y),(b-.23,y)],.003,MID)
for x in (a+.43,b-.23):line([(x,-1.65),(x,-1.79)],.005,INK)
# Building envelope, glazing channels, posts and a masonry service core.
for x in (a,b):
    line([(x,-1.47),(x,-.61)],.010,INK);line([(x+.025,-1.47),(x+.025,-.61)],.003,MID)
for y in (-1.48,-1.453,-.627,-.60):line([(a,y),(b,y)],.004,INK)
for k in range(8):
    x=a+(b-a)*k/7
    for y in (-1.465,-.615):fill(x-.016,y-.021,x+.016,y+.021,STRONG)
    if k in (0,3,7):
        dashed(x,-1.90,x,-.18);circ(x,-1.94,.045,.003,MID);text(x,-1.94,str(k+1),.049,MID,anchor='mm')
core=a+1.78
rect(core,-1.26,core+.57,-.63,.010,INK)
for k in range(8):
    xx=core+.57*k/8;line([(xx,-1.26),(xx+.04,-1.22)],.0018,FAINT)
line([(core+.2,-1.26),(core+.2,-.83),(core+.57,-.83)],.006,INK)
# Soft furniture symbols: tables, benches and openings.
for x,y,l in [(a+.32,-1.03,.54),(a+.98,-1.1,.42),(b-.36,-1.14,.2)]:
    rect(x,y,x+l,y+.13,.003,MID)
    for j in range(3):line([(x+.035+l*j/3,y+.011),(x+.035+l*j/3,y+.12)],.002,FAINT)
for x in (core-.06,core+.29):
    line([(x,-.63),(x,-.82)],.003,INK);arc(x,-.63,.19,-90,0)
for y,k in [(-.50,'A'),(-1.57,'B')]:
    dashed(a-.35,y,b+.22,y);circ(a-.42,y,.042,.003,MID);text(a-.42,y,k,.045,MID,anchor='mm')
# A dimension slightly in front of the moving blade.
dim(a,b,-.31,'10 000' if MEASURED else '3 050');text(a-.15,-2.045,'GROUND PLAN',.065,INK,True,tracking=.006);text(a+.69,-2.045,'1  :  50',.046,MID)
for x in (a,b):
    line([(x,-.56),(x,-.07)],.007,INK)
    circ(x,-.16,.042,.003,INK)
    line([(x-.05,-.16),(x+.05,-.16)],.003,INK)
if WITNESS:
    # A second seating mark for the fixed right divider point, in front of the blade.
    x,y=.770,-.414
    line([(x,-.16),(x,y)],.003,MID)
    circ(x,y,.041,.004,STRONG)
    line([(x-.063,y),(x+.063,y)],.0035,INK)
    line([(x,y-.061),(x,y+.061)],.0035,INK)
# Working elevation above the measuring lane.
el0,el1=-2.62,.44;ground=.50;roof=1.31
for y0,y1 in [(ground,ground+.055),(roof,roof+.053)]:rect(el0-.1,y0,el1+.13,y1,.007,INK)
for k in range(12):
    x=el0+(el1-el0)*k/11;line([(x,ground+.057),(x,roof)],.006,MID)
for y in (ground+.15,1.095,1.125):line([(el0,y),(el1,y)],.0027,MID)
for k in range(3):line([(el0-.33,ground-.024*k),(el1+.25,ground-.024*k)],.003,FAINT)
text(el0,ground-.12,'LAKE ELEVATION',.056,MID,True,tracking=.0045)
# Restrained site contours down the margin, each cut off before it reaches the floor plan.
for row in range(11):
    pts=[]
    for j in range(101):
        y=-1.88+j*.032;x=-3.98+row*.066+.080*math.sin(2.12*y+row*.07)+.051*math.sin(3.94*y-row*.1)+.07*math.sin(1.8*y+.24*row)
        pts.append((x,y))
    line(pts,.0023,FAINT if row%3 else MID)
text(-4.04,1.52,'LAKE EDGE',.039,MID,tracking=.005)
# Secondary material key, scale bar and hand-composed architectural title block.
for j,label in enumerate(('CAST ROOF SLAB','TIMBER SCREEN','CURTAIN WALL','TRAVERTINE')):
    y=.98-.145*j;rect(1.61,y-.027,1.82,y+.027,.0025,MID)
    for k in range(8):line([(1.615+.023*k,y-.02),(1.632+.023*k,y+.02)],.002,FAINT)
    text(1.89,y,label,.046,MID)
text(1.61,1.18,'FABRIC / KEY',.055,MID,True,tracking=.003)
rect(1.29,-2.11,2.95,-1.30,.004,MID)
for y in (-1.44,-1.82,-1.96):line([(1.29,y),(2.95,y)],.0025,MID)
line([(2.53,-2.11),(2.53,-1.82)],.0025,MID)
text(1.36,-1.37,'NORTH SHORE  /  PROJECT 41',.052,INK,True,tracking=.003)
text(1.36,-1.625,'LAKE PAVILION',.106,INK,True,tracking=.003)
text(1.36,-1.89,'WORKING DRAWING',.044,MID,tracking=.002)
text(1.36,-2.043,'PLAN   +   ELEVATION',.046,MID);text(2.59,-2.04,'A 02',.078,INK,True)
# A five-metre scale bar is half of the ten-metre facade above. Its five
# metre intervals use the exact same paper coordinate system as the witnesses.
bar_left,bar_step,count=(1.40,(b-a)/10,5) if MEASURED else (1.60,.14,8)
for j in range(count):
    x=bar_left+bar_step*j;rect(x,-.82,x+bar_step,-.785,.002,INK)
    if j%2==0:fill(x,-.82,x+bar_step,-.785,INK)
text(bar_left,-.91,'0',.037,MID);text(bar_left+count*bar_step-.060,-.91,'5 M',.037,MID)
# Printer's registration crosses at the four borders.
for x in (X0+.22,X1-.20):
    for y in (Y0+.21,Y1-.21):
        line([(x-.033,y),(x+.033,y)],.0027,MID);line([(x,y-.033),(x,y+.033)],.0027,MID)
image.save(HERE/('lake-pavilion-cyanotype-measured.jpg' if MEASURED else 'lake-pavilion-cyanotype-witness.jpg' if WITNESS else 'lake-pavilion-cyanotype-deep.jpg' if DEEP else 'lake-pavilion-cyanotype.jpg'),quality=96,subsampling=0,optimize=True)
