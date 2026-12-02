"""Shared constants for "Sandcastles All the Way Down" — v3 (revision 2, 28 Nov 09:05).  OWNER: loop5-fable.
V3 IN SHORT: the nesting is STRAIGHT again (THETA = 0: no quarter-turn, so the camera has nothing to turn for); the
mold waits against the BACK wall and is filled over the pocket's back edge by a push along -Y; the mold is NOT
twisted (lift_twist is 0), it lifts straight; the times in EV moved.  The v2 text below is corrected where it
differed.  (v2 as delivered: delivered-v2/src/common.py.)
Read-only for everyone else (ask the lead for changes).  Pure python: importable inside Blender and outside it.

THE GEOMETRY IN ONE PARAGRAPH (v2: the spiral)
Every station (sculpture + its floor + its act) is built in the SAME local layout, in "level units", where the
sculpture is about 1 unit across.  Station k+1 is that layout scaled by 1/8 about the ORIGIN (0,0,0), not turned (v3).  A point p of the next level sits at  p/8  in this
station's frame (`to_parent`).  +Z is up; the floor of a station is at z = Z_FLOOR in its own units.

In a station's OWN frame:
  court      x in [-2.72, 2.72], y in [-2.40, 2.914]; its walls are the cut edge of the parent floor (0.80 high)
  sculpture  SCULPT_POS = (0, 1.4143): this station's mold lands here at s = 0
  mold wait  MOLD_WAIT_POS = (0, 2.3293): before that, the mold waited here against the BACK wall, opening up,
             rim flush with the parent floor, and was filled from above by the parent's brush
  pocket     x in [POCKET_X0, POCKET_X1] = [-0.34, 0.34], y in [POCKET_Y0, POCKET_Y1] = [-0.30, 0.3643]:
             the next station's court.  THE POUR EDGE is y = POCKET_BACK = POCKET_Y1 = 0.3643 (the side facing the
             sculpture, whose foot is at y = 0.914).  Just under it sits the next mold: NEXT_MOLD_POS =
             (0, 0.29116), rim top at z = Z_FLOOR.  The sand is pushed along -Y, toward the camera.
"""
import math, os, re, time

ROOT = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- scale + layout (level units)
SCALE = 8.0                      # each station is 1/8 of the one before
# v3: THETA = 0 (not turned) for camera A and for both proofs.  Camera B (chosen by the owner, 28 Nov 11:30) arcs 25
# degrees a station, so for the LOOP to close each level is turned by -25 degrees: set the environment variable
# LOOP_THETA_DEG=-25 (everything below follows: to_parent, the pocket's corners, the next mold, the pour edge).
THETA = math.radians(float(os.environ.get("LOOP_THETA_DEG", "0")))
N_STATIONS = 5
HM = 0.80                        # mold outer height
HS = 0.775                       # sculpture height (= mold cavity depth)
MOLD_WALL = 0.025                # mold shell thickness
R_SCULPT = 0.50                  # sculpture stays inside this radius of its centre
R_MOLD = 0.56                    # mold rim flange outer radius (max)
POCKET_DEPTH = HM / SCALE        # 0.1 : pocket is exactly one (small) mold deep
Z_FLOOR = POCKET_DEPTH * SCALE / (SCALE - 1.0)   # 0.114286 : floor height so that floor(k+1) = Z_FLOOR/8
COURT_HALF_W = 2.72              # own court: x in [-2.72, 2.72]
COURT_FRONT = 2.40               #            y in [-2.40, WALL_BACK]
WALL_BACK = 2.9142857
SCULPT_Y = 1.4142857
SCULPT_POS = (0.0, SCULPT_Y, Z_FLOOR)
WALL_H = Z_FLOOR * (SCALE - 1.0) # 0.80 : court wall height (top = the parent's floor)

# the pocket = the next court seen from here = court / 8
POCKET_X0, POCKET_X1 = -COURT_HALF_W / SCALE, COURT_HALF_W / SCALE    # -0.34, 0.34
POCKET_Y0, POCKET_Y1 = -COURT_FRONT / SCALE, WALL_BACK / SCALE        # -0.30, 0.364286
POCKET_BACK = POCKET_Y1          # 0.3643 : THE POUR EDGE (y), the pocket side that faces the sculpture
POCKET_FRONT = -POCKET_Y0        # 0.30 (pocket spans y in [-POCKET_FRONT, POCKET_BACK])
POCKET_HALF_W = max(-POCKET_X0, POCKET_X1)   # 0.34

