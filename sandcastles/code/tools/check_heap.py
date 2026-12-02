"""Measure the drawn floor heap against the same grains' eventual share of the cup.

blender -b SEG.blend --threads 2 -P tools/check_heap.py -- K TAG --json /tmp/heap.json
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common as C
from tools.check_fill_view import realize_clods, triangles, volume
from tools.grain_cache import particle_frames


def spacing(points, radii):
    tree = KDTree(len(points))
    for i, point in enumerate(points):
        tree.insert(Vector(point), i)
    tree.balance()
    distances = [tree.find_n(Vector(point), 2)[1][2] for point in points]
    return float(np.median(distances/radii))


def final_mouth_contacts(station, last, radius):
    # A position in contact must be at or below the mouth and no further
    # than one collision radius from an interior column of the real cavity.
    with np.load(ROOT/"cache"/f"sand_hmap_{(station+1)%len(C.FLOORS)}.npz") as data:
        h, extent = data["H"],float(data["ext"])
    cell = 2*extent/(len(h)-1)
    iy,ix = np.nonzero(h>C.SCALE*.0004)
    local = np.column_stack([ix*cell-extent,iy*cell-extent])
    origin = np.array(C.next_mold_local_to_station((0,0,0)))[:2]
    axes = np.array([np.array(C.next_mold_local_to_station(v))[:2]-origin
                     for v in ((1,0,0),(0,1,0))])
    opening = KDTree(len(local))
    for i,(x,y) in enumerate(local@axes+origin):
        opening.insert(Vector((x,y,0)),i)
    opening.balance()
    dist = np.array([opening.find(Vector((x,y,0)))[2] for x,y,_ in last])
    return (dist<=radius+cell/C.SCALE+1.e-7) & (last[:,2]<=C.Z_FLOOR+radius+1.e-7)


def floor_columns(tree, centres, radius, pitch):
    # Integrate the actual rendered upper surface above the horizontal floor.
    # A second ray measures the underside so a floating clod contributes its
    # own thickness, without counting the air between it and the floor.
    margin = 4*radius.max()
    xmin, ymin, _ = centres.min(axis=0)-margin
    xmax, ymax, ztop = centres.max(axis=0)+margin
    xmin, xmax = int(np.floor(xmin/pitch)), int(np.ceil(xmax/pitch))
    ymin = max(int(np.ceil(C.POCKET_BACK/pitch-.5)), int(np.floor(ymin/pitch)))
    ymax = int(np.ceil(ymax/pitch))
    floor = C.Z_FLOOR
    bottom = floor-margin
    down, up = Vector((0,0,-1)), Vector((0,0,1))
    depth = ztop-bottom
    bulk = np.zeros(4)
    span = np.zeros(4)
    for iy in range(ymin, ymax+1):
        y = (iy+.5)*pitch
        for ix in range(xmin, xmax+1):
            x = (ix+.5)*pitch
            hit = tree.ray_cast(Vector((x,y,ztop)), down, depth)[0]
            if hit is None or hit.z <= floor:
                continue
            lower = tree.ray_cast(Vector((x,y,bottom)), up, depth)[0]
            if lower is None:
                raise ValueError("Found the top of the pile but could not find its underside")
            phase = (ix % 2) + 2*(iy % 2)
            bulk[phase] += hit.z-floor
            span[phase] += hit.z-max(floor,lower.z)
    return bulk*pitch**2, span*pitch**2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("station", type=int)
    parser.add_argument("tag")
    parser.add_argument("--frames", nargs="+", type=int, default=range(148,167))
    parser.add_argument("--pitch", type=float, default=.0015)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    base = ROOT/"cache"/f"sand_{args.station}_{args.tag}"
    with np.load(str(base)+"_static.npz") as static:
        radius = static["R"].astype(float)
    path = Path(str(base)+"_grains.pc2")
    poses, live = particle_frames(path,len(radius))
    flip = round(C.EV["flip0"]*C.FPS)
    before,after = poses[:flip],poses[1:flip+1]
    dy = after[:,:,1]-before[:,:,1]
    t = np.divide(C.POCKET_BACK-before[:,:,1],dy,out=np.zeros_like(dy),where=dy!=0)
    x = before[:,:,0]+t*(after[:,:,0]-before[:,:,0])
    crossed = (live[:flip] & live[1:flip+1] & (before[:,:,1]>=C.POCKET_BACK) &
               (after[:,:,1]<C.POCKET_BACK) & (x>=C.POCKET_X0) & (x<=C.POCKET_X1)).any(axis=0)
    last_frame = flip-1-np.argmax(live[:flip][::-1],axis=0)
    ids = np.arange(len(radius))
    last_contact = final_mouth_contacts(args.station,poses[last_frame,ids],radius)
    # The position cache retains the final seat after the visibility flag
    # turns off. A moving grain can reach the surface between two displayed
    # frames. Keep both observations so an occlusion audit can examine that
    # interval without discarding the measured transfer of its volume.
    next_contact = final_mouth_contacts(args.station,poses[last_frame+1,ids],radius)
    contact = last_contact|next_contact
    earlier = np.zeros(len(radius),bool)
    # The strike may lift a grain after it has already landed in the cup.
    # Measure that earlier arrival directly instead of requiring it to
    # enter a second time on its last free sample.
    possible = (live[:flip] & ~contact & (poses[:flip,:,1]<C.POCKET_BACK) &
                (poses[:flip,:,2]<=C.Z_FLOOR+radius+1.e-7))
    frames, candidates = np.nonzero(possible)
    if len(candidates):
        hits = final_mouth_contacts(args.station,poses[frames,candidates],radius[candidates])
        earlier[candidates[hits]] = True
    landed = crossed & ~live[flip] & (contact|earlier)
    if not landed.all():
        raise ValueError(f"{len(radius)-landed.sum()} grains cannot be traced across the lip and into the fill")
    scene = bpy.context.scene
    grains = scene.objects[f"SandGrains_{args.station}"]
    actual_cache = next(m for m in grains.modifiers if m.type=="MESH_CACHE")
    if Path(actual_cache.filepath).name != path.name:
        raise ValueError(f"Scene uses {actual_cache.filepath}, expected {path.name}")
    realize_clods(grains)
    fill = scene.objects[f"SandFill_{args.station}"]
    full_cup = volume(triangles(fill.data))/C.SCALE**3
    weight = radius**3
    rows = []
    for frame in args.frames:
        scene.frame_set(frame)
        centre = poses[frame]
        upstream = live[frame] & (centre[:,1]>=C.POCKET_BACK)
        if upstream.sum()<2:
            raise ValueError(f"No measurable floor heap at frame {frame}")
        # A grain straddling the lip contributes the spherical-cap fraction
        # upstream, rather than changing the denominator by a whole grain.
        signed = np.clip((centre[:,1]-C.POCKET_BACK)/radius,-1.,1.)
        fraction = .5+.75*signed-.25*signed**3
        floor_share = np.dot(weight, fraction*live[frame])/weight.sum()
        target = floor_share*full_cup
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = BVHTree.FromObject(grains,graph)
        nearby = live[frame] & (centre[:,1]>=C.POCKET_BACK-4*radius)
        bulk, span = floor_columns(mesh,centre[nearby],radius[nearby],args.pitch)
        rows.append(dict(frame=frame,floor_centres=int(upstream.sum()),
                         later_cup_share_pct=100*floor_share,expected_volume=float(target),
                         top_to_floor_volume=float(bulk.sum()),underside_to_top_volume=float(span.sum()),
                         top_to_floor_ratio=float(bulk.sum()/target),drawn_span_ratio=float(span.sum()/target),
                         phase_sensitivity=float(np.max(np.abs(4*span-span.sum()))/target),
                         median_neighbour_spacing_R=spacing(centre[upstream],radius[upstream])))
    result = dict(station=args.station,tag=args.tag,scene=bpy.data.filepath,pitch=args.pitch,
                  full_cup_volume=full_cup,grains=len(radius),traced=int(landed.sum()),
                  last_live_contact=int(last_contact.sum()),
                  next_sample_only_ids=np.flatnonzero(next_contact&~last_contact).tolist(),
                  earlier_contact_only_ids=np.flatnonzero(earlier).tolist(),frames=rows)
    if args.json:
        args.json.write_text(json.dumps(result,indent=2)+"\n")
    for r in rows:
        print(f"f{r['frame']}  heap thickness / eventual packed volume {r['drawn_span_ratio']:.3f}"
              f"  top-to-floor {r['top_to_floor_ratio']:.3f}  nn/R {r['median_neighbour_spacing_R']:.2f}")


if __name__=="__main__":
    main()
