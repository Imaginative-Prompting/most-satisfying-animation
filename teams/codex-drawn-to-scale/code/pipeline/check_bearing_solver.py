"""Independently check the synthesized bearing position on Blender's evaluated meshes."""
from pathlib import Path
import sys
import bpy
import numpy as np

sys.path[:0]=[str(Path(__file__).resolve().parent)]
import bearing
from contact_check import Mesh,TRAVEL,EYE,MM_PER_UNIT,overlaps,aperture,hole_sections

s=bpy.context.scene
car=s.objects['Terminal • follows the loose end']
point=s.objects['Divider / traveling point']
pivot=s.objects['Common friction hinge']
hinge=s.objects['Hinge • responds to the upward pull']
for f in [1,53,116,175,181,183,184,185,185.5,186,272,280,286]:
    s.frame_set(int(f),subframe=f%1)
    real=car.location.x
    correction=bearing.carrier_at_bearing(point.location,pivot.location,hinge.rotation_euler.y)
    if correction is None:
        print(f,'clear of the left inside surface')
        continue
    car.location.x=correction
    bpy.context.view_layer.update()
    deps=bpy.context.evaluated_depsgraph_get()
    pt=Mesh(s.objects[TRAVEL].evaluated_get(deps))
    eye=Mesh(s.objects[EYE].evaluated_get(deps))
    err=aperture(pt,eye,hole_sections(eye))
    hits,depth=overlaps(pt,eye)
    print(f,'carrier change mm',round((correction-real)*MM_PER_UNIT,5),'13-slice clearance mm',None if err is None else round(err*MM_PER_UNIT,6),'crossing triangles',hits,'sampled depth um',round(depth*MM_PER_UNIT*1e3,6))