# v3: a FUNNEL on the floor in front of the pour edge: two low brass rails forming a V that opens toward the sculpture
# and ends at the edge over the next mold's mouth.  Rail lines (this station's frame): from
# (+-FUNNEL_MOUTH, POCKET_BACK + 0.006 + FUNNEL_LEN) to (+-FUNNEL_THROAT, POCKET_BACK + 0.006).  Swept sand is squeezed
# down the V and leaves the floor only over the edge inside the throat.  (A kerb along the edge was tried 09:45:
# it read as a fence and hid the pour.)
FUNNEL_MOUTH = 0.17
FUNNEL_THROAT = 0.05
FUNNEL_LEN = 0.13
RAIL_H = 0.0                     # v3 as decided 11:20: NO rails or lines at all (0.022 and 0.010 read as bars, the
                                 # flush inlay 0.0012 as "antennas" and as invisible walls); the brush alone gathers,
                                 # the simulation's guide is soft and curved and is not drawn
RAIL_T = 0.006
KERB_H = 0.0                     # (the kerb that was tried; 0 = none)
KERB_T = 0.006
GATE_HALF = FUNNEL_THROAT

MOLD_WAIT_POS = (0.0, WALL_BACK - 0.585, Z_FLOOR)      # (0, 2.3293): mold base on the floor, opening UP
# travel of the flip (own frame): from the waiting spot to the sculpture spot; the mold rolls over about this axis
_dx, _dy = SCULPT_POS[0] - MOLD_WAIT_POS[0], SCULPT_POS[1] - MOLD_WAIT_POS[1]
FLIP_LEN = math.hypot(_dx, _dy)                                       # 0.915
FLIP_DIR = (_dx / FLIP_LEN, _dy / FLIP_LEN, 0.0)                      # (0, -1, 0)
# the NEXT (1/8) mold as seen from this station: where this station's swept sand has to go
# (THETA = 0: (0, 0.291161, 0.0142857); with a turned nesting it is turned with the pocket)
NEXT_MOLD_POS = ((math.cos(THETA) * MOLD_WAIT_POS[0] - math.sin(THETA) * MOLD_WAIT_POS[1]) / SCALE,
                 (math.sin(THETA) * MOLD_WAIT_POS[0] + math.cos(THETA) * MOLD_WAIT_POS[1]) / SCALE, Z_FLOOR / SCALE)
# THE SAND FRAME: this station's frame turned by -THETA about Z.  In it the pocket is axis-aligned whatever THETA
# is (x in POCKET_X0..X1, y in POCKET_Y0..Y1), the pour edge is y = POCKET_BACK and the next mold stands at
# NEXT_MOLD_SAND = (0, 0.291161).  The sand is simulated and drawn in this frame (build.py parents it to an empty
# turned by THETA); only the sculpture's place and facing in it depend on THETA: SCULPT_SAND_POS, SCULPT_SAND_YAW.
NEXT_MOLD_SAND = (MOLD_WAIT_POS[0] / SCALE, MOLD_WAIT_POS[1] / SCALE, Z_FLOOR / SCALE)
SCULPT_SAND_POS = (math.cos(-THETA) * SCULPT_POS[0] - math.sin(-THETA) * SCULPT_POS[1],
                   math.sin(-THETA) * SCULPT_POS[0] + math.cos(-THETA) * SCULPT_POS[1], Z_FLOOR)
SCULPT_SAND_YAW = -THETA         # the sculpture's own +X axis, as an angle in the sand frame


LAYOUT = os.environ.get("LOOP_LAYOUT", "")
LAYOUT_F = (-0.846, 0.2) if LAYOUT == "side" else (0.0, 0.0)   # the nesting's fixed point in a court's own frame
# Revision 4 (his note, 30 Nov 00:43: "one layer at a time ... literally just over to the left revealed by a slight
# camera turn"): LOOP_SIDE_F="x,y" moves the side set's fixed point, so the next court lies directly beside the
# sculpture.  The revision 4 court: LOOP_SIDE_F=-0.294,1.000 (pour edge 0.55 from the foot, next mold 1.13 from the
# sculpture's centre, the 16:9's own proportions).  Unset: the side set as delivered.
if LAYOUT == "side" and os.environ.get("LOOP_SIDE_F"):
    LAYOUT_F = tuple(float(v) for v in os.environ["LOOP_SIDE_F"].split(","))


