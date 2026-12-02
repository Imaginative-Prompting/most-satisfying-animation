"""Prepare our window crop from Alex Radosnov's CC0 Shudu Lake photograph."""
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).resolve().parent/'textures'
im=Image.open(HERE/'shudu-lake-photograph-05.jpg').convert('RGB')
# Crop before the lakeside observation deck enters below the moving water.
w,h=im.size; im=im.crop((0,round(.020*h),w,round(.568*h))); im.thumbnail((2800,1700),Image.Resampling.LANCZOS)
a=np.asarray(im,dtype=np.float32)/255;lum=a[:,:,0]*.2126+a[:,:,1]*.7152+a[:,:,2]*.0722
chroma=.67*a+.33*lum[:,:,None];haze=np.array((.51,.60,.62),np.float32)
grade=(.77*chroma+.23*haze)*np.array((.97,1.,1.025));out=Image.fromarray(np.uint8(255*np.clip(grade,0,1)))
out.save(HERE/'shudu-lake-window-grade.jpg',quality=94,subsampling=0,optimize=True)
