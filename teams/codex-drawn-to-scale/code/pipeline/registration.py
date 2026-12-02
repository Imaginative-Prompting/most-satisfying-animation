"""Locate the 200 mm artwork tick on the actual deformed blade and compare its mouth."""
import argparse
import json
from pathlib import Path
import sys
import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from contact_check import Mesh,MM_PER_UNIT,BLADE,GUARD


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    s=bpy.context.scene;s.frame_set(116);d=bpy.context.evaluated_depsgraph_get()
    blade=s.objects[BLADE];evaluated=blade.evaluated_get(d)
    material=evaluated.data.materials[0]
    mul=next(n for n in material.node_tree.nodes if getattr(n,"operation",None)=="MULTIPLY")
    add=next(n for n in material.node_tree.nodes if getattr(n,"operation",None)=="ADD")
    image=next(n.image for n in material.node_tree.nodes if n.type=="TEX_IMAGE")
    axis_mul=mul.inputs[1].default_value[0]
    axis_add=add.inputs[1].default_value[0]
    # The packed artwork is a 240 mm strip; use the mesh's UV interpolation
    # to find the world location where that artwork reads exactly 200 mm.
    texture_u=200/240
    mesh_u=(texture_u-axis_add)/axis_mul
    uv=blade.data.uv_layers.active
    mapped={}
    for poly in blade.data.polygons:
        for idx in poly.loop_indices:
            u,v=uv.data[idx].uv
            if abs(v-.5)>1e-6:continue
            vi=blade.data.loops[idx].vertex_index
            co=evaluated.matrix_world@evaluated.data.vertices[vi].co
            mapped[float(u)]=tuple(co)
    us=np.array(sorted(mapped)); xyz=np.array([mapped[k] for k in us])
    tick=np.array([np.interp(mesh_u,us,xyz[:,j]) for j in range(3)])
    guard=Mesh(s.objects[GUARD].evaluated_get(d))
    carrier=s.objects["Terminal • follows the loose end"].matrix_world.translation
    foot=s.objects["Divider / traveling point"].matrix_world.translation
    result={"source":bpy.data.filepath,"source_frame":116,"artwork":image.name,"artwork_width_px":image.size[0],
            "millimetres_across_artwork":240,"camera_facing_mouth_world_x":float(guard.low[0]),
            "computed_world_xyz_of_200mm_tick":tick.tolist(),"tick_error_mm":float((tick[0]-guard.low[0])*MM_PER_UNIT),
            "independent_carrier_to_guard_distance_mm":float((guard.low[0]-carrier.x)*MM_PER_UNIT),
            "witness_intended_xy":[-2.28,-.16],"divider_foot_xy":[foot.x,foot.y],
            "witness_error_mm":float(np.linalg.norm(np.array([foot.x+2.28,foot.y+.16]))*MM_PER_UNIT)}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
