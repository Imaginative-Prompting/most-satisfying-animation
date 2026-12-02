"""Combine a full-view reference and a live cropped render of the very same scene."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from render import digest, frame_complete, frame_list


def read_rgb(path):
    with Image.open(path) as img:
        return np.array(img.convert("RGB"))


def delta_metrics(a,b):
    d = np.abs(a.astype(np.int16)-b.astype(np.int16))
    return {"mean_abs_rgb_8bit": round(float(d.mean()),5), "p99_rgb_error": round(float(np.percentile(d,99)),3),
            "p99.9_rgb_error": round(float(np.percentile(d,99.9)),3), "max_rgb_error": int(d.max()),
            "fraction_pixels_any_error_over_3": round(float((d.max(axis=-1)>3).mean()),7)}


def check_patch(plate, tile, live_full, rect, feather):
    fixed = read_rgb(plate)
    animated = read_rgb(tile)
    complete = read_rgb(live_full)
    result, weight = lay_patch(fixed,animated,rect,feather)
    x0,y0,x1,y1 = rect
    outside = np.ones(fixed.shape[:2],bool)
    outside[y0:y1,x0:x1] = False
    guard = weight[:,:,0] < .999
    return {"complete_composite": delta_metrics(result,complete),
            "inside_live_region": delta_metrics(result[y0:y1,x0:x1],complete[y0:y1,x0:x1]),
            "outside_region_original_plate": delta_metrics(fixed[outside],complete[outside]) if outside.any() else None,
            "guard_strip": delta_metrics(result[y0:y1,x0:x1][guard],complete[y0:y1,x0:x1][guard]) if guard.any() else None}


def feather_mask(size, n):
    width,height=size
    if n<=0:
        return np.ones((height,width,1),np.float32)
    ry,rx=np.ogrid[:height,:width]
    dx=np.minimum(rx,width-1-rx)
    dy=np.minimum(ry,height-1-ry)
    t=np.minimum(1,np.minimum(dx,dy)/n).astype(np.float32)
    return (t*t*(3-2*t))[:,:,None]


def lay_patch(plate, tile, rect, feather, weight=None):
    left,top,right,bottom=rect
    if not (0<=left<right<=plate.shape[1] and 0<=top<bottom<=plate.shape[0]):
        raise ValueError(f"Invalid scene region {rect} for plate {plate.shape}")
    if tile.shape != (bottom-top,right-left,3):
        raise ValueError(f"Expected {right-left} by {bottom-top} live tile, got {tile.shape}")
    if weight is None:
        weight=feather_mask((right-left,bottom-top),feather)
    result=plate.copy()
    patch=result[top:bottom,left:right]
    # The guard strip is a validation surface, chosen in a stationary region.
    # Interior weights are exactly one, preserving the live rendered pixels.
    merged=np.rint(patch*(1-weight)+tile*weight).astype(np.uint8)
    patch[:]=merged
    return result,weight


def build(args):
    tile_dir,output=args.tiles,args.out
    output.mkdir(parents=True,exist_ok=True)
    src=json.loads((tile_dir/"render-settings.json").read_text())
    region=src.get("region")
    if not region:
        raise ValueError("Tile sequence has no recorded --region")
    plate=read_rgb(args.plate)
    expected_full=tuple(n*src["scale"]//100 for n in src["size"])
    if (plate.shape[1],plate.shape[0])!=expected_full:
        raise ValueError(f"Wrong plate dimensions {plate.shape}, expected {expected_full}")
    settings={"plate_sha256":digest(args.plate),"tile_render":src,"region":region,"feather":args.feather}
    manifest=output/"composite-settings.json"
    if manifest.exists() and json.loads(manifest.read_text())!=settings:
        raise ValueError("Output contains a previous composite; use a new directory for this version.")
    manifest.write_text(json.dumps(settings,indent=2)+"\n")
    left,top,right,bottom=region
    weight=feather_mask((right-left,bottom-top),args.feather)
    def single(index):
        filename=f"frame-{index:04}.png"
        final=output/filename
        if frame_complete(final,expected_full):
            return
        tile=read_rgb(tile_dir/filename)
        result,_=lay_patch(plate,tile,region,args.feather,weight)
        temp=final.with_suffix(".part.png")
        Image.fromarray(result).save(temp,compress_level=2)
        temp.replace(final)
    frames=frame_list(args.frames)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(single,frames))
    print(f"{len(frames)} full-view frames in {output}")


def suggest(args):
    src=read_rgb(args.plates[0]).astype(np.float32)
    mask=np.zeros(src.shape[:2],bool)
    for path in args.plates[1:]:
        other=read_rgb(path).astype(np.float32)
        if other.shape!=src.shape:
            raise ValueError("Reference frames must match dimensions")
        # Suppress isolated changing shadow/dither samples, preserving broad or high-contrast motion.
        signed=other-src
        smoothed=ndimage.gaussian_filter(signed,(1.5,1.5,0))
        mask |= np.abs(smoothed).max(axis=2)>=args.threshold
    conn,n=ndimage.label(mask)
    counts=np.bincount(conn.ravel())
    keep=counts>=args.area
    keep[0]=False
    y,x=np.where(keep[conn])
    if len(x)==0:
        print("No motion footprint above the supplied thresholds.")
        return
    h,w=mask.shape
    rect=[max(0,int(x.min())-args.guard),max(0,int(y.min())-args.guard),
          min(w,int(x.max())+1+args.guard),min(h,int(y.max())+1+args.guard)]
    print(json.dumps({"region":rect,"fraction_of_full_frame":round((rect[2]-rect[0])*(rect[3]-rect[1])/(h*w),4),
                      "detected_motion_fraction":round(len(x)/(h*w),4),"guard":args.guard},indent=2))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    q=sub.add_parser("suggest",help="bound observed differences across full reference frames")
    q.add_argument("plates",type=Path,nargs="+")
    q.add_argument("--threshold",type=float,default=3)
    q.add_argument("--area",type=int,default=10)
    q.add_argument("--guard",type=int,default=32)
    q=sub.add_parser("check",help="compare one composite against the normal Blender render of that exact frame")
    q.add_argument("plate",type=Path)
    q.add_argument("tile",type=Path)
    q.add_argument("reference",type=Path)
    q.add_argument("--region",type=int,nargs=4,required=True)
    q.add_argument("--feather",type=int,default=16)
    q=sub.add_parser("build",help="patch the live images into the static full-view plate")
    q.add_argument("plate",type=Path)
    q.add_argument("tiles",type=Path)
    q.add_argument("--out",type=Path,required=True)
    q.add_argument("--frames",required=True)
    q.add_argument("--feather",type=int,default=16)
    a=p.parse_args()
    if a.command=="build":
        build(a)
    elif a.command=="check":
        print(json.dumps(check_patch(a.plate,a.tile,a.reference,a.region,a.feather),indent=2))
    else:
        suggest(a)