def station_to_sand(p):
    c, s_ = math.cos(-THETA), math.sin(-THETA)
    x, y = p[0] - LAYOUT_F[0], p[1] - LAYOUT_F[1]
    return (c * x - s_ * y, s_ * x + c * y, p[2])


def sand_to_station(p):
    c, s_ = math.cos(THETA), math.sin(THETA)
    return (c * p[0] - s_ * p[1] + LAYOUT_F[0], s_ * p[0] + c * p[1] + LAYOUT_F[1], p[2])


def pocket_corners():
    """The pocket's four corners in this station's frame (the next court's corners, to_parent)."""
    return [to_parent(q)[:2] for q in ((-COURT_HALF_W, -COURT_FRONT, 0), (COURT_HALF_W, -COURT_FRONT, 0),
                                       (COURT_HALF_W, WALL_BACK, 0), (-COURT_HALF_W, WALL_BACK, 0))]
NEXT_MOLD_R_SAFE = 0.20 / SCALE  # sand must land within this radius of the next mold's centre (0.025)
BITS_R_MIN, BITS_R_MAX = 0.50, 0.90   # fallen bits come to rest in this ring round the sculpture centre


def to_parent(p):
    """A point of the next level (its own units) -> this station's frame (scaled 1/8 and turned about LAYOUT_F)."""
    c, s_ = math.cos(THETA), math.sin(THETA)
    x, y = p[0] - LAYOUT_F[0], p[1] - LAYOUT_F[1]
    return ((c * x - s_ * y) / SCALE + LAYOUT_F[0], (s_ * x + c * y) / SCALE + LAYOUT_F[1], p[2] / SCALE)


def from_parent(q):
    """Inverse of to_parent: a point in this station's frame -> the next level's own units."""
    c, s_ = math.cos(THETA), math.sin(THETA)
    x, y = q[0] - LAYOUT_F[0], q[1] - LAYOUT_F[1]
    return ((c * x + s_ * y) * SCALE + LAYOUT_F[0], (-s_ * x + c * y) * SCALE + LAYOUT_F[1], q[2] * SCALE)


def wait_local_to_level(l):
    """A point in a mold's LOCAL coordinates (as modelled: opening at z=0, closed top at z=HM, i.e. the sculpture's
    own coordinates) -> that mold's own level frame while it WAITS (upside down: rolled by pi about FLIP_DIR, its
    opening at z = Z_FLOOR + HM)."""
    d = FLIP_DIR
    dot = l[0] * d[0] + l[1] * d[1]
    return (MOLD_WAIT_POS[0] + 2.0 * dot * d[0] - l[0], MOLD_WAIT_POS[1] + 2.0 * dot * d[1] - l[1],
            Z_FLOOR + HM - l[2])


def next_mold_local_to_station(l):
    """A point in the NEXT mold's local (= next sculpture's own) coordinates -> THIS station's frame, while that
    mold waits to be filled.  Its cavity is local z from 0 (the mouth, at station z = Z_FLOOR) to HS (the bottom,
    0.0969 below).  The fill rises from local z = HS toward local z = 0."""
    return to_parent(wait_local_to_level(l))


# ---------------------------------------------------------------- stations
SCULPTURES = ["bucket castle", "starfish", "stepped pyramid", "fluted shell dome", "turtle-shell dome"]
FLOORS = ["polished white marble", "honed dark slate", "smoked oak herringbone parquet",
          "glazed ceramic checker tile", "cream terrazzo"]
FLOOR_KEYS = ["marble", "slate", "oak", "ceramic", "terrazzo"]

# ---------------------------------------------------------------- time
FPS = 30
T = 8.0                          # seconds per station (v2: was 7.0)
LOOP_SECONDS = T * N_STATIONS    # 40.0
SEG_FRAMES = int(round(T * FPS)) # 240 ; segment-local frame f = 0..239, s = f / FPS, Blender frame number = f
LOOP_FRAMES = SEG_FRAMES * N_STATIONS   # 1200

