"""Fixed lenses, practical highlights and daylight for the drafting table."""
import math
import bpy
from mathutils import Vector


def point(obj, target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()


def camera(name, pos, target, lens, fstop):
    data=bpy.data.cameras.new(name)
    obj=bpy.data.objects.new(name,data); bpy.context.scene.collection.objects.link(obj)
    obj.location=pos; point(obj,target); data.lens=lens; data.clip_start=.03
    data.dof.use_dof=True; data.dof.focus_distance=(Vector(target)-obj.location).length
    data.dof.aperture_fstop=fstop; data.dof.aperture_blades=8
    return obj


def lamp(name, pos, target, power, color, width, height):
    data=bpy.data.lights.new(name,'AREA')
    obj=bpy.data.objects.new(name,data); bpy.context.scene.collection.objects.link(obj)
    obj.location=pos; point(obj,target)
    data.shape='RECTANGLE'; data.size=width; data.size_y=height
    data.energy=power; data.color=color
    return obj


def setup(flavor='afternoon'):
    sc=bpy.context.scene
    sc.render.engine='CYCLES'
    sc.cycles.samples=24; sc.cycles.use_denoising=True
    sc.render.resolution_x=1920; sc.render.resolution_y=1080; sc.render.resolution_percentage=100
    sc.render.fps=30; sc.frame_start=1; sc.frame_end=360
    sc.render.image_settings.file_format='PNG'
    sc.view_settings.view_transform='AgX'
    sc.view_settings.look='AgX - Medium High Contrast'
    sc.world=bpy.data.worlds.new('Skylight reflecting in the instruments')
    sc.world.use_nodes=True
    bg=sc.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value=(.49,.62,.78,1)
    bg.inputs[1].default_value=.29 if flavor=='afternoon' else .48
    day=flavor=='afternoon'
    lamp("West-facing atelier window",(-4.5,2.2,5.8),(-.8,0,0),1450 if day else 900,(1,.74,.48) if day else (.77,.88,1),3.0 if day else 5.0,4.5)
    lamp("White drafting paper bounce",(.1,-4.6,3.9),(.65,0,.3),630 if day else 850,(.86,.92,1) if day else (1,.86,.67),5.8,3.4)
    lamp("Vertical pane reflected in enamel",(3.3,3.2,4.0),(.8,0,.5),1250 if day else 830,(1,.9,.71),.8,4.0)
    lamp("Blue room side",(-2.0,-1.0,5.2),(0,1,.1),145,(.63,.79,1),2.2,4.0)
    c=camera('Camera_Landscape',(-3.5,-7.3,4.15),(-.27,.45,.53),51,4.0)
    camera('Camera_Portrait',(-6.35,-4.85,4.65),(-.30,.32,.57),43,4.5)
    sc.camera=c
    return sc


def late_window(sc):
    """Put the source just outside a real window so its sash can break up the light."""
    daylight=bpy.data.objects.get("West-facing atelier window")
    daylight.location=(-6.2,8.35,5.3); point(daylight,(0,-.2,.1))
    daylight.data.energy=4550; daylight.data.color=(1,.68,.37)
    daylight.data.size=.51;daylight.data.size_y=.74
    fill=bpy.data.objects.get("White drafting paper bounce")
    fill.location=(-1.6,-4.7,3.5);point(fill,(.25,0,.2))
    fill.data.energy=140;fill.data.color=(.66,.80,1)
    rim=bpy.data.objects.get("Vertical pane reflected in enamel")
    rim.data.energy=310;rim.data.color=(1,.84,.63);rim.data.size=.58
    overhead=bpy.data.objects.get("Blue room side")
    overhead.data.energy=90;overhead.data.color=(.53,.70,1)
    sc.world.node_tree.nodes['Background'].inputs[1].default_value=.18
    sc.world.node_tree.nodes['Background'].inputs[0].default_value=(.39,.50,.66,1)
    # Screen direction stays constant, but there is air above the raised handle.
    wide=bpy.data.objects['Camera_Landscape']
    wide.location=(-3.50,-7.36,4.03);point(wide,(-.27,.46,.68))
    wide.data.lens=50.5;wide.data.dof.aperture_fstop=.65
    wide.data.dof.focus_distance=(wide.location-Vector((-.32,-.12,.60))).length
    tall=bpy.data.objects['Camera_Portrait']
    tall.location=(-7.35,-4.30,4.45);point(tall,(.075,.46,.63))
    tall.data.lens=45.2;tall.data.dof.aperture_fstop=.68
    tall.data.dof.focus_distance=(tall.location-Vector((-.34,-.08,.58))).length


def overcast(sc):
    """Same cameras as western light; compare diffuse northern daylight."""
    late_window(sc)
    window=bpy.data.objects['West-facing atelier window']
    window.location=(-3.6,3.8,5.5);point(window,(-.5,.1,0))
    window.data.energy=1150;window.data.size=5.8;window.data.size_y=4.4
    window.data.color=(.63,.79,1)
    fill=bpy.data.objects['White drafting paper bounce']
    fill.data.energy=250;fill.data.color=(1,.87,.68)
    sc.world.node_tree.nodes['Background'].inputs[1].default_value=.31


def macro_cameras(sc):
    """Two close lenses on the stop. Their differing angles preserve the screen direction."""
    wide=camera('Macro_Landscape',(-1.65,-2.55,1.08),(.65,-.18,.236),73,.90)
    tall=camera('Macro_Portrait',(-2.2,-1.15,1.62),(.60,-.10,.34),59,1.05)
    for ob in (wide,tall):
        ob.data.dof.focus_distance=(ob.location-Vector((.70,-.16,.105))).length
    return wide,tall


def view_tests(sc):
    cams=[
        ('Low_Landscape',(-3.9,-7.25,2.66),(-.35,.15,.67),51.0,.70),
        ('Rail_Landscape',(-5.0,-5.52,2.64),(-.29,.18,.62),50.0,.68),
        ('Studio_Portrait',(-5.18,-6.65,3.97),(-.18,.34,.70),40.0,.64),
        ('Rail_Portrait',(-7.28,-4.35,3.32),(-.12,.43,.59),43.0,.72),
        ('Rail_Close_Landscape',(-4.40,-2.25,1.16),(-.62,-.15,.24),47,1.25),
        ('Rail_Close_Portrait',(-5.0,-1.30,2.18),(-.56,-.04,.34),43,1.25),
        ('Left_Eye_Landscape',(-3.18,-2.11,.96),(-2.1,-.16,.16),62,1.15),
        ('Left_Eye_Portrait',(-3.95,-1.82,1.36),(-2.00,-.12,.22),63,1.35)
    ]
    for name,pos,target,lens,aperture in cams:
        ob=camera(name,pos,target,lens,aperture)
        focus=target if 'Close' not in name else (-1.94,-.16,.11)
        ob.data.dof.focus_distance=(ob.location-Vector(focus)).length
