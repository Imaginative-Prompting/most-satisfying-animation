"""Ray-cast visible, unobstructed finish and paper patches during the seated hold."""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np


SURFACES={"Enamel dome • facing the draftsman":"enamel", "Enamel dome • back":"enamel",
          "Lake pavilion · working cyanotype":"paper"}
SIZES={"landscape":(1920,1080),"portrait":(1080,1920)}


def camera_raster(scene,shape,graph):
    width,height=SIZES[shape]
    camera=scene.objects['Camera_'+shape.capitalize()].evaluated_get(graph)
    world=np.asarray(camera.matrix_world)
    return np.asarray(camera.calc_matrix_camera(graph,x=width,y=height))@np.linalg.inv(world),camera.matrix_world.translation


def moving_camera_tracks(scene,shape,times,patch_boxes,out):
    width,height=SIZES[shape]
    views=[]
    for t in times:
        scene.frame_set(int(t),subframe=t%1)
        matrix,_=camera_raster(scene,shape,bpy.context.evaluated_depsgraph_get())
        views.append(matrix)
    if np.max(np.abs(np.stack(views)-views[0]))<1e-6:
        return None
    scene.frame_set(int(times[0]),subframe=times[0]%1)
    graph=bpy.context.evaluated_depsgraph_get();raster,position=camera_raster(scene,shape,graph);inv=np.linalg.inv(raster)
    # A five-by-five ray grid follows the actual curved enamel, and its
    # interpolated image coordinates also cover the locally flat blueprint.
    candidates=[];world=[];surfaces=[]
    for name,boxes in patch_boxes.items():
        for box in boxes:
            x0,y0,x1,y1=box;points=[]
            for y in np.linspace(y0+.5,y1-.5,5):
                for x in np.linspace(x0+.5,x1-.5,5):
                    hit_name,hit,_=surface_at(scene,graph,position,inv,x,y,width,height)
                    if hit_name!=name:break
                    points.append([*hit,1.0])
                else:continue
                break
            if len(points)==25:
                candidates.append(box);world.append(points);surfaces.append(name)
    points=np.array(world);valid=np.ones(len(points),dtype=bool);all_uv=[]
    for ti,t in enumerate(times):
        clip=points@views[ti].T;ndc=clip[:,:,:2]/clip[:,:,3,None]
        uv=(ndc*np.array([1,-1])+1)/2
        valid&=np.all((uv>.001)&(uv<.999),axis=(1,2));all_uv.append(uv.reshape(-1,5,5,2))
        if ti not in (0,7,15,len(times)-1):continue
        scene.frame_set(int(t),subframe=t%1);graph=bpy.context.evaluated_depsgraph_get();_,position=camera_raster(scene,shape,graph)
        for i in np.flatnonzero(valid):
            for j in (0,4,12,20,24):
                target=Vector(points[i,j,:3]);ray=target-position
                hit,location,_,_,obj,_=scene.ray_cast(graph,position,ray.normalized(),distance=ray.length+.005)
                if not hit or SURFACES.get(obj.name)!=surfaces[i] or (location-target).length>.002:
                    valid[i]=False;break
    path=out.with_name(out.stem+'-'+shape+'-surface-tracks.npz')
    indexes=np.flatnonzero(valid)
    np.savez_compressed(path,boxes=np.array(candidates)[indexes],times=times,uv=np.asarray(all_uv,np.float32)[:,indexes])
    for name in patch_boxes:
        patch_boxes[name]=[candidates[i] for i in indexes if surfaces[i]==name]
    return path.name


def surface_at(scene,graph,position,inv_raster,x,y,width,height):
    ndc=np.array([2*x/width-1,1-2*y/height,0,1.0])
    world=inv_raster@ndc
    delta=Vector(world[:3]/world[3])-position
    hit,point,normal,index,obj,matrix=scene.ray_cast(graph,position,delta.normalized())
    return (SURFACES.get(obj.name),point,normal) if hit else (None,None,None)


def moving_blocker(obj):
    while obj is not None:
        if obj.name.startswith(('Divider /','Terminal •','Ash branch •','Continuous cupped blade')):
            return True
        obj=obj.parent
    return False


