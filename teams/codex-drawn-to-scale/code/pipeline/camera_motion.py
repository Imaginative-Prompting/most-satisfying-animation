"""Measure visible travel and shutter streaks from both saved production cameras."""
import argparse
import csv
import json
from pathlib import Path
import sys

import bpy
import numpy as np


CAMERAS = {"landscape": (1920, 1080), "portrait": (1080, 1920)}
CAMERA_OBJECTS={shape:'Camera_'+shape.capitalize() for shape in CAMERAS}
FEATURES = {"eye":"Raised punched eye", "needle":"Hardened steel point", "datum":"Hardened steel point.001",
            "stop":"Lower end stop • hook impacts here", "badge":"Inset in the medallion"}
MOUTH_PARTS=('Lower end stop • hook impacts here','Upper rolled guard','Slotted mouth • side cheek','Slotted mouth • side cheek.001')


def image_point(matrix, xyz, size):
    clip = matrix @ np.r_[xyz,1.0]
    ndc = clip[:2]/clip[3]
    return (ndc*np.array([1,-1])+1)*np.asarray(size)/2


def sample(scene, time, shape, locals_):
    scene.frame_set(int(np.floor(time)),subframe=time%1)
    graph=bpy.context.evaluated_depsgraph_get()
    camera=scene.objects[CAMERA_OBJECTS[shape]].evaluated_get(graph)
    width,height=CAMERAS[shape]
    world=np.asarray(camera.matrix_world).copy()
    raster=np.asarray(camera.calc_matrix_camera(graph,x=width,y=height))@np.linalg.inv(world)
    focus=float(camera.data.dof.focus_distance)
    center=world[:3,3]-world[:3,2]*focus
    stored={"matrix":raster,"world":world,"lens":float(camera.data.lens),"center":center}
    for name,objname in FEATURES.items():
        obj=scene.objects[objname].evaluated_get(graph)
        object_matrix=np.asarray(obj.matrix_world)
        xyz=(object_matrix@locals_[name])[:3]
        stored[name]=image_point(raster,xyz,(width,height))
        if name in ('eye','badge'):
            projected=locals_[name+'_vertices']@(raster@object_matrix).T
            points=projected[:,:2]/projected[:,3,None]
            pixels=(points*np.array([1,-1])+1)*np.array([width,height])/2
            stored[name+'_bounds']=[*pixels.min(axis=0),*pixels.max(axis=0)]
    mouth=[]
    for name in MOUTH_PARTS:
        obj=scene.objects[name].evaluated_get(graph)
        projected=locals_[name]@(raster@np.asarray(obj.matrix_world)).T
        ndc=projected[:,:2]/projected[:,3,None]
        mouth.append((ndc*np.array([1,-1])+1)*np.array([width,height])/2)
    outline=np.concatenate(mouth);stored['mouth_bounds']=[*outline.min(axis=0),*outline.max(axis=0)]
    return stored


def local_anchors(scene):
    locals_={}
    for key,name in FEATURES.items():
        obj=scene.objects[name]
        co=np.array([v.co[:] for v in obj.data.vertices])
        # Real sharpened apex for each point; the elliptical eye, sprung
        # rail and case-medallion centers are the bounding-box midpoints.
        if key in ('needle','datum'):
            mat=np.asarray(obj.matrix_world)
            world=co@mat[:3,:3].T+mat[:3,3]
            point=co[np.argmin(world[:,2])]
        else:
            point=(co.min(axis=0)+co.max(axis=0))/2
        locals_[key]=np.r_[point,1.0]
        if key in ('eye','badge'):
            locals_[key+'_vertices']=np.column_stack((co,np.ones(len(co))))
    for name in MOUTH_PARTS:
        co=np.array([v.co[:] for v in scene.objects[name].data.vertices]);locals_[name]=np.column_stack((co,np.ones(len(co))))
    return locals_


def metric(values):
    return {"min":round(float(np.min(values)),3),"median":round(float(np.median(values)),3),
            "max":round(float(np.max(values)),3)}


