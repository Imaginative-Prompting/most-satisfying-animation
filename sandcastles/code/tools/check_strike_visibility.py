"""Check for an exposed grain disappearing above the sand bed during the strike.

blender -b SEG.blend --threads 2 -P tools/check_strike_visibility.py -- K TAG --json RESULT.json
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import common as C
from tools.check_fill_view import obstruction,realize_clods
from tools.check_origins import load_grains,inside_camera,SHAPES


def removal_control(grains):
    """In an unsaved copy of the grain graph, selectively hide one original point."""
    realize_clods(grains)
    group=next(m.node_group for m in grains.modifiers if m.type=="NODES")
    deletion=next(n for n in group.nodes if n.bl_idname=="GeometryNodeDeleteGeometry"
                  and n.inputs["Geometry"].links[0].from_node.bl_idname=="GeometryNodeStoreNamedAttribute"
                  and n.inputs["Geometry"].links[0].from_node.inputs["Name"].default_value=="id")
    original=deletion.inputs["Selection"].links[0].from_socket
    index=group.nodes.new("GeometryNodeInputIndex")
    equal=group.nodes.new("ShaderNodeMath")
    equal.operation="COMPARE"
    equal.inputs[1].default_value=-1
    equal.inputs[2].default_value=.1
    group.links.new(index.outputs[0],equal.inputs[0])
    either=group.nodes.new("FunctionNodeBooleanMath")
    either.operation="OR"
    group.links.new(original,either.inputs[0])
    group.links.new(equal.outputs[0],either.inputs[1])
    group.links.new(either.outputs[0],deletion.inputs["Selection"])
    return equal.inputs[1]


def observe(scene,graph,ray):
    eye,direction,r=ray
    hit,where,_,_,obj,_=scene.ray_cast(graph,eye,direction)
    return (obj.name,float((where-eye).length/r)) if hit else (None,None)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("station",type=int)
    parser.add_argument("tag")
    parser.add_argument("--json",type=Path)
    parser.add_argument("--first",type=int,default=180)
    parser.add_argument("--last",type=int,default=210)
    a=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    scene=bpy.context.scene
    level=scene.objects[f"L0_st{a.station}"]
    grains=scene.objects[f"SandGrains_{a.station}"]
    cache=next(m for m in grains.modifiers if m.type=="MESH_CACHE")
    if Path(cache.filepath).name!=f"sand_{a.station}_{a.tag}_grains.pc2":
        raise ValueError(f"The scene uses {cache.filepath} rather than tag {a.tag}")
    remove=removal_control(grains)
    pos,live,radius=load_grains(a.station,a.tag)
    bed_level=scene.objects[f"SandFillLevel_{a.station}"]
    offsets=[(x,y) for x in (-.8,-.4,0,.4,.8) for y in (-.8,-.4,0,.4,.8)]
    outcomes=[]
    covered_by_next_surface=[]
    measured=retired=high=0
    for f in range(a.first,a.last+1):
        remove.default_value=-1
        scene.frame_set(f-1,subframe=.499)
        graph=bpy.context.evaluated_depsgraph_get()
        bed=C.Z_FLOOR-float(bed_level.location.z)/C.SCALE
        # PC2 with interpolation NONE switches its whole sample at the half
        # frame. The visible particle is at the PREVIOUS position until then.
        xyz=pos[f-1] if cache.interpolation=="NONE" else .501*pos[f-1]+.499*pos[f]
        departing=live[f-1]&~live[f]
        retired+=int(departing.sum())
        ids=np.flatnonzero(departing & (xyz[:,2]>bed+1.16*radius))
        high+=len(ids)
        if not len(ids):
            continue
        before_vertices=len(grains.evaluated_get(graph).data.vertices)
        rays={}
        for name,shape in SHAPES.items():
            camera=scene.objects["CAM"+name]
            projected=inside_camera(camera,graph,xyz[ids],level,shape)
            eye=camera.matrix_world.translation.copy()
            right,up=[camera.matrix_world.to_3x3().col[n].normalized() for n in (0,1)]
            for i in ids[projected]:
                centre=level.matrix_world@Vector(xyz[i])
                r=float(radius[i]*level.matrix_world.to_scale().x)
                for x,y in offsets:
                    ray=(eye,(centre-eye+r*(x*right+y*up)).normalized(),r)
                    surface=observe(scene,graph,ray)
                    if surface[0]==grains.name:
                        rays[(int(i),name,x,y)]=(ray,surface)
        # Attribute the before surface to this particular grain by removing
        # just its point at the EXACT SAME sample. All adjacent grains, the
        # brush, the cap and both cameras stay in the same places.
        witnesses=[]
        for i in sorted({key[0] for key in rays}):
            remove.default_value=i
            scene.frame_set(f-1,subframe=.499)
            graph=bpy.context.evaluated_depsgraph_get()
            if len(grains.evaluated_get(graph).data.vertices)>=before_vertices:
                raise ValueError(f"Could not isolate retiring grain {i} at frame {f}")
            measured+=1
            for key,(ray,prior) in rays.items():
                if key[0]!=i:
                    continue
                behind=observe(scene,graph,ray)
                if behind[1] is None or behind[1]-prior[1]>1.16:
                    witnesses.append((key,ray,prior,behind))
        remove.default_value=-1
        scene.frame_set(f-1,subframe=.501)
        graph=bpy.context.evaluated_depsgraph_get()
        potential=[]
        for (i,name,x,y),ray,prior,behind in witnesses:
            after=observe(scene,graph,ray)
            if after[1] is None or after[1]-prior[1]>1.16:
                potential.append(dict(frame=f,id=i,camera=name,offset=[x,y],above_cap_R=float((xyz[i,2]-bed)/radius[i]),
                                      underneath=behind[0],after=after[0],
                                      depth_step_R=after[1]-prior[1] if after[1] is not None else None))
        if potential:
            # A rising bed can genuinely engulf sand before the next pictured
            # frame. Ray-test the next evaluated solid at each grain's last XY,
            # including the real cavity outline; its plane alone is insufficient.
            scene.frame_set(f)
            graph=bpy.context.evaluated_depsgraph_get()
            fill=scene.objects[f"SandFill_{a.station}"].evaluated_get(graph)
            solid,local=obstruction(fill,graph,level)
            covered=set()
            for i in {row["id"] for row in potential}:
                x,y,z=xyz[i]
                start=local@Vector((x,y,C.Z_FLOOR+.20))
                end=local@Vector((x,y,C.Z_FLOOR-.20))
                hit=solid.ray_cast(start,(end-start).normalized(),(end-start).length)[0]
                if hit is not None and z-1.16*radius[i] <= (local.inverted()@hit).z:
                    covered.add(i)
                    covered_by_next_surface.append([f,i])
            outcomes.extend(row for row in potential if row["id"] not in covered)
    counts={s:sorted({(x["frame"],x["id"]) for x in outcomes if x["camera"]==s}) for s in SHAPES}
    result=dict(station=a.station,tag=a.tag,scene=bpy.data.filepath,cache_interpolation=cache.interpolation,
                first_frame=a.first,last_frame=a.last,retired=retired,above_surface=high,
                rays_per_camera=len(offsets),individually_isolated=measured,
                engulfed_by_next_surface=covered_by_next_surface,exposed=counts,rays=outcomes)
    if a.json:
        a.json.write_text(json.dumps(result,indent=2)+"\n")
    print(a.station,a.tag,counts)


if __name__=="__main__":
    main()
