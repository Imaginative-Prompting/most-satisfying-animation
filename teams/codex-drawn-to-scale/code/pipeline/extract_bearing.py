"""Export the actual evaluated bearing and stop meshes from an authored scene."""
import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np

root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from contact_check import EYE,TRAVEL,HOOK,RAIL,Mesh

scene=bpy.context.scene
scene.frame_set(209)
g=bpy.context.evaluated_depsgraph_get()
out={}
for name,prefix in ((TRAVEL,"point"),(EYE,"eye"),(HOOK,"shoe"),(RAIL,"rail")):
    m=Mesh(scene.objects[name].evaluated_get(g))
    if prefix=="point":
        # The turned point is installed with a 180-degree local spin in
        # these leg assemblies. Honed, asymmetric flats retain that mounting.
        leg=scene.objects["Divider / traveling point"].evaluated_get(g)
        inv=np.linalg.inv(np.asarray(leg.matrix_world))
        coordinates=m.world@inv[:3,:3].T+inv[:3,3]
    elif prefix=="shoe":
        # Express the lip in carriage-local space, preserving its own offset.
        carrier=scene.objects["Terminal • follows the loose end"].evaluated_get(g)
        inv=np.linalg.inv(np.asarray(carrier.matrix_world))
        coordinates=m.world@inv[:3,:3].T+inv[:3,3]
    elif prefix=="rail":
        coordinates=m.world
    else:
        coordinates=m.local
    out[prefix+"_v"]=coordinates
    out[prefix+"_f"]=m.faces
out["source"]=np.array(Path(bpy.data.filepath).name)
tmp=root/".bearing-meshes.next.npz"
np.savez_compressed(tmp,**out)
os.replace(tmp,root/"bearing-meshes.npz")
print("Saved actual needle, hinged eye, bent shoe and fixed rail from",bpy.data.filepath)