def examine(scene,shape,locals_,target):
    size=CAMERAS[shape]
    samples=[sample(scene,1+i/2,shape,locals_) for i in range(720)]
    times=1+np.arange(720)/2
    rows=[]
    for i,item in enumerate(samples):
        prev=samples[i-1];nxt=samples[(i+1)%720]
        center=item['center']
        center_px=np.array(size)/2
        camera=(image_point(nxt['matrix'],center,size)-image_point(prev['matrix'],center,size))/2
        row={"delivered":i+1,"source":times[i],"camera_x":camera[0],"camera_y":camera[1],
             "camera_speed_px":np.linalg.norm(camera),"lens_mm":item['lens']}
        for name in ('eye','badge','mouth'):
            for side,value in zip(('left','top','right','bottom'),item[name+'_bounds']):
                row[name+'_'+side]=value
        angular=prev['world'][:3,:3].T@nxt['world'][:3,:3]
        skew=[angular[2,1]-angular[1,2],angular[0,2]-angular[2,0],angular[1,0]-angular[0,1]]
        row['angular_speed_deg_s']=np.degrees(np.arctan2(np.linalg.norm(skew),np.trace(angular)-1))*30
        for name in FEATURES:
            xy=item[name];vector=(nxt[name]-prev[name])/2
            row[name+'_x'],row[name+'_y']=xy
            row[name+'_speed']=np.linalg.norm(vector)
            row[name+'_vx'],row[name+'_vy']=vector
            row[name+'_visible']=bool(np.all((xy>=0)&(xy<np.asarray(size))))
        rows.append(row)
    camera=np.array([[r['camera_x'],r['camera_y']] for r in rows])
    # Pixel-coordinate change of a locally fixed target at current focus distance:
    # camera-speed change is a directly interpretable acceleration on the image.
    acceleration=(np.roll(camera,-1,axis=0)-np.roll(camera,1,axis=0))/2
    jerk=np.roll(camera,-1,axis=0)-2*camera+np.roll(camera,1,axis=0)
    for i,row in enumerate(rows):
        row['camera_acceleration_px']=np.linalg.norm(acceleration[i]);row['camera_jerk_px']=np.linalg.norm(jerk[i])
    release=(times>=174)&(times<=211)
    # Evaluate actual endpoints of the transmitted .42/60 s exposure, not
    # only a linearized speed estimate. These include any fast spring recoil.
    half=.42/4
    for idx in np.flatnonzero(release):
        t=times[idx];a=sample(scene,t-half,shape,locals_);b=sample(scene,t+half,shape,locals_)
        for name in FEATURES:
            rows[idx][name+'_streak_px']=float(np.linalg.norm(b[name]-a[name]))
        center=samples[idx]['center']
        rows[idx]['camera_streak_px']=float(np.linalg.norm(image_point(b['matrix'],center,size)-image_point(a['matrix'],center,size)))
    columns=list(dict.fromkeys(k for r in rows for k in r))
    with (target/(shape+'.csv')).open('w') as output:
        w=csv.DictWriter(output,fieldnames=columns);w.writeheader();w.writerows(rows)
    report={}
    for a,b in [(1,360.5),(174,185.5),(186,209),(209.5,215),(359,2.5)]:
        chosen=[r for r in rows if (a<=r['source']<=b if a<=b else r['source']>=a or r['source']<=b)]
        phase={}
        for k in ['camera_speed_px','camera_acceleration_px','camera_jerk_px','angular_speed_deg_s','eye_speed','eye_streak_px','needle_streak_px','camera_streak_px']:
            measured=[r for r in chosen if k in r]
            if not measured:continue
            largest=max(measured,key=lambda r:r[k]);phase[k]={**metric([r[k] for r in measured]),'maximum_source_frame':largest['source']}
        for k in ['eye','needle']:
            visible=[r for r in chosen if r[k+'_visible']]
            phase[k+'_visible_fraction']=round(len(visible)/len(chosen),4)
        report[f'{a:g}-{b:g}']=phase
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--wide-camera',default='Camera_Landscape');p.add_argument('--tall-camera',default='Camera_Portrait')
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);a.out.mkdir(parents=True,exist_ok=True)
    CAMERA_OBJECTS.update(landscape=a.wide_camera,portrait=a.tall_camera)
    s=bpy.context.scene;s.frame_set(1);loc=local_anchors(s)
    report={'source':bpy.data.filepath,'size':CAMERAS,'samples_per_shape':720,'shutter_60fps':.42}
    for shape in CAMERAS:report[shape]=examine(s,shape,loc,a.out)
    (a.out/'camera-motion.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Wrote',a.out/'camera-motion.json')