# station-local seconds s. s = 0 is the instant THIS station's mold lands upside down on THIS floor.
EV = dict(                       # v3
    land=0.00,                   # mold (full of sand, upside down) contacts the floor: THE placing sound
    settle_end=0.30,
    twist=(0.40, 0.40),          # v3: NO twist (kept so old code finds the key)
    lift0=0.45, lift_free=0.87, lift1=1.35,   # mold starts straight up / rim 0.10 up / rim clears the top
    mold_gone=1.95,              # lifted mold is out of frame
    fall=(1.50, 3.40),           # v3: fine sand lets go from the walls and edges, runs down, gathers at the foot
    crumbs0=1.50, crumbs1=3.40,  # (old names for the same window)
    sweep=(3.30, 5.10),          # v3: the brush gathers the drifts in front of the sculpture into one heap
    sweep1=(3.30, 4.15), sweep2=(4.25, 5.10),   # (old names: first and second gathering stroke)
    push=(5.05, 5.85),           # the heap is pushed along -Y to the pour edge (y = POCKET_BACK)
    pour=(5.45, 6.50),           # sand going over the edge into the next mold; its level rises
    flick=(6.20, 6.45),          # (old; optional) one short stroke for the last bit
    level=(6.55, 6.90),          # strike-off: one pass across the mound leaves the sand flush with the rim
    brush_gone=7.05,             # brush out of frame and hidden
    flip0=7.00, flip_up=7.15, flip_land=8.00,   # next mold rises out of the pocket, rolls over, lands (= next s=0)
)

TWIST_AMP = 0.0                  # v3: no twist
LIFT_STICK = 0.02                # the mold comes up this much while the sand still holds it (lift0 .. lift0+0.20)
LIFT_ACC = 1.6                   # then dz = LIFT_STICK + LIFT_ACC * (s - lift0 - 0.20)**2


def _smoothstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


def _smootherstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (6.0 * x - 15.0) + 10.0)


def lift_twist(s):
    """Yaw (radians, about the mold's own vertical axis) of THIS station's mold: twisted loose before the lift."""
    a, b = EV["twist"]
    if TWIST_AMP == 0.0 or s <= a or s >= b:
        return 0.0
    x = (s - a) / (b - a)
    return TWIST_AMP * math.sin(2.0 * math.pi * x) * (1.0 - 0.35 * x) * _smoothstep(x * 6.0) * _smoothstep((1.0 - x) * 6.0)


def lift_dz(s):
    """Height (level units) of THIS station's mold above its seated position: 0 until lift0, a 0.02 stick, then
    up and away.  The rim clears the sculpture's top (dz >= HM) at s ~ 1.75."""
    t0 = EV["lift0"]
    if s <= t0:
        return 0.0
    dz = LIFT_STICK * _smoothstep((s - t0) / 0.20)
    if s > t0 + 0.20:
        dz += LIFT_ACC * (s - t0 - 0.20) ** 2
    return dz


def timing_dict():
    return dict(fps=FPS, seconds_per_station=T, loop_seconds=LOOP_SECONDS, stations=[
        dict(index=k, t0=k * T, sculpture=SCULPTURES[k], floor=FLOORS[k], floor_key=FLOOR_KEYS[k])
        for k in range(N_STATIONS)], events=EV,
        note="v3 (revision 2: straight nesting, no twist, sand falls 1.5-3.4 s). v2 text:  Event times are seconds after each station's t0; 'land' at s=0 of station k is on "
             "FLOORS[k]; the twist, the fall of the sand and the sweeps of station k are on FLOORS[k]; the pour "
             "goes into the plastic mold of station k+1; 'flip_land' of station k is the 'land' of station k+1. "
             "There are no pats any more.")


