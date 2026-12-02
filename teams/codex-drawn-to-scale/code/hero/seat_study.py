"""Audition three genuine endpoint lenses on the existing registered instrument."""
from pathlib import Path
import sys
import bpy
from mathutils import Vector

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'hero'),str(root/'timelapse')]
from studio import camera
from capture import save_step

sc=bpy.context.scene;sc.frame_set(209)
for name,pos,aim,lens,ap in [
    ('Lower_Landscape',(-.58,-3.05,.68),(.86,-.11,.242),67,1.23),
    ('Lowside_Landscape',(-1.12,-2.65,.53),(.88,-.13,.23),66,1.35),
    ('Front_Landscape',(.10,-3.12,.78),(.97,-.05,.26),69,1.35),
    ('Lower_Portrait',(-1.64,-2.15,.93),(.98,-.11,.34),55,1.35),
    ('Lowfront_Portrait',(-1.14,-2.59,.67),(.99,-.10,.35),55,1.4),
    ('Front_Portrait',(-.58,-2.98,.72),(1.00,-.10,.40),54,1.5),
]:
    ob=camera(name,pos,aim,lens,ap)
    ob.data.dof.focus_distance=(ob.location-Vector((.89,-.16,.107))).length
sc.camera=bpy.data.objects['Lower_Landscape']
save_step('lower-stop-lens','The returning point was physically clear but seemed to enter the mouth from the high lens. We lowered the camera to look across the metal stop.')
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(root/'progress'/'stop-lenses.blend'),compress=True)
