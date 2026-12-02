"""Measure native temporal stability on the ray-confirmed red enamel and blue paper."""
import argparse
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont

from encode import FROM_709,media_info


WEIGHTS=np.array([.2126,.7152,.0722],np.float32)


def source_images(sequence,images,stride):
    result=[]
    for n in images:
        source=1+(n-1)*stride
        with Image.open(sequence/f'frame-{source:04}.png') as im:
            result.append(np.asarray(im.convert('RGB')))
    return np.stack(result)


def movie_images(movie,frames):
    video=next(s for s in media_info(movie)['streams'] if s['codec_type']=='video')
    width,height=video['width'],video['height']
    cmd=['ffmpeg','-v','error','-filter_threads','1','-i',str(movie),'-map','0:v:0','-vf',
         f'select=between(n\\,{frames[0]-1}\\,{frames[-1]-1}),{FROM_709},format=rgb24',
         '-fps_mode','vfr','-f','rawvideo','-pix_fmt','rgb24','-']
    raw=subprocess.check_output(cmd)
    return np.frombuffer(raw,np.uint8).reshape(len(frames),height,width,3)


def percentiles(values):
    return {key:round(float(np.percentile(values,pct)),4) for key,pct in [('median',50),('p95',95),('p99',99),('p99_9',99.9)]}


def crop_sequence(images,box,track):
    x0,y0,x1,y1=box
    if track is None:return images[:,y0:y1,x0:x1,:]
    height,width=images.shape[1:3]
    u=np.linspace(0,4,x1-x0);v=np.linspace(0,4,y1-y0)
    ix=np.minimum(u.astype(int),3);iy=np.minimum(v.astype(int),3)
    tx=(u-ix)[None,:,None];ty=(v-iy)[:,None,None]
    crops=[]
    for image,grid in zip(images,track):
        top=grid[iy[:,None],ix[None,:]]*(1-tx)+grid[iy[:,None],ix[None,:]+1]*tx
        bottom=grid[iy[:,None]+1,ix[None,:]]*(1-tx)+grid[iy[:,None]+1,ix[None,:]+1]*tx
        xy=((top*(1-ty)+bottom*ty)*np.array([width,height])-.5).astype(np.float32)
        crops.append(cv2.remap(image,xy[:,:,0],xy[:,:,1],cv2.INTER_LINEAR))
    return np.stack(crops)


