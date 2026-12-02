"""Compare renderable subjects and the deforming steel across the two saved shots."""
from pathlib import Path
import json
import hashlib
import sys

import bpy
import numpy as np

FRAMES = list(range(316,361)) + list(range(1,146))
DRAWABLE_TYPES = {'MESH','CURVE','FONT','SURFACE','META','VOLUME','LIGHT','POINTCLOUD'}
ALL_MESHES='--all-meshes' in sys.argv


def shader_inputs(tree):
    values=[]
    for node in sorted(tree.nodes,key=lambda n:n.name):
        for socket in node.inputs:
            default=getattr(socket,'default_value',None)
            if isinstance(default,(bool,float,int)):
                values.append(float(default))
            elif default is not None and not isinstance(default,(str,bpy.types.ID)):
                try: values.extend(float(v) for v in default)
                except TypeError: pass
        if hasattr(node,'color_ramp'):
            for stop in node.color_ramp.elements:
                values.extend([stop.position,*stop.color])
    return values


def track(path):
    bpy.ops.wm.open_mainfile(filepath=str(Path(path).resolve()),load_ui=False)
    scene=bpy.context.scene
    objects=sorted((o for o in scene.objects if o.type in DRAWABLE_TYPES and not o.hide_render),key=lambda o:o.name)
    names=[o.name for o in objects]
    objects_by_name={o.name:o for o in objects}
    materials={o.name:[slot.material.name if slot.material else '' for slot in o.material_slots] for o in objects}
    material_names=sorted({name for slots in materials.values() for name in slots if name})
    trees=[bpy.data.materials[name].node_tree for name in material_names if bpy.data.materials[name].node_tree]
    if scene.world and scene.world.node_tree: trees.append(scene.world.node_tree)
    scene.frame_set(117)
    shader_graphs=[(t.name,[(n.name,n.bl_idname) for n in sorted(t.nodes,key=lambda n:n.name)],
        sorted((l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier) for l in t.links),
        shader_inputs(t)) for t in trees]
    animated=[t for t in trees if t.animation_data]
    image_hashes={im.name:hashlib.sha256(im.packed_file.data).hexdigest() for im in bpy.data.images if im.packed_file}
    matrices=[]
    blade_coords=[]
    lights=[]
    varying_shader_inputs=[]
    mesh_hashes=[]
    mesh_vertex_counts=[]
    for frame in FRAMES:
        scene.frame_set(int(frame),subframe=frame%1)
        graph=bpy.context.evaluated_depsgraph_get()
        evaluated=[o.evaluated_get(graph) for o in objects]
        matrices.append(np.array([np.array(o.matrix_world,dtype=np.float32) for o in evaluated]))
        blade=objects_by_name['Continuous cupped blade'].evaluated_get(graph)
        coords=np.empty(len(blade.data.vertices)*3,dtype=np.float32)
        blade.data.vertices.foreach_get('co',coords)
        blade_coords.append(coords)
        lights.append([[o.data.energy,*o.data.color] for o in evaluated if o.type=='LIGHT'])
        varying_shader_inputs.append([value for tree in animated for value in shader_inputs(tree)])
        if ALL_MESHES:
            digest=hashlib.sha256()
            vertices=0
            for obj in evaluated:
                if obj.type!='MESH':continue
                mesh=obj.data
                coords=np.empty(len(mesh.vertices)*3,dtype=np.float32)
                mesh.vertices.foreach_get('co',coords)
                digest.update(coords.tobytes())
                vertices+=len(mesh.vertices)
            mesh_hashes.append(digest.hexdigest())
            mesh_vertex_counts.append(vertices)
    return (names,materials,np.array(matrices),np.array(blade_coords),np.array(lights),
            shader_graphs,image_hashes,np.array(varying_shader_inputs),mesh_hashes,mesh_vertex_counts)


args=sys.argv[sys.argv.index('--')+1:]
if ALL_MESHES:args.remove('--all-meshes')
if '--include-click' in args:
    args.remove('--include-click')
    # The HQ shutter is 0.42 delivery frames at two pictures per source frame.
    FRAMES=[*np.linspace(209-.105,209+.105,9),*FRAMES]
a=track(args[0])
b=track(args[1])
if a[0]!=b[0]:
    raise ValueError(('Render subject names differ',set(a[0])-set(b[0]),set(b[0])-set(a[0])))
if a[1]!=b[1]:
    raise ValueError('Surface material assignments differ')
if a[5]!=b[5]:
    raise ValueError('Baseline shader graph, ramp or input values differ')
if a[6]!=b[6]:
    raise ValueError('Packed image content differs')
if a[8]!=b[8] or a[9]!=b[9]:
    raise ValueError('An evaluated mesh surface differs between the archived stages')
result=dict(stages=[Path(s).name for s in args],render_subjects=len(a[0]),source_frames=len(FRAMES),
            click_shutter_source_frames=[round(float(f),6) for f in FRAMES if 208.8<f<209.2],
            maximum_world_transform_difference=float(np.abs(a[2]-b[2]).max()),
            evaluated_blade_vertices=a[3].shape[1]//3,
            maximum_evaluated_blade_coordinate_difference=float(np.abs(a[3]-b[3]).max()),
            lights=a[4].shape[1],maximum_light_energy_or_color_difference=float(np.abs(a[4]-b[4]).max()),
            matching_shader_graphs=len(a[5]),matching_packed_images=len(a[6]),
            animated_shader_input_values_per_frame=a[7].shape[1],
            maximum_animated_shader_input_difference=float(np.abs(a[7]-b[7]).max()))
if ALL_MESHES:
    result['bit_identical_evaluated_mesh_vertices_per_sample']=[min(a[9]),max(a[9])]
print('SCENE COMPARISON '+json.dumps(result),flush=True)
