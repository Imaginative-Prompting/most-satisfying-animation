"""Read the tape's sampled print coordinate at the physical mouth in a saved pose."""
import bpy
from mathutils import Vector
s=bpy.context.scene
s.frame_set(117)
obj=bpy.data.objects['Continuous cupped blade']
deps=bpy.context.evaluated_depsgraph_get()
evaluated=obj.evaluated_get(deps)
mesh=evaluated.to_mesh()
xs=[(evaluated.matrix_world @ v.co).x for v in mesh.vertices]
lo,hi=min(xs),max(xs)
mat=obj.data.materials[0]
sv=next(n for n in mat.node_tree.nodes if n.type=='VECT_MATH' and n.operation=='MULTIPLY')
av=next(n for n in mat.node_tree.nodes if n.type=='VECT_MATH' and n.operation=='ADD')
idx=bpy.data.objects.get('Lacquer index on the lip')
if idx:
    pos=[(idx.matrix_world @ Vector(tuple(p.co)[:3])).x for spline in idx.data.splines for p in spline.points]
    mouth=min(pos)
else:
    mouth=.735
mesh.calc_loop_triangles()
uv_layer=mesh.uv_layers.active.data
raw_u=None
for tri in mesh.loop_triangles:
    if tri.material_index!=0 or tri.normal.z<.1:
        continue
    vertices=[evaluated.matrix_world @ mesh.vertices[i].co for i in tri.vertices]
    a,b,c=vertices
    den=(b.y-c.y)*(a.x-c.x)+(c.x-b.x)*(a.y-c.y)
    if abs(den)<1e-12:continue
    x,y=mouth,-.16
    wa=((b.y-c.y)*(x-c.x)+(c.x-b.x)*(y-c.y))/den
    wb=((c.y-a.y)*(x-c.x)+(a.x-c.x)*(y-c.y))/den
    wc=1-wa-wb
    if min(wa,wb,wc)<-.0001:continue
    raw_u=sum(w*uv_layer[li].uv[0] for w,li in zip((wa,wb,wc),tri.loops))
    break
if raw_u is None:raise RuntimeError('Could not locate the top face at the mouth')
evaluated.to_mesh_clear()
uv=av.inputs[1].default_value[0] + sv.inputs[1].default_value[0]*raw_u
left=bpy.data.objects['Divider / traveling point'].matrix_world.translation
right=bpy.data.objects['Divider / datum point'].matrix_world.translation
print('INDEX TEST',s.frame_current,'mouth',round(mouth,7),'blade range',round(lo,7),round(hi,7),
      'printed mm',round(uv*240,4),'projected tip span mm',round((right.x-left.x)*200/3.05,4))