def describe(images,patches,size,material,tracks):
    height,width=images.shape[1:3]
    scale=np.array([width/size[0],height/size[1]]*2)
    first_diffs=[];residuals=[];patch_steps=[];patch_residuals=[];scores=[];boxes=[]
    for original in patches:
        x0,y0,x1,y1=np.rint(np.array(original)*scale).astype(int)
        rgb=crop_sequence(images,(x0,y0,x1,y1),tracks.get(tuple(original))).astype(np.float32)
        representative=rgb[len(rgb)//2]
        r,g,b=representative.transpose(2,0,1)
        if material=='paper':
            mask=(b>r+6)&(g>r+2)
        else:
            mask=(r>g+10)&(r>b+12)
        if np.count_nonzero(mask)<mask.size/2:continue
        luminance=(rgb@WEIGHTS)[:,mask]
        change=np.diff(luminance,axis=0)
        residual=(change[1:]-change[:-1])/2
        first_diffs.append(np.abs(change).ravel());residuals.append(np.abs(residual).ravel())
        patch_steps.append(np.abs(change.mean(axis=1)));patch_residuals.append(np.abs(residual.mean(axis=1)))
        scores.append(float(np.max(np.mean(np.abs(residual),axis=1))))
        boxes.append([int(x0),int(y0),int(x1),int(y1)])
    if not boxes:raise ValueError(f'No confirmed {material} patch with matching display color')
    diffs=np.concatenate(first_diffs);res=np.concatenate(residuals);index=int(np.argmax(scores))
    return {'patch_count':len(boxes),'temporal_pixel_comparisons':len(diffs),
            'absolute_adjacent_luma_delta_8bit':percentiles(diffs),
            'absolute_luma_deviation_from_adjacent_frame_mean_8bit':percentiles(res),
            'fraction_residual_above_2_levels':round(float(np.mean(res>2)),7),
            'fraction_residual_above_4_levels':round(float(np.mean(res>4)),7),
            'absolute_patch_mean_adjacent_delta_8bit':percentiles(np.concatenate(patch_steps)),
            'absolute_patch_mean_temporal_residual_8bit':percentiles(np.concatenate(patch_residuals)),
            'worst_patch_xyxy_in_tested_images':boxes[index],
            'worst_patch_single_frame_mean_absolute_residual_8bit':round(scores[index],4)},boxes


def review(images,results,all_boxes,path,scaled_tracks):
    h,w=images.shape[1:3];scale=min(475/w,440/h)
    canvas=Image.new('RGB',(1040,560),(22,28,32));draw=ImageDraw.Draw(canvas);font=ImageFont.load_default(size=16)
    overlay=Image.fromarray(images[0]);mark=ImageDraw.Draw(overlay)
    for name,boxes in all_boxes.items():
        for box in boxes:mark.rectangle(box,outline=(244,160,93) if name=='enamel' else (86,175,213),width=2)
    overlay=overlay.resize((round(w*scale),round(h*scale)),Image.Resampling.LANCZOS);canvas.paste(overlay,(10,43))
    draw.text((10,10),'Verified surface patches',fill='white',font=font)
    draw.text((10,505),'Enamel in orange; cyanotype in blue',font=font,fill=(210,218,220))
    positions=np.linspace(0,len(images)-1,5).round().astype(int)
    for row,name in enumerate(('enamel','paper')):
        box=results[name]['worst_patch_xyxy_in_tested_images'];x0,y0,x1,y1=box;yy=15+row*260
        draw.text((490,yy),name.title()+' patch with the largest temporal change',font=font,fill='white')
        crops=crop_sequence(images,box,scaled_tracks.get(tuple(box)));size=98
        for k,i in enumerate(positions):
            crop=Image.fromarray(crops[i]).resize((size,size),Image.Resampling.NEAREST)
            canvas.paste(crop,(490+105*k,yy+28))
        draw.text((490,yy+141),'Temporal residual, amplified 8×',font=font,fill='white')
        for k,i in enumerate(positions):
            value=min(max(i,1),len(crops)-2);cur=crops[value].astype(float);left=crops[value-1].astype(float);right=crops[value+1].astype(float)
            error=np.clip(np.abs(cur-(left+right)/2)*8,0,255).astype(np.uint8)
            crop=Image.fromarray(error).resize((size,size),Image.Resampling.NEAREST);canvas.paste(crop,(490+105*k,yy+168))
    canvas.save(path,quality=93)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('patches',type=Path);p.add_argument('--shape',choices=['landscape','portrait'],required=True)
    p.add_argument('--source',type=Path);p.add_argument('--movie',type=Path);p.add_argument('--fps',type=int,choices=[30,60],required=True)
    p.add_argument('--source-stride',type=int,choices=[1,2],default=1);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    if not a.source and not a.movie:p.error('Supply --source and/or --movie')
    data=json.loads(a.patches.read_text());start,end=data['source_interval'];frames=list(range(1+int((start-1)*a.fps/30),2+int((end-1)*a.fps/30)))
    tracks={};track_file=data.get(a.shape+'_surface_tracks')
    if track_file:
        with np.load(a.patches.parent/track_file) as packed:
            field=packed['uv'][::60//a.fps]
            tracks={tuple(b):field[:,i] for i,b in enumerate(packed['boxes'])}
    report={'geometry':data['source'],'source_interval':[start,end],'delivery_frames':frames,'fps':a.fps,'shape':a.shape,
            'camera_alignment':'tracked actual world surface with a 5x5 projection grid per patch' if tracks else 'fixed physical camera and lens',
            'method':'32-pixel grid patches intersecting the same real surface at nine rays across each patch on four different source frames. Luminance is measured only on red finish or blue paper pixels. The temporal residual is a frame minus the average of its two neighbors.'}
    for name,path in [('source',a.source),('decoded',a.movie)]:
        if path is None:continue
        images=source_images(path,frames,a.source_stride) if name=='source' else movie_images(path,frames)
        result={'path':str(path),'image_size':[images.shape[2],images.shape[1]]};all_boxes={}
        for material in ['enamel','paper']:
            result[material],all_boxes[material]=describe(images,data[a.shape][material],data['size'][a.shape],material,tracks)
            controls=data.get(a.shape+'_stable_light',{}).get(material)
            if controls:
                result[material+'_clear_of_moving_daylight_shadows'],_=describe(images,controls,data['size'][a.shape],material,tracks)
        scale=np.array([images.shape[2]/data['size'][a.shape][0],images.shape[1]/data['size'][a.shape][1]]*2)
        scaled_tracks={tuple(np.rint(np.array(box)*scale).astype(int)):field for box,field in tracks.items()}
        review(images,result,all_boxes,a.out/(name+'-stability.jpg'),scaled_tracks);report[name]=result;del images
    (a.out/'temporal-stability.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
