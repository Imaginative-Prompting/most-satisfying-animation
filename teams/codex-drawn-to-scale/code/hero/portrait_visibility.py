"""Compare real lines of sight from a portrait camera to the red twenty and the hook."""
from pathlib import Path
import sys,math,json
import bpy
from mathutils import Vector

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'hero'))
from studio import camera
sc=bpy.context.scene;sc.frame_set(116)
dg=bpy.context.evaluated_depsgraph_get()
blade=bpy.data.objects['Continuous cupped blade']; terminal=bpy.data.objects['Terminal • follows the loose end']
eye=terminal.matrix_world.translation.x
def seen(p,targets):
    counts={}
    for x,y in targets:
        # Cast down onto the actual exposed strip to use its curved render surface.
        ev=blade.evaluated_get(dg)
        hit,loc,n,index=ev.ray_cast(Vector((x,y,2)),Vector((0,0,-1)))
        if not hit:continue
        target=loc+Vector((0,0,.0005))
        ray=(target-p);ok,lo,no,ix,ob,ma=sc.ray_cast(dg,p,ray.normalized(),distance=ray.length+.002)
        key=ob.name if ok and ob!=blade else 'clear'
        counts[key]=counts.get(key,0)+1
    return counts
targets=[(eye+(192+a*1.0)*3.05/200,-.16+(b-2)*.016) for a in range(7) for b in range(5)]
out=[]
for angle in (16,22,28,34,40,48,56,64,72,81):
 for z in (2.9,3.8,4.8,5.7):
    r=8.65;theta=math.radians(angle);p=Vector((-r*math.cos(theta),-r*math.sin(theta),z))
    counts=seen(p,targets);out.append((angle,z,counts))
print('VISIBILITY',json.dumps(out))
for theta,z,lens,aim,name in [(20,4.8,45,(.15,.15,.65),'Lengthwise'),(29,5.7,45,(.22,.1,.70),'HighLong'),(55,4.8,41,(.00,.12,.65),'HighFront'),(68,4.5,36.4,(-.02,.08,.64),'Frontal'),(76,5.7,35.5,(-.12,.07,.58),'HighFrontal'),(38,5.35,43,(.16,.12,.68),'Diagonal')]:
    th=math.radians(theta);r=8.65
    camera(name+'_Portrait',(-r*math.cos(th),-r*math.sin(th),z),aim,lens,.70)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(root/'progress'/'portrait-registration-study.blend'),compress=True)
