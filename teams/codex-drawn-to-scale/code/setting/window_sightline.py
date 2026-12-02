import bpy
from mathutils import Vector
s=bpy.context.scene
for name,w,h in [('Camera_Landscape',1920,1080),('Camera_Portrait',1080,1920)]:
    cam=s.objects[name];s.render.resolution_x=w;s.render.resolution_y=h
    v=cam.data.view_frame(scene=s); inv=cam.matrix_world.to_3x3()
    ll,lr,ur,ul=v[2],v[1],v[0],v[3]
    print(name,cam.location[:])
    for frac in (.99,.95,.9,.85,.80):
        for u in (.1,.5,.9):
            ray=inv@ll.lerp(lr,u).lerp(ul.lerp(ur,u),frac)
            p=cam.location+ray*((7.3-cam.location.y)/ray.y);q=cam.location+ray*((17-cam.location.y)/ray.y)
            print(f'{u:>4.1f},{frac:.2f}  pane({p.x:.1f},{p.z:.2f})  exterior({q.x:.1f},{q.z:.2f})')
