"""Count first-visible grain centres in both composition cameras against the actual scene surfaces.

blender -b STATION.blend --threads 2 --python-exit-code 1 -P tools/check_origins.py -- K vNN --json result.json

This reads the PC2 points and the evaluated Blender sculpture, mold and cameras.
It does not read the simulator's release times, source labels or audit.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.grain_cache import current_drawn_reach, particle_frames
SHAPES = {"16x9": (1920, 1080), "9x16": (1080, 1920)}


def load_grains(station, tag):
    base = ROOT / "cache" / f"sand_{station}_{tag}"
    with np.load(str(base) + "_static.npz") as src:
        radius = np.asarray(src["R"], dtype=float)
    pos,visible = particle_frames(Path(str(base)+"_grains.pc2"),len(radius))
    return pos,visible,radius


def inside_camera(camera, graph, world, level, size):
    project = camera.calc_matrix_camera(graph, x=size[0], y=size[1])
    clip = np.asarray(project @ camera.matrix_world.inverted() @ level.matrix_world)
    homogeneous = np.column_stack([world, np.ones(len(world))]) @ clip.T
    w = homogeneous[:, 3]
    return (w > 0) & np.all(np.abs(homogeneous[:, :3]) <= w[:, None], axis=1)


def local_geometry(obj, level, graph):
    obj = obj.evaluated_get(graph)
    world_to_local = obj.matrix_world.inverted() @ level.matrix_world
    linear = np.asarray(world_to_local.to_3x3())
    scales = np.linalg.norm(linear, axis=0)
    if np.ptp(scales) > 1.e-4:
        raise ValueError(f"Nonuniform transform on {obj.name}")
    return BVHTree.FromObject(obj, graph), world_to_local, float(scales.mean())


def is_blocked(geometry, camera_pos, target, radius):
    for tree, transform, scale in geometry:
        origin = transform @ camera_pos
        ray = (transform @ target) - origin
        length = ray.length
        if length <= radius * scale:
            continue
        # A ray ending at the grain's front surface avoids calling a grain that
        # actually touches its source hidden merely because its centre is inside.
        hit = tree.ray_cast(origin, ray.normalized(), length - radius*scale)
        if hit[0] is not None:
            return True
    return False


def neighbours_at_birth(positions, visible_now, first, direct, reaches):
    """Connected grains can form one chip whose outside touches its parent."""
    ids = np.flatnonzero(visible_now)
    tree = KDTree(len(ids))
    for i in ids:
        tree.insert(Vector(positions[i]), int(i))
    tree.balance()
    maximum = reaches[ids].max()
    unseen = set(np.flatnonzero(first))
    linked = np.zeros(len(positions), bool)
    while unseen:
        group = [unseen.pop()]
        touches = False
        for i in group:
            touches |= bool(direct[i])
            for _, j, distance in tree.find_range(Vector(positions[i]), reaches[i]+maximum):
                if i == j or distance > reaches[i]+reaches[j]+1.e-6:
                    continue
                if not first[j]:
                    touches = True
                elif j in unseen:
                    unseen.remove(j)
                    group.append(j)
        if touches:
            linked[group] = True
    return linked


def enclosed(tree, point):
    # Independent parity check. Agreement across three oblique rays avoids
    # trusting vertex normals on the thin flange and on Boolean edges.
    votes = 0
    for axis in ((.73,.41,.55),(-.39,.87,.29),(.23,-.49,.84)):
        direction = Vector(axis).normalized()
        p = point.copy()
        hits = 0
        while hits < 128:
            hit = tree.ray_cast(p, direction)
            if hit[0] is None:
                break
            hits += 1
            p = hit[0] + direction*1.e-5
        votes += hits % 2
    return votes >= 2


def intervening_grain(positions, visible_now, reaches, index, eye):
    """A generous spherical occluder test gives a conservative clear-ray count."""
    route = positions[index] - eye
    distance = np.linalg.norm(route)
    delta = positions - eye
    along = delta @ (route / distance)
    eligible = visible_now & (along > 0) & (along < distance-reaches[index])
    eligible[index] = False
    side = delta[eligible] - along[eligible,None]*(route/distance)
    return bool(np.any(np.einsum("ij,ij->i",side,side) <= reaches[eligible]**2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("station", type=int)
    parser.add_argument("tag")
    parser.add_argument("--drawn-reach", type=float, default=current_drawn_reach())
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    scene = bpy.context.scene
    level = scene.objects[f"L0_st{args.station}"]
    sources = [scene.objects[name] for name in ("sculpt_L0", "mold_L0")]
    cameras = {shape: scene.objects["CAM"+shape] for shape in SHAPES}
    pos, visible, radius = load_grains(args.station, args.tag)
    with np.load(ROOT/"cache"/f"sand_{args.station}_{args.tag}_fill_level.npz") as saved:
        target_depth = saved["d_local"]
    fill_level = scene.objects[f"SandFillLevel_{args.station}"]
    grain_object = scene.objects[f"SandGrains_{args.station}"]
    scene_cache = Path(bpy.path.abspath(next(m for m in grain_object.modifiers if m.type=="MESH_CACHE").filepath))
    seen = np.zeros(len(radius), bool)
    first_off = np.zeros(len(radius), bool)
    rows, details = [], []
    counts = Counter()
    # The file includes the duplicate landing at the next station. Only the
    # first N-1 samples are displayed as this station's frames.
    for f in range(len(pos)-1):
        scene.frame_set(f)
        graph = bpy.context.evaluated_depsgraph_get()
        first = visible[f] & ~seen
        indices = np.flatnonzero(first)
        row = {"frame": f, "first_visible": len(indices),
               "scene_fill_depth":float(fill_level.location.z), "tag_fill_depth":float(target_depth[f])}
        frusta = {s: inside_camera(cam, graph, pos[f], level, SHAPES[s]) for s, cam in cameras.items()}
        off = np.zeros(len(radius), bool)
        clear = {s: np.zeros(len(radius), bool) for s in SHAPES}
        unexplained = np.zeros(len(radius), bool)
        unobstructed = {s: np.zeros(len(radius), bool) for s in SHAPES}
        if len(indices):
            geometry = [local_geometry(obj, level, graph) for obj in sources]
            eye = {s: level.matrix_world.inverted() @ cam.matrix_world.translation for s, cam in cameras.items()}
            local_details = {}
            interior = np.zeros(len(radius), bool)
            reaches = radius*args.drawn_reach
            for i in indices:
                p = Vector(pos[f, i])
                reach = radius[i]*args.drawn_reach
                distances = [tree.find_nearest(trans @ p)[3]/scale for tree, trans, scale in geometry]
                off[i] = min(distances) > reach + 1.e-6
                if off[i]:
                    interior[i] = any(enclosed(tree, trans @ p) for tree, trans, scale in geometry)
                    for s in SHAPES:
                        if frusta[s][i]:
                            clear[s][i] = not is_blocked(geometry, eye[s], p, reach)
                    local_details[i] = dict(id=int(i), frame=f, centre=[float(c) for c in p],
                                        closest_surface_gap_R=float(min(distances)/radius[i]),
                                        inside_source_solid=bool(interior[i]),
                                        in_frustum={s: bool(frusta[s][i]) for s in SHAPES},
                                        clear_to_source_meshes={s: bool(clear[s][i]) for s in SHAPES})
            linked = neighbours_at_birth(pos[f], visible[f], first, ~off | interior, reaches)
            unexplained = off & ~interior & ~linked
            for i, detail in local_details.items():
                detail["part_of_supported_chip"] = bool(linked[i])
                for s in SHAPES:
                    if unexplained[i] and clear[s][i]:
                        unobstructed[s][i] = not intervening_grain(pos[f],visible[f],reaches,i,np.asarray(eye[s]))
                detail["unattached_clear_past_grains"] = {s: bool(unobstructed[s][i]) for s in SHAPES}
                details.append(detail)
        first_off |= off
        seen |= visible[f]
        row["off_surface_first_visible"] = int(off.sum())
        for s in SHAPES:
            row[s] = dict(first_in_frame=int((first & frusta[s]).sum()),
                          first_off_surface_in_frame=int((off & frusta[s]).sum()),
                          first_off_surface_clear_to_source_meshes=int(clear[s].sum()),
                          first_unattached_outside_source_solid=int((unexplained & frusta[s]).sum()),
                          first_unattached_on_clear_ray=int(unobstructed[s].sum()),
                          all_visible_with_off_surface_origin=int((visible[f] & frusta[s] & first_off).sum()))
            for k, v in row[s].items():
                if k.startswith("first_"):
                    counts[s+" "+k] += v
        rows.append(row)
    result = dict(station=args.station, tag=args.tag, scene=bpy.data.filepath, grain_count=len(radius),
                  scene_grain_cache=scene_cache.name,
                  scene_grain_tag_matches=scene_cache.name==f"sand_{args.station}_{args.tag}_grains.pc2",
                  max_baked_depth_difference=max(abs(r["scene_fill_depth"]-r["tag_fill_depth"]) for r in rows),
                  drawn_reach_R=args.drawn_reach, frames_scanned=len(rows), appeared=int(seen.sum()),
                  off_surface_first_appearances=int(first_off.sum()), totals=dict(counts),
                  frames=rows, off_surface_grains=details)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n")
    print("ORIGIN RESULT", json.dumps({k:v for k,v in result.items() if k not in ("frames","off_surface_grains")}))


if __name__ == "__main__":
    main()
