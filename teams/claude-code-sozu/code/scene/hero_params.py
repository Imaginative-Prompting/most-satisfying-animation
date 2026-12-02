"""Shared numbers for the sozu: geometry, cameras, and the motion's key times. Pure Python (no bpy)."""
import json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

FPS = 60
T_LOOP = 15.0
N_FRAMES = 900

# ---- geometry (metres) ----
PIVOT = (0.0, 0.0, 0.42)
X_MOUTH = 0.50        # lower lip tip, along the tube from the pivot
X_CUT_TOP = 0.335     # where the oblique cut meets the top of the tube
X_TAIL = -0.30
R_TUBE = 0.040
WALL = 0.006
R_IN = R_TUBE - WALL
TH_REST = 22.0        # mouth-up angle at rest, degrees
TH_TIP = -24.0        # mouth-down angle at full tip
POST_Y = 0.078
POST_TOP = 0.57
R_POST = 0.023
R_AXLE = 0.009
SPOUT_X = 0.385
SPOUT_LIP_Y = 0.035
SPOUT_POST_Y = 0.50
SPOUT_Z = 0.745       # height of the water leaving the lip
R_SPOUT = 0.017
R_SPOUT_POST = 0.030
STONE_X = -0.295
# the tail's lowest point at rest: where the stone's hollow is
STONE_TOP = PIVOT[2] + X_TAIL * math.sin(math.radians(TH_REST)) - R_TUBE / math.cos(math.radians(TH_REST)) + 0.004

# ---- cameras ----
# 16:9: near-profile, the tube a long diagonal, pond and reflection along the bottom. 9:16: more end-on, so the act
# is tall: maple above, spout, tube, pour, pond below; act between 25% and 78% of the height.
def _cam(tgt, dist, az_deg, el_deg):
    az, el = math.radians(az_deg), math.radians(el_deg)
    return (tgt[0] + dist * math.cos(el) * math.cos(az), tgt[1] - dist * math.cos(el) * math.sin(az),
            tgt[2] + dist * math.sin(el))


CAM16_TGT = (0.40, -0.02, 0.27)
CAM16_LENS = 60.0
CAM16_LOC = _cam(CAM16_TGT, 4.00, 58.0, 16.0)
CAM16_FSTOP = 2.8
CAM16_PUSH = 0.06
CAM916_TGT = (0.34, 0.08, 0.33)
CAM916_LENS = 85.0
CAM916_LOC = _cam(CAM916_TGT, 2.75, 40.0, 15.0)
CAM916_FSTOP = 2.8
CAM916_PUSH = 0.06
FOCUS_PT = (0.20, 0.0, 0.48)

# ---- water ----
G = 9.81
SPOUT_V = 0.20        # m/s, horizontal speed of the thread leaving the spout lip (toward -Y)
THREAD_R0 = 0.0072    # thread radius at the lip (about 33 mL/s: fills the pour volume in one loop)
POUR_VOLUME = 0.00048  # m^3 leaving the tube per cycle: what the thread delivers in 15 s

# ---- motion key times, loop seconds ----
# From audio/timing.json (g's sample-exact measurements of the public-domain recording; loop_s = rec_s - 0.41322).
# The recording hears the water LAND; it leaves the lip about 0.17 s earlier (the fall), so lip times lead by that.
#   heard: first spill 7.987 | surge 8.27-8.59 | lull 8.69-9.04 | main dump 9.08-9.67 | last rush 9.85-10.0
#   heard: TOK 10.000 (frame 600) | second knock 10.269 (frame 616)
FALL = 0.17
TIMES = dict(
    creep_start=6.92,   # the mouth starts to sink, very slowly
    spill=7.72,         # first water over the lip (heard landing at 7.987)
    full=8.90,          # full tip reached as the main dump starts
    gush_end=9.50,      # main dump over at the lip (heard to 9.667)
    tok=10.000,         # tail lands: frame 600
    bounce=10.269,      # second, smaller knock: frame 616
    bounce2=10.375,
    last_drop=11.60,    # the bead lets go of the lip: late, when the pour's rings have left the centre calm
)
# flow over the lip as (time, fraction of peak): two surges with a lull, as heard
FLOW_KEYS = [(7.72, 0.0), (7.82, 0.10), (8.04, 0.55), (8.38, 0.60), (8.54, 0.30), (8.80, 0.32), (8.95, 1.0),
             (9.42, 1.0), (9.56, 0.26), (9.66, 0.07), (9.73, 0.0)]


def load_times():
    return dict(TIMES)
