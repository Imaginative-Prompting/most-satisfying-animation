"""One continuous slider move: the camera leans in, travels with the spring, and opens out."""
from mathutils import Vector
import bpy
from motion import move,state
from studio import camera,point

# Each shot lists camera position, look-at, focal length, aperture, and focus mark.
WIDE={
    'Landscape': [
        ((-3.67,-7.38,3.12),(-.29,.21,.765),49.7,.70,(-.33,-.14,.46)),
        ((-3.02,-2.73,1.28),(-1.90,-.14,.205),62.0,1.20,(-2.03,-.16,.107)),
        ((-1.12,-2.65,.53),(.88,-.13,.23),66.0,1.35,(.62,-.16,.107)),
    ],
    'Portrait': [
        ((-5.7679,-6.4059,4.50),(-.0906,.15,.9498),40.19,.72,(-.28,-.16,.45)),
        ((-3.65,-2.18,1.40),(-1.92,-.09,.265),51.5,1.45,(-2.01,-.16,.107)),
        ((-1.14,-2.59,.61),(1.0513,-.18,.34),39.643,1.4,(.62,-.16,.107)),
    ]
}


def interpolate(v0,v1,t):
    if isinstance(v0,(list,tuple,Vector)):return Vector(v0).lerp(Vector(v1),t)
    return v0+(v1-v0)*t


def pose(format,frame):
    opening,far,seat=WIDE[format]
    lean=move(frame,111,170) if format=='Portrait' else move(frame,106,166)
    travel=move(frame,178,210)
    return_to_start=move(frame,232,288) if format=='Landscape' else move(frame,241,309)
    closeup=[interpolate(a,b,travel) for a,b in zip(far,seat)]
    # Give the loose end breathing room as it passes between the macro views.
    # Both adjustments arrive and depart with the slider's zero end velocity.
    crossing=4*travel*(1-travel)
    closeup[0].y-=.95*crossing
    closeup[2]*=1-.35*crossing
    gaze=move(frame,181.5,210)
    closeup[1]=interpolate(far[1],seat[1],gaze)
    closeup[1].x-=.62*4*gaze*(1-gaze)
    result=[interpolate(a,b,lean*(1-return_to_start)) for a,b in zip(opening,closeup)]
    if format=='Landscape':
        result[1].z+=.17*move(frame,239,279)*(1-move(frame,309,348))
    # Pull focus to the travelling eye as the spring retracts. Keep the case readable
    # after its impact while the point starts to close over it.
    pick_up=move(frame,143,170)*(1-move(frame,238,291))
    if pick_up:
        q,ext,eye,left,right,pivot,flick,buzz=state(frame)
        result[4]=interpolate(result[4],(eye,-.16,.107),pick_up)
    return result


def build(sc):
    for fmt in WIDE:
        name='Travel_'+fmt
        pos,target,lens,aperture,focus=pose(fmt,1)
        ob=camera(name,pos,target,lens,aperture); ob.rotation_mode='QUATERNION'
        previous=None
        for frame in range(1,362):
            pos,target,lens,aperture,focus=pose(fmt,frame)
            ob.location=pos
            q=(target-pos).to_track_quat('-Z','Y')
            if previous and previous.dot(q)<0:q.negate()
            ob.rotation_quaternion=q;previous=q.copy()
            ob.data.lens=lens;ob.data.dof.aperture_fstop=aperture
            ob.data.dof.focus_distance=(focus-pos).length
            ob.keyframe_insert(data_path='location',frame=frame,group='Dolly track')
            ob.keyframe_insert(data_path='rotation_quaternion',frame=frame,group='Dolly track')
            ob.data.keyframe_insert(data_path='lens',frame=frame,group='Lens')
            ob.data.dof.keyframe_insert(data_path='focus_distance',frame=frame,group='Lens')
            ob.data.dof.keyframe_insert(data_path='aperture_fstop',frame=frame,group='Lens')
    return bpy.data.objects['Travel_Landscape'],bpy.data.objects['Travel_Portrait']
