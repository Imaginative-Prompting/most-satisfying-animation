"""Check cross-assembly contact on visible divider parts, the tape and its housing."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from contact_check import Mesh,MM_PER_UNIT,EYE,TRAVEL,BLADE,FRONT,BACK,BODY,HOOK,LEAF,RAIL,GUARD,overlaps


def mesh_children(ob):
    return [x.name for x in ob.children_recursive if x.type=="MESH"]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--step",type=float,default=1)
    p.add_argument("--trial-uncross",action="store_true",help="try a reversible fore/aft lug arrangement in memory")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    s=bpy.context.scene
    if a.trial_uncross:
        for label,new_side in (("Divider / traveling point",1),("Divider / datum point",-1)):
            root=s.objects[label]
            for obj in root.children:
                if obj.name.startswith("Drawn brass measuring leg"):
                    for v in obj.data.vertices:
                        h=v.co.z
                        original_offset=.047 if h>2.0 else .038 if h>1.9 else .010 if h>1.6 else 0.
                        extra=.003 if 1.9<h<2.0 else .012 if 1.6<h<=1.9 else .006 if 1.2<h<=1.6 else 0.
                        v.co.y+=new_side*(2*original_offset+extra)
                    obj.data.update()
                elif obj.name.startswith("Hinge leaf"):
                    obj.location.y+=2*new_side*.043
                elif obj.location.z>1.7 and obj.name.startswith("Flush instrument pivot"):
                    obj.location.y=new_side*.069+.007
                elif obj.location.z>1.7 and obj.name.startswith("Gunmetal screw cut"):
                    obj.location.y=new_side*.079
        bpy.context.view_layer.update()
    left=mesh_children(s.objects["Divider / traveling point"])
    right=mesh_children(s.objects["Divider / datum point"])
    terminal=mesh_children(s.objects["Terminal • follows the loose end"])+[BLADE]
    body=[n for n in (FRONT,BACK,BODY,RAIL,GUARD,"Rolled nickel cover joint","Rolled nickel cover joint.001","Vulcanized foot",
                       "Slotted mouth • side cheek","Slotted mouth • side cheek.001","Curved dark lining above the strip") if n in s.objects]
    # Fast moving-assembly bounds reject the many objects whose paths never
    # meet at all without giving internal screw/shaft joints a false warning.
    tests=[]
    for label,aa,bb in [("fixed case / moving dividers",body,left+right),
                        ("movable tape / dividers",terminal,left+right),
                        ("two divider legs",left,right)]:
        tests.extend((label,x,y) for x in aa for y in bb if not (x==EYE and y==TRAVEL))
    meshes={};stats={}
    for sampled in np.arange(1,361,a.step):
        f=float(sampled);s.frame_set(int(f),subframe=f%1)
        g=bpy.context.evaluated_depsgraph_get()
        # Cache the static shape/indices; these rigid parts only change pose.
        for n in dict.fromkeys(left+right+terminal+body):
            obj=s.objects[n].evaluated_get(g)
            mat=np.asarray(obj.matrix_world)
            if n not in meshes or n==BLADE:
                meshes[n]=Mesh(obj)
            elif not np.array_equal(meshes[n].matrix,mat):
                m=meshes[n];m.matrix=mat.copy()
                m.world=m.local@mat[:3,:3].T+mat[:3,3]
                m.low,m.high=m.world.min(axis=0),m.world.max(axis=0)
                m._bvh=None
        for label,x,y in tests:
            ma,mb=meshes[x],meshes[y]
            if ma.high[0]<mb.low[0] or mb.high[0]<ma.low[0] or ma.high[1]<mb.low[1] or mb.high[1]<ma.low[1] or ma.high[2]<mb.low[2] or mb.high[2]<ma.low[2]:continue
            count,depth=overlaps(ma,mb)
            if not count and depth<1e-7:continue
            key=label+" | "+x+" / "+y
            r=stats.setdefault(key,{"frames":[],"deepest_sampled_mm":0,"deepest_frame":None,"largest_crossing_count":0})
            r["frames"].append(f)
            if depth*MM_PER_UNIT>r["deepest_sampled_mm"]:
                r["deepest_sampled_mm"]=round(depth*MM_PER_UNIT,6);r["deepest_frame"]=f
            r["largest_crossing_count"]=max(r["largest_crossing_count"],count)
    for r in stats.values():
        frames=r.pop("frames"); runs=[];start=prev=frames[0]
        for f in frames[1:]:
            if f-prev>a.step+1e-8:runs.append([start,prev]);start=f
            prev=f
        runs.append([start,prev]);r["sample_intervals"]=runs
    report={"source":bpy.data.filepath,"trial_uncrossed_lugs":a.trial_uncross,"source_frame_step":a.step,"pairs_examined_each_frame":len(tests),"overlaps":stats}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,indent=2)+"\n")
    print("Overlaps",len(stats),"of",len(tests),"pairs",flush=True)