# ---------------------------------------------------------------- timelapse steps
def save_step(desc, who="fable"):
    """Call INSIDE Blender whenever the scene changed in a way worth seeing. Saves a numbered copy of the open
    scene to timelapse/steps/NNNN-<slug>.blend (number picked atomically, so all four sessions can call it) and
    appends 'NNNN | clock | who | desc' to timelapse/steps.md. Returns the path."""
    import bpy
    d = os.path.join(ROOT, "timelapse", "steps")
    os.makedirs(d, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", desc.lower()).strip("-")[:48]
    while True:
        nums = [int(m.group(1)) for f in os.listdir(d) if (m := re.match(r"(\d{4})-", f))]
        n = max(nums, default=0) + 1
        path = os.path.join(d, f"{n:04d}-{slug}.blend")
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            continue
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, compress=True)
    with open(os.path.join(ROOT, "timelapse", "steps.md"), "a") as fh:
        fh.write(f"{n:04d} | {time.strftime('%H:%M:%S')} | {who} | {desc}\n")
    return path



# ---------------------------------------------------------------- the 9:16's own set (LOOP_LAYOUT=side)
# Revision 3 notes, note 3 (the director, 29 Nov 15:52): the next court lies BESIDE the sculpture, to its left, so the
# narrow frame hides it until the sweep heads there; the loss stays on the lens's side.  The court, its walls and its
# dressing are as delivered; the sculpture stands at (1.1, 1.0), the mold waits against the RIGHT wall at the
# sculpture's depth (the pocket's right edge is the pour edge), and the nesting's fixed point is LAYOUT_F: the next
# court is this court scaled 1/8 and turned THETA about it.  Foot to pour edge about 1.0, flip 1.035.
if LAYOUT == "side":
    SCULPT_Y = 1.0
    SCULPT_POS = (1.1, SCULPT_Y, Z_FLOOR)
    MOLD_WAIT_POS = (COURT_HALF_W - 0.585, SCULPT_Y, Z_FLOOR)
    _dx, _dy = SCULPT_POS[0] - MOLD_WAIT_POS[0], SCULPT_POS[1] - MOLD_WAIT_POS[1]
    FLIP_LEN = math.hypot(_dx, _dy)
    FLIP_DIR = (_dx / FLIP_LEN, _dy / FLIP_LEN, 0.0)
    # the pocket in the SAND frame (the station frame moved by -LAYOUT_F and turned by -THETA): axis-aligned
    POCKET_X0, POCKET_X1 = (-COURT_HALF_W - LAYOUT_F[0]) / SCALE, (COURT_HALF_W - LAYOUT_F[0]) / SCALE
    POCKET_Y0, POCKET_Y1 = (-COURT_FRONT - LAYOUT_F[1]) / SCALE, (WALL_BACK - LAYOUT_F[1]) / SCALE
    POCKET_HALF_W = max(-POCKET_X0, POCKET_X1)
    POUR_EDGE_X = POCKET_X1          # side: the pour edge is the pocket's +X side (sand frame)
    NEXT_MOLD_POS = to_parent(MOLD_WAIT_POS)
    NEXT_MOLD_SAND = station_to_sand(NEXT_MOLD_POS)
    SCULPT_SAND_POS = station_to_sand(SCULPT_POS)



# ---------------------------------------------------------------- the LIP frame: where the sand drawing works
# build.py draws the swept body, its curtain and its spray in a frame in which the pour edge is a straight row
# y = LIP_BACK (the sculpture's side above it) and the next mold's mouth is at NEXT_MOLD_LIP: station = LIP_ORIGIN +
# R(LIP_ANGLE) * lip.  As delivered (and in the 16:9 set) that is the pocket's own frame (THETA about the origin).  In
# the 9:16 side set the pour edge is the pocket's +X side, so the lip frame is the pocket's turned a further -90 deg
# about the fixed point: the same drawing code, unchanged.
LIP_ANGLE, LIP_ORIGIN, LIP_BACK, NEXT_MOLD_LIP = THETA, (0.0, 0.0), POCKET_BACK, NEXT_MOLD_SAND
if LAYOUT == "side":
    LIP_ANGLE = THETA - math.pi / 2.0
    LIP_ORIGIN = LAYOUT_F
    LIP_BACK = POCKET_X1
    NEXT_MOLD_LIP = (-NEXT_MOLD_SAND[1], NEXT_MOLD_SAND[0], NEXT_MOLD_SAND[2])

if __name__ == "__main__":
    import json, sys
    if "--timing" in sys.argv:
        print(json.dumps(timing_dict(), indent=1))
    else:
        for k, v in sorted(globals().items()):
            if k.isupper() and not k.startswith("_"):
                print(k, "=", v)
