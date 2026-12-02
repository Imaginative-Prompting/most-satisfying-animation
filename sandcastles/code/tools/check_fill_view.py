"""Measure the baked sand bed and its sightlines past the plastic and brush, without rendering.

blender -b STATION.blend --threads 2 -P tools/check_fill_view.py -- 0 v43 --json /tmp/cap.json

The cap fractions sample surface area. With --include-grains the actual clods
and the mesh joining neighbouring grains also obstruct sightlines. Inspect the
corresponding PNGs for the finished lighting and material.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SHAPES = {"16x9": (1920,1080), "9x16": (1080,1920)}


def triangles(mesh):
    mesh.calc_loop_triangles()
    vertices = np.asarray([v.co[:] for v in mesh.vertices]).reshape(-1,3)
    indices = np.asarray([t.vertices[:] for t in mesh.loop_triangles],dtype=int).reshape(-1,3)
    return vertices[indices]


def volume(tris):
    six_volumes = np.einsum("ij,ij->i",tris[:,0],np.cross(tris[:,1],tris[:,2]))
    return float(abs(six_volumes.sum())/6)


def sample_cap(tris, depth, sample_count):
    # The mold waits with its opening up, hence the cap is the mesh's lowest
    # *local* z after the fill is rotated into the upside-down receiving mold.
    cap = tris[np.max(np.abs(tris[:,:,2]-depth),axis=1)<.0001]
    if not len(cap):
        return np.empty((0,3))
    weights = np.linalg.norm(np.cross(cap[:,1]-cap[:,0],cap[:,2]-cap[:,0]),axis=1)
    if weights.sum()==0:
        return np.empty((0,3))
    rng = np.random.default_rng(20261128)
    faces = cap[rng.choice(len(cap),sample_count,p=weights/weights.sum())]
    u,v = rng.random((2,sample_count))
    u = np.sqrt(u)
    barycentric = np.column_stack((1-u,u*(1-v),u*v))
    return np.einsum("ij,ijk->ik",barycentric,faces)


def obstruction(obj, graph, fill):
    local = obj.matrix_world.inverted() @ fill.matrix_world
    return BVHTree.FromObject(obj,graph), local


def line_blocked(occluder, eye, endpoint):
    tree, local = occluder
    start = local @ eye
    direction = (local @ endpoint)-start
    return tree.ray_cast(start,direction.normalized(),max(0,direction.length-1.e-5))[0] is not None


def realize_clods(obj):
    # This ephemeral node sits after the existing geometry graph. It exposes
    # the individual clod triangles to the BVH without changing their shape or
    # transform. The scene on disk is never saved by this audit.
    modifier = next(m for m in obj.modifiers if m.type=="NODES")
    group = modifier.node_group.copy()
    modifier.node_group = group
    output = next(n for n in group.nodes if n.bl_idname=="NodeGroupOutput" and n.is_active_output)
    source = output.inputs["Geometry"].links[0].from_socket
    realize = group.nodes.new("GeometryNodeRealizeInstances")
    group.links.new(source,realize.inputs["Geometry"])
    group.links.new(realize.outputs["Geometry"],output.inputs["Geometry"])


def camera_result(camera, size, graph, fill, samples, mold, brush, clods=None):
    eye = fill.matrix_world.inverted() @ camera.matrix_world.translation
    camera_matrix = camera.calc_matrix_camera(graph,x=size[0],y=size[1])
    clip = np.asarray(camera_matrix @ camera.matrix_world.inverted() @ fill.matrix_world)
    projected = np.column_stack((samples,np.ones(len(samples)))) @ clip.T
    in_frame = (projected[:,3]>0) & np.all(np.abs(projected[:,:3])<=projected[:,3,None],axis=1)
    clear_mold = clear_both = clear_all = 0
    for xyz in samples[in_frame]:
        endpoint = Vector(xyz)
        if line_blocked(mold,eye,endpoint):
            continue
        clear_mold += 1
        if not any(line_blocked(piece,eye,endpoint) for piece in brush):
            clear_both += 1
            if clods is not None and not line_blocked(clods,eye,endpoint):
                clear_all += 1
    result = dict(in_frustum=int(in_frame.sum()),clear_of_plastic=clear_mold,
                  clear_of_plastic_and_brush=clear_both,total=len(samples))
    if clods is not None:
        result["clear_of_plastic_brush_and_loose_sand"] = clear_all
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("station",type=int)
    p.add_argument("tag")
    p.add_argument("--frames",type=int,nargs="+")
    p.add_argument("--samples",type=int,default=768)
    p.add_argument("--include-grains",action="store_true",help="measure unobstructed packed surface including all loose clods")
    p.add_argument("--json",type=Path)
    args = p.parse_args(sys.argv[sys.argv.index("--")+1:])
    scene = bpy.context.scene
    fill = scene.objects[f"SandFill_{args.station}"]
    level = scene.objects[f"SandFillLevel_{args.station}"]
    full = volume(triangles(fill.data))
    grains = scene.objects[f"SandGrains_{args.station}"] if args.include_grains else None
    if grains is not None:
        realize_clods(grains)
    with np.load(ROOT/"cache"/f"sand_{args.station}_{args.tag}_fill_level.npz") as src:
        cached = src["d_local"]
    timing = json.loads((ROOT/"timing.json").read_text())
    if args.frames:
        frames = sorted(set(args.frames))
    else:
        first = round(timing["fps"]*timing["events"]["push"][0])
        last = round(timing["fps"]*timing["events"]["flip0"])
        frames = range(first,last+1)
    results = []
    for f in frames:
        scene.frame_set(f)
        graph = bpy.context.evaluated_depsgraph_get()
        baked = fill.evaluated_get(graph)
        mesh = baked.to_mesh()
        try:
            tri = triangles(mesh)
        finally:
            baked.to_mesh_clear()
        depth = float(level.location.z)
        row = dict(frame=f,baked_depth=depth,tag_depth=float(cached[f]),actual_mesh_fill_pct=100*volume(tri)/full,
                   views={})
        results.append(row)
        if not len(tri):
            continue
        top = float(tri[:,:,2].min())
        samples = sample_cap(tri,top,args.samples)
        row["cap_depth"] = top
        if not len(samples):
            continue
        mold = obstruction(fill.parent.evaluated_get(graph),graph,baked)
        brush = [obstruction(o.evaluated_get(graph),graph,baked) for o in scene.objects
                 if o.name.startswith(f"Brush_{args.station}_") and o.type=="MESH" and not o.hide_render]
        clods = obstruction(grains.evaluated_get(graph),graph,baked) if grains is not None else None
        for shape,size in SHAPES.items():
            row["views"][shape] = camera_result(scene.objects["CAM"+shape],size,graph,baked,samples,mold,brush,clods)
    summary = dict(station=args.station,tag=args.tag,scene=bpy.data.filepath,frames=results,
                   max_baked_depth_difference=max(abs(r["baked_depth"]-r["tag_depth"]) for r in results))
    if args.json:
        args.json.write_text(json.dumps(summary,indent=2)+"\n")
    for row in results:
        fractions = [round(v["clear_of_plastic_and_brush"]/v["total"],3) for v in row["views"].values()]
        print(row["frame"],round(row["actual_mesh_fill_pct"],2),fractions)


if __name__=="__main__":
    main()
