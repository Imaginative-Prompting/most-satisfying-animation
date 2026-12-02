"""Compare an independent source rebuild with the packed production scene at the film's main beats."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'pipeline'))
from scene_seam import capture

FRAMES=(1,42,116,149.5,178,186,196.5,208.5,209,224,286,360.5)


def state(path):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()),load_ui=False)
    media={}
    for item in list(bpy.data.images)+list(bpy.data.sounds):
        if item.users and getattr(item,'packed_file',None):
            media[item.name]=hashlib.sha256(item.packed_file.data).hexdigest()
    return media,[capture(frame) for frame in FRAMES]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('master',type=Path);p.add_argument('rebuilt',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    packed,original=state(a.master)
    rebuilt_packed,rebuilt=state(a.rebuilt)
    worst=[]
    for frame,first,second in zip(FRAMES,original,rebuilt):
        if sorted(first)!=sorted(second):
            raise ValueError('Scene keys differ: '+str(sorted(set(first)^set(second))[:10]))
        errors=[]
        for name in first:
            if first[name].shape!=second[name].shape:
                raise ValueError(f'{name} topology changed at {frame}')
            if first[name].size:
                errors.append((float(np.max(np.abs(first[name].astype(float)-second[name].astype(float)))),name))
        maximum,name=max(errors)
        worst.append(dict(frame=frame,values=sum(v.size for v in first.values()),maximum=maximum,at=name))
    report=dict(frames=worst,packed_media_match=packed==rebuilt_packed,packed_blocks=len(packed),
                maximum=max(r['maximum'] for r in worst))
    a.out.write_text(json.dumps(report,indent=2)+'\n')
    print('REBUILD CHECK',json.dumps(report))
    if not report['packed_media_match'] or report['maximum']>0.00002:
        raise ValueError('The rebuild differs from the selected scene')
