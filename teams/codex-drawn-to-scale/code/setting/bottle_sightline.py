import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
s=bpy.context.scene
for name in ['Camera_Landscape','Low_Landscape','Rail_Landscape','Camera_Portrait','Studio_Portrait','Rail_Portrait','Rail_Close_Portrait']:
    s.render.resolution_x,s.render.resolution_y=(1080,1920) if 'Portrait' in name else (1920,1080);cam=s.objects[name]
    print(name)
    for xyz in [(2.9,1.6,.35),(3.5,1.55,.35),(3.8,2,.35),(4.25,1.25,.35),(3.4,2.9,.35),(3.35,1.30,.35),(3.5,2.25,.35)]:
        v=world_to_camera_view(s,cam,Vector(xyz));print(xyz,tuple(round(n,2) for n in (v.x,1-v.y)),end='  ')
    print()
