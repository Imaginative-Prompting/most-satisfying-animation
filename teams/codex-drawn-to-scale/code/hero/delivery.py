"""Leave the editable deliverable on its two finished cameras, with packed sound and simple collections."""
import bpy


def collect(name,objects):
    col=bpy.data.collections.new(name);bpy.context.scene.collection.children.link(col)
    for ob in objects:
        for old in list(ob.users_collection):old.objects.unlink(ob)
        col.objects.link(ob)


def prepare(scene,travel):
    for ob in list(scene.objects):
        if ob.type=='CAMERA' and ob not in travel:
            bpy.data.objects.remove(ob,do_unlink=True)
    for ob,fmt in zip(travel,('Landscape','Portrait')):
        ob.name='Camera_'+fmt;ob.data.name='Lens • '+fmt
    collect('Photography • two finished views',travel)
    collect('Photography • studio lights',[ob for ob in scene.objects if ob.type=='LIGHT'])
    scene.camera=travel[0]
    scene['Title']='Drawn to Scale'
    scene['Millimetres per scene unit']=200/3.05
    scene['Render cadence']='30 source frames per second, half-frame poses for 60 fps delivery'
    scene['Seam']='Source frame 361 exactly repeats 1. Present source time 1 through 360.5.'
    scene.render.resolution_x=1920;scene.render.resolution_y=1080
    scene.render.resolution_percentage=100
    scene.cycles.samples=96
    scene.cycles.use_denoising=True
    if hasattr(scene.cycles,'denoising_use_gpu'):scene.cycles.denoising_use_gpu=True
    scene.cycles.use_animated_seed=False
    scene.render.use_motion_blur=True;scene.render.motion_blur_shutter=.42
    scene.render.filepath='//renders/landscape/frame-####'
    scene.frame_set(1)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                for space in area.spaces:
                    if space.type=='VIEW_3D':
                        space.region_3d.view_perspective='CAMERA'
                        space.region_3d.view_camera_zoom=0
                        space.shading.color_type='MATERIAL'
