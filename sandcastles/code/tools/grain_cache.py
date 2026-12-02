"""Read the point cache and the renderer's declared maximum crumb extent."""
import ast
from pathlib import Path
import struct

import numpy as np


def current_drawn_reach():
    # Reading the literal keeps the checks in step with build.py without
    # importing Blender or executing the scene builder in an audit process.
    path = Path(__file__).resolve().parents[1]/"build.py"
    for node in ast.parse(path.read_text()).body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="CRUMB_BOUND" for t in node.targets):
            return float(ast.literal_eval(node.value))
    raise ValueError(f"Cannot find CRUMB_BOUND in {path}")


def particle_frames(path, n):
    with path.open("rb") as stream:
        magic,version,points,start,step,frames = struct.unpack("<12siiffi",stream.read(32))
    if (magic,version,points,start,step) != (b"POINTCACHE2\0",1,n*3,0.,1.):
        raise ValueError(f"Unexpected particle cache header: {path}")
    data = np.memmap(path,mode="r",dtype="<f4",offset=32,shape=(frames,points,3))
    return data[:,:n],data[:,2*n:,0]>.5
