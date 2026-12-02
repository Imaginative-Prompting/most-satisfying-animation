"""A physical daylight test. The fine shadows on the desk come from a tree outside the sash."""
import math
import random
from mathutils import Vector
import bpy
import primitives as g
from studio import point


def garden_light(sc):
    g.collection('Daylight study • tree outside the west window')
    bark=g.material('Outside • warm grey bark','554F3F',.87)
    leafmats=[g.material('Outside • sage leaf '+str(i),c,.69) for i,c in enumerate(('52654C','53634C','667458','7B8062'))]
    gl=bpy.data.lights.new('Late sun through a garden tree','SUN');gl.energy=2.4
    gl.color=(1,.72,.44);gl.angle=math.radians(1.1)
    sun=bpy.data.objects.new('Late sun through a garden tree',gl);g.ACTIVE.objects.link(sun)
    sun.location=(-6.2,8.35,5.3);point(sun,(0,0,0))
    window=bpy.data.objects['West-facing atelier window']
    window.data.energy=3000;window.data.size=.82;window.data.size_y=1.22
    window.data.color=(1,.71,.41)
    rng=random.Random(314159)
    group=g.empty('Ash branch • slow movement in the air')
    anchor=Vector((-5.74,7.87,3.36))
    group.location=anchor
    def twig(label,points,radius):
        obj=g.path(label,[tuple(Vector(p)-anchor) for p in points],radius,bark,False,2);obj.parent=group
    def leaf(center,along,side,mat):
        along=Vector(along);side=Vector(side);c=Vector(center)-anchor
        # A single low ridge catches daylight across the thin blade of each leaf.
        vs=[c-along,c-.45*along+side,c+.36*along+.88*side,c+along,c+.43*along-.89*side,c-.48*along-side,c+Vector((0,.012,.012))]
        obj=g.mesh('Ash leaflet',vs,[(i,(i+1)%6,6) for i in range(6)],mat);obj.parent=group
    trunk=[anchor,(-5.15,7.89,3.56),(-4.63,7.97,3.72),(-4.0,8.03,3.84),(-3.24,8.17,3.90)]
    twig('Outer branch',trunk,.027)
    for i in range(11):
        t=i/11
        base=anchor+Vector((2.50*t,.30*t,.68*t))
        h=.27+rng.random()*.48
        tip=base+Vector((.36+rng.random()*.65,rng.uniform(-.20,.23),h*(1 if i%3 else -.56)))
        twig('Smaller ash twig',[base,(base+tip)/2+Vector((0,.035,.045)),tip],.0095)
        direction=(tip-base).normalized()
        for j in range(2,8):
            u=j/8
            c=base.lerp(tip,u)
            for sign in (-1,1):
                a=Vector((rng.uniform(.065,.145),sign*rng.uniform(.08,.16),sign*rng.uniform(.045,.155)))
                ctr=c+a
                side=Vector((-.58*a.z,.18*a.y,.58*a.x))
                leaf(ctr,a,side,rng.choice(leafmats))
    group.rotation_mode='XYZ'
    for frame in range(-5,368,3):
        phase=(frame-1)/360*math.tau
        group.rotation_euler=(.006*math.sin(phase+.84),.009*math.sin(phase),.006*math.sin(phase-.4))
        group.keyframe_insert(data_path='rotation_euler',frame=frame,group='Lake air')
    # The first/virtual-next frames agree exactly, including animation tangents.


def room_reflections(sc):
    g.collection('Studio • shapes reflected in the brass')
    plaster=g.material('Unseen studio wall • chalk limewash','9B927E',.88)
    wood=g.material('Unseen studio • dark timber','43382F',.64)
    glass=g.material('Unseen clerestory • muted morning glass','B0BDB7',.33,.05)
    g.cube('Wall opposite the lake',(1.3,-9.7,2.0),(18,.18,6.5),plaster,.03)
    g.cube('Shadowed bookcase reflected in the enamel',(4.1,-7.5,1.25),(3.4,.5,3.5),wood,.03)
    for i in range(4):
        g.cube('Frosted borrowed light',(-3.9+i*1.07,-9.58,3.24),(.96,.035,1.55),glass,.012)
