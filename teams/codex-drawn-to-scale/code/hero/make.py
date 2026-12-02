"""Rebuild the instruments and combined set without relying on Blender's open session."""
import os
import sys
from pathlib import Path
import bpy

ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'hero'),str(ROOT/'timelapse')]
from capture import save_step
import primitives as g
import studio
from setting import atelier

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
scene=studio.setup(os.environ.get('LOOK','afternoon'))
atelier.build()
from instruments import build, snapshot
import surface
build()
if os.environ.get('REFINE', '1')=='1':
    surface.build(snapshot)
    scene.frame_set(116)
    snapshot('witness-registration','At full span the sharp point had missed the crossed centre. We solved its contact against the inside of the eye at every opening angle; the tip now takes the cross exactly.')
    surface.articulated_eye(snapshot)
    surface.machine_the_slot(snapshot)
    surface.hand_finished_points(snapshot)
    surface.engrave_case(snapshot)
    surface.clear_the_swept_volume(snapshot)
    surface.blade_response(snapshot)
    surface.small_signs_of_use(snapshot)
    surface.graduated_register(snapshot)
    import flush_index
    flush_index.finish()
    if os.environ.get("PAPER_TOOTH","1")=="1": surface.paper_tooth(snapshot)
    if os.environ.get('LOOK','late')=='late':
        studio.late_window(scene)
        scene.frame_set(116)
        snapshot('low-western-light','We moved the sun outside the actual sash and lowered the fill. Cold shadows and a shallow lens give the metal its evening light.')
    elif os.environ.get('LOOK')=='overcast':
        studio.overcast(scene)
        scene.frame_set(209)
        snapshot('north-window-test','We tried the same instruments in cool north-window light with a warm paper bounce, keeping the lens and point of contact fixed.')
surface.face_bounce(scene)
if os.environ.get('GARDEN','1')=='1':
    import illumination
    illumination.room_reflections(scene)
    illumination.garden_light(scene)
studio.macro_cameras(scene)
studio.view_tests(scene)
import cinematography
travel=cinematography.build(scene)
import timeline
timeline.add(scene,ROOT)
scene.camera=travel[0]
scene.frame_set(185)
if os.environ.get('TRAVEL_STEP')=='1':
    snapshot('continuous-slider','We tried one unbroken camera move. It leans toward the point at the mark, rides along the blade as it winds in, then opens back out to the room.')
import camera_finish
travel=camera_finish.build(scene,travel)
scene.camera=travel[0]
scene.frame_set(int(os.environ.get('FRAME','116')))
if os.environ.get('SNAPSHOT'):
    save_step(os.environ['SNAPSHOT'],os.environ['STEP_NOTE'])
if os.environ.get('DELIVERY','1')=='1':
    import delivery
    delivery.prepare(scene,travel)
dest=ROOT/os.environ.get('BLEND_OUT','drawn-to-scale.blend')
bpy.ops.wm.save_as_mainfile(filepath=str(dest),compress=True)
print('STUDIO SCENE',dest,flush=True)
