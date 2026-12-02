"""Compare a locked-off view of the spring's travel with production camera 04.

Run in background Blender with production-candidate-04.blend open. The original
camera animation remains in the file; Bridge_Landscape and Bridge_Portrait are
its alternatives. Source geometry and existing lenses are never overwritten.
"""
from pathlib import Path
import argparse
import csv
import json
import math
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'progress'/'bridge-camera'
sys.path.insert(0,str(ROOT/'timelapse'))
from capture import save_step

# Position, optical centre, focal length, f-stop, focus mark. The paper runs
# along world X, with the full witness at -2.28 and the receiving case at +1.
BRIDGE={
    'Landscape': ((-2.25,-4.55,1.60),(-.37,-.12,.30),42.0,2.2,(-.45,-.16,.12)),
    'Portrait': ((-5.15,-2.42,3.05),(-.44,-.09,.28),41.0,2.6,(-.64,-.16,.12)),
}
FORMATS={'Landscape':(1920,1080),'Portrait':(1080,1920)}


def ease(frame,first,last):
    t=max(0.,min(1.,(frame-first)/(last-first)))
    return t*t*t*(t*(6*t-15)+10)


def get_pose(cam):
    pos=cam.matrix_world.translation.copy();rot=cam.matrix_world.to_quaternion();depth=cam.data.dof.focus_distance
    target=pos+rot@Vector((0,0,-depth))
    return pos,target,cam.data.lens,cam.data.dof.aperture_fstop,depth,rot


def bridge_pose(fmt):
    position,target,lens,aperture,focus=BRIDGE[fmt]
    p,t,fp=Vector(position),Vector(target),Vector(focus);r=(t-p).to_track_quat('-Z','Y');axis=(t-p).normalized()
    return p,t,lens,aperture,(fp-p).dot(axis),r


def mix_poses(old,new,weight):
    if weight<=0:return old
    if weight>=1:return new
    p=old[0].lerp(new[0],weight);t=old[1].lerp(new[1],weight)
    l,a,d=(old[i]+(new[i]-old[i])*weight for i in (2,3,4))
    return p,t,l,a,d,(t-p).to_track_quat('-Z','Y')


def apply(cam,pose,frame=None):
    p,t,l,a,d,q=pose
    cam.location=p;cam.rotation_quaternion=q;cam.data.lens=l;cam.data.dof.aperture_fstop=a;cam.data.dof.focus_distance=d
    if frame is None:return
    cam.keyframe_insert(data_path='location',frame=frame,group='Measured bridge')
    cam.keyframe_insert(data_path='rotation_quaternion',frame=frame,group='Measured bridge')
    cam.data.keyframe_insert(data_path='lens',frame=frame,group='Measured bridge')
    cam.data.dof.keyframe_insert(data_path='aperture_fstop',frame=frame,group='Measured bridge')
    cam.data.dof.keyframe_insert(data_path='focus_distance',frame=frame,group='Measured bridge')


def add_camera(scene,fmt):
    old=scene.objects['Camera_'+fmt];cam=old.copy();cam.data=old.data.copy();cam.name='Bridge_'+fmt;cam.data.name='Spring bridge '+fmt
    cam.animation_data_clear();cam.data.animation_data_clear();scene.collection.objects.link(cam);cam.rotation_mode='QUATERNION'
    return cam


def projected_bounds(scene,cam,objects,dg):
    pts=[]
    for ob in objects:
        ev=ob.evaluated_get(dg)
        if ev.type in ('MESH','FONT','CURVE'):
            # The plate and eye were custom-shaped. Their true mesh is needed for
            # meaningful margins when looking along the diagonal of the blade.
            m=ev.to_mesh();pts.extend(world_to_camera_view(scene,cam,ev.matrix_world@v.co) for v in m.vertices);ev.to_mesh_clear()
        else:pts.append(world_to_camera_view(scene,cam,ev.matrix_world.translation))
    return min(v.x for v in pts),max(v.x for v in pts),min(1-v.y for v in pts),max(1-v.y for v in pts)


def source_groups(scene):
    return {'eye':[scene.objects['Raised punched eye']],
            'mouth':[scene.objects['Lower end stop • hook impacts here']],
            'case':[scene.objects['Enamel dome • facing the draftsman']],
            'tip':[scene.objects['Divider / traveling point']]}


