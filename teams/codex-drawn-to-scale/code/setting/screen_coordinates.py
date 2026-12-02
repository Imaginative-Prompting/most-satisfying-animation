import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
s=bpy.context.scene
points={'A left-lower paper(-4, -2.2)':(-4,-2.2,0),'B lower-left paper(-2.6,-2.2)':(-2.6,-2.2,0),'C lower-med paper(-1.5,-2.2)':(-1.5,-2.22,0),'D bottom-med paper(0,-2.2)':(0,-2.22,0),'E corner paper(2.9,-2.2)':(2.95,-2.2,.0),'F back-right roll(1.8,1.4)':(1.8,1.4,.25),'G left corner(-4.2,1.9)':(-4.2,1.9,0),'H actual pencil tip(-2.6,-1.4)':(-2.6,-1.4,0),'I backright print(3,1.8)':(3,1.8,0),'J between nearprint pencil&edge(-3.3,-1.2)':(-3.3,-1.2,.0),'K print leftedge(-4.3,0)':(-4.3,0,0),'L near-right (1.85,-1.75)':(1.85,-1.75,0)}
for n,dim in [('Camera_Landscape',(1920,1080)),('Camera_Portrait',(1080,1920))]:
    s.render.resolution_x,s.render.resolution_y=dim;cam=s.objects[n]; print(n)
    for name,p in points.items():
        q=world_to_camera_view(s,cam,Vector(p));print(name,f'  ({q.x:.2f}, {1-q.y:.2f})')
