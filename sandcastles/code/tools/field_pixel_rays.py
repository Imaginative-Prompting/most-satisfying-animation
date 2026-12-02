"""Confirm candidate phone pixels against evaluated spray and plastic in Blender.

blender -b SCENE -P tools/field_pixel_rays.py -- 9x16 candidates.json hits.json
Each candidate is a 480-wide pixel island with local frame, mold and phase.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def first_inner_vertex(mesh):
    # sculpt._build_mold_mesh orders its rings outer wall, ten flange rings,
    # inner wall. The first pole's triangular fan gives the angular resolution.
    count = 0
    for polygon in mesh.polygons:
        if 0 not in polygon.vertices[:]:
            break
        count += 1
    rings, remainder = divmod(len(mesh.vertices)-2, count)
    if remainder or rings < 12 or (rings-10)%2:
        raise ValueError(f'Unrecognized plastic shell topology in {mesh.name}')
    return 1 + (rings-(rings-10)//2)*count


def confirm(scene, camera, frame, packet, phone_height, boundaries):
    scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    cam = camera.evaluated_get(dg)
    corners = cam.data.view_frame(scene=scene)
    left, right = min(v.x for v in corners), max(v.x for v in corners)
    bottom, top = min(v.y for v in corners), max(v.y for v in corners)
    origin = cam.matrix_world.translation.copy()
    mold = scene.objects[packet['mold']].evaluated_get(dg)
    matrix = mold.matrix_world.inverted()
    local_source = matrix @ origin
    if mold.name not in boundaries:
        boundaries[mold.name] = first_inner_vertex(mold.data)
    hits = []
    for island in packet['islands']:
        best = None
        for x, y in island['points']:
            local = Vector((left+(right-left)*(x+.5)/480,
                            top-(top-bottom)*(y+.5)/phone_height, corners[0].z))
            ray = (cam.matrix_world @ local-origin).normalized()
            behind, at, normal, face = mold.ray_cast(local_source, (matrix.to_3x3() @ ray).normalized())
            if not behind:
                continue
            limit = (mold.matrix_world @ at-origin).length-.00001
            found, point, _, idx, obj, _ = scene.ray_cast(dg, origin, ray, distance=limit)
            if not found or obj.name != 'SAND_SPRAY':
                continue
            spray = obj.evaluated_get(dg).data
            vertex = spray.polygons[idx].vertices[0]
            kind = int(spray.attributes['kind'].data[vertex].value)
            outside = max(mold.data.polygons[face].vertices) < boundaries[mold.name]
            depth = (matrix @ point).z
            # During filling the stream can legitimately pass between the
            # camera and the flange in midair. Compare below-rim positions.
            issue = packet['phase']=='before release' or (outside and at.z>.05 and depth>.05)
            hit = dict(frame=frame, pixel=[x,y], kind=kind, mold=mold.name, phase=packet['phase'],
                       exterior_face=outside, spray_depth=depth, shell_depth=at.z, box=island['box'], issue=issue)
            if issue:
                best = hit
                break
            best = best or hit
        if best:
            hits.append(best)
    return hits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('shape', choices=['16x9','9x16'])
    parser.add_argument('candidates', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cache', type=Path, help='require this exact field point cache in the scene')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    scene = bpy.context.scene
    if args.cache:
        for object_name, suffix in (('SAND_SPRAY','_spray.pc2'),('SAND_FIELD','_surf.pc2')):
            modifier = next(m for m in scene.objects[object_name].modifiers if m.type=='MESH_CACHE')
            attached = Path(bpy.path.abspath(modifier.filepath)).resolve(strict=True)
            expected = args.cache.with_name(args.cache.stem+suffix).resolve(strict=True)
            if not attached.samefile(expected):
                raise ValueError(f'{object_name} uses {attached}, expected {expected}')
    scene.camera = scene.objects['CAM'+args.shape]
    wide = args.shape=='16x9'
    scene.render.resolution_x, scene.render.resolution_y = (960,540) if wide else (540,960)
    height = round(480*scene.render.resolution_y/scene.render.resolution_x)
    boundaries, results = {}, []
    packets = json.loads(args.candidates.read_text())
    for row in packets:
        results.extend(confirm(scene, scene.camera, row['frame'], row, height, boundaries))
    args.output.write_text(json.dumps(results, indent=2)+'\n')


if __name__=='__main__':
    main()
