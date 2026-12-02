"""Export the evaluated plastic, cut solid and open fill sheet for check_drawn_fill.py."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def arrays(mesh):
    vertex=np.empty(len(mesh.vertices)*3,dtype=np.float32)
    mesh.vertices.foreach_get('co',vertex)
    mesh.calc_loop_triangles()
    indices=np.empty(len(mesh.loop_triangles)*3,dtype=np.int32)
    mesh.loop_triangles.foreach_get('vertices',indices)
    return vertex.reshape(-1,3),indices.reshape(-1,3)


def signed_area(triangles):
    a,b,c=triangles.transpose(1,0,2)
    return (b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])


def volume(triangles):
    a,b,c=triangles.astype(float).transpose(1,0,2)
    return float(abs(np.einsum('ij,ij->',a,np.cross(b,c)))/6)


p=argparse.ArgumentParser()
p.add_argument('station',type=int)
p.add_argument('out',type=Path)
p.add_argument('--frames',nargs='+',type=int,required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
a.out.mkdir(parents=True,exist_ok=True)
sc=bpy.context.scene
fill=sc.objects[f'SandFill_{a.station}']
mold=fill.parent
group=fill.modifiers['fill'].node_group.copy()
fill.modifiers['fill'].node_group=group
join=next(n for n in group.nodes if n.bl_idname=='GeometryNodeJoinGeometry')
# The sheet branch contains the grid's named point attribute. Mark its faces
# explicitly to distinguish the boolean cap from the open triangles after Join.
def from_grid(node,seen):
    if node in seen:return False
    seen.add(node)
    return node.bl_idname=='GeometryNodeMeshGrid' or any(from_grid(link.from_node,seen) for sock in node.inputs for link in sock.links)
link=next(l for l in join.inputs[0].links if from_grid(l.from_node,set()))
mark=group.nodes.new('GeometryNodeStoreNamedAttribute')
mark.data_type='BOOLEAN'
mark.domain='FACE'
mark.inputs['Name'].default_value='audit_surface_face'
mark.inputs['Value'].default_value=True
source=link.from_socket
group.links.remove(link)
group.links.new(source,mark.inputs['Geometry'])
group.links.new(mark.outputs['Geometry'],join.inputs[0])
sc.frame_set(a.frames[0])
graph=bpy.context.evaluated_depsgraph_get()
m=mold.evaluated_get(graph)
mv,mi=arrays(m.data)
# The molded shell is stored in radial rings: outer, flange (ten), inner.
# Two pole fans identify the angular resolution independently of its station.
nt=int(np.any(mi==0,axis=1).sum())
rings,remainder=divmod(len(mv)-2,nt)
assert remainder==0 and (rings-10)%2==0
inner=1+(rings-(rings-10)//2)*nt
mt=mv[mi]
inner_surface=mt[(mi.min(axis=1)>=inner)&(signed_area(mt)<0)]
outer_surface=mt[(mi.max(axis=1)<inner)&(signed_area(mt)>0)]
sv,si=arrays(fill.data)
st=sv[si]
np.savez(a.out/'static.npz',cast=st[signed_area(st)>0],inner=inner_surface[:,::-1],outer=outer_surface,
         full_volume=volume(st))
depth_obj=sc.objects[f'SandFillLevel_{a.station}']
rows=[]
known={}
for f in a.frames:
    sc.frame_set(f)
    depth=float(depth_obj.location.z)
    e=fill.evaluated_get(graph)
    mesh=e.to_mesh()
    try:
        v,i=arrays(mesh)
        marked=np.zeros(len(mesh.polygons),dtype=bool)
        attr=mesh.attributes.get('audit_surface_face')
        if attr is not None:attr.data.foreach_get('value',marked)
        face=np.empty(len(i),dtype=np.int32)
        mesh.loop_triangles.foreach_get('polygon_index',face)
        mask=marked[face]
        solid=v[i[~mask]]
        sheet=v[i[mask]]
        digest=hashlib.sha256(solid.tobytes())
        digest.update(sheet.tobytes())
        key=(len(solid),len(sheet),digest.hexdigest())
        if key not in known:
            file=f'frame-{f}.npy'
            np.save(a.out/file,sheet)
            known[key]=dict(sheet=file,cut_volume=volume(solid),cut_depth=float(solid[:,:,2].min()) if len(solid) else 2.,
                            mesh_sha256=key[2])
    finally:e.to_mesh_clear()
    rows.append(dict(frame=f,depth=depth,**known[key]))
(a.out/'frames.json').write_text(json.dumps(rows))
print(f'{a.station}: evaluated {len(rows)} frames, {len(known)} different meshes.')
