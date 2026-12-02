"""The dividers' sharpened point bears against the left wall of the punched eye."""
from math import cos, exp, pi, sin, sqrt
from mathutils import Vector
from pipeline.bearing import solve_foot, carrier_at_bearing

LENGTH=2.06
Y=-.16
EYE_HEIGHT=.107
PIN_X=.096
BEARING_X=-.072


def geometry(x,left_lift,right_lift):
    left=Vector((x,Y,left_lift))
    right=Vector((.77,-.414,right_lift))
    # The very small flat ground into the end of each needle rests on the page.
    for unused in range(3):
        chord=right-left
        across=chord.normalized()
        up=(Vector((0,0,1))-across*across.z).normalized()
        pivot=(left+right)*.5+up*sqrt(LENGTH**2-chord.length_squared*.25)
        left.z=left_lift+.0015*sqrt(max(0,1-((pivot.z-left.z)/LENGTH)**2))
        right.z=right_lift+.0015*sqrt(max(0,1-((pivot.z-right.z)/LENGTH)**2))
    return left,right,pivot


def ring_position(foot_x,lift,right_lift,angle):
    foot,datum,head=geometry(foot_x,lift,right_lift)
    z=EYE_HEIGHT+(PIN_X-BEARING_X)*sin(angle)
    dx=PIN_X+(BEARING_X-PIN_X)*cos(angle)
    if z<foot.z:
        return foot.x-dx
    return foot.x+(head.x-foot.x)*(z-foot.z)/(head.z-foot.z)-dx


def foot_position(eye,lift,right_lift,angle):
    # The point leans farther into the eye as the legs spread.
    lo,hi=eye-.38,eye+.08
    for unused in range(22):
        mid=(lo+hi)*.5
        if ring_position(mid,lift,right_lift,angle)<eye:lo=mid
        else:hi=mid
    return solve_foot(eye,(lo+hi)*.5,geometry,lift,right_lift,angle)

def reference_eye():
    foot,other,head=geometry(-2.28,0,0)
    return carrier_at_bearing(foot,head,0)
