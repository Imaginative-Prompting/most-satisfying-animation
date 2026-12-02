"""Open last actual assembly checkpoint, execute newly authored stages, save each new state."""
from pathlib import Path
import sys
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'timelapse'))
from setting import atelier
from capture import save_step

path=HERE/'atelier.blend'
if path.exists():
    bpy.ops.wm.open_mainfile(filepath=str(path))
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cam=bpy.data.cameras.new('Atelier study lens'); cam.lens=45
    obj=bpy.data.objects.new('Atelier study camera',cam);bpy.context.scene.collection.objects.link(obj)
    obj.location=(-4.9,-9.4,5.8);obj.rotation_euler=(Vector((-.35,1.0,.37))-obj.location).to_track_quat('-Z','Y').to_euler();bpy.context.scene.camera=obj
    for name,location,watts,color,size in [('Gold study',(-4,2,6),1100,(1,.74,.49),5),('Blue study',(0,-5,6),500,(.60,.75,1),6)]:
        dat=bpy.data.lights.new(name,'AREA');dat.energy=watts;dat.shape='DISK';dat.size=size;dat.color=color
        light=bpy.data.objects.new(name,dat);bpy.context.scene.collection.objects.link(light);light.location=location;light.rotation_euler=(Vector((0,0,0))-light.location).to_track_quat('-Z','Y').to_euler()
    world=bpy.data.worlds.new('Atelier study ambience');world.color=(.16,.16,.16);bpy.context.scene.world=world
    bpy.context.scene.render.engine='CYCLES'
    bpy.context.scene.render.resolution_x=1920;bpy.context.scene.render.resolution_y=1080;bpy.context.scene.render.resolution_percentage=100
bpy.context.preferences.filepaths.save_version=0

def capture(slug,description):
    save_step('atelier-'+slug,description)
    bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True)

atelier.build(on_stage=capture)
