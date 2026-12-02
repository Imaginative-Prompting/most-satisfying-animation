"""One uninterrupted measure. Frame 361 is the next frame 1."""
import os
from math import sqrt, pi, sin, exp
from functools import lru_cache
from contact import geometry, reference_eye, foot_position

FAR=reference_eye()
MOUTH=FAR+3.05
CASE_SHIFT=MOUTH-.735
CLOSED=.598+CASE_SHIFT
Y=-.16
LENGTH=2.06
FPS=30


def unit(x):
    return min(1.,max(0.,x))


def ease(s):
    s=unit(s)
    return s*s*s*(s*(s*6-15)+10)


def move(t,a,b):
    return ease((t-a)/(b-a))


def ring_angle(q):
    if q<237:
        return .28*move(q,226,236)
    if q<260:
        t=q-237
        return .28*exp(-t/4.4)*(sin(t*.55+.84)/sin(.84))
    t=q-260
    return .12*exp(-t/3.6)*sin(t*.74) if t<24 else 0.


@lru_cache(maxsize=2048)
def state(frame):
    q=(frame-309)%360
    measuring=os.environ.get('STROKE','measured')=='measured'
    first_span=.61 if measuring else .468
    if q<96:
        t=q/96
        if measuring:
            t+=.115*sin(pi*t)
        ext=first_span*ease(t)
    elif q<167:
        ext=first_span+(1-first_span)*move(q,100,167)
    elif q<237:
        ext=1-.070*move(q,206,237)
    elif q<260:
        u=(q-237)/23
        # The spring takes up inertia, then sends the small terminal across at speed.
        ext=.93*(1-(1.22*u-.22*(1-exp(-5.5*u))/(1-exp(-5.5))))
    else:
        ext=0
    eye=CLOSED+(FAR-CLOSED)*ext
    lift=.235*move(q,226,243)*(1-move(q,312,337))
    right_lift=.235*move(q,237,253)*(1-move(q,312,337))
    # The planted point lifts slightly higher while the released terminal runs
    # past it. At the low oblique stop lens this leaves visible air over the rail.
    # Hold the extra height as the brass folds. Lower both points on the one
    # return to the paper. The earlier two-stage descent is saved in step 79.
    right_lift+=.096*move(q,237,248)*(1-move(q,312,337))
    angle=ring_angle(q)
    if q<237:
        x=foot_position(eye,lift,right_lift,angle)
    else:
        free=CLOSED+(FAR-CLOSED)*.93
        start=foot_position(free,.235*move(237,226,243),0,ring_angle(237))
        home=foot_position(CLOSED,lift,right_lift,0)
        x=start+(home-start)*move(q,249,315)
    left,right,pivot=geometry(x,lift,right_lift)
    flick=sin(pi*unit((q-237)/23))*sin((q-237)*.42) if 237<q<260 else 0.
    # A few hundredths of a millimetre in the case after impact.
    buzz=exp(-(q-260)/3.)*sin((q-260)*1.63) if 260<q<279 else 0.
    return q,ext,eye,left,right,pivot,flick,buzz
