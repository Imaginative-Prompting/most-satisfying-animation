"""Compare the evaluated Blender scene at the first and virtual closing frame."""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np


def capture(frame):
    scene = bpy.context.scene
    scene.frame_set(math.floor(frame),subframe=frame%1)
    deps = bpy.context.evaluated_depsgraph_get()
    data = {}
    for original in scene.objects:
        obj = original.evaluated_get(deps)
        prefix = obj.name
        data[prefix + "/transform"] = np.asarray(obj.matrix_world).ravel().copy()
        data[prefix + "/visibility"] = np.array([obj.hide_render, obj.hide_viewport], dtype=np.int8)
        if obj.type == "MESH":
            mesh = obj.to_mesh()
            try:
                coords = np.empty(len(mesh.vertices)*3, np.float32)
                mesh.vertices.foreach_get("co",coords)
                data[prefix + "/surface"] = coords
            finally:
                obj.to_mesh_clear()
        elif obj.type == "CAMERA":
            d = obj.data
            focus = d.dof
            data[prefix+"/lens"] = np.array([d.lens,d.ortho_scale,d.shift_x,d.shift_y,
                                             focus.focus_distance,focus.aperture_fstop])
        elif obj.type == "LIGHT":
            d = obj.data
            data[prefix+"/light"] = np.array([*d.color,d.energy])
    for block in [*bpy.data.materials,*bpy.data.worlds]:
        nt = getattr(block,"node_tree",None)
        if nt is None or not nt.animation_data:
            continue
        for node in nt.nodes:
            for index,socket in enumerate(node.inputs):
                if not hasattr(socket,"default_value"):
                    continue
                try:
                    vals = np.asarray(socket.default_value,dtype=np.float64).reshape(-1)
                except (ValueError,TypeError):
                    continue
                data[f"{block.name}/{node.name}/{index}"] = vals.copy()
    return data


def compare(a,b):
    changes={}
    for key,x in a.items():
        y=b[key]
        if x.shape != y.shape:
            changes[key] = "changed topology"
        elif x.size:
            error = float(np.max(np.abs(x-y)))
            if error>0:
                changes[key]=error
    return changes


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--first",type=int,default=1)
    p.add_argument("--count",type=int,default=360)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--shutter",type=float,default=0,help="centered exposure width, in delivered output frames")
    p.add_argument("--cadence",type=int,default=1)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    first=capture(a.first)
    final=capture(a.first+a.count)
    changed=compare(first,final)
    result={"source":bpy.data.filepath,"first":a.first,"closing":a.first+a.count,
            "properties_compared":len(first),"numeric_values_compared":sum(x.size for x in first.values()),
            "objects":len(bpy.context.scene.objects),"differences":changed}
    if a.shutter:
        summary=[]
        for off in (-.5,-.25,0,.25,.5):
            delta=off*a.shutter/a.cadence
            aa=capture(a.first+delta);bb=capture(a.first+a.count+delta)
            changes=compare(aa,bb)
            significant={k:v for k,v in changes.items() if isinstance(v,str) or v>1e-6}
            max_item=max(((k,v) for k,v in changes.items() if isinstance(v,float)),key=lambda x:x[1],default=(None,0))
            summary.append({"source_frame_offset":delta,"largest_numeric_difference":max_item[1],
                            "largest_difference_property":max_item[0],"values_over_1e_6":significant})
        result["centered_shutter_comparisons"]=summary
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
