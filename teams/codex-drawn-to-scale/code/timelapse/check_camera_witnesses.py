"""Project the two steel points into each signed format at full extension."""
import json
from pathlib import Path
from bpy_extras.object_utils import world_to_camera_view
import bpy

scene=bpy.context.scene
scene.frame_set(117)
points=[bpy.data.objects['Divider / traveling point'],bpy.data.objects['Divider / datum point']]
results={}
for shape,cam_name,dimensions in [('landscape','Travel_Landscape',(1920,1080)),('portrait','Travel_Portrait',(1080,1920))]:
    camera=bpy.data.objects[cam_name]
    scene.camera=camera
    scene.render.resolution_x,scene.render.resolution_y=dimensions
    projected={}
    for point in points:
        p=world_to_camera_view(scene,camera,point.matrix_world.translation)
        projected[point.name]=[round(p.x,6),round(1-p.y,6)]
        if p.z<=0 or not (0<p.x<1 and 0<p.y<1):
            raise RuntimeError((shape,point.name,p))
    results[shape]=projected
print('SIGNED FULL SPAN '+json.dumps({'stage':Path(bpy.data.filepath).name,'frame':117,
                                     'coordinates_from_upper_left':results}),flush=True)
