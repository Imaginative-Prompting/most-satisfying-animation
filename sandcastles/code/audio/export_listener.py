"""Export both camera paths in station coordinates. Run under background Blender.

blender -b SEGMENT_0.blend -P audio/export_listener.py -- audio/listener.npz
blender -b -P audio/export_listener.py -- audio/listener.npz --scenes SEG0.blend SEG1.blend SEG2.blend SEG3.blend SEG4.blend
"""
import argparse
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
timing=json.loads((root/os.environ.get('LOOP_TIMING','timing.json')).read_text())   # LOOP_TIMING switch, default as delivered

def sample(scene,level):
    poses,cup,mold=[],[],[]
    for frame in range(round(timing['seconds_per_station']*timing['fps'])+1):
        scene.frame_set(frame)
        inverse=level.matrix_world.inverted()
        cup.append(list(inverse@scene.objects['mold_L1'].matrix_world.translation))
        mold.append(list(inverse@scene.objects['mold_L0'].matrix_world.translation))
        cameras=[]
        for name in ('CAM16x9','CAM9x16'):
            cam=scene.objects[name]
            pos=inverse@cam.matrix_world.translation
            right=(inverse.to_3x3()@cam.matrix_world.to_3x3().col[0]).normalized()
            cameras.append([*pos,*right])
        poses.append(cameras)
    return tuple(np.asarray(curve,np.float32) for curve in (poses,cup,mold))


p=argparse.ArgumentParser(description=__doc__)
p.add_argument('target',type=Path)
p.add_argument('--scenes',nargs=len(timing['stations']),type=Path,help='station bakes in playback order')
args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if args.scenes:
    paths=[path.resolve(strict=True) for path in args.scenes]
    poses,cup,mold=[],[],[]
    for k,path in enumerate(paths):
        bpy.ops.wm.open_mainfile(filepath=str(path))
        scene=bpy.context.scene
        station,cup_path,mold_path=sample(scene,scene.objects[f'L0_st{k}'])
        poses.append(station)
        cup.append(cup_path)
        mold.append(mold_path)
    poses,cup=np.stack(poses),np.stack(cup)
    sources={'mold':np.stack(mold)}
else:
    scene=bpy.context.scene
    poses,cup,mold=sample(scene,next(o for o in scene.objects if o.name.startswith('L0_')))
    sources={'mold':mold}
np.savez_compressed(args.target,poses=poses,cup=cup,fps=np.array(timing['fps']),**sources)
print(f'{args.target}: camera array {poses.shape}, receiving cups {cup.shape}')
