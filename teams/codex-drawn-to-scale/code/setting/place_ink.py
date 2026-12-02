"""Project possible inkwell placements using the real travelling lenses and roll clearances."""
import bpy,math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
s=bpy.context.scene;glass=s.objects['Ink bottle · hollow amber glass'];cap=s.objects['Ink bottle · fine black screw-cap knurling']
print('CASES', [o.name for o in s.objects if 'shell' in o.name.lower() or 'enamel face' in o.name.lower()][:18])
for name in ['Travel_Landscape','Travel_Portrait']:
    s.render.resolution_x,s.render.resolution_y=(1080,1920) if 'Portrait' in name else (1920,1080);cam=s.objects[name];s.frame_set(116)
    print(name,'frame116; x fractions across image and y fractions down')
    def proj(x,y,z):v=world_to_camera_view(s,cam,Vector((x,y,z)));return tuple(round(n,3) for n in (v.x,1-v.y))
    for x,y in [(3.69,1.57),(3.75,3.0),(3.75,3.38),(3.75,3.6),(4.05,3.8),(2.20,3.40),(2.15,3.65),(2.55,3.88),(3.05,4.30),(3.75,4.79),(3.90,5.10)]:
        aa=proj(x,y,.29);bb=proj(x,y,.59);print((x,y),'centre',aa,'cap',bb)
    print('case centre',proj(1.15,0,.48),'top',proj(1.15,0,.98),'roll front',proj(1.92,1.98,.27),'roll far',proj(4.96,3.69,.27),'other roll',proj(2.48,2.94,.21))
