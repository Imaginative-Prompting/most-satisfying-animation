"""Measure the actual evaluated divider and tape meshes. Run inside Blender."""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


MM_PER_UNIT = 200 / 3.05  # From the authored metric artwork / blade UV scale.
TRAVEL = "Hardened steel point"
DATUM = "Hardened steel point.001"
EYE = "Raised punched eye"
HOOK = "Bent steel lip • stops the return"
LEAF = "Upper leaf of the sliding hook"
BLADE = "Continuous cupped blade"
RAIL = "Lower end stop • hook impacts here"
GUARD = "Upper rolled guard"
CAVITY = "Dark cavity behind the blade"
BODY = "Structural middle of the spring case"
FRONT = "Enamel dome • facing the draftsman"
BACK = "Enamel dome • back"


def fvalue(value):
    return None if value is None or not math.isfinite(value) else round(float(value), 6)


class Mesh:
    def __init__(self, obj):
        self.obj = obj
        data = obj.data
        data.calc_loop_triangles()
        self.local = np.empty((len(data.vertices), 3), np.float32)
        data.vertices.foreach_get("co", self.local.ravel())
        faces = np.empty((len(data.loop_triangles),3),np.int32)
        data.loop_triangles.foreach_get("vertices", faces.ravel())
        self.faces = faces
        self.face_list = faces.tolist()
        self.edges = np.unique(np.sort(np.concatenate((faces[:,(0,1)],faces[:,(1,2)],faces[:,(2,0)])),axis=1),axis=0)
        matrix = np.asarray(obj.matrix_world, dtype=np.float64)
        self.matrix = matrix.copy()
        self.world = self.local @ matrix[:3,:3].T + matrix[:3,3]
        self.low, self.high = self.world.min(axis=0), self.world.max(axis=0)
        self._bvh = None

    @property
    def bvh(self):
        if self._bvh is None:
            self._bvh = BVHTree.FromPolygons(self.world.tolist(),self.face_list,all_triangles=True)
        return self._bvh


def section(v, edges, z):
    points=v[edges]
    za=points[:,0,2]; zb=points[:,1,2]
    take=((za<=z)&(zb>z))|((zb<=z)&(za>z))
    a=points[take,0]; b=points[take,1]
    if not len(a):
        return np.empty((0,2))
    u=((z-a[:,2])/(b[:,2]-a[:,2]))[:,None]
    return np.unique(np.round(a[:,:2]+u*(b[:,:2]-a[:,:2]),9),axis=0)


def hole_sections(eye):
    verts=eye.local
    middle=(verts[:,:2].max(axis=0)+verts[:,:2].min(axis=0))/2
    radii=(verts[:,:2].max(axis=0)-verts[:,:2].min(axis=0))/2
    lo,hi=verts[:,2].min(),verts[:,2].max()
    sections=[]
    for z in np.linspace(lo+1e-6,hi-1e-6,13):
        boundary=section(verts,eye.edges,z)
        radius=np.linalg.norm((boundary-middle)/radii,axis=1)
        radii_sorted=np.sort(radius)
        i=np.argmax(np.diff(radii_sorted))
        threshold=(radii_sorted[i]+radii_sorted[i+1])/2
        inner=boundary[radius<threshold]
        angle=np.arctan2(inner[:,1]-middle[1],inner[:,0]-middle[0])
        inner=inner[np.argsort(angle)]
        # Triangulation adds collinear points. Discard near-duplicates, so
        # those micro-edges cannot introduce false half-plane violations.
        keep=np.linalg.norm(inner-np.roll(inner,1,axis=0),axis=1)>1e-7
        inner=inner[keep]
        edges=np.roll(inner,-1,axis=0)-inner
        length=np.linalg.norm(edges,axis=1)
        normals=np.stack((-edges[:,1],edges[:,0]),axis=1)/length[:,None]
        sections.append((z,inner,normals))
    return sections


def aperture(point,eye,sections):
    # Rigidly transform the actual beveled point into the swivelling eye's
    # coordinates. Slice true triangle edges at several heights through its lip.
    inv=np.linalg.inv(eye.matrix)
    v=point.world @ inv[:3,:3].T + inv[:3,3]
    # A free point that happens to share the band's height far from the eye
    # has no aperture reading at all.
    if np.any(v[:,:2].min(axis=0)>eye.local[:,:2].max(axis=0)) or np.any(v[:,:2].max(axis=0)<eye.local[:,:2].min(axis=0)):
        return None
    best=None
    for z,inner,normals in sections:
        p=section(v,point.edges,z)
        if not len(p):
            continue
        # The opening is convex. The smallest signed inward half-plane
        # distance equals the inward clearance for a fully engaged point.
        d=(p@normals.T)-(inner*normals).sum(axis=1)[None,:]
        gap=float(d.min())
        if best is None or gap<best:
            best=gap
    return best


