"""Render a small selection of real camera poses in one queue ticket."""
import os
from pathlib import Path
import time
import bpy

if os.environ.get('GPU_WHO') != 'os2-r4-codex':raise RuntimeError('Use the render queue.')
root=Path(__file__).resolve().parent.parent
sc=bpy.context.scene
prefs=bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type='METAL';prefs.refresh_devices()
for dev in prefs.devices:dev.use=dev.type=='METAL'
sc.cycles.device='GPU';sc.cycles.samples=int(os.environ.get('STUDY_SAMPLES','20'))
if 'STUDY_SHUTTER' in os.environ:
    sc.render.use_motion_blur=True
    sc.render.motion_blur_shutter=float(os.environ['STUDY_SHUTTER'])
    sc.render.motion_blur_position='CENTER'
sc.render.use_persistent_data=True;sc.render.resolution_percentage=int(os.environ.get('STUDY_SCALE','55'))
target=root/'progress'/os.environ.get('STUDY_FOLDER','lens-studies')
target.mkdir(parents=True,exist_ok=True)
items=os.environ.get('VIEWS','Camera_Landscape@116,Low_Landscape@116,Rail_Landscape@116,Camera_Portrait@116,Studio_Portrait@116,Rail_Portrait@116,Rail_Close_Landscape@178,Rail_Close_Landscape@208,Rail_Close_Portrait@178,Left_Eye_Landscape@179,Left_Eye_Portrait@179')
for item in items.split(','):
    camera,frame=item.split('@')
    sc.camera=bpy.data.objects[camera];sc.frame_set(int(frame))
    sc.render.resolution_x,sc.render.resolution_y=((1080,1920) if 'Portrait' in camera else (1920,1080))
    path=target/f'{camera}-{int(frame):03d}.png'
    sc.render.filepath=str(path)
    start=time.monotonic();bpy.ops.render.render(write_still=True)
    print('STUDY FRAME',path.name,round(time.monotonic()-start,2),flush=True)
