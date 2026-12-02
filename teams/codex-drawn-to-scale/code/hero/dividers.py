"""Two solid legs on a common friction hinge. All joints remain usable in a saved blend."""
import math
import bpy
from mathutils import Vector, Matrix
import primitives as g
from motion import LENGTH, state, MOUTH, CASE_SHIFT


def octagonal_leg(name, sections, metal):
    verts=[]
    for h,rx,ry,shift in sections:
        corners=[(-.7,-1),(.7,-1),(1,-.65),(1,.65),(.7,1),(-.7,1),(-1,.65),(-1,-.65)]
        verts.extend((x*rx,y*ry+shift,h) for x,y in corners)
    faces=[tuple(reversed(range(8)))]
    for j in range(len(sections)-1):
        for i in range(8):
            a=j*8+i;b=j*8+(i+1)%8
            faces.append((a,b,b+8,a+8))
    faces.append(tuple(range(len(verts)-8,len(verts))))
    return g.bevel(g.mesh(name,verts,faces,metal),.004,3)


def orient(a,b):
    z=(b-a).normalized()
    x=Vector((0,1,0)).cross(z).normalized()
    y=z.cross(x)
    return Matrix((x,y,z)).transposed().to_quaternion()


def place(parents,frame):
    l,r,j=parents
    q,ext,eye,left,right,pivot,flick,buzz=state(frame)
    for root,foot in ((l,left),(r,right)):
        root.location=foot
        root.rotation_quaternion=orient(foot,pivot)
    j.location=pivot
    return ext,eye,flick,buzz


def make(brass,silver,gun,dark,save):
    g.collection('Instrument • jointed brass dividers')
    legs=[g.empty('Divider / traveling point'),g.empty('Divider / datum point')]
    joint=g.empty('Common friction hinge')
    parents=(*legs,joint)
    for ob in legs: ob.rotation_mode='QUATERNION'
    place(parents,116)
    for i,leg in enumerate(legs):
        sign=(1,-1)[i]
        def child(ob): ob.parent=leg;return ob
        child(g.lathe('Hardened steel point',[(0,.0015),(.031,.006),(.195,.020),(.449,.027),(.521,.030)],gun))
        child(g.lathe('Ground bright facet of the point',[(.002,.0015),(.095,.0106),(.157,.0162)],silver))
        child(octagonal_leg('Drawn brass measuring leg',[(.462,.028,.022,0),(.482,.039,.033,0),(.63,.043,.031,0),(1.34,.054,.034,sign*.006),(1.70,.070,.035,sign*.022),(1.95,.085,.035,sign*.041),(2.063,.072,.034,sign*.047)],brass))
    save('divider-triangle','We planted two fine hardened points and opened their tapering brass legs from a common hinge to the two marks on the drawing.')
    for i,leg in enumerate(legs):
        sign=(1,-1)[i]
        def child(ob): ob.parent=leg;return ob
        for h,x,r in ((.534,.0,.032),(1.867,.0,.040)):
            face_y=sign*.069 if h>1.5 else -.032+sign*.010
            face_side=sign if h>1.5 else -1
            child(g.cylinder('Flush instrument pivot',(x,face_y,h),r,.014,silver,(0,face_side,0),.003))
            slot=child(g.cube('Gunmetal screw cut',(x,face_y+face_side*.009,h),(r*1.3,.003,.005),dark,.001))
            slot.rotation_euler.y=sign*.52
        child(g.path('Long chased line in the brass',[(0,-.032,.68),(0,-.035+sign*.006,1.34),(0,-.036+sign*.022,1.70)],.004,dark))
        child(g.lathe('Split steel point collet',[(.434,.027),(.441,.036),(.482,.036),(.494,.030)],silver))
        child(g.cylinder('Hinge leaf',(0,sign*.043,LENGTH),.096,.052,brass,(0,1,0),.008))
    save('divider-fittings','Each divider received its own replaceable point, split collet, dark chased line and slotted adjustment screws.')
    def mount(ob): ob.parent=joint;return ob
    mount(g.lathe('Pin and knurled hinge wheel',[(0,.055),(.016,.085),(.025,.098),(.056,.098),(.063,.087),(.069,.066)],gun,(0,-.067,0),(0,-1,0)))
    mount(g.cylinder('Polished centre of the hinge',(0,-.137,0),.060,.011,brass,(0,-1,0),.004))
    s=mount(g.cube('Driver slot on main pin',(0,-.145,0),(.067,.003,.009),dark,.002));s.rotation_euler.y=-.6
    for i in range(32):
        a=i*math.tau/32
        mount(g.path('Fine cut on friction wheel',[(.096*math.cos(a),-.121,.096*math.sin(a)),(.096*math.cos(a+.07),-.093,.096*math.sin(a+.07))],.0028,brass))
    mount(g.lathe('Palm stem',[(.070,.039),(.120,.045),(.135,.038),(.164,.026),(.198,.030),(.208,.039),(.296,.039),(.311,.032),(.318,.024)],brass))
    for h in (.219,.240,.261,.282):
        mount(g.cylinder('Ring cut in the lifting stem',(0,0,h),.0395,.004,gun))
    save('divider-friction-joint','The crown of the dividers is a friction wheel with cut knurling and a short ribbed handle for lifting both points.')
    return parents


def animate(parents,blade,save):
    extend,wave,mult,carrier=blade
    sc=bpy.context.scene
    from pipeline.bearing import stop_carrier_x
    for tick in range(-2,727):
        frame=tick/2
        ext,eye,flick,buzz=place(parents,frame)
        for ob in parents:
            ob.keyframe_insert(data_path='location',frame=frame,group='Measured motion')
        for ob in parents[:2]:
            ob.keyframe_insert(data_path='rotation_quaternion',frame=frame,group='Measured motion')
        extend.value=ext; extend.keyframe_insert(data_path='value',frame=frame)
        wave.value=flick; wave.keyframe_insert(data_path='value',frame=frame)
        tilt=-.022*buzz
        corrected_x=min(eye,stop_carrier_x(tilt)+CASE_SHIFT) if buzz else eye
        carrier.location=(corrected_x,-.16,0)
        carrier.rotation_euler.y=tilt
        carrier.keyframe_insert(data_path='location',frame=frame,group='Return')
        carrier.keyframe_insert(data_path='rotation_euler',frame=frame,group='End stop')
        mult.inputs[1].default_value=((MOUTH+.054-eye-.12)*200/3.05/240,1,1)
        mult.inputs[1].keyframe_insert(data_path='default_value',index=0,frame=frame)
    sc.frame_set(186)
    save('release-animation','We coupled the two legs to the measured span, then lifted the point clear and timed the blade’s twenty-three-frame run to a real recording.')
    sc.frame_set(209)
    save('contact-on-209','We seated the metal hook on the lip on frame two hundred and nine, and saved the contact pose for the two-format look test.')