def inside_by_ray(vertex,bvh):
    origin=np.asarray(vertex,dtype=np.float64)
    direction=np.array([.893721,.314517,.319961])
    direction/=np.linalg.norm(direction)
    count=0
    for _ in range(100):
        hit=bvh.ray_cast(origin,direction)[0]
        if hit is None:break
        count+=1
        origin=np.asarray(hit)+direction*2e-6
    return count%2==1


def signed_vertex_depths(src,dest):
    within=np.all((src.world>=dest.low-1e-7)&(src.world<=dest.high+1e-7),axis=1)
    deepest=0.0
    for vertex in src.world[within]:
        hit,normal,_,distance=dest.bvh.find_nearest(vertex)
        if hit is None or distance<=max(1e-7,deepest):continue
        # Near a concave boolean corner the sign of the nearest face normal
        # can be ambiguous. Require an odd ray-crossing count as well.
        if float(np.dot(vertex-np.asarray(hit),normal))<0 and inside_by_ray(vertex,dest.bvh):
            deepest=distance
    return deepest


def ground_gap(point,paper):
    # Bottom cap of the actual tapered / honed needle, including its tilt.
    low=point.local[:,2].min()
    cap=point.world[abs(point.local[:,2]-low)<1e-7]
    values=[]
    for x,y,z in cap:
        hit=paper.bvh.ray_cast((x,y,z+2),(0,0,-1))[0]
        if hit is not None:values.append(z-hit.z)
    return min(values) if values else None


def overlaps(a,b):
    if np.any(a.high < b.low-1e-7) or np.any(b.high<a.low-1e-7):
        return 0,0.0
    hits = a.bvh.overlap(b.bvh)
    # On closed, outward-oriented objects this measures sampled penetration
    # even when one vertex or face is fully enclosed without crossing an edge.
    depth=max(signed_vertex_depths(a,b),signed_vertex_depths(b,a))
    return len(hits),depth


def rail_gap(hook,rail):
    # Opposed ray casts intersect the actual two stop faces. Points sit inside
    # their shared flat landing area and avoid rounded perimeter corners.
    gaps=[]
    yc=(rail.low[1]+rail.high[1])/2
    zc=(rail.low[2]+rail.high[2])/2
    for y in np.linspace(yc-.055,yc+.055,3):
        for z in np.linspace(zc-.014,zc+.014,3):
            left=hook.bvh.ray_cast((max(hook.high[0],rail.high[0])+1,y,z),(-1,0,0))[0]
            right=rail.bvh.ray_cast((min(hook.low[0],rail.low[0])-1,y,z),(1,0,0))[0]
            if left and right:
                gaps.append(right.x-left.x)
    return (min(gaps),max(gaps)) if gaps else (None,None)


def summary_range(rows,field,lo,hi):
    values=[(r[field],r["frame"]) for r in rows if lo<=r["frame"]<=hi and r[field] is not None]
    if not values:return None
    low=min(values); high=max(values)
    return {"min":low[0],"frame_at_min":low[1],"max":high[0],"frame_at_max":high[1]}