def direct_light_controls(scene,shape,patch_boxes,times):
    """Keep patches whose sampled daylight rays miss every moving instrument part."""
    width,height=SIZES[shape]
    controls={tuple(box):name for name,boxes in patch_boxes.items() for box in boxes}
    scene.frame_set(int(times[0]));graph=bpy.context.evaluated_depsgraph_get()
    camera=scene.objects['Camera_'+shape.capitalize()].evaluated_get(graph)
    world=np.asarray(camera.matrix_world)
    projection=np.asarray(camera.calc_matrix_camera(graph,x=width,y=height))
    inv_raster=world@np.linalg.inv(projection);position=camera.matrix_world.translation
    rays={}
    sun=scene.objects['Late sun through a garden tree']
    sunshine=(sun.matrix_world.to_3x3()@Vector((0,0,1))).normalized()
    window=scene.objects['West-facing atelier window']
    window_targets=[window.matrix_world@Vector((dx*window.data.size,dy*window.data.size_y,0))
                    for dx,dy in ((0,0),(-.45,-.45),(-.45,.45),(.45,-.45),(.45,.45))]
    for box in controls:
        x0,y0,x1,y1=box;start=[]
        for u,v in ((.5,.5),(.1,.1),(.9,.1),(.1,.9),(.9,.9)):
            _,point,normal=surface_at(scene,graph,position,inv_raster,x0+(x1-x0)*u,y0+(y1-y0)*v,width,height)
            origin=point+normal*.0005
            start.append((origin,sunshine,100.0))
            for target in window_targets:
                direction=target-origin;start.append((origin,direction.normalized(),float(direction.length)))
        rays[box]=start
    for t in times:
        scene.frame_set(int(t),subframe=t%1);graph=bpy.context.evaluated_depsgraph_get()
        for box in list(controls):
            for point,direction,distance in rays[box]:
                hit,_,_,_,obj,_=scene.ray_cast(graph,point,direction,distance=distance)
                if hit and moving_blocker(obj):
                    del controls[box]
                    break
    return {name:[list(box) for box,material in controls.items() if material==name] for name in ('enamel','paper')}


def patches(scene,shape,times,side,stride):
    width,height=SIZES[shape]
    candidates=[(x,y) for y in range(12,height-side,stride) for x in range(12,width-side,stride)]
    verified={p:None for p in candidates}
    for t in times:
        scene.frame_set(int(t),subframe=t%1)
        graph=bpy.context.evaluated_depsgraph_get()
        camera=scene.objects['Camera_'+shape.capitalize()].evaluated_get(graph)
        world=np.asarray(camera.matrix_world)
        projection=np.asarray(camera.calc_matrix_camera(graph,x=width,y=height))
        inv_raster=world@np.linalg.inv(projection);position=camera.matrix_world.translation
        for x,y in list(verified):
            expected=verified[(x,y)]
            for dx,dy in ((.5,.5),(0,0),(1,0),(1,1),(0,1),(.5,0),(.5,1),(0,.5),(1,.5)):
                material,_,_=surface_at(scene,graph,position,inv_raster,x+side*dx,y+side*dy,width,height)
                if material is None or (expected is not None and expected!=material):
                    del verified[(x,y)]
                    break
                expected=material
            else:
                verified[(x,y)]=expected
    return {key:[[x,y,x+side,y+side] for (x,y),surface in verified.items() if surface==key] for key in ('enamel','paper')}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True); a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    times=[218.0,222.0,225.5,229.5];s=bpy.context.scene
    data={'source':bpy.data.filepath,'size':SIZES,'source_interval':[218,229.5],'ray_test_source_frames':times,
          'patch_side':32,'grid_spacing':48,'used_surfaces':SURFACES}
    for shape in SIZES:
        data[shape]=patches(s,shape,times,32,48)
        a.out.parent.mkdir(parents=True,exist_ok=True)
        track=moving_camera_tracks(s,shape,np.arange(218,230,.5),data[shape],a.out)
        if track:data[shape+'_surface_tracks']=track
        for name,items in data[shape].items():
            if not items:raise ValueError(f'No unobstructed {name} patches in {shape}')
        data[shape+'_stable_light']=direct_light_controls(s,shape,data[shape],np.arange(218,230,.5))
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(data,indent=2)+'\n');print({s:{k:len(v) for k,v in data[s].items()} for s in SIZES})
