"""Independent micron bracketing of the authored bearing with Blender's triangle collider."""
import argparse
import csv
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0,str(Path(__file__).resolve().parent))
from contact_check import Mesh,EYE,TRAVEL,MM_PER_UNIT
from bearing import carrier_at_bearing


def runs(frames,step):
    if not frames:return []
    result=[];start=last=frames[0]
    for f in frames[1:]:
        if f-last>step+1e-6:
            result.append([start,last]);start=f
        last=f
    result.append([start,last]);return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--step",type=float,default=.5)
    p.add_argument("--use-corrected-profile",action="store_true",help="validate a predicted updated pose in memory")
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    args.out.mkdir(parents=True,exist_ok=True)
    scene=bpy.context.scene
    rows=[]
    for raw in np.arange(1,361,args.step):
        f=float(raw)
        scene.frame_set(int(f),subframe=f%1)
        dep=bpy.context.evaluated_depsgraph_get()
        pt=Mesh(scene.objects[TRAVEL].evaluated_get(dep))
        eye=Mesh(scene.objects[EYE].evaluated_get(dep))
        offset=0.
        if args.use_corrected_profile:
            physical=carrier_at_bearing(scene.objects["Divider / traveling point"].matrix_world.translation,scene.objects["Common friction hinge"].matrix_world.translation,scene.objects["Hinge • responds to the upward pull"].rotation_euler.y)
            if physical is not None:
                move=physical-scene.objects["Terminal • follows the loose end"].matrix_world.translation.x
                if abs(move)<.003:offset=move
        def test(um):
            v=eye.world.copy();v[:,0]+=offset+um/(MM_PER_UNIT*1000)
            if np.any(v.max(axis=0)<pt.low) or np.any(v.min(axis=0)>pt.high):
                return 0
            bvh=BVHTree.FromPolygons(v.tolist(),eye.face_list,all_triangles=True)
            return len(pt.bvh.overlap(bvh))
        minus,base,plus=test(-1),test(0),test(1)
        rows.append({"frame":f,"minus_1_um_triangle_pairs":minus,"as_authored_triangle_pairs":base,
                     "plus_1_um_triangle_pairs":plus,"bearing_within_1_micron":minus==0 and plus>0})
    with (args.out/"bracket.csv").open("w",newline="") as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary={"source":bpy.data.filepath,"predicted_profile_in_memory":args.use_corrected_profile,"step_source_frames":args.step,
             "within_1_um_intervals":runs([r["frame"] for r in rows if r["bearing_within_1_micron"]],args.step),
             "intersection_even_after_moving_outward_1_um":runs([r["frame"] for r in rows if r["minus_1_um_triangle_pairs"]>0],args.step),
             "clear_even_after_moving_inward_1_um":runs([r["frame"] for r in rows if not r["plus_1_um_triangle_pairs"]],args.step),
             "method":"At every sample translate only the evaluated ring mesh one micrometre in each direction on its actual travel axis and test triangle intersections with the unaltered point. Clear on outward shift and intersecting on inward shift independently brackets the authored point of contact."}
    (args.out/"bracket.json").write_text(json.dumps(summary,indent=2)+"\n");print(json.dumps(summary,indent=2))