def comp(f,step,lo,hi):
    return f>=lo-1e-6 and f<=hi+1e-6


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--all-pairs",action="store_true",help="test all sliding-part/fixed-hardware pairs at every sampled time")
    p.add_argument("--first",type=float,default=1)
    p.add_argument("--last",type=float,default=360.5)
    p.add_argument("--step",type=float,default=.5)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.out.mkdir(parents=True,exist_ok=True)
    scene=bpy.context.scene
    static_names=[RAIL,GUARD,CAVITY,BODY,FRONT,BACK,"Slotted mouth • side cheek","Slotted mouth • side cheek.001",
                  "Rolled nickel cover joint","Rolled nickel cover joint.001","Vulcanized foot","Steel guide roller inside the case","Roller end stop","Roller end stop.001","Curved dark lining above the strip"]
    carrier=scene.objects["Terminal • follows the loose end"]
    dynamic_names=list(dict.fromkeys([TRAVEL,DATUM,EYE,HOOK,LEAF,BLADE]+[o.name for o in carrier.children_recursive if o.type=="MESH"]))
    names=[name for name in static_names+dynamic_names if name in scene.objects]
    base=scene.evaluated_depsgraph_get() if hasattr(scene,"evaluated_depsgraph_get") else bpy.context.evaluated_depsgraph_get()
    static={n:Mesh(scene.objects[n].evaluated_get(base)) for n in static_names if n in names}
    template=Mesh(scene.objects[EYE].evaluated_get(base))
    sections=hole_sections(template)
    paper_name="Lake pavilion · working cyanotype"
    paper=Mesh(scene.objects[paper_name].evaluated_get(base)) if paper_name in scene.objects else None
    records=[]; collisions={}
    for f in np.arange(a.first,a.last+a.step/2,a.step):
        scene.frame_set(math.floor(f),subframe=float(f%1))
        deps=bpy.context.evaluated_depsgraph_get()
        objects={**static,**{n:Mesh(scene.objects[n].evaluated_get(deps)) for n in dynamic_names}}
        pt,eye,hook=objects[TRAVEL],objects[EYE],objects[HOOK]
        gap=aperture(pt,eye,sections)
        point_hits,point_pen=overlaps(pt,eye)
        min_rail,max_rail=rail_gap(hook,objects[RAIL]) if RAIL in objects else (None,None)
        ground=ground_gap(pt,paper) if paper else None
        row={"frame":float(f),"needle_paper_gap_mm":fvalue(ground*MM_PER_UNIT if ground is not None else None),"hole_clearance_mm":fvalue(None if gap is None else gap*MM_PER_UNIT),
             "point_eye_mesh_crossings":point_hits,"point_eye_sampled_penetration_mm":fvalue(point_pen*MM_PER_UNIT),
             "lower_stop_min_axial_gap_mm":fvalue(None if min_rail is None else min_rail*MM_PER_UNIT),
             "lower_stop_max_axial_gap_mm":fvalue(None if max_rail is None else max_rail*MM_PER_UNIT)}
        records.append(row)
        # The rail, side walls, case shell and nearby fixed tip are checked
        # throughout the close, with broad-phase boxes rejecting far pairs.
        if a.all_pairs or 184<=f<=236 or 270<=f<=305:
            for dynamic in dynamic_names:
                for fixed in static:
                    ca,cb=objects[dynamic],objects[fixed]
                    hits,depth=overlaps(ca,cb)
                    if hits or depth*MM_PER_UNIT>.0005:
                        key=f"{dynamic} / {fixed}"
                        item=collisions.setdefault(key,{"frames":[],"largest_sampled_depth_mm":0.0,"deepest_frame":None,"largest_crossing_count":0})
                        item["frames"].append(float(f))
                        item["largest_crossing_count"]=max(item["largest_crossing_count"],hits)
                        if depth*MM_PER_UNIT>item["largest_sampled_depth_mm"]:
                            item["largest_sampled_depth_mm"]=fvalue(depth*MM_PER_UNIT);item["deepest_frame"]=float(f)
    with (a.out/"half-frame-contact.csv").open("w",newline="") as dest:
        writer=csv.DictWriter(dest,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    for item in collisions.values():
        frames=item.pop("frames")
        runs=[];begin=prev=frames[0]
        for v in frames[1:]:
            if v-prev>a.step+1e-6:
                runs.append([begin,prev]);begin=v
            prev=v
        runs.append([begin,prev]);item["sample_intervals"]=runs
    report={"source":bpy.data.filepath,"sample_step_scene_frames":a.step,"sample_count":len(records),"full_cycle_pair_sweep":a.all_pairs,
            "scale_mm_per_scene_unit_from_printed_tape":MM_PER_UNIT,
            "method":"True evaluated meshes at each time. Opening clearance uses thirteen cuts through a hinged eye; negative clearance only denotes crossing an aperture half-plane, and must be read with actual triangle overlaps. Stop error uses nine opposed rays through the shared faces. Depths are vertex-sampled lower bounds; coplanar contact alone can return surface crossing pairs.",
            "loaded_first_pull_gap_mm":summary_range(records,"hole_clearance_mm",1,174),
            "loaded_wrapping_pull_gap_mm":summary_range(records,"hole_clearance_mm",309,360.5),
            "release_and_reentry": [r for r in records if r["frame"] in (175,180,183,184,185,185.5,186,186.5,187,205,207,208,208.5,209,209.5,210,211,212,213,275,280,284,285,285.5,286,286.5,287,300,309)],
            "worst_tip_eye_sampled_penetration_mm":summary_range(records,"point_eye_sampled_penetration_mm",a.first,a.last),
            "worst_closed_stop_gap_mm":summary_range(records,"lower_stop_min_axial_gap_mm",209,270),
            "endpoint_mesh_intersections":collisions}
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k in ["sample_count","loaded_first_pull_gap_mm","worst_tip_eye_sampled_penetration_mm","worst_closed_stop_gap_mm"]},indent=2))
    print("Candidate pair overlaps:",len(collisions),flush=True)


if __name__=="__main__":
    main()
