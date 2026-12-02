"""Sweep the actual moving envelope and measure clearance to the internal roller."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from contact_check import Mesh,BLADE,HOOK,EYE,LEAF,MM_PER_UNIT,RAIL
from bearing import _min_difference


def clip_points(m,lo,hi):
    v=m.world
    parts=[v[(v[:,0]>=lo)&(v[:,0]<=hi)]]
    seg=v[m.edges]
    for x in (lo,hi):
        a,b=seg[:,0],seg[:,1]
        keep=((a[:,0]<x)&(b[:,0]>x))|((b[:,0]<x)&(a[:,0]>x))
        a,b=a[keep],b[keep]
        if not len(a):continue
        t=((x-a[:,0])/(b[:,0]-a[:,0]))[:,None]
        parts.append(a+t*(b-a))
    return np.concatenate(parts)


def axis_gap(fixed,moving,axes):
    # Cyclic permutation Z,X,Y or Y,Z,X retains surface winding while
    # measuring the difference along that chosen axis.
    a=fixed.world[fixed.faces][:,:,axes]
    b=moving.world[moving.faces][:,:,axes]
    return _min_difference(a,b)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--all-gaps",action="store_true",help="measure directed guide clearances over the full sample range")
    p.add_argument("--first",type=float,default=1)
    p.add_argument("--last",type=float,default=360.5)
    p.add_argument("--step",type=float,default=.5)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    s=bpy.context.scene;d=bpy.context.evaluated_depsgraph_get()
    car=s.objects["Terminal • follows the loose end"]
    names=[o.name for o in car.children_recursive if o.type=="MESH"]+[BLADE]
    fix_names=["Steel guide roller inside the case","Roller end stop","Roller end stop.001","Upper rolled guard",RAIL,"Dark cavity behind the blade","Slotted mouth • side cheek","Slotted mouth • side cheek.001","Curved dark lining above the strip"]
    fixed={n:Mesh(s.objects[n].evaluated_get(d)) for n in fix_names if n in s.objects}
    corridors={"outer_nose_0.64_to_0.742":(.64,.742),"inner_throat_0.734_to_0.909":(.734,.909),"inside_roller_span_0.824_to_0.877":(.824,.877)}
    shift=float(fixed[RAIL].low[0]-.734) if RAIL in fixed else 0.
    corridors={name:(a+shift,b+shift) for name,(a,b) in corridors.items()}
    envelope={}; distances={}
    for f in np.arange(a.first,a.last+a.step/2,a.step):
        s.frame_set(int(f),subframe=f%1);d=bpy.context.evaluated_depsgraph_get()
        for n in names:
            m=Mesh(s.objects[n].evaluated_get(d))
            for label,(lo,hi) in corridors.items():
                if m.high[0]<lo or m.low[0]>hi:continue
                clipped=clip_points(m,lo,hi)
                if not len(clipped):continue
                key=(label,n)
                if key not in envelope:envelope[key]=[clipped.min(axis=0),clipped.max(axis=0)]
                else:
                    envelope[key][0]=np.minimum(envelope[key][0],clipped.min(axis=0))
                    envelope[key][1]=np.maximum(envelope[key][1],clipped.max(axis=0))
            if not a.all_gaps and not (205<=f<=226):continue
            for fn,solid in fixed.items():
                if fn in ("Steel guide roller inside the case","Roller end stop","Roller end stop.001","Upper rolled guard","Curved dark lining above the strip"):
                    axes=(2,0,1)
                    first,second=solid,m
                elif fn=="Dark cavity behind the blade":
                    axes=(0,1,2)
                    first,second=solid,m
                elif fn in ("Slotted mouth • side cheek","Slotted mouth • side cheek.001"):
                    axes=(1,2,0)
                    first,second=(m,solid) if solid.world[:,1].mean()<-.16 else (solid,m)
                elif fn==RAIL and n==HOOK:
                    axes=(0,1,2); first,second=solid,m
                elif fn==RAIL and n==LEAF:
                    axes=(2,0,1); first,second=m,solid
                else:continue
                if any(first.high[axis]<second.low[axis] or second.high[axis]<first.low[axis] for axis in axes[1:]):continue
                gap=axis_gap(first,second,axes)
                if gap is None:continue
                key=(fn,n); mm=gap*MM_PER_UNIT
                if key not in distances or mm<distances[key][0]:distances[key]=[mm,float(f)]
    bounds={label:{n:[np.round(l,7).tolist(),np.round(h,7).tolist()] for (cl,n),(l,h) in envelope.items() if cl==label} for label in corridors}
    grouped={label:[np.min([v[0] for v in items.values()],axis=0).tolist(),np.max([v[1] for v in items.values()],axis=0).tolist()] for label,items in bounds.items() if items}
    gaps={f"{cl} / {n}":{"mm":round(v[0],6),"frame":v[1]} for (cl,n),v in sorted(distances.items())}
    out={"source":bpy.data.filepath,"range":[a.first,a.last,a.step],"shift_of_case_x":shift,"corridor_x_intervals":corridors,"window_bounds_world":grouped,"individual_bounds_world":bounds,"minimum_directed_surface_gaps":gaps}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(grouped,indent=2))
