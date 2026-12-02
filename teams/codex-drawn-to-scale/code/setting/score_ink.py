"""Compare physical footprints and native-camera overlaps for the original bottle."""
import bpy,math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
s=bpy.context.scene
for obj in list(bpy.data.collections['Atelier / amber-drawing-ink'].objects):bpy.data.objects.remove(obj,do_unlink=True)
candidates=[(round(2.10+i*.15,2),round(3.0+j*.15,2)) for i in range(15) for j in range(16)]
candidates+= [(3.75,3.0),(3.75,3.3),(3.75,3.6),(3.75,4.79),(4.05,3.81),(3.69,1.57),(2.15,3.65),(2.20,3.40)]
dg=bpy.context.evaluated_depsgraph_get()
valid=[]
for x,y in candidates:
    footprint=[]
    for i in range(9):
        ang=math.tau*i/8;d=.245 if i<8 else 0;p=Vector((x+d*math.cos(ang),y+d*math.sin(ang),.85));ok,hit,nn,ii,obj,m=s.ray_cast(dg,p,Vector((0,0,-1)),distance=1.25);footprint.append(obj.name if ok else '')
    if all('Walnut bench' in o for o in footprint):valid.append((x,y))
    elif x==3.75 and y in (3.0,3.3,3.6):print('blocked real wood',x,y,sorted(set(footprint)))
# At each candidate use a grid on a billboard inside the silhouette. Count rays
# through surrounding objects both in front of and directly behind the bottle.
score={v:[0,0,0,0] for v in valid}
for name in ('Travel_Landscape','Travel_Portrait'):
    s.render.resolution_x,s.render.resolution_y=(1080,1920) if name.endswith('Portrait') else (1920,1080);cam=s.objects[name]
    for frame in (1,116,178,209,280):
        s.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get();origin=cam.matrix_world.translation;axis=cam.matrix_world.to_3x3()@Vector((1,0,0))
        for (x,y),sc in score.items():
            for dx in (-.15,0,.15):
                for zz in (.08,.25,.41,.55):
                    p=Vector((x,y,zz))+axis*dx;v=world_to_camera_view(s,cam,p);direction=p-origin;ok,hit,nn,ii,obj,m=s.ray_cast(dg,origin,direction.normalized(),distance=60)
                    if not ok or not (.02<v.x<.98 and .025<v.y<.975):sc[3]+=1;continue
                    coll=obj.users_collection[0].name
                    if not coll.startswith('Atelier /') and 'Atelier |' not in coll:sc[0]+=1
                    if obj.name.startswith(('Open roll','Roll ·')):
                        sc[2]+=1
                        if (hit-origin).length<direction.length:sc[1]+=1
            
for p,sc in sorted(score.items(),key=lambda q:(6*q[1][0]+4*q[1][1]+.8*q[1][2]+5*q[1][3],abs(q[0][0]-3.75)+abs(q[0][1]-3.6)))[:16]:print('INK CANDIDATE',p,sc)