def print_locked(scene,cams,frame=186):
    scene.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get();groups=source_groups(scene)
    for fmt,cam in cams.items():
        scene.render.resolution_x,scene.render.resolution_y=FORMATS[fmt]
        print('LOCKED VIEW',fmt,{k:[round(a,3) for a in projected_bounds(scene,cam,obs,dg)] for k,obs in groups.items()})


def make(scene,record=False):
    originals={fmt:scene.objects['Camera_'+fmt] for fmt in FORMATS};cams={fmt:add_camera(scene,fmt) for fmt in FORMATS}
    for fmt,cam in cams.items():apply(cam,bridge_pose(fmt))
    print_locked(scene,cams);scene.camera=cams['Landscape']
    if record:save_step('two-tools-one-bridge','We tried both lenses from a fixed position where the loose hook and the waiting case could share the picture before the spring ran.')
    # Reuse exact sampled source transforms at both ends. The camera continues
    # its real approach at 145; the quintic weight brings velocity and acceleration
    # to zero at the locked view, then gives them back to the source at the end.
    previous={}
    for frame in range(1,362):
        scene.frame_set(frame)
        for fmt,cam in cams.items():
            old=get_pose(originals[fmt]);weight=ease(frame,149,183)*(1-ease(frame,204,238));new=mix_poses(old,bridge_pose(fmt),weight)
            q=new[5].copy()
            if fmt in previous and q.dot(previous[fmt])<0:q.negate()
            previous[fmt]=q.copy();apply(cam,(*new[:5],q),frame)
    scene.frame_set(194);scene.camera=cams['Landscape'];scene.render.resolution_x,scene.render.resolution_y=FORMATS['Landscape']
    if record:save_step('let-the-spring-cross-the-frame','We eased out before the release, held the lens still through most of the run, and pushed in after the hook reached its case.')
    return cams


def validate(scene,cams):
    groups=source_groups(scene);rows=[];errors=[]
    for frame in list(range(1,146,12))+list(range(145,243))+list(range(242,362,12)):
        scene.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get()
        for fmt,cam in cams.items():
            scene.render.resolution_x,scene.render.resolution_y=FORMATS[fmt]
            reference=scene.objects['Camera_'+fmt];source=get_pose(reference);current=get_pose(cam)
            if frame<=145 or frame>=241:
                error=max((current[0]-source[0]).length,abs(current[2]-source[2]),abs(current[3]-source[3]),abs(current[4]-source[4]),1-abs(current[5].dot(source[5])))
                errors.append(error)
            if not 145<=frame<=241:continue
            for kind,ob in [('tracked',reference),('bridge',cam)]:
                # Track the actual moving eye and fixed mouth, not proxy empty axes.
                eye=projected_bounds(scene,ob,groups['eye'],dg);mouth=projected_bounds(scene,ob,groups['mouth'],dg)
                rows.append([frame,fmt,kind,*eye,*mouth,*ob.matrix_world.translation,ob.data.lens,ob.data.dof.focus_distance])
    names=['frame','format','camera','eye_left','eye_right','eye_top','eye_bottom','mouth_left','mouth_right','mouth_top','mouth_bottom','camera_x','camera_y','camera_z','lens_mm','focus_distance']
    with (OUT/'tracks.csv').open('w') as f:
        w=csv.writer(f);w.writerow(names);w.writerows(rows)
    print('IDENTICAL ENDS, worst error',max(errors));assert max(errors)<.0001
    for fmt in FORMATS:
        region=[r for r in rows if r[1]==fmt and r[2]=='bridge' and 185<=r[0]<=210]
        print('ALL SPRING FRAMES',fmt,'eye min/max x',min(r[3] for r in region),max(r[4] for r in region),'mouth min/max x',min(r[7] for r in region),max(r[8] for r in region))
    scene.frame_set(194)


def main():
    p=argparse.ArgumentParser();p.add_argument('--capture',action='store_true');p.add_argument('--probe',action='store_true');args=p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    scene=bpy.context.scene;OUT.mkdir(parents=True,exist_ok=True);bpy.context.preferences.filepaths.save_version=0
    if args.probe:
        cams={fmt:add_camera(scene,fmt) for fmt in FORMATS}
        for fmt,cam in cams.items():apply(cam,bridge_pose(fmt))
        print_locked(scene,cams);return
    cams=make(scene,args.capture);validate(scene,cams)
    scene.render.resolution_x,scene.render.resolution_y=FORMATS['Landscape'];scene.camera=cams['Landscape']
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'spring-bridge.blend'),compress=True)

if __name__=='__main__':main()
