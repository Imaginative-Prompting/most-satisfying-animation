"""Inspect the editable film without rendering or opening a window."""
import json
import hashlib
from pathlib import Path
import bpy

sc=bpy.context.scene
cams=sorted(o.name for o in sc.objects if o.type=='CAMERA')
images=[(img.name,bool(img.packed_files),img.filepath) for img in bpy.data.images if img.source=='FILE' and img.users]
sounds=[{'name':s.name,'packed':bool(s.packed_file),'sha256':hashlib.sha256(s.packed_file.data).hexdigest() if s.packed_file else None} for s in bpy.data.sounds if s.users]
out=dict(scene=sc.name,cameras=cams,active=sc.camera.name,frames=[sc.frame_start,sc.frame_end],fps=sc.render.fps,frame=sc.frame_current,
         objects=len(sc.objects),used_images=len(images),unpacked_images=[n for n,packed,path in images if not packed],used_sounds=sounds,engine=sc.render.engine,
         shutter=sc.render.motion_blur_shutter,cycles_samples=sc.cycles.samples,denoise_gpu=sc.cycles.denoising_use_gpu,
         main_script_name=Path(bpy.data.filepath).name,scene_scale=sc.get('Millimetres per scene unit'))
print('DELIVERY_JSON '+json.dumps(out,sort_keys=True))
