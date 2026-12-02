"""Assemble one 8-second segment of "Sandcastles All the Way Down" (v2, the revision) and optionally render it.
OWNER: loop5-fable.   (v1's builder is kept as build_v1.py.)

  blender -b -P build.py -- --seg 0 --shape 16x9 --still 66 --out x.png
  blender -b -P build.py -- --seg 2 --save scratch/t/seg2.blend            (build only, no GPU)
  blender -b -P build.py -- --load scratch/t/seg2.blend --seg 2 --shape 9x16 --frames 0 239 --tag final
  blender -b -P build.py -- --seg 0 --probe                                 (camera table, no GPU)

THE SPIRAL.  Level j is the station layout scaled 8**-j and turned j*90 degrees about Z (common.py).  Segment k shows
station k at level 0.  Everything hangs from ROOT, which over the segment scales x8 and turns -90 degrees, so that at
frame 240 level 1 sits exactly where level 0 sat at frame 0: "render space" is the camera's own space, in which the
camera path, the focus, the sun and the haze are periodic.  The camera is designed in the STATION frame (CAM_KEYS:
where it is, what it looks at) and converted.
"""
import bpy, sys, os, math, argparse, importlib, time, re
import numpy as np
from mathutils import Vector, Quaternion, Matrix

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import common as C
import floors

T0 = time.time()
PI = math.pi
NF = C.SEG_FRAMES
FR = range(-3, NF + 4)        # keyed frames: a little beyond both ends, for motion blur across the loop point


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--seg", type=int, default=0)
    p.add_argument("--shape", default="16x9")
    p.add_argument("--still", type=float, default=None, help="segment-local frame to render as a still")
    p.add_argument("--frames", type=int, nargs="+", default=None, help="a b [step]")
    p.add_argument("--out", default=None)
    p.add_argument("--tag", default="test")
    p.add_argument("--res", type=int, default=100)
    p.add_argument("--samples", type=int, default=None)
    p.add_argument("--step", default=None, help="save a timelapse step with this description")
    p.add_argument("--sandtag", default=None, help="sim cache tag to use instead of cache/sand_K_latest.txt")
    p.add_argument("--grains", default=None, help="revision 3: draw the grain solve cache/sandg_K_<tag>.* (every grain "
                   "stays) instead of the height field and its spray")
    p.add_argument("--carrytag", default=None, help="revision 3: the tag of the PREVIOUS station's grain cache for "
                   "carry_resting (default: --grains)")
    p.add_argument("--bodytag", default=None, help="revision 3, engulf line: with --grains, ALSO draw the body "
                   "cache/sandf_K_<bodytag>.* (the heap that grows by engulfing grains; its brush and fill too); "
                   "--sandtag stays the delivered cache the castle's wall track is drawn from")
    p.add_argument("--save", default=None)
    p.add_argument("--load", default=None, help="render a saved segment .blend instead of building")
    p.add_argument("--nosand", action="store_true")
    p.add_argument("--noprops", action="store_true")
    p.add_argument("--mblur", type=int, default=1)
    p.add_argument("--resume", action="store_true", help="skip frames that already exist")
    p.add_argument("--levels", type=int, nargs=2, default=[-3, 4])
    p.add_argument("--probe", action="store_true", help="print the camera table for both shapes; no render")
    p.add_argument("--centres", default=None, help="write per-frame screen centres of the action to this json")
    p.add_argument("--fog", type=float, default=None)
    p.add_argument("--set", nargs="*", default=[], help="overrides: sun_left=55 elev=23 fstop=2 lens=26 ee.x=y")
    return p.parse_args(argv)


A = parse()
LEVELS = list(range(A.levels[0], A.levels[1] + 1))

# ------------------------------------------------------------------ look
# look C of three tried at 04:48 (A: v1's cooler sun and sky; B: warmer; C: lower, further to the side, warm haze)
LOOK = dict(elev=26.0, sun_left=115.0, sun=13.0, col="#FFBE7A", sky=0.10, skysat=0.6, angle=2.2,
            warm="1.2,0.95,0.72", view="AgX", look="AgX - Medium High Contrast", exposure=0.0, fog=0.0064)
EEV = {}

# ------------------------------------------------------------------ the camera (v3: revision 2)
# The owner: "the camera is way over done now and just makes me feel nauseous how much it moves".  So: ONE slow push,
# nothing else.  In render space the lens does not move or turn at all; the world (ROOT) grows x8 a station about the
# origin, so in the station's own frame the lens travels a straight line toward the origin with its heading and
# pitch fixed and the horizon level.  The only thing designed is HOW FAST: the zoom exponent u(s) (render scale
# 8**u), slow while the mold lifts, the sand runs down and the mound is struck, faster while the lens follows the
# heap to the edge.  The same on every station.
S_ = C.SCULPT_POS
CUP = (C.NEXT_MOLD_POS[0], C.NEXT_MOLD_POS[1], C.Z_FLOOR)       # centre of the next mold's mouth
# rate against the mean (8x in 8 s): 0.5 while the mold lands and lifts, 0.4 while the sand runs down, 2.0 following
# the heap to the edge, 0.6 on the fill and the strike, 1.45 with the flip, easing to 0.5 for the landing
U_KEYS = [(0.00, 0.000), (1.40, 0.0875), (3.40, 0.180), (3.95, 0.265), (4.75, 0.482), (5.50, 0.6845), (6.00, 0.7658),
          (6.90, 0.8333), (7.60, 0.9602), (8.00, 1.000)]
# focus: a point in the STATION frame at s (it is carried into render space by 8**u); the key at s = T is made from
# the first one (the next sculpture's front)
FOCUS_KEYS = [(0.00, (0.0, 1.00, 0.50)), (3.20, (0.0, 0.95, 0.35)), (4.40, (0.0, 0.72, 0.16)),
              (5.50, (0.0, 0.40, 0.13)), (6.90, CUP), (7.40, (0.0, 0.26, 0.15))]
# (on a turned nesting the mouth is not on the sculpture's line: the focus drifts over to it as it comes down)
FOCUS_KEYS = [(t_, p_ if p_ is CUP else (CUP[0] * min(1.0, max(0.0, (1.0 - p_[1]) / (1.0 - CUP[1]))), p_[1], p_[2]))
              for t_, p_ in FOCUS_KEYS]
if C.LAYOUT == "side":
    # the 9:16's own set: little zoom while the sand falls and gathers at the foot, the dive while the heap is carried
    # sideways to the pour edge (so the heap holds near the frame's centre), held through the pour and the fill
    U_KEYS = [(0.00, 0.000), (1.40, 0.015), (3.40, 0.030), (4.25, 0.045), (4.80, 0.220), (5.35, 0.500),
              (5.85, 0.720), (6.40, 0.770), (6.90, 0.800), (7.60, 0.930), (8.00, 1.000)]
    # the lens: aimed at the sculpture's middle (render space is about the fixed point), nearer than the Short's
    SIDE_AIM = (C.SCULPT_POS[0] - C.LAYOUT_F[0] - 0.05, C.SCULPT_POS[1] - C.LAYOUT_F[1] - 0.10, 0.45)
    # the stand-in heap's line: from the foot on the lens's side to just short of the pour edge
    SIDE_HEAP = ((C.SCULPT_POS[0] - 0.40, C.SCULPT_POS[1] - 0.45), (C.NEXT_MOLD_POS[0] + 0.17, C.NEXT_MOLD_POS[1] + 0.07))
    _S = C.SCULPT_POS
    CUP = (C.NEXT_MOLD_POS[0], C.NEXT_MOLD_POS[1], C.Z_FLOOR)
    FOCUS_KEYS = [(0.00, (_S[0], _S[1] - 0.40, 0.50)), (3.20, (_S[0] - 0.15, _S[1] - 0.45, 0.35)),
                  (4.40, (0.45, 0.50, 0.16)), (5.50, (-0.30, 0.20, 0.13)), (6.90, CUP),
                  (7.40, tuple(0.5 * (a + b) for a, b in zip(CUP, C.to_parent((_S[0], _S[1] - 0.40, 0.50)))))]
    if os.environ.get("LOOP_SIDE_F"):
        # revision 4: the next court beside the sculpture (common.LOOP_SIDE_F): the focus follows the heap from the
        # foot on the court's side straight to the next mold's mouth
        _foot = (_S[0] - 0.45, _S[1] - 0.08, 0.16)
        FOCUS_KEYS = [(0.00, (_S[0], _S[1] - 0.40, 0.50)), (3.20, (_S[0] - 0.15, _S[1] - 0.45, 0.35)),
                      (4.40, _foot), (5.50, tuple(0.5 * (a + b) for a, b in zip(_foot, CUP))), (6.90, CUP),
                      (7.40, tuple(0.5 * (a + b) for a, b in zip(CUP, C.to_parent((_S[0], _S[1] - 0.40, 0.50)))))]
SHAPES = {
    # aim: the render-space point the lens looks at; az: degrees round from the front (-Y) toward +X; el: degrees
    # above the horizon as seen from the aim; dist: render-space distance from the aim
    # (14:35: the lens starts closer and aims higher: the castle is 44 % of the frame's height as the mold clears (it was
    # 38 % by the same measure and the collapsing tooth 16 px on an upright phone); the pocket is below the frame at
    # that moment and whole in it by the push)
    "16x9": dict(lens=42.0, fstop=4.0, aim=(0.0, 1.45, 0.64), az=35.0, el=27.0, dist=3.7),
    "9x16": dict(lens=42.0, fstop=4.0, aim=(-0.21, 1.15, 0.50), az=12.0, el=29.0, dist=4.5),   # x -0.16: with the arc the flipping mold left the Short's frame on the left
}


def _overrides():
    for kv in A.set:
        k, v = kv.split("=", 1)
        val = float(v) if re.match(r"^-?[0-9.]+$", v) else v.replace("_", ",") if k == "warm" else v
        if k.startswith("ee."):
            EEV[k[3:]] = (int(val) if isinstance(val, float) and val.is_integer() else val) \
                if not isinstance(val, str) else (val == "True" if val in ("True", "False") else val)
        elif k in ("lens", "fstop", "az", "el", "dist"):
            SHAPES[A.shape][k] = val
        elif k == "aim":
            SHAPES[A.shape][k] = tuple(float(x) for x in str(v).split("_"))
        else:
            LOOK[k] = val
    if A.fog is not None:
        LOOK["fog"] = A.fog


# ------------------------------------------------------------------ small maths
def sm(x):
    return C._smoothstep(x)


def sm2(x):
    return C._smootherstep(x)


def rz(p, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (c * p[0] - s * p[1], s * p[0] + c * p[1], p[2])


def pchip(xk, yk):
    """Monotone cubic (Fritsch-Carlson) through the keys; returns f(x)."""
    xk = np.asarray(xk, float)
    yk = np.asarray(yk, float)
    h = np.diff(xk)
    d = np.diff(yk) / h
    m = np.zeros_like(yk)
    for i in range(1, len(xk) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0], m[-1] = d[0], d[-1]

    def f(x):
        i = int(np.clip(np.searchsorted(xk, x, side="right") - 1, 0, len(xk) - 2))
        t = (x - xk[i]) / h[i]
        h00, h10 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t
        h01, h11 = -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
        return float(h00 * yk[i] + h10 * h[i] * m[i] + h01 * yk[i + 1] + h11 * h[i] * m[i + 1])
    return f


def periodic(sk, yk, inc=0.0):
    """Keys on [0, T] with y(T) = y(0) + inc; continued both ways so the curve is smooth across the loop point."""
    sk, yk = list(sk), list(yk)
    xs = [sk[-3] - C.T, sk[-2] - C.T] + sk + [sk[1] + C.T, sk[2] + C.T]
    ys = [yk[-3] - inc, yk[-2] - inc] + yk + [yk[1] + inc, yk[2] + inc]
    return pchip(xs, ys)


class CamPath:
    """The camera for one shape (v3): fixed in render space; the world scales by 8**u(s)."""

    def __init__(self, shape, seg=None):
        sh = SHAPES[shape]
        uk = U_KEYS
        if C.LAYOUT and LOOK.get("side_ukeys"):
            # revision 4 (--set side_ukeys=t:u,t:u,...; 0:0 and 8:1 implied): the side set's zoom timing.  ROOT is
            # one for both lenses, so a side scene's 16:9 lens follows it too (the side scenes render only the 9:16)
            uk = [(0.0, 0.0)] + [tuple(float(v) for v in kv.split(":")) for kv in str(LOOK["side_ukeys"]).split(",")] \
                + [(C.T, 1.0)]
        self.f_u = periodic([k[0] for k in uk], [k[1] for k in uk], 1.0)
        az, el = math.radians(float(sh["az"])), math.radians(float(sh["el"]))
        aim = Vector(sh["aim"])
        if C.LAYOUT and shape == "9x16":
            aim = Vector(SIDE_AIM) + Vector((float(LOOK.get("side_dx", 0.0)), float(LOOK.get("side_dy", 0.0)),
                                             float(LOOK.get("side_dz", 0.0))))
            sh = dict(sh, dist=float(LOOK.get("side_dist", 3.6)))
        self.pos = aim + float(sh["dist"]) * Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el),
                                                     math.sin(el)))
        d = aim - self.pos
        self.yaw0 = math.atan2(d.y, d.x)
        self.pit = math.atan2(d.z, math.hypot(d.x, d.y))
        fk = list(FOCUS_KEYS) + [(C.T, C.to_parent(FOCUS_KEYS[0][1]))]
        sk = [k[0] for k in fk]
        arc = arc_rad()
        _F = (C.LAYOUT_F[0], C.LAYOUT_F[1], 0.0) if C.LAYOUT else (0.0, 0.0, 0.0)
        fr = [[c * C.SCALE ** self.f_u(k[0]) for c in rz(tuple(a - b for a, b in zip(k[1], _F)), arc * self.f_u(k[0]))]
              for k in fk]
        self.f_f = [periodic(sk, [p[i] for p in fr], 0.0) for i in range(3)]
        self.sk = [k[0] for k in U_KEYS]
        # revision 4 (--set side_turn=<deg>|auto, 9:16 side set only): the lens turns LEFT (positive yaw) as the sweep
        # heads to the court beside the sculpture, holds through the pour and the fill, and turns back during the
        # dive, so at s = T it looks where it looked at s = 0 (the next sculpture's place): the loop holds.
        self.f_turn = None
        if C.LAYOUT and shape == "9x16" and LOOK.get("side_turn") is not None:
            t1, t2, t3, t4 = (float(LOOK.get(k_, d_)) for k_, d_ in (("turn_t1", 4.20), ("turn_t2", 5.30),
                                                                    ("turn_t3", 6.90), ("turn_t4", 7.90)))
            a_ = LOOK.get("side_turn")
            if str(a_) == "auto":
                # face the next mold's mouth at the middle of the pour (s = turn_tc)
                tc = float(LOOK.get("turn_tc", 5.90))
                sig, ang = self.root(tc)
                m = rz(tuple(a - b for a, b in zip(CUP, _F)), ang)
                m = Vector(m) * sig
                d_ = m - self.pos
                a_ = math.degrees(math.atan2(d_.y, d_.x) - self.yaw0)
                a_ = (a_ + 180.0) % 360.0 - 180.0
            a_ = math.radians(float(a_))
            self.turn_deg = math.degrees(a_)
            self.f_turn = periodic([0.0, t1, t2, t3, t4, C.T], [0.0, 0.0, a_, a_, 0.0, 0.0], 0.0)
            print(f"[build] side turn: {self.turn_deg:.1f} deg left over s {t1}-{t2}, held to {t3}, back by {t4}")

    def root(self, s):
        """(scale, rotation about Z) of ROOT at s.  Camera A: no rotation.  Camera B (--set arc=25): the world turns
        by arc degrees over the station, tied to the push, so the lens arcs slowly round the origin and never
        reverses.  (For the loop to close with an arc the nesting itself must be turned by the same angle per level
        - common.THETA; the one-station proof of camera B arcs over the straight layout.)"""
        u = self.f_u(s if LOOK.get("freezecam") is None else float(LOOK["freezecam"]) / C.FPS)
        return C.SCALE ** u, arc_rad() * u

    def cam(self, s):
        """render-space position, yaw, pitch and focus point of the camera at s."""
        yaw = self.yaw0 + (float(self.f_turn(s)) if self.f_turn is not None else 0.0)
        return self.pos.copy(), yaw, self.pit, Vector([f(s) for f in self.f_f])

    def station(self, s):
        """station-frame position and heading (for the shot cards and the probe)."""
        sig, ang = self.root(s)
        return Vector(rz(self.pos / sig, -ang)), self.yaw0 + (float(self.f_turn(s)) if self.f_turn is not None else 0.0) - ang, self.pit


# ------------------------------------------------------------------ helpers
def arc_rad():
    """ROOT's turn over one station.  --set arc=<deg> says it (the one-station proofs: 25 over the straight layout);
    without it, the turn that closes the loop on the nesting as built: -common.THETA (0 on the straight layout)."""
    a = LOOK.get("arc")
    return math.radians(float(a)) if a is not None else -C.THETA


def fcurves_of(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    out = []
    try:
        for layer in act.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out.extend(cb.fcurves)
    except Exception:
        out = list(getattr(act, "fcurves", []))
    return out


def set_interp(idb, mode="LINEAR", only=None):
    """only: restrict to fcurves whose data_path is in this tuple (so a visibility switch never steps a motion)."""
    for fc in fcurves_of(idb):
        if only is not None and fc.data_path not in only:
            continue
        for kp in fc.keyframe_points:
            kp.interpolation = mode


def key_vis(ob, spans, children=True):
    """Visible only inside the given [(s_on, s_off), ...] (seconds). Keyed on hide_render + hide_viewport."""
    obs = [ob] + (list(ob.children_recursive) if children else [])
    for o in obs:
        prev = None
        for f in FR:
            s = f / C.FPS
            vis = any(a <= s < b for a, b in spans)
            if vis != prev or f == FR[-1]:
                o.hide_render = not vis
                o.hide_viewport = not vis
                o.keyframe_insert("hide_render", frame=f)
                o.keyframe_insert("hide_viewport", frame=f)
                prev = vis
        set_interp(o, "CONSTANT", only=("hide_render", "hide_viewport"))


SHADOW_MAX_SCALE = 256.0


def key_shadow(obs, j, path):
    """A thing casts shadows only while its render scale (8**(u - j)) is <= SHADOW_MAX_SCALE.  Decided by scale, not
    by level, so that what casts at frame 240 is exactly what casts at frame 0 one level up (the loop point), and
    the giant far levels never enter the shadow maps.  Done with a driver on each object (frame < N): keyframes
    would land in actions that the copies of the dressing share."""
    states = [C.SCALE ** (path.f_u(f / C.FPS) - j) <= SHADOW_MAX_SCALE for f in FR]
    if all(states):
        return
    f_off = next(f for f, on in zip(FR, states) if not on)
    for o in obs:
        if not states[0]:
            o.visible_shadow = False
            continue
        fc = o.driver_add("visible_shadow")
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = f"frame < {f_off}"


# revision 4 (the channel's owner, 30 Nov 01:54, option (a)): each world's building front along its back wall kept low
LOW_FRONTS = ("BW_cabana_0", "BW_cabana_1", "BW_cabana_2", "BW_cabana_3", "BW_cabana_4", "BW_cabana_5", "BW_windbreak",
              "RD_arcade", "RD_arcade_dado", "RD_arcade_L", "RD_arcade_R", "RD_arcade_L_dado", "RD_arcade_R_dado",
              "RD_landing_panel", "RD_LanternBeam", "TC_far_wall", "GS_far_wall", "GD_veranda", "GD_veranda_L",
              "GD_veranda_R", "GD_landing_panel")
LOW_LEANING = ("BW_Surfboards_Root", "RD_RugStanding_Root")     # stand against the front: lowered with it
LOW_HANGING = ("RD_Lantern_1", "RD_Lantern_2", "RD_Lantern_3")  # hang from the beam: each scaled whole about its hook


def lower_fronts(fac):
    """--set lowwing=<fac>: each world's building front along the back wall kept at fac of its height above the floor,
    so the court's own wall (the step under the pour edge, seen from the world before) shows above it, dark and
    polished.  In each dressing's own frame and at every level alike, so the hand-offs hold.  The fronts and what
    stands against them are scaled in height about the floor; what hangs (the Riad's lanterns) is scaled whole about
    its hook, which comes down with its beam."""
    z0 = C.Z_FLOOR
    Sz = np.eye(4); Sz[2, 2] = fac; Sz[2, 3] = z0 * (1.0 - fac)
    bpy.context.view_layer.update()         # the dressings were just made and parented: their world matrices first

    def base(o):
        return o.name.split(".")[0]

    def apply(o, R, S):
        """S (4x4, in the dressing's frame) applied to o's vertices; returns (old top, new top) in that frame"""
        M = np.array(R.matrix_world.inverted() @ o.matrix_world)
        me = o.data
        if me.users > 1:
            me = me.copy(); o.data = me
        co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
        P = np.c_[co.reshape(-1, 3).astype(np.float64), np.ones(len(me.vertices))] @ M.T        # in the dressing frame
        Q = P @ S.T
        me.vertices.foreach_set("co", (Q @ np.linalg.inv(M).T)[:, :3].astype(np.float32).ravel()); me.update()
        return float(P[:, 2].max()), float(Q[:, 2].max()), float(Q[:, 2].min())

    n = {"front": 0, "leaning": 0, "hanging": 0}
    tops, low = {}, {}
    for R in [o for o in bpy.data.objects if o.name.startswith("dressing_")]:
        Ri = R.matrix_world.inverted()
        hooks = {base(h): np.array(Ri @ h.matrix_world.translation) for h in R.children_recursive if base(h) in LOW_HANGING}
        for o in R.children_recursive:
            if o.type != "MESH":
                continue
            b = base(o)
            anc, a = [], o.parent
            while a is not None and a is not R:
                anc.append(base(a)); a = a.parent
            if b in LOW_FRONTS or any(x in LOW_LEANING for x in anc):
                t0, t1, _ = apply(o, R, Sz); n["front" if b in LOW_FRONTS else "leaning"] += 1
                if b in LOW_FRONTS:
                    tops.setdefault(b, set()).add((round(t0, 3), round(t1, 3)))
                continue
            h = next((h for h in hooks if b.startswith(h + "_") or h in anc), None)
            if h is not None:
                hk = hooks[h]
                S = np.eye(4) * fac; S[3, 3] = 1.0
                S[:3, 3] = np.array([hk[0], hk[1], z0 + (hk[2] - z0) * fac]) - fac * hk
                _, t1, b1 = apply(o, R, S); n["hanging"] += 1
                low[h] = (round(b1, 3), round(t1, 3))
    print(f"[build] low fronts at {fac:.2f} of their height above the floor {z0:.3f}: {n['front']} front meshes, "
          f"{n['leaning']} standing against them, {n['hanging']} hanging")
    print("[build] low fronts, top before -> after (every level): " +
          ", ".join(f"{k} {'/'.join(f'{x:.3f}->{y:.3f}' for x, y in sorted(v))}" for k, v in sorted(tops.items())))
    if low:
        print("[build] low fronts, the lanterns now hang (z min, max): " + ", ".join(f"{k} {v}" for k, v in sorted(low.items())))


def dup_hierarchy(root):
    """Duplicate an object and all its descendants (shared mesh data and actions), keeping the hierarchy."""
    m = {}
    for o in [root] + list(root.children_recursive):
        c = o.copy()
        bpy.context.scene.collection.objects.link(c)
        m[o] = c
    for o, c in m.items():
        if o is not root and o.parent in m:
            c.parent = m[o.parent]
            c.matrix_parent_inverse = o.matrix_parent_inverse.copy()
    return m[root]


def empty(name, parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.2
    bpy.context.scene.collection.objects.link(e)
    if parent:
        e.parent = parent
    return e


def _try(modname):
    try:
        return importlib.import_module(modname)
    except Exception as e:
        print(f"[build] {modname} not available: {e!r}")
        return None


sculpt = _try("sculpt")
props = None if A.noprops else _try("props")
sand = None          # v3: the grain module (sand.py) is not used; see loose_sand()

_tmpl = {}


def template(kind, st):
    """One template object per (kind, station); instances share its mesh."""
    key = (kind, st)
    if key in _tmpl:
        return _tmpl[key]
    ob = sculpt.make_sculpture(st) if kind == "sculpture" else sculpt.make_mold(st)
    ob.name = f"TMPL_{kind}_{st}"
    ob.hide_render = True
    ob.hide_viewport = True
    ob.location = (0, 0, -1000)
    _tmpl[key] = ob
    return ob


def instance(kind, st, name, parent):
    t = template(kind, st)
    ob = t.copy()
    ob.name = name
    ob.hide_render = False
    ob.hide_viewport = False
    ob.location = (0, 0, 0)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    return ob


# ------------------------------------------------------------------ choreography of the molds (own level units)
TILT = math.radians(0.9)      # the mold touches down one edge first, then rocks flat
FD = Vector(C.FLIP_DIR)
ZAX = Vector((0, 0, 1))


def lift_pose(s):
    """This station's mold (level 0): just landed over the sculpture at s=0 (edge first), rocks flat, is twisted
    loose, then lifted straight up and away."""
    x, y, z = C.SCULPT_POS
    E = C.EV
    dz = C.lift_dz(s)
    tilt = 0.0
    # (18:10, revision 2: the landing and its rock are over BEFORE s = 0, see flip_pose: the mold stands still here)
    # v3: no twist and no wobble: until it is clear of the sculpture the mold moves exactly as the sculpture does
    # (the landing rock, sculpture_pose), then it goes straight up
    q = Quaternion(FD, tilt)
    return (x, y, z + dz), q


def flip_pose(s):
    """A mold in its own level's units: waits opening-up against the right wall, rises, rolls over about its line
    of travel (its open, sand-filled face passes the lens), comes down on the sculpture spot and touches at s = T
    (== lift_pose(0))."""
    E = C.EV
    wx, wy, zf = C.MOLD_WAIT_POS
    sx, sy = C.SCULPT_POS[0], C.SCULPT_POS[1]
    if s <= E["flip0"]:
        return (wx, wy, zf + C.HM), Quaternion(FD, PI)
    p = min(1.0, (s - E["flip0"]) / (E["flip_land"] - E["flip0"]))
    a = sm2((p - 0.02) / 0.60)
    roll = PI * (1.0 - sm2((p - 0.14) / 0.60))
    lift = 0.22 * sm(p / 0.25)
    zo = lambda p_: (C.HM + 0.22 * sm(p_ / 0.25)) * (1.0 - 0.965 * sm2((p_ - 0.30) / 0.50))
    if p <= 0.70:                     # exactly as it was: these frames are unchanged
        tilt = 0.0
        z = zo(p)                     # v3: it comes down sooner, so its top stays inside the 16:9 frame
    else:
        # The landing (the director on the rough loop, 18:05: the placing sound came 8 frames after the eye saw the
        # mold stop, because it hovered 3.5 % up from f234 and touched only at s = T).  Now it comes straight down
        # from where it is at p = 0.70, slowing to half its speed, touches one edge first (TILT) on a definite
        # frame (about f233), rocks flat within five frames and stands still through the loop point until the lift.
        z70 = zo(0.70)
        v70 = (z70 - zo(0.699)) / 0.001                     # < 0
        tc = -z70 / (0.75 * v70)
        t = p - 0.70
        if t <= tc:
            z = z70 + v70 * t * (1.0 - 0.25 * t / tc)
            tilt = TILT * sm(t / tc)
        else:
            z = 0.0
            q = (t - tc) / ((5.0 / C.FPS) / (E["flip_land"] - E["flip0"]))
            tilt = TILT * (1 - q) ** 2 * math.cos(q * PI * 1.5) if q < 1.0 else 0.0
    z += C.R_MOLD * abs(math.sin(tilt))
    return (wx + (sx - wx) * a, wy + (sy - wy) * a, zf + z), Quaternion(FD, roll + tilt)


def mold_pose(s):
    """Level 0's mold over the whole (extended) segment: still arriving (the end of its flip) before s = 0."""
    return flip_pose(C.T + s) if s < 0 else lift_pose(s)


def next_mold_pose(s):
    """Level 1's mold: waits, flips, and after s = T is the next station's landed mold."""
    return flip_pose(s) if s <= C.T else lift_pose(s - C.T)


def sculpture_pose(s):
    """Level 0's sculpture: packed in its mold until the mold has settled (it arrives and rocks with it), then
    it stands."""
    if s < 0:
        return flip_pose(C.T + s)
    return C.SCULPT_POS, Quaternion()      # (the rock is over before s = 0: flip_pose)


def bake(ob, fn):
    ob.rotation_mode = "QUATERNION"
    prev = None
    for f in FR:
        loc, q = fn(f / C.FPS)
        if prev is not None and q.dot(prev) < 0:
            q = -q
        prev = q.copy()
        ob.location = loc
        ob.rotation_quaternion = q
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_quaternion", frame=f)
    set_interp(ob, "LINEAR")


# ------------------------------------------------------------------ scene
def build(seg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 0, NF - 1
    sc.render.fps = C.FPS
    path = CamPath(A.shape)
    root = empty("ROOT")
    root.rotation_mode = "XYZ"
    for f in FR:
        sig, ang = path.root(f / C.FPS)
        root.scale = (sig, sig, sig)
        root.rotation_euler = (0, 0, ang)
        root.keyframe_insert("scale", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
    set_interp(root, "LINEAR")

    L, made, dressings = {}, {}, {}
    dressing = None
    dressing_used = False
    if props is not None:
        try:
            dressing = props.make_dressing(seed=0) if hasattr(props, "make_dressing") else None
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"[build] props.make_dressing failed: {e!r}")
    if dressing is not None:
        # whatever sways in the dressing repeats outside its keyed range, so motion blur is right at the loop point
        for o in [dressing] + list(dressing.children_recursive):
            for fc in fcurves_of(o):
                if not any(m.type == "CYCLES" for m in fc.modifiers):
                    fc.modifiers.new("CYCLES")
    for j in LEVELS:
        st = (seg + j) % C.N_STATIONS
        e = empty(f"L{j}_st{st}" if not C.LAYOUT else f"LV{j}_st{st}", root)
        sca = C.SCALE ** (-j)
        e.scale = (sca, sca, sca)
        e.rotation_euler = (0, 0, j * C.THETA)
        if C.LAYOUT:
            # the 9:16's own set: the court's own frame hangs at -LAYOUT_F in the level's, so the level's origin (the
            # nesting's fixed point, which ROOT zooms about) is LAYOUT_F of the court
            e = empty(f"L{j}_st{st}", e)
            e.location = (-C.LAYOUT_F[0], -C.LAYOUT_F[1], 0.0)
        L[j] = e
        floors.WALL_POLISH = float(LOOK.get("wall_polish", 0.0))       # revision 4 (0: as delivered)
        floors.WALL_ROUGH = float(LOOK.get("wall_rough", 0.30))
        floors.LIP_BAND = float(LOOK.get("lip_band", 0.0))
        floors.WALL_DARK = float(LOOK.get("wall_dark", 0.0))
        floors.LIP_MIRROR = float(LOOK.get("lip_mirror", 0.0))
        floors.POL_FLAT = int(float(LOOK.get("pol_flat", 0)))
        floors.WALL_RABS = float(LOOK.get("wall_rabs", 0.15))
        court = floors.build_court(st, e, f"court_L{j}", cap=(j == LEVELS[-1]))
        key_shadow([court], j + 1, path)          # its walls are the walls of court j+1
        if -2 <= j <= 0:
            sp = instance("sculpture", st, f"sculpt_L{j}", e)
            sp.location = C.SCULPT_POS
            key_shadow([sp], j, path)
            if j == 0:
                bake(sp, sculpture_pose)
                made["sculpture"] = sp
        if j == 0:
            mo = instance("mold", st, "mold_L0", e)
            bake(mo, mold_pose)
            key_vis(mo, [(-1, C.EV["mold_gone"] + 1.2)])
            made["mold"] = mo
        elif j >= 1:
            mo = instance("mold", st, f"mold_L{j}", e)
            if j == 1:
                bake(mo, next_mold_pose)
                made["next_mold"] = mo
            else:
                mo.rotation_mode = "QUATERNION"
                mo.location, mo.rotation_quaternion = flip_pose(0.0)
        _wm = None
        if os.environ.get("LOOP_WORLDS"):
            import worlds                   # the designed worlds (worlds.py's registry): this station's own dressing
            _wm = worlds.world_module(st)
        if _wm is not None and getattr(_wm, "make", None) is not None and -2 <= j <= 3:
            dressings[j] = _wm.make(e)
        elif dressing is not None and -2 <= j <= 3:
            dr = dressing if j == -2 else dup_hierarchy(dressing)
            dr.name = f"dressing_L{j}"
            dr.parent = e
            dressings[j] = dr
            if j == -2:
                dressing_used = True
    if dressing is not None and not dressing_used:
        # the designed worlds: the level that takes the original (j = -2) has its own world, so the original was only
        # copied from: remove it, or it stands orphaned at the scene's root inside the level-0 court (worlds-b, 19:1x)
        for o_ in [dressing] + list(dressing.children_recursive):
            bpy.data.objects.remove(o_, do_unlink=True)
        dressing = None
    if LOOK.get("lowwing"):
        lower_fronts(float(LOOK["lowwing"]))
    for j, dr in dressings.items():     # after all the copies exist
        key_shadow([o for o in [dr] + list(dr.children_recursive) if o.type == "MESH"], j, path)
    if not A.nosand:
        loose_sand(seg, L[0], made, path)
        if C.LAYOUT and LOOK.get("side_standin", 0):
            side_standin(made)              # stills only (--set side_standin=1): the sweep hidden, a stand-in heap
    else:
        crumble(made["sculpture"], seg % C.N_STATIONS)       # the sculpture still loses its part in a layout test
    if LOOK.get("fillsurf", 1) and made.get("next_mold") is not None and bpy.data.node_groups.get("OPUS_fill_cut"):
        fill_surface(L[0], made["next_mold"])
    elif made.get("next_mold") is not None and not bpy.data.node_groups.get("OPUS_fill_cut"):
        # no fill from the simulation (layout tests): the mold holds its sculpture from the flip on
        st1 = (seg + 1) % C.N_STATIONS
        key_vis(instance("sculpture", st1, "sand_in_mold_L1", made["next_mold"]), [(C.EV["flip0"], 99)])
    setup_world_light(path)
    add_haze()
    setup_cameras(path)
    if LOOK.get("shift916"):
        shift_916(L[0])
    setup_render()
    if A.grains and A.bodytag and not A.nosand and (not C.LAYOUT or not LOOK.get("side_standin", 0)):
        carry_resting(seg, L, path)         # the side set too (its own caches, its own lens), except the stand-in stills
    return made


def shift_916(L0):
    """Revision 3 notes, note 3 (--set shift916=1; OFF by default): the 9:16 keeps its own lens and path and only gets
    a vertical lens shift that holds each next court under the frame's bottom edge exactly as long and as far as the
    16:9 does (he likes that in the 16:9 the next court is not seen until the sweep heads there).  Per frame,
    d = the court's top in the 9:16 minus its top in the 16:9 (NDC; a court not yet in the 16:9 counts at its bottom
    edge), the largest of this station's next court and the one after it (which at f240 IS the next station's next
    court, so d(240) = d(0) and the hand-off holds), never below 0; smoothed by a 15-frame Gaussian (period 240) and
    keyed on CAM9x16's shift_y (a portrait frame's shift is in frame heights: NDC / 2).  Must run before
    carry_resting(), which counts the resting grains in the shifted picture."""
    sc = bpy.context.scene
    g = [(x, y) for x in np.linspace(-C.COURT_HALF_W, C.COURT_HALF_W, 25)
         for y in np.linspace(-C.COURT_FRONT, C.WALL_BACK, 25)]
    courts = (np.array([[*C.to_parent((x, y, 0.0))[:2], C.Z_FLOOR] for x, y in g]),
              np.array([C.to_parent((*C.to_parent((x, y, 0.0))[:2], C.Z_FLOOR)) for x, y in g]))
    cam9, cam16 = bpy.data.objects["CAM9x16"], bpy.data.objects["CAM16x9"]

    def top(cam, w, h, P, dg):
        Pm = np.array(cam.calc_matrix_camera(dg, x=w, y=h) @ cam.matrix_world.inverted())
        Mw = np.array(L0.matrix_world)
        V = P @ Mw[:3, :3].T + Mw[:3, 3]
        H = np.c_[V, np.ones(len(V))] @ Pm.T
        ok = H[:, 3] > 0
        x, y = H[ok, 0] / H[ok, 3], H[ok, 1] / H[ok, 3]
        m = np.abs(x) <= 1
        return float(y[m].max()) if m.any() else None
    D = []
    for f in range(0, NF + 1):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        dd = [0.0]
        for P in courts:
            t9 = top(cam9, 1080, 1920, P, dg)
            if t9 is None:
                continue
            t16 = top(cam16, 1920, 1080, P, dg)
            dd.append(t9 - max(-1.0, t16 if t16 is not None else -1.0))
        D.append(max(dd))
    D = np.array(D)
    pad = np.r_[D[-16:-1], D, D[1:16]]
    ker = np.exp(-0.5 * (np.arange(-15, 16) / 5.0) ** 2)
    Ds = np.convolve(pad, ker / ker.sum(), mode="valid")
    Ds = Ds - (Ds[-1] - Ds[0]) * np.arange(NF + 1) / NF          # exactly periodic
    cd = cam9.data
    for f in FR:
        cd.shift_y = float(Ds[f % NF]) / 2.0
        cd.keyframe_insert("shift_y", frame=f)
    set_interp(cd, "LINEAR")
    sc.frame_set(0)
    print(f"[build] 9:16 shift (shift916): raw d f0 {D[0]:.3f} f240 {D[NF]:.3f}; keyed d f0 {Ds[0]:.3f} min {Ds.min():.3f} "
          f"max {Ds.max():.3f} (NDC; the 16:9's court timing)")


def side_standin(made):
    """The 9:16's own set, STILLS ONLY: the fall's grains are the delivered solve's (station frame, made for the
    sculpture at (0, 1.414)); here they are moved with the sculpture.  The sweep (Opus's body and brush path) is not
    simulated for this layout yet: the body, the spray and the brush are hidden and the grains are never engulfed
    (they lie where they fell): a stand-in, said so on every still."""
    d = Vector((C.SCULPT_POS[0] - 0.0, C.SCULPT_POS[1] - 1.4142857, 0.0))
    _g = np.load(os.path.join(ROOT, "cache", f"sandg_{A.seg % C.N_STATIONS}_{A.grains}.npz"), allow_pickle=True) \
        if A.grains else None
    if _g is not None and "layout" in _g.files and str(_g["layout"]) == "side":
        d = Vector((0.0, 0.0, 0.0))                 # Opus's side caches (w1s) are already moved with the sculpture
    for nm in ("SAND_GRAINS", "SAND_GRAINS_FALL", "SAND_BED"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.location = d
    for o in list(bpy.data.objects):
        if o.name.startswith(("SAND_FIELD", "SAND_SPRAY", "Brush_")) and o.type in ("MESH", "EMPTY"):
            if o.animation_data is not None:      # their own visibility keys would switch them back on
                for fc in fcurves_of(o):
                    if fc.data_path in ("hide_render", "hide_viewport"):
                        fc.mute = True
            o.hide_render = True
            o.hide_viewport = True
    # a STAND-IN heap (not simulated): a low mound of the body's sand carried along the new push line, growing as
    # the gathering takes the grains (they go under at their delivered engulf frames) and shrinking into the pour
    me = bpy.data.meshes.new("SIDE_HEAP")
    import bmesh as _bm
    bm = _bm.new()
    _bm.ops.create_uvsphere(bm, u_segments=32, v_segments=12, radius=1.0)
    for v in bm.verts:
        v.co.z = max(v.co.z, 0.0)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(sand_loose_material())
    ob = bpy.data.objects.new("SIDE_HEAP", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = made["sculpture"].parent
    (ax, ay), (bx, by) = SIDE_HEAP
    for f in FR:
        t = f / C.FPS
        g = min(1.0, max(0.0, (t - 3.6) / 0.9))            # gathered by 4.5 s
        u = min(1.0, max(0.0, (t - 4.25) / 1.60))          # carried 4.25 .. 5.85 s
        u = u * u * (3 - 2 * u)
        w = 1.0 - min(1.0, max(0.0, (t - 5.6) / 0.9))      # poured away 5.6 .. 6.5 s
        r = 0.13 * g * w + 1e-4
        ob.location = (ax + (bx - ax) * u, ay + (by - ay) * u, C.Z_FLOOR)
        ob.scale = (r, r * 0.8, 0.45 * r)
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("scale", frame=f)
    key_vis(ob, [(3.6, 6.5)] if LOOK.get("side_heap", 1) else [], children=False)
    print(f"[build] side layout stand-in: grains moved by {tuple(round(v, 3) for v in d)}; sweep hidden; stand-in heap")


def sky_group(sun_az):
    """Node group  direction -> the sky's radiance in that direction.  The world uses it, and every material fades
    into it with distance (haze), so far things dissolve into exactly the sky that is behind them."""
    lk = LOOK
    g = bpy.data.node_groups.new("SKY_COLOR", "ShaderNodeTree")
    g.interface.new_socket("Vector", in_out="INPUT", socket_type="NodeSocketVector")
    g.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    gi, go = g.nodes.new("NodeGroupInput"), g.nodes.new("NodeGroupOutput")
    sky = g.nodes.new("ShaderNodeTexSky")
    for typ in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE"):
        try:
            sky.sky_type = typ
            break
        except Exception:
            continue
    # the sky texture's sun_rotation runs clockwise from +Y
    for k, v in dict(sun_disc=False, sun_elevation=math.radians(lk["elev"]),
                     sun_rotation=PI / 2 - sun_az, altitude=0.0, air_density=1.0,
                     aerosol_density=1.6, dust_density=1.6, ozone_density=1.0).items():
        try:
            setattr(sky, k, v)
        except Exception:
            pass
    hsv = g.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = lk.get("skysat", 1.0)
    hsv.inputs["Value"].default_value = lk["sky"]
    tint = g.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    tw = [float(x) for x in str(lk.get("warm", "1,1,1")).split(",")]
    tint.inputs[7].default_value = (tw[0], tw[1], tw[2], 1.0)
    g.links.new(gi.outputs[0], sky.inputs["Vector"])
    g.links.new(sky.outputs[0], hsv.inputs["Color"])
    g.links.new(hsv.outputs[0], tint.inputs[6])
    g.links.new(tint.outputs[2], go.inputs[0])
    return g


def setup_world_light(path):
    sc = bpy.context.scene
    lk = LOOK
    sun_az = path.yaw0 + math.radians(lk["sun_left"])        # where the sun stands, CCW from +X, in render space
    g = sky_group(sun_az)
    w = bpy.data.worlds.new("World")
    sc.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    neg = nt.nodes.new("ShaderNodeVectorMath")
    neg.operation = "SCALE"
    neg.inputs["Scale"].default_value = -1.0
    grp = nt.nodes.new("ShaderNodeGroup")
    grp.node_tree = g
    nt.links.new(geo.outputs["Incoming"], neg.inputs[0])
    nt.links.new(neg.outputs[0], grp.inputs[0])
    nt.links.new(grp.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs[0], out.inputs["Surface"])

    ld = bpy.data.lights.new("Sun", "SUN")
    ld.energy = lk["sun"]
    ld.color = floors.srgb(lk["col"])[:3]
    ld.angle = math.radians(lk["angle"])
    sun = bpy.data.objects.new("Sun", ld)
    sc.collection.objects.link(sun)
    sun.rotation_mode = "XYZ"
    sun.rotation_euler = (PI / 2 - math.radians(lk["elev"]), 0.0, sun_az + PI / 2)
    for k, v in dict(shadow_maximum_resolution=0.0005, use_shadow_jitter=True, shadow_jitter_overblur=10.0,
                     shadow_filter_radius=1.0).items():
        try:
            setattr(ld, k, v)
        except Exception as e:
            print("[light]", k, e)


CRUMB_BOUND = 1.16     # a grain's clod stays inside this many collision radii of its centre; so does the skin
                       # past the pour edge (<= 0.7 R round a lone grain there); on the floor above, the skin
                       # fills the gaps inside a clod and stays within 0.7 R of its outer grains


def crumb_grains():
    """Opus's loose grains are drawn as lumpy little spheres in a flat colour; beside the cup one is 30 px
    across: a bead. Draw each as a BIT OF THE SCULPTURE'S OWN DAMP SAND instead: an irregular clod (four shapes
    and sizes, no larger than the grain: the cup's wall is thin)
    with the sculpture's own material at the sculpture's own grain size. Same points, same radii, same paths:
    only what is drawn for a grain changes, and it stays within CRUMB_BOUND radii of the grain's centre."""
    base = bpy.data.materials.get("SandDamp")
    if base is None:
        base = importlib.import_module("sculpt").sand_material()
    lump_mat = bpy.data.materials.get("SandLump")
    if lump_mat is None:
        lump_mat = base.copy()
        lump_mat.name = "SandLump"
        nt = lump_mat.node_tree
        N, L = nt.nodes, nt.links
        tc = next(n for n in N if n.type == "TEX_COORD")
        targets = [l.to_socket for l in tc.outputs["Object"].links]
        at = N.new("ShaderNodeAttribute")          # the clod's own rest position (1 = the grain's radius)
        at.attribute_type = "GEOMETRY"
        at.attribute_name = "crumb_p"
        ti = N.new("ShaderNodeAttribute")          # per-grain random: another piece of the pattern for each
        ti.attribute_type = "INSTANCER"
        ti.attribute_name = "tint"
        off = N.new("ShaderNodeVectorMath")
        off.operation = "SCALE"
        off.inputs[0].default_value = (371.0, 917.0, 533.0)
        L.new(ti.outputs["Fac"], off.inputs["Scale"])
        add = N.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        L.new(at.outputs["Vector"], add.inputs[0])
        L.new(off.outputs[0], add.inputs[1])
        sc = N.new("ShaderNodeVectorMath")         # into level units: the textures then have the sculpture's scale
        sc.operation = "SCALE"
        sc.inputs["Scale"].default_value = 0.0034
        L.new(add.outputs[0], sc.inputs[0])
        for t in targets:
            L.new(sc.outputs[0], t)

    def en(socks, name):       # a Random Value node has one socket of each name per data type; take the live one
        return next(x for x in socks if x.name == name and x.enabled)

    done = 0
    for ng in bpy.data.node_groups:
        if not ng.name.startswith("OPUS_") or ng.get("crumb"):
            continue
        N, L = ng.nodes, ng.links
        for iop in [n for n in N if n.bl_idname == "GeometryNodeInstanceOnPoints"]:
            lk = iop.inputs["Instance"].links
            if not lk:
                continue
            # only the grain instancers: their instance is an icosphere pushed about by noise
            up, seen, is_grain, the_mat = [lk[0].from_node], set(), False, None
            while up:
                n = up.pop()
                if n.name in seen:
                    continue
                seen.add(n.name)
                if n.bl_idname == "GeometryNodeMeshIcoSphere":
                    is_grain = True
                if n.bl_idname == "GeometryNodeSetMaterial":
                    the_mat = n.inputs["Material"].default_value
                for i in n.inputs:
                    if i.name in ("Geometry", "Mesh"):
                        up += [l.from_node for l in i.links]
            if not is_grain or the_mat is None or the_mat.name != "OPUS_grain":
                continue

            def lump(seed, size, squash):
                ico = N.new("GeometryNodeMeshIcoSphere")
                ico.inputs["Radius"].default_value = 1.0
                ico.inputs["Subdivisions"].default_value = 3
                pos = N.new("GeometryNodeInputPosition")
                sh = N.new("ShaderNodeVectorMath")
                sh.operation = "ADD"
                sh.inputs[1].default_value = (7.3 * seed + 1.1, 1.7 * seed, 4.1 * seed + 0.6)
                L.new(pos.outputs[0], sh.inputs[0])
                n1 = N.new("ShaderNodeTexNoise")           # the clod's shape
                n1.inputs["Scale"].default_value = 0.85
                n1.inputs["Detail"].default_value = 2.0
                n1.inputs["Roughness"].default_value = 0.55
                L.new(sh.outputs[0], n1.inputs["Vector"])
                m1 = N.new("ShaderNodeMapRange")
                m1.clamp = True
                m1.inputs["From Min"].default_value = 0.30
                m1.inputs["From Max"].default_value = 0.70
                m1.inputs["To Min"].default_value = 0.72
                m1.inputs["To Max"].default_value = 1.10
                L.new(n1.outputs["Fac"], m1.inputs["Value"])
                n2 = N.new("ShaderNodeTexNoise")           # its broken surface
                n2.inputs["Scale"].default_value = 3.4
                n2.inputs["Detail"].default_value = 1.0
                L.new(sh.outputs[0], n2.inputs["Vector"])
                m2 = N.new("ShaderNodeMapRange")
                m2.clamp = True
                m2.inputs["From Min"].default_value = 0.35
                m2.inputs["From Max"].default_value = 0.65
                m2.inputs["To Min"].default_value = 0.95
                m2.inputs["To Max"].default_value = 1.05
                L.new(n2.outputs["Fac"], m2.inputs["Value"])
                mu = N.new("ShaderNodeMath")
                mu.operation = "MULTIPLY"
                L.new(m1.outputs["Result"], mu.inputs[0])
                L.new(m2.outputs["Result"], mu.inputs[1])
                mu2 = N.new("ShaderNodeMath")
                mu2.operation = "MULTIPLY"
                L.new(mu.outputs[0], mu2.inputs[0])
                mu2.inputs[1].default_value = size
                vs = N.new("ShaderNodeVectorMath")
                vs.operation = "SCALE"
                L.new(pos.outputs[0], vs.inputs[0])
                L.new(mu2.outputs[0], vs.inputs["Scale"])
                sp = N.new("GeometryNodeSetPosition")
                L.new(ico.outputs["Mesh"], sp.inputs["Geometry"])
                L.new(vs.outputs[0], sp.inputs["Position"])
                tr = N.new("GeometryNodeTransform")        # squashed, never stretched: stays inside the bound
                tr.inputs["Scale"].default_value = squash
                L.new(sp.outputs[0], tr.inputs["Geometry"])
                p2 = N.new("GeometryNodeInputPosition")
                st = N.new("GeometryNodeStoreNamedAttribute")
                st.data_type = "FLOAT_VECTOR"
                st.domain = "POINT"
                st.inputs["Name"].default_value = "crumb_p"
                L.new(tr.outputs[0], st.inputs["Geometry"])
                L.new(p2.outputs[0], st.inputs["Value"])
                sm = N.new("GeometryNodeSetMaterial")
                sm.inputs["Material"].default_value = lump_mat
                L.new(st.outputs[0], sm.inputs["Geometry"])
                shs = N.new("GeometryNodeSetShadeSmooth")
                L.new(sm.outputs[0], shs.inputs["Geometry"])
                return shs.outputs[0]

            g2i = N.new("GeometryNodeGeometryToInstance")
            for seed, size, squash in ((0, 1.00, (1.0, 0.92, 0.80)), (1, 0.92, (1.0, 0.80, 0.66)),
                                       (2, 0.85, (0.84, 1.0, 0.74)), (3, 0.96, (0.90, 0.86, 1.0))):
                L.new(lump(seed, size, squash), g2i.inputs[0])
            pick = N.new("FunctionNodeRandomValue")
            pick.data_type = "INT"
            en(pick.inputs, "Min").default_value = 0
            en(pick.inputs, "Max").default_value = 3
            pick.inputs["Seed"].default_value = 23
            L.new(g2i.outputs[0], iop.inputs["Instance"])
            iop.inputs["Pick Instance"].default_value = True
            L.new(en(pick.outputs, "Value"), iop.inputs["Instance Index"])
            done += 1
            if iop.inputs["Scale"].links:
                # below the rim plane, inside the cup, the plastic is about one grain radius thick and the sim
                # lets a grain rest against it: draw the clods at 0.72 there (<= 0.84 R), so none shows through
                src_scale = iop.inputs["Scale"].links[0].from_socket
                zp = N.new("GeometryNodeInputPosition")
                zs = N.new("ShaderNodeSeparateXYZ")
                L.new(zp.outputs[0], zs.inputs[0])
                zm = N.new("ShaderNodeMapRange")
                zm.clamp = True
                zm.inputs["From Min"].default_value = C.Z_FLOOR - 0.008
                zm.inputs["From Max"].default_value = C.Z_FLOOR - 0.001
                zm.inputs["To Min"].default_value = 0.72
                zm.inputs["To Max"].default_value = 1.0
                L.new(zs.outputs[2], zm.inputs["Value"])
                zv = N.new("ShaderNodeVectorMath")
                zv.operation = "SCALE"
                L.new(src_scale, zv.inputs[0])
                L.new(zm.outputs["Result"], zv.inputs["Scale"])
                L.new(zv.outputs[0], iop.inputs["Scale"])
            if LOOK.get("skin", 1) and iop.inputs["Points"].links:
                # Where grains lie near each other they are ONE piece of damp sand. A skin in the sculpture's own
                # material closes the gaps between them: every grain is first grown to RHO radii (neighbours
                # merge), then the surface is drawn back in by DELTA radii, so a grain on its own is left with
                # less than its own clod (which is what you see), while a broken-off flake — sheets of grains
                # with air between them — becomes a solid clod (gaps up to ~4 radii close). Only on the floor
                # above the pocket: past the pour edge, where the sand falls and the cup's wall is thin, grains
                # are drawn as their own clods and nothing else.
                pts = iop.inputs["Points"].links[0].from_socket

                def maprange(src, f0, f1, t0, t1):
                    m = N.new("ShaderNodeMapRange")
                    m.clamp = True
                    m.inputs["From Min"].default_value = f0
                    m.inputs["From Max"].default_value = f1
                    m.inputs["To Min"].default_value = t0
                    m.inputs["To Max"].default_value = t1
                    L.new(src, m.inputs["Value"])
                    return m.outputs["Result"]

                def math(op, a_, b_):
                    m = N.new("ShaderNodeMath")
                    m.operation = op
                    for i_, v in ((0, a_), (1, b_)):
                        if isinstance(v, (int, float)):
                            m.inputs[i_].default_value = v
                        else:
                            L.new(v, m.inputs[i_])
                    return m.outputs[0]

                R_MEAN = 0.0032
                ppos = N.new("GeometryNodeInputPosition")
                sxyz = N.new("ShaderNodeSeparateXYZ")
                L.new(ppos.outputs[0], sxyz.inputs[0])
                rad = N.new("GeometryNodeInputNamedAttribute")
                rad.data_type = "FLOAT"
                rad.inputs["Name"].default_value = "R"
                rho = math("MULTIPLY", 2.8, rad.outputs["Attribute"])
                over = math("LESS_THAN", sxyz.outputs[1], C.POCKET_BACK + 0.012)     # past the pour edge: no skin
                dlp = N.new("GeometryNodeDeleteGeometry")
                dlp.domain = "POINT"
                L.new(pts, dlp.inputs["Geometry"])
                L.new(over, dlp.inputs["Selection"])
                p2v = N.new("GeometryNodePointsToVolume")
                L.new(dlp.outputs[0], p2v.inputs["Points"])
                p2v.inputs["Density"].default_value = 1.0
                p2v.inputs["Resolution Mode"].default_value = "Size"
                p2v.inputs["Voxel Size"].default_value = 0.0011
                L.new(rho, p2v.inputs["Radius"])
                v2m = N.new("GeometryNodeVolumeToMesh")
                L.new(p2v.outputs[0], v2m.inputs["Volume"])
                v2m.inputs["Resolution Mode"].default_value = "Grid"
                v2m.inputs["Threshold"].default_value = 0.5
                v2m.inputs["Adaptivity"].default_value = 0.0
                # draw the surface back in along its normals
                nrm = N.new("GeometryNodeInputNormal")
                mpos = N.new("GeometryNodeInputPosition")
                msep = N.new("ShaderNodeSeparateXYZ")
                L.new(mpos.outputs[0], msep.inputs[0])
                delta = -1.95 * R_MEAN
                offv = N.new("ShaderNodeVectorMath")
                offv.operation = "SCALE"
                L.new(nrm.outputs[0], offv.inputs[0])
                offv.inputs["Scale"].default_value = delta
                sp2 = N.new("GeometryNodeSetPosition")
                L.new(v2m.outputs[0], sp2.inputs["Geometry"])
                L.new(offv.outputs[0], sp2.inputs["Offset"])
                blur = N.new("GeometryNodeBlurAttribute")
                blur.data_type = "FLOAT_VECTOR"
                p3 = N.new("GeometryNodeInputPosition")
                L.new(p3.outputs[0], blur.inputs["Value"])
                blur.inputs["Iterations"].default_value = 3
                sp3 = N.new("GeometryNodeSetPosition")
                L.new(sp2.outputs[0], sp3.inputs["Geometry"])
                L.new(blur.outputs[0], sp3.inputs["Position"])
                sm3 = N.new("GeometryNodeSetMaterial")
                sm3.inputs["Material"].default_value = base
                L.new(sp3.outputs[0], sm3.inputs["Geometry"])
                ss3 = N.new("GeometryNodeSetShadeSmooth")
                L.new(sm3.outputs[0], ss3.inputs["Geometry"])
                for lk2 in list(iop.outputs["Instances"].links):
                    dst = lk2.to_socket
                    jn = N.new("GeometryNodeJoinGeometry")
                    L.new(iop.outputs["Instances"], jn.inputs[0])
                    L.new(ss3.outputs[0], jn.inputs[0])
                    L.new(jn.outputs[0], dst)
        ng["crumb"] = 1
    print(f"[build] grains: {done} grain instancers now draw clods of the sculpture's sand (clod <= {CRUMB_BOUND} R, 0.84 R inside the cup; skin on the floor only: gaps closed, 0.85 R round a lone grain)")


def fill_surface(station, next_mold):
    """The packed sand inside the mold while it fills. Opus's fill is the next sculpture cut flat at the landed
    volume's depth d; its cut face was drawn with no material (a boolean's cap comes from the cutter) and as a
    plane: a smooth olive sheet that read as liquid. Here: (1) the whole cut solid gets the sculpture's own sand
    material; (2) it is cut a little deeper and a SURFACE is laid over it: a grid at the level, heaped under the
    stream (where the sand comes over the lip), spreading to the walls, with clod-size relief everywhere, the heap
    relaxing as the level nears the rim; it is trimmed to the cavity and is gone the moment the mold is flush (the
    flush face is the next sculpture's own base). Driven by d alone: no keys, nothing appears that d does not say."""
    ng = bpy.data.node_groups.get("OPUS_fill_cut")
    sand_mat = sand_loose_material("SandLooseSolid", dust=False)      # v3: the same fine sand as on the floor
    if ng is None or sand_mat is None or ng.get("surf"):
        return
    # inside the mold the sand stands in the plastic's shadow and is lit almost only by light bounced off turquoise
    # walls: it turned olive. A copy of the sculpture's material that keeps a little of its own colour in shade
    # (a weak emission of its own base colour: +0.2 where the sun gives 3-5, so it changes nothing in the light)
    base = bpy.data.materials.get("SandInMold")
    if base is None:
        base = sand_mat.copy()
        base.name = "SandInMold"
        nt = base.node_tree
        bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        if bs.inputs["Base Color"].links:
            # a surface facing the sky reads paler than the clods lying on it (their sides are in their own
            # shadow): the same sand a little deeper, so mound and grains are one sand in the same light
            t = float(LOOK.get("filltint", 0.96))
            mul = nt.nodes.new("ShaderNodeVectorMath")
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = (t, t * 0.95, t * 0.86)
            nt.links.new(bs.inputs["Base Color"].links[0].from_socket, mul.inputs[0])
            nt.links.new(mul.outputs[0], bs.inputs["Base Color"])
            nt.links.new(mul.outputs[0], bs.inputs["Emission Color"])
        bs.inputs["Emission Strength"].default_value = float(LOOK.get("fillglow", 0.08))
    sc = bpy.context.scene
    f_keep = sc.frame_current
    sc.frame_set(170)
    bpy.context.view_layer.update()
    Mi = next_mold.matrix_world.inverted()
    # where the stream comes down: Opus's export (cache/fill_mound_K.json) puts the mean landing near the middle of
    # the mouth with a wide scatter; the stream itself enters on the lip's side. The heap sits between the two.
    # (in the pocket's frame the mouth is at NEXT_MOLD_SAND and the lip lies toward +Y, whatever THETA is)
    _ms = C.NEXT_MOLD_SAND
    land = Mi @ (station.matrix_world @ Vector(C.sand_to_station((_ms[0], _ms[1] + 0.015, C.Z_FLOOR))))
    centre = Mi @ (station.matrix_world @ Vector(C.sand_to_station((_ms[0], _ms[1], C.Z_FLOOR))))
    sc.frame_set(f_keep)
    N, L = ng.nodes, ng.links
    gi = next(n for n in N if n.bl_idname == "NodeGroupInput")
    go = next(n for n in N if n.bl_idname == "NodeGroupOutput")
    oi = next(n for n in N if n.bl_idname == "GeometryNodeObjectInfo")
    sepd = next(l.to_node for l in oi.outputs["Location"].links if l.to_node.bl_idname == "ShaderNodeSeparateXYZ")
    d = sepd.outputs[2]
    EPS, HS = 0.012, C.HS

    def math(op, a_, b_=None, clamp=False):
        m = N.new("ShaderNodeMath")
        m.operation = op
        m.use_clamp = clamp
        for i_, v in ((0, a_), (1, b_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i_].default_value = v
            else:
                L.new(v, m.inputs[i_])
        return m.outputs[0]

    def maprange(src, f0, f1, t0, t1, smooth=True):
        m = N.new("ShaderNodeMapRange")
        m.clamp = True
        m.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
        m.inputs["From Min"].default_value = f0
        m.inputs["From Max"].default_value = f1
        m.inputs["To Min"].default_value = t0
        m.inputs["To Max"].default_value = t1
        L.new(src, m.inputs["Value"])
        return m.outputs["Result"]

    # the heap under the stream. s = how full (by depth). It is steepest while the sand is arriving and relaxes as
    # the level nears the rim; DELTA is how much lower the sand stands at the walls than Opus's flat level d: the
    # heap holds that volume (and stays below what has arrived but is not yet packed)
    fill = math("SUBTRACT", 1.0, math("DIVIDE", d, HS))
    dscale = math("MINIMUM", math("DIVIDE", d, 0.04), 1.0)               # everything goes to nothing at the flush plane
    hmax = math("MULTIPLY", maprange(fill, 0.0, 0.12, 0.036, 0.24), maprange(fill, 0.55, 0.93, 1.0, 0.085))
    hmax = math("MULTIPLY", hmax, dscale)
    delta = math("MULTIPLY", hmax, 0.45)
    # at the 92 % hold the surface stands a little UNDER the simulation's level, so the loose grains that lie on
    # that level (the mound the strike presses in) stay in view on it instead of being drawn inside it
    sink = math("MULTIPLY", maprange(fill, 0.80, 0.93, 0.0, 0.012 * float(LOOK.get("fillsink", 0.0))), dscale)
    wall = math("ADD", math("ADD", d, delta), sink)                      # the sand's depth at the walls
    relief_gain = math("MULTIPLY", maprange(fill, 0.75, 0.93, 1.0, 0.45), dscale)

    # (1) the cut solid: under the surface everywhere, and the sculpture's material on every face of it
    for n in N:
        if n.bl_idname == "ShaderNodeMath" and n.operation == "ADD" and abs(n.inputs[1].default_value - 1.0) < 1e-6 \
                and n.inputs[0].links and n.inputs[0].links[0].from_node.name == sepd.name:
            L.new(math("ADD", math("ADD", delta, sink), 1.0 + EPS), n.inputs[1])
    # ... only while it is a cut solid: once the mold is flush the group passes the next sculpture itself, with
    # its own material, exactly as before (so nothing after the flush frame changes)
    src = go.inputs[0].links[0].from_socket
    sw = next(n for n in N if n.bl_idname == "GeometryNodeSwitch")
    cut_in = sw.inputs["False"]
    smat0 = N.new("GeometryNodeSetMaterial")
    smat0.inputs["Material"].default_value = base
    L.new(cut_in.links[0].from_socket, smat0.inputs["Geometry"])
    L.new(smat0.outputs[0], cut_in)

    class _Pass:                       # the surface below is joined to the group's existing output
        outputs = [src]
    smat = _Pass()

    # (2) the surface
    grid = N.new("GeometryNodeMeshGrid")
    grid.inputs["Size X"].default_value = 1.5
    grid.inputs["Size Y"].default_value = 1.5
    grid.inputs["Vertices X"].default_value = 201
    grid.inputs["Vertices Y"].default_value = 201
    pos = N.new("GeometryNodeInputPosition")
    sx = N.new("ShaderNodeSeparateXYZ")
    L.new(pos.outputs[0], sx.inputs[0])
    dx = math("SUBTRACT", sx.outputs[0], float(land.x))
    dy = math("SUBTRACT", sx.outputs[1], float(land.y))
    r2 = math("ADD", math("MULTIPLY", dx, dx), math("MULTIPLY", dy, dy))
    sig = maprange(fill, 0.0, 0.9, 0.17, 0.36)                           # it spreads as it fills
    gauss = math("EXPONENT", math("DIVIDE", math("MULTIPLY", r2, -0.5), math("MULTIPLY", sig, sig)))
    heap = math("MULTIPLY", hmax, gauss)
    # clod-size relief that changes as new sand covers the old: noise in (x, y, d)
    cmb = N.new("ShaderNodeCombineXYZ")
    L.new(sx.outputs[0], cmb.inputs[0])
    L.new(sx.outputs[1], cmb.inputs[1])
    L.new(math("MULTIPLY", d, 2.5), cmb.inputs[2])
    n1 = N.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 21.0
    n1.inputs["Detail"].default_value = 3.0
    n1.inputs["Roughness"].default_value = 0.7
    L.new(cmb.outputs[0], n1.inputs["Vector"])
    n2 = N.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 5.0
    n2.inputs["Detail"].default_value = 1.0
    L.new(cmb.outputs[0], n2.inputs["Vector"])
    relief = math("ADD", maprange(n1.outputs["Fac"], 0.28, 0.72, 0.001, 0.044, smooth=False),      # always above
                  maprange(n2.outputs["Fac"], 0.3, 0.7, 0.003, 0.026, smooth=False))                 # the cut solid
    relief = math("MULTIPLY", relief, math("MULTIPLY", relief_gain, float(LOOK.get("fillrelief", 0.22))))
    z = math("SUBTRACT", wall, math("ADD", heap, relief))                # local z: 0 = the mouth, HS = the bottom
    # v3: the last 8 % stands as a MOUND above the rim (a cone over the mouth holding what the level at the walls
    # lacks) until the strike presses it in: it grows as the level passes 84 %, and sinks with d during the strike
    mcx = math("SUBTRACT", sx.outputs[0], float(centre.x))
    mcy = math("SUBTRACT", sx.outputs[1], float(centre.y))
    rc = math("SQRT", math("ADD", math("MULTIPLY", mcx, mcx), math("MULTIPLY", mcy, mcy)))
    mamp = math("MULTIPLY", maprange(fill, 0.87, 0.92, 0.0, float(LOOK.get("mound", 0.105))),
                math("MINIMUM", math("DIVIDE", d, 0.055), 1.0))
    z = math("SUBTRACT", z, math("MULTIPLY", mamp, maprange(rc, 0.0, 0.50, 1.0, 0.0)))
    z = math("MAXIMUM", z, -0.25)
    cz = N.new("ShaderNodeCombineXYZ")
    L.new(sx.outputs[0], cz.inputs[0])
    L.new(sx.outputs[1], cz.inputs[1])
    L.new(z, cz.inputs[2])
    # only inside the cavity: the column under each point (taken 3 % nearer the middle, so the sheet's edge runs a
    # little into the wall's thickness) must meet the sculpture's far side BELOW the surface there; where the
    # sand has not spread yet the bare mold shows
    col = N.new("ShaderNodeCombineXYZ")
    L.new(math("MULTIPLY", sx.outputs[0], 0.97), col.inputs[0])
    L.new(math("MULTIPLY", sx.outputs[1], 0.97), col.inputs[1])
    col.inputs[2].default_value = 0.002
    ray = N.new("GeometryNodeRaycast")
    L.new(gi.outputs["Geometry"], ray.inputs["Target Geometry"])
    L.new(col.outputs[0], ray.inputs["Source Position"])
    ray.inputs["Ray Direction"].default_value = (0.0, 0.0, 1.0)
    ray.inputs["Ray Length"].default_value = 2.0
    bottom = math("ADD", ray.outputs["Hit Distance"], 0.002)             # the cavity's depth in that column
    under = math("GREATER_THAN", z, math("SUBTRACT", bottom, 0.006))     # the surface would be under the plastic
    miss = N.new("FunctionNodeBooleanMath")
    miss.operation = "NOT"
    L.new(ray.outputs["Is Hit"], miss.inputs[0])
    off = math("MAXIMUM", math("LESS_THAN", d, 0.0005), math("GREATER_THAN", d, HS - 0.004))   # flush / empty
    kill = N.new("FunctionNodeBooleanMath")
    kill.operation = "OR"
    L.new(miss.outputs[0], kill.inputs[0])
    L.new(math("MAXIMUM", under, off), kill.inputs[1])
    sp = N.new("GeometryNodeSetPosition")
    L.new(grid.outputs["Mesh"], sp.inputs["Geometry"])
    L.new(cz.outputs[0], sp.inputs["Position"])
    # the test is made on the flat grid (before it is moved): capture it there
    cap = N.new("GeometryNodeStoreNamedAttribute")
    cap.data_type = "BOOLEAN"
    cap.domain = "POINT"
    cap.inputs["Name"].default_value = "kill"
    L.new(grid.outputs["Mesh"], cap.inputs["Geometry"])
    L.new(kill.outputs[0], cap.inputs["Value"])
    L.new(cap.outputs[0], sp.inputs["Geometry"])
    kn = N.new("GeometryNodeInputNamedAttribute")
    kn.data_type = "BOOLEAN"
    kn.inputs["Name"].default_value = "kill"
    dl = N.new("GeometryNodeDeleteGeometry")
    dl.domain = "POINT"
    L.new(sp.outputs[0], dl.inputs["Geometry"])
    L.new(kn.outputs["Attribute"], dl.inputs["Selection"])
    flip = N.new("GeometryNodeFlipFaces")
    L.new(dl.outputs[0], flip.inputs["Mesh"])
    sm2 = N.new("GeometryNodeSetMaterial")
    sm2.inputs["Material"].default_value = base
    L.new(flip.outputs[0], sm2.inputs["Geometry"])
    ss2 = N.new("GeometryNodeSetShadeSmooth")
    L.new(sm2.outputs[0], ss2.inputs["Geometry"])
    jn = N.new("GeometryNodeJoinGeometry")
    L.new(smat.outputs[0], jn.inputs[0])
    L.new(ss2.outputs[0], jn.inputs[0])
    L.new(jn.outputs[0], go.inputs[0])
    ng["surf"] = 1
    print(f"[build] fill surface: sand material on the cut solid; heap under the stream at mold-local "
          f"({land.x:.3f}, {land.y:.3f}, {land.z:.3f}); the mouth's centre is at ({centre.x:.3f}, {centre.y:.3f}, {centre.z:.3f})")


# ------------------------------------------------------------------ the loose sand (v3): ONE continuous body
# Revision 2.  The owner: "much less clumpy and actually look like the fine sand that would fall from the sides of
# the sculptures".  The simulation (Opus, sand_field.py) is a height field h(x, y, frame) plus points where sand is
# in the air; here it is drawn: the field as a surface in the sculpture's own sand, whose grain is fixed to the
# surface but changes octave as the world grows (so it is as fine on screen at the edge as at the foot), thinning
# to a dusting where it is thin; the points as specks about a pixel across at phone size.
SAND_SINK = 0.0010        # the surface is drawn this far lower, so sand thinner than this is not drawn at all


def _pc2_write(path, P, start=-3.0):
    import struct
    with open(path, "wb") as fh:
        fh.write(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, P.shape[1], start, 1.0, P.shape[0]))
        fh.write(np.ascontiguousarray(P, "<f4").tobytes())


def _pc2_head(path):
    import struct
    with open(path, "rb") as fh:
        _, _, n, start, rate, nf = struct.unpack("<12siiffi", fh.read(32))
        p0 = np.frombuffer(fh.read(n * 12), "<f4").reshape(n, 3).copy()
    return n, nf, start, p0


def _meshcache(ob, path, start=-3.0):
    m = ob.modifiers.new("cache", "MESH_CACHE")
    m.cache_format = "PC2"
    m.filepath = path
    m.frame_start = start
    m.frame_scale = 1.0
    m.play_mode = "SCENE"
    m.time_mode = "FRAME"
    m.interpolation = "LINEAR"
    m.deform_mode = "OVERWRITE"
    return m


def _blur(a, sigma):
    """Gaussian blur of the last two axes (numpy only)."""
    r = max(1, int(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    for ax in (-1, -2):
        o = np.zeros_like(a)
        for i, w in enumerate(k):
            o += w * np.roll(a, i - r, axis=ax)
        a = o
    return a


def sand_loose_material(name="SandLoose", dust=True):
    """The sculpture's own sand (a copy of SandDamp) with (1) its grain and its micro-bump made of two octaves that
    cross-fade with the object's scale in the picture: at scale 1 it IS the sculpture's texture, at scale 8 it is
    that texture 8 times finer, i.e. the next sculpture's; nothing slides, the pattern stays on the surface;
    (2) dust=True: where the body is thin (height above the floor, in picture units) it breaks up into specks."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    base = bpy.data.materials.get("SandDamp") or sculpt.sand_material()
    mat = base.copy()
    mat.name = name
    nt = mat.node_tree
    N, K = nt.nodes, nt.links

    def math_(op, a_, b_=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a_, b_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                K.new(v, n.inputs[i])
        return n.outputs[0]
    vt = N.new("ShaderNodeVectorTransform")
    vt.vector_type, vt.convert_from, vt.convert_to = "VECTOR", "OBJECT", "WORLD"
    vt.inputs[0].default_value = (1.0, 0.0, 0.0)
    ln = N.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    K.new(vt.outputs[0], ln.inputs[0])
    S = ln.outputs["Value"]
    lg = math_("ADD", math_("LOGARITHM", S, 2.0), float(LOOK.get("grain_bias", -1.5)))
    fl = math_("FLOOR", lg)
    fr = math_("SUBTRACT", lg, fl)
    mr = N.new("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    K.new(fr, mr.inputs["Value"])
    frs = mr.outputs["Result"]
    p2 = math_("POWER", 2.0, fl)
    skip = ("rna_type", "name", "label", "location", "width", "height", "parent", "select", "type", "inputs",
            "outputs", "internal_links", "dimensions", "bl_idname")
    vor_pair = None
    for node in [n for n in N if n.type in ("TEX_VORONOI", "TEX_NOISE")]:
        sc0 = node.inputs["Scale"].default_value
        if sc0 < 10.0:              # the large soft mottling stays as it is
            continue
        sa = math_("MULTIPLY", p2, sc0)
        sb = math_("MULTIPLY", sa, 2.0)
        dup = N.new(node.bl_idname)
        for pr in node.bl_rna.properties:
            if pr.identifier in skip or pr.is_readonly:
                continue
            try:
                setattr(dup, pr.identifier, getattr(node, pr.identifier))
            except Exception:
                pass
        for i_, inp in enumerate(node.inputs):
            if inp.links:
                K.new(inp.links[0].from_socket, dup.inputs[i_])
            elif hasattr(inp, "default_value"):
                try:
                    dup.inputs[i_].default_value = inp.default_value
                except Exception:
                    pass
        K.new(sa, node.inputs["Scale"])
        K.new(sb, dup.inputs["Scale"])
        if node.type == "TEX_VORONOI":
            vor_pair = (node, dup)
        for oi, o in enumerate(node.outputs):
            dests = [l.to_socket for l in o.links]
            if not dests:
                continue
            mx = N.new("ShaderNodeMix")
            mx.data_type = "RGBA" if o.type == "RGBA" else ("VECTOR" if o.type == "VECTOR" else "FLOAT")
            ia, ib = {"RGBA": ("A_Color", "B_Color"), "VECTOR": ("A_Vector", "B_Vector"),
                      "FLOAT": ("A_Float", "B_Float")}[mx.data_type]
            ins = {s_.identifier: s_ for s_ in mx.inputs}
            K.new(frs, ins["Factor_Float"])
            K.new(o, ins[ia])
            K.new(dup.outputs[oi], ins[ib])
            res = next(s_ for s_ in mx.outputs if s_.enabled)
            for d_ in dests:
                K.new(res, d_)
    for b in [n for n in N if n.type == "BUMP"]:
        K.new(math_("DIVIDE", b.inputs["Distance"].default_value, S), b.inputs["Distance"])
    bs_ = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    sepc0 = next((n for n in N if n.type == "SEPARATE_COLOR"), None)
    if vor_pair is not None and sepc0 is not None and float(LOOK.get("gran", 0.11)) > 0:
        # loose sand is seen as GRAINS: each cell a little lighter or darker than its neighbours, and standing a
        # little proud, so the low sun rakes across it (the packed sculpture keeps its smoother skin)
        amp = float(LOOK.get("gran", 0.11))
        vm = N.new("ShaderNodeMapRange")
        vm.inputs["To Min"].default_value, vm.inputs["To Max"].default_value = 1.0 - amp, 1.0 + amp
        K.new(sepc0.outputs["Blue"], vm.inputs["Value"])
        cm = N.new("ShaderNodeVectorMath")
        cm.operation = "SCALE"
        K.new(bs_.inputs["Base Color"].links[0].from_socket, cm.inputs[0])
        K.new(vm.outputs["Result"], cm.inputs["Scale"])
        K.new(cm.outputs[0], bs_.inputs["Base Color"])
        dmx = N.new("ShaderNodeMix")
        dmx.data_type = "FLOAT"
        ins = {s_.identifier: s_ for s_ in dmx.inputs}
        K.new(frs, ins["Factor_Float"])
        K.new(vor_pair[0].outputs["Distance"], ins["A_Float"])
        K.new(vor_pair[1].outputs["Distance"], ins["B_Float"])
        bp = N.new("ShaderNodeBump")
        bp.invert = True
        bp.inputs["Strength"].default_value = float(LOOK.get("gran_bump", 0.32))
        K.new(math_("DIVIDE", float(LOOK.get("gran_d", 0.0035)), S), bp.inputs["Distance"])
        K.new(next(s_ for s_ in dmx.outputs if s_.enabled), bp.inputs["Height"])
        if bs_.inputs["Normal"].links:
            K.new(bs_.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
        K.new(bp.outputs[0], bs_.inputs["Normal"])
    if dust:
        out = next(x for x in N if x.type == "OUTPUT_MATERIAL" and x.is_active_output)
        src = out.inputs["Surface"].links[0].from_socket
        tc = N.new("ShaderNodeTexCoord")
        sep = N.new("ShaderNodeSeparateXYZ")
        K.new(tc.outputs["Object"], sep.inputs[0])
        hw = math_("MULTIPLY", math_("SUBTRACT", sep.outputs["Z"], C.Z_FLOOR), S)      # height in picture units
        cov = N.new("ShaderNodeMapRange")
        cov.inputs["From Min"].default_value = 0.0
        cov.inputs["From Max"].default_value = float(LOOK.get("dust_h", 0.018))
        K.new(hw, cov.inputs["Value"])
        sepc = next((n for n in N if n.type == "SEPARATE_COLOR"), None)
        rnd = sepc.outputs["Green"]
        al = math_("GREATER_THAN", cov.outputs["Result"], rnd)
        tr = N.new("ShaderNodeBsdfTransparent")
        mixs = N.new("ShaderNodeMixShader")
        K.new(al, mixs.inputs[0])
        K.new(tr.outputs[0], mixs.inputs[1])
        K.new(src, mixs.inputs[2])
        K.new(mixs.outputs[0], out.inputs["Surface"])
        for k_, v_ in dict(surface_render_method="DITHERED", use_transparent_shadow=True,
                           use_backface_culling=False).items():
            try:
                setattr(mat, k_, v_)
            except Exception as e:
                print("[sand mat]", k_, e)
    mat.pop("hazed", None)
    return mat


def sand_surface(station, k, tag, path):
    """The height field as a surface: a grid over the cells that ever hold sand, moved by a point cache."""
    src = os.path.join(ROOT, "cache", f"sandf_{k}_{tag}.npz")
    d = np.load(src)
    h = np.asarray(d["h"], np.float32)
    x0, y0, dx = float(d["x0"]), float(d["y0"]), float(d["dx"])
    nF = h.shape[0]
    if C.LAYOUT or LOOK.get("despike", 0):
        # the side caches (n3s) carry fins: one to seven cells standing far above the body (up to 6.5 on the pyramid
        # at f144, against a body of about 0.1).  Three passes lower any cell higher than 2.5x (and 0.03 above) the
        # highest of its eight neighbours to that height; then any cell over 3x its 5x5 median (+0.04) to 1.5x that
        # median.  Measured on the five n3s bodies: maxima 0.12-0.19 after (16:9: 0.07-0.10), volume -0.3 to -1.4 %.
        # Off in the 16:9 set (its caches have none).
        v0_, nfin = float(h.sum()), 0
        for _ in range(3):
            hp = np.pad(h, ((0, 0), (1, 1), (1, 1)))
            nb = np.zeros_like(h)
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    if dj or di:
                        nb = np.maximum(nb, hp[:, 1 + dj:1 + dj + h.shape[1], 1 + di:1 + di + h.shape[2]])
            fin = (h > 2.5 * nb) & (h > nb + 0.03)
            nfin += int(fin.sum())
            h = np.where(fin, nb, h).astype(np.float32)
        hp = np.pad(h, ((0, 0), (2, 2), (2, 2)))
        md = np.median(np.stack([hp[:, 2 + dj:2 + dj + h.shape[1], 2 + di:2 + di + h.shape[2]]
                                 for dj in range(-2, 3) for di in range(-2, 3)]), axis=0)
        fin = h > 3.0 * md + 0.04
        nfin += int(fin.sum())
        h = np.where(fin, 1.5 * md, h).astype(np.float32)
        print(f"[build] despike: {nfin} fin cells lowered; max now {float(h.max()):.3f}; volume {100 * (float(h.sum()) - v0_) / v0_:+.2f} %")
    turned = "grid_phi" in getattr(d, "files", [])
    if turned:
        # A turned nesting (camera B's loop).  Opus's grid lies in his pour frame: station = R(phi)(pour - o).  Here
        # it is resampled into the POCKET's frame (the station turned by -THETA: the lip is the straight row
        # y = POCKET_BACK and the mouth is at NEXT_MOLD_SAND, exactly as on the straight layout), so the cut row,
        # the closing row and the skirt below work unchanged and the slanted lip shows no stair-step.
        phi, gox, goy = float(d["grid_phi"]), float(d["grid_ox"]), float(d["grid_oy"])
        a_ = C.LIP_ANGLE - phi                               # pour = R(a_) lip + o'   (the lip frame: common.py)
        if C.LIP_ORIGIN != (0.0, 0.0):                       # station = O + R(LIP) lip = R(phi)(pour - o)
            cp_, sp_ = math.cos(-phi), math.sin(-phi)
            gox += cp_ * C.LIP_ORIGIN[0] - sp_ * C.LIP_ORIGIN[1]
            goy += sp_ * C.LIP_ORIGIN[0] + cp_ * C.LIP_ORIGIN[1]
        ca, sa = math.cos(a_), math.sin(a_)
        jj, ii = np.where((h > 2e-5).any(axis=0))
        ux, uy = x0 + dx * ii - gox, y0 + dx * jj - goy
        qx, qy = ca * ux + sa * uy, -sa * ux + ca * uy       # the sand's cells in the pocket's frame
        gx = np.arange(math.floor(qx.min() / dx) - 12, math.ceil(qx.max() / dx) + 13) * dx
        gy = np.arange(math.floor(qy.min() / dx) - 12, math.ceil(qy.max() / dx) + 13) * dx
        GX, GY = np.meshgrid(gx, gy)
        ci = (ca * GX - sa * GY + gox - x0) / dx
        cj = (sa * GX + ca * GY + goy - y0) / dx
        # bilinear, zero outside the source grid (Blender's Python has no scipy)
        Hs = np.pad(h, ((0, 0), (1, 1), (1, 1)))
        fi, fj = np.clip(ci + 1.0, 0.0, Hs.shape[2] - 1.001), np.clip(cj + 1.0, 0.0, Hs.shape[1] - 1.001)
        i_, j_ = fi.astype(np.int32), fj.astype(np.int32)
        wi, wj = (fi - i_).astype(np.float32), (fj - j_).astype(np.float32)
        h = (Hs[:, j_, i_] * (1 - wi) * (1 - wj) + Hs[:, j_, i_ + 1] * wi * (1 - wj)
             + Hs[:, j_ + 1, i_] * (1 - wi) * wj + Hs[:, j_ + 1, i_ + 1] * wi * wj).astype(np.float32)
        x0, y0 = float(gx[0]), float(gy[0])
        print(f"[build] sand field turned into the pocket's frame: {h.shape[2]}x{h.shape[1]} cells; "
              f"volume at the peak frame {float(d['h'].sum(axis=(1, 2)).max()) * dx * dx:.6f} -> "
              f"{float(h.sum(axis=(1, 2)).max()) * dx * dx:.6f}")
    elif abs(C.THETA) > 1e-9:
        print("[build] WARNING: the nesting is turned but this sand cache is for the straight layout")
    jj, ii = np.where((h > 2e-5).any(axis=0))
    m_ = 8
    j0, j1 = max(int(jj.min()) - m_, 0), min(int(jj.max()) + m_ + 1, h.shape[1])
    i0, i1 = max(int(ii.min()) - m_, 0), min(int(ii.max()) + m_ + 1, h.shape[2])
    h = h[:, j0:j1, i0:i1]
    ny, nx = h.shape[1:]
    # a thin skirt round every body of sand: the dusting (drawn as specks by the material where it is thin)
    rngf = np.random.default_rng(5).normal(size=h.shape[1:]).astype(np.float32)
    # cells the sand may be drawn in: everywhere above the funnel's mouth, between the rails below it
    Xc, Yc = np.meshgrid(x0 + dx * (i0 + np.arange(nx)), y0 + dx * (j0 + np.arange(ny)))
    y_e = C.LIP_BACK + 0.006
    fl_ = getattr(C, "FUNNEL_LEN", 0.0)
    if fl_ > 0 and getattr(C, "RAIL_H", 0.0) > 0:
        half = C.FUNNEL_THROAT + (Yc - y_e) * (C.FUNNEL_MOUTH - C.FUNNEL_THROAT) / fl_ - 0.5 * C.RAIL_T \
            * float(np.hypot(fl_, C.FUNNEL_MOUTH - C.FUNNEL_THROAT)) / fl_
        allow = (Yc >= y_e + fl_) | (np.abs(Xc) <= half)
    else:
        allow = np.ones_like(Xc, bool)
    soft = float(LOOK.get("soften", 1.5))
    ruf = float(LOOK.get("rough", 0.0020))
    sk = float(LOOK.get("skirt", 0.0052))
    if sk > 0:
        sg = float(LOOK.get("skirt_w", 0.023)) / dx
        for f in range(nF):
            S_f = C.SCALE ** path.f_u((f - 3) / C.FPS)
            if soft > 0:                      # no knife-edged crests: a pile of loose sand is soft
                h[f] = np.where(h[f] > 0, 0.4 * h[f] + 0.6 * _blur(h[f], soft), 0.0)
            if ruf > 0:
                nf = _blur(rngf, max(0.8, 0.010 / dx / S_f))
                nf /= max(1e-6, float(nf.std()))
                h[f] = np.where(h[f] > 0, np.maximum(h[f] + nf * np.minimum(0.15 * h[f], ruf / S_f), 0.0), 0.0)
            b = _blur(np.minimum(h[f], sk * 2.0) / (sk * 2.0), max(1.0, sg / S_f ** 0.6))
            h[f] = np.maximum(h[f], sk / S_f ** 0.6 * np.clip(b * 1.6, 0.0, 1.0))
            h[f][~allow] = 0.0                # the dust fringe does not creep past a rail
    # ... and nothing STANDS over it either (the director, 18:05, on the stations with 2.3x the castle's sand: "a
    # rounded lump of dough that droops over the edge ... dry sand cannot overhang ... the leading face falling away
    # the moment it passes the lip"): at the lip the body can stand no higher than a slope at the angle of repose
    # rising from the edge; what the simulation holds above that line there is the sand already going over, which
    # is drawn as the falling sheet.  (The castle's and the starfish's low piles never reach that line: their
    # surfaces come out byte-identical.)
    lr = float(LOOK.get("lip_repose", 0.62 if k >= 2 else 0.0))     # stations 2-4 only: 0 and 1 stay as approved
    if lr > 0:
        ramp = np.maximum(lr * (Yc - (C.LIP_BACK + 0.0055)) + float(LOOK.get("lip_h0", 0.004)), 0.0).astype(np.float32)
        for f in range(nF):
            h[f] = np.minimum(h[f], ramp)
    # the grid ends on the floor's edge above the pocket (y = POCKET_BACK + the 0.006 chamfer): nothing hangs over it
    jcut = int(np.ceil((C.LIP_BACK + 0.0055 - (y0 + dx * j0)) / dx))
    if jcut > 0:
        h = h[:, jcut:, :]
        j0 += jcut
        ny = h.shape[1]
    X, Y = np.meshgrid(x0 + dx * (i0 + np.arange(nx)), y0 + dx * (j0 + np.arange(ny)))
    Z3 = C.Z_FLOOR + h - SAND_SINK
    # close the body at the edge: one more row under the first, on the floor, so the sand banked against the kerb
    # (and the stream in the gate) has a front face instead of an open section
    X = np.concatenate([X[:1], X], 0)
    Y = np.concatenate([Y[:1] - 0.0004, Y], 0)
    Z3 = np.concatenate([np.full_like(Z3[:, :1], C.Z_FLOOR - 0.003), Z3], 1)
    ny += 1
    P = np.empty((nF, ny * nx, 3), np.float32)
    P[:, :, 0] = X.ravel()
    P[:, :, 1] = Y.ravel()
    P[:, :, 2] = Z3.reshape(nF, -1)
    pc2 = os.path.join(ROOT, "cache", f"sandf_{k}_{tag}_surf.pc2")
    same = False
    if os.path.exists(pc2) and os.path.getsize(pc2) == 32 + P.size * 4:
        with open(pc2, "rb") as fh:
            fh.seek(32)
            same = fh.read() == np.ascontiguousarray(P, "<f4").tobytes()
    if not same:              # (a render may be reading it: it is rewritten only when it would differ)
        _pc2_write(pc2, P)
    me = bpy.data.meshes.new("SAND_FIELD")
    nv, nq = nx * ny, (nx - 1) * (ny - 1)
    me.vertices.add(nv)
    me.vertices.foreach_set("co", P[3].ravel())
    idx = np.arange(nv, dtype=np.int32).reshape(ny, nx)
    quads = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1)
    me.loops.add(nq * 4)
    me.loops.foreach_set("vertex_index", quads)
    me.polygons.add(nq)
    me.polygons.foreach_set("loop_start", np.arange(0, nq * 4, 4, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(nq, 4, np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(nq, bool))
    me.update(calc_edges=True)
    me.materials.append(sand_loose_material())
    ob = bpy.data.objects.new("SAND_FIELD", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = station
    if turned:
        ob.rotation_euler = (0.0, 0.0, C.LIP_ANGLE)      # the lip frame -> station
        ob.location = (C.LIP_ORIGIN[0], C.LIP_ORIGIN[1], 0.0)
    _meshcache(ob, pc2)
    print(f"[build] sand surface: {nx}x{ny} cells of {dx}, {nF} frames, max h {float(h.max()):.3f} -> {os.path.basename(pc2)}")
    return ob


def _scoop_numbers(k):
    """The dome slide's numbers of station k (cache/crumble_<k>_geom.json "scoop" over the defaults) and its spec, or
    (None, None) where the station's loss is not a slide."""
    import json
    fp, gp = (os.path.join(ROOT, "cache", f"crumble_{k}{e}.json") for e in ("", "_geom"))
    if not (os.path.exists(fp) and os.path.exists(gp)) or not LOOK.get("crumble", 1):
        return None, None
    gm = json.load(open(gp))
    if "scoop" not in gm:
        return None, None
    S_ = dict(az=-51.4, ha=12.0, z0=0.40, z1=0.742, D=0.04, soft=0.25, hex=0.0, top=0.10, bot=0.5, pw=0.7,
              a=0.46, c=0.65, zc=0.09, toe_ha=16.0, toe_z0=0.12, toe_z1=0.42, B=0.0, vol=0.0, lean=0.006,
              dark=float(LOOK.get("break_dark", 1.7)), order=0.5, gamma=1.0)
    S_.update({k_: float(v_) for k_, v_ in gm["scoop"].items() if isinstance(v_, (int, float))})
    for k_ in list(S_):
        if "sc_" + k_ in LOOK:
            S_[k_] = float(LOOK["sc_" + k_])
    return S_, json.load(open(fp))


def _spray_apron(g, geo, k):
    """On the two domes the sand that stays is an apron swelling out of the wall below the scar (crumble_scoop's
    toe).  The simulation's stream hugs the ORIGINAL wall, so the apron swallowed it (Neon, 17:12: "the stream only
    peeks out below").  The stream's points are moved out with the very same field, a little proud of it: the sand
    runs over the apron.  Points are in the station's coordinates; elsewhere the field is zero."""
    S_, spec = _scoop_numbers(k)
    if S_ is None or S_["B"] <= 0.0 or S_["order"]:
        return geo
    N, K = g.nodes, g.links

    def m(op, a_, b_=None, c_=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a_, b_, c_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                K.new(v, n.inputs[i])
        return n.outputs[0]
    vtab = {int(r_[0]): float(r_[1]) for r_ in spec["per_frame"]["rows"]}
    shed = lambda f: vtab.get(f, 0.0 if f < 0 else 1.0)
    Vc_ = float(spec["packed_volume_target"])
    Vt_ = max(S_["vol"], Vc_)
    Vm_ = Vt_ - Vc_
    p2 = lambda f: shed(f) if Vm_ < 1e-7 else min(1.0, max(0.0, (Vt_ * shed(f) ** S_["gamma"] - Vc_ * shed(f)) / Vm_))
    v = N.new("ShaderNodeValue")
    v.name = "apron"
    for f in FR:
        v.outputs[0].default_value = S_["B"] * p2(f) + 0.004 * min(1.0, 8.0 * p2(f))
        v.outputs[0].keyframe_insert("default_value", frame=f)
    set_interp(g, "LINEAR")
    pos = N.new("GeometryNodeInputPosition")
    sx = N.new("ShaderNodeSeparateXYZ")
    K.new(pos.outputs[0], sx.inputs[0])
    x = m("SUBTRACT", sx.outputs[0], C.SCULPT_POS[0])
    y = m("SUBTRACT", sx.outputs[1], C.SCULPT_POS[1])
    z = m("SUBTRACT", sx.outputs[2], C.Z_FLOOR)
    daz = m("ABSOLUTE", m("SUBTRACT", m("ARCTAN2", y, x), math.radians(S_["az"])))
    ssn = N.new("ShaderNodeMapRange")
    ssn.interpolation_type = "SMOOTHSTEP"
    ssn.inputs["From Min"].default_value, ssn.inputs["From Max"].default_value = 0.45, 1.0
    K.new(m("DIVIDE", daz, math.radians(S_["toe_ha"])), ssn.inputs["Value"])
    cl = N.new("ShaderNodeClamp")
    K.new(m("DIVIDE", m("SUBTRACT", z, S_["toe_z0"]), S_["toe_z1"] - S_["toe_z0"]), cl.inputs["Value"])
    tt = cl.outputs[0]
    Wt = m("MULTIPLY", m("SUBTRACT", 1.0, ssn.outputs["Result"]), m("MULTIPLY", m("MULTIPLY", tt, m("SUBTRACT", 1.0, tt)), 4.0))
    amt = m("MULTIPLY", Wt, v.outputs[0])
    if not S_["hex"]:
        # ... and INTO the scar (17:40: the stream is now born at the upper break and runs down the scar's face):
        # the points sink with the scar's floor, a little proud of it
        vs = N.new("ShaderNodeValue")
        vs.name = "scar"
        for f in FR:
            pg = shed(f) ** S_["gamma"]
            vs.outputs[0].default_value = max(0.0, S_["D"] * pg - 0.004 * min(1.0, 8.0 * pg))
            vs.outputs[0].keyframe_insert("default_value", frame=f)
        set_interp(g, "LINEAR")
        z0, z1 = S_["z0"], S_["z1"]

        def ss(v_, a_, b_):
            n = N.new("ShaderNodeMapRange")
            n.interpolation_type = "SMOOTHSTEP"
            n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a_, b_
            K.new(v_, n.inputs["Value"])
            return n.outputs["Result"]
        an = m("DIVIDE", daz, math.radians(S_["ha"]))
        Wa = m("POWER", m("MAXIMUM", m("COSINE", m("MULTIPLY", m("MINIMUM", an, 1.0), 0.5 * PI)), 0.0), S_["pw"])
        Wz = m("MULTIPLY", ss(z, z0, z0 + S_["bot"] * (z1 - z0)), m("SUBTRACT", 1.0, ss(z, z1 - S_["top"] * (z1 - z0), z1)))
        amt = m("SUBTRACT", amt, m("MULTIPLY", m("MULTIPLY", Wa, Wz), vs.outputs[0]))
    nxr, nyr = m("DIVIDE", x, S_["a"] ** 2), m("DIVIDE", y, S_["a"] ** 2)
    nzr = m("DIVIDE", m("SUBTRACT", z, S_["zc"]), S_["c"] ** 2)
    ln = m("SQRT", m("ADD", m("ADD", m("MULTIPLY", nxr, nxr), m("MULTIPLY", nyr, nyr)), m("MULTIPLY", nzr, nzr)))
    cz = N.new("ShaderNodeCombineXYZ")
    for i_, c_ in enumerate((nxr, nyr, nzr)):
        K.new(m("MULTIPLY", m("DIVIDE", c_, ln), amt), cz.inputs[i_])
    spn = N.new("GeometryNodeSetPosition")
    K.new(geo, spn.inputs["Geometry"])
    K.new(cz.outputs[0], spn.inputs["Offset"])
    print(f"[build] spray: the stream rides station {k}'s scar (to {S_['D']:.3f} in) and apron (to {S_['B'] + 0.004:.3f} out)")
    return spn.outputs[0]


def sand_spray(station, k, tag, path):
    """The points where sand is in the air (trickles on the wall, the front before the bristles, the curtain over
    the edge): specks of the same sand, a constant size in the picture."""
    pc2 = os.path.join(ROOT, "cache", f"sandf_{k}_{tag}_spray.pc2")
    if not os.path.exists(pc2):
        print("[build] no spray cache", pc2)
        return None
    n, nf, start, p0 = _pc2_head(pc2)
    me = bpy.data.meshes.new("SAND_SPRAY")
    me.vertices.add(n)
    me.vertices.foreach_set("co", p0.ravel())
    me.update()
    kd = np.zeros(n, np.float32)
    try:
        kk = np.load(os.path.join(ROOT, "cache", f"sandf_{k}_{tag}.npz"))["kind"]
        kd[:min(n, len(kk))] = kk[:n]
    except Exception as e:
        print("[build] spray kinds not read:", e)
    me.attributes.new("kind", "FLOAT", "POINT").data.foreach_set("value", kd)
    # the frame each point comes to rest (read from the cache): a grain that has left the sculpture is drawn until it
    # has landed and no longer. (One gate for all of them cut 94 in the air at f120, and at f134 a tuft of long-landed
    # ones, uncovered when the brush took their pile away, went out in one frame: Astra.)
    te = np.full(n, -1.0e9, np.float32)
    tb = np.full(n, 1.0e9, np.float32)       # ... and the frame it first moves (a grain parked at the source before its turn is not drawn)
    try:
        P = np.memmap(pc2, dtype="<f4", mode="r", offset=32, shape=(nf, n, 3))
        prev = np.array(P[0])
        for j in range(1, nf):
            cur = np.array(P[j])
            mv_ = np.abs(cur - prev).max(axis=1) > 1e-6
            te[mv_] = start + j
            tb[mv_ & (tb > 1.0e8)] = start + j
            prev = cur
        del P
    except Exception as e:
        print("[build] spray rest frames not read:", e)
    me.attributes.new("tend", "FLOAT", "POINT").data.foreach_set("value", te)
    me.attributes.new("tbeg", "FLOAT", "POINT").data.foreach_set("value", tb)
    if (kd < 0.5).any():
        print(f"[build] spray rest frames: kind 0 last {te[kd < 0.5].max():.0f}, never moving {int((te[kd < 0.5] < -1e8).sum())}")
    else:
        print("[build] spray: no kind-0 points (the fall is drawn as grains)")
    ob = bpy.data.objects.new("SAND_SPRAY", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = station
    _meshcache(ob, pc2)
    mat = sand_loose_material("SandSpray", dust=False)
    if not mat.get("sprayed"):
        nt_ = mat.node_tree
        bs = next(n_ for n_ in nt_.nodes if n_.type == "BSDF_PRINCIPLED")
        gain = float(LOOK.get("spray_gain", 1.06))      # (1.5 with a glow read as "a pale towel": falling sand takes the wall's shade)
        mul = nt_.nodes.new("ShaderNodeVectorMath")
        mul.operation = "MULTIPLY"
        at = nt_.nodes.new("ShaderNodeAttribute")
        at.attribute_name = "kind"
        d1 = nt_.nodes.new("ShaderNodeMath")          # 1 where kind == 1
        d1.operation = "COMPARE"
        d1.inputs[1].default_value, d1.inputs[2].default_value = 1.0, 0.3
        nt_.links.new(at.outputs["Fac"], d1.inputs[0])
        gm = nt_.nodes.new("ShaderNodeMapRange")
        gm.inputs["To Min"].default_value, gm.inputs["To Max"].default_value = gain, 1.0
        nt_.links.new(d1.outputs[0], gm.inputs["Value"])
        mul.operation = "SCALE"
        nt_.links.new(gm.outputs["Result"], mul.inputs["Scale"])
        nt_.links.new(bs.inputs["Base Color"].links[0].from_socket, mul.inputs[0])
        d2 = nt_.nodes.new("ShaderNodeMath")          # 1 where kind == 2 (the sheet into the mold: lighter, as it was)
        d2.operation = "COMPARE"
        d2.inputs[1].default_value, d2.inputs[2].default_value = 2.0, 0.3
        nt_.links.new(at.outputs["Fac"], d2.inputs[0])
        g2 = nt_.nodes.new("ShaderNodeMapRange")
        g2.inputs["To Min"].default_value, g2.inputs["To Max"].default_value = 1.0, float(LOOK.get("curtain_gain", 1.5)) / gain
        nt_.links.new(d2.outputs[0], g2.inputs["Value"])
        mul2 = nt_.nodes.new("ShaderNodeVectorMath")
        mul2.operation = "SCALE"
        nt_.links.new(mul.outputs[0], mul2.inputs[0])
        nt_.links.new(g2.outputs["Result"], mul2.inputs["Scale"])
        nt_.links.new(mul2.outputs[0], bs.inputs["Base Color"])
        nt_.links.new(mul2.outputs[0], bs.inputs["Emission Color"])
        e2 = nt_.nodes.new("ShaderNodeMapRange")
        e2.inputs["To Min"].default_value, e2.inputs["To Max"].default_value = 0.0, float(LOOK.get("curtain_glow", 0.3))
        nt_.links.new(d2.outputs[0], e2.inputs["Value"])
        em = nt_.nodes.new("ShaderNodeMapRange")
        em.inputs["To Min"].default_value, em.inputs["To Max"].default_value = float(LOOK.get("spray_glow", 0.03)), 0.0
        nt_.links.new(d1.outputs[0], em.inputs["Value"])
        ea = nt_.nodes.new("ShaderNodeMath")
        ea.operation = "MAXIMUM"
        nt_.links.new(em.outputs["Result"], ea.inputs[0])
        nt_.links.new(e2.outputs["Result"], ea.inputs[1])
        nt_.links.new(ea.outputs[0], bs.inputs["Emission Strength"])
        mat["sprayed"] = 1
    g = bpy.data.node_groups.new("FABLE_spray", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, K = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    sv = N.new("ShaderNodeValue")
    sv.name = "S"
    for f in FR:
        sv.outputs[0].default_value = C.SCALE ** path.f_u(f / C.FPS)
        sv.outputs[0].keyframe_insert("default_value", frame=f)
    set_interp(g, "LINEAR")
    ico = N.new("GeometryNodeMeshUVSphere")          # 4 x 2: an octahedron; a speck is about a pixel
    ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Segments"].default_value = 4
    ico.inputs["Rings"].default_value = 2
    rv = N.new("FunctionNodeRandomValue")
    rv.data_type = "FLOAT"
    en = lambda socks, name: next(s_ for s_ in socks if s_.name == name and s_.enabled)
    en(rv.inputs, "Min").default_value = 0.65
    en(rv.inputs, "Max").default_value = 1.25
    dv = N.new("ShaderNodeMath")
    dv.operation = "DIVIDE"
    dv.inputs[0].default_value = float(LOOK.get("spray_r", 0.0022))
    K.new(sv.outputs[0], dv.inputs[1])
    mu = N.new("ShaderNodeMath")
    mu.operation = "MULTIPLY"
    K.new(dv.outputs[0], mu.inputs[0])
    K.new(en(rv.outputs, "Value"), mu.inputs[1])
    m2p = N.new("GeometryNodeMeshToPoints")
    K.new(gi.outputs[0], m2p.inputs["Mesh"])
    dup = N.new("GeometryNodeDuplicateElements")
    dup.domain = "POINT"
    dup.inputs["Amount"].default_value = int(LOOK.get("spray_n", 4))
    K.new(_spray_apron(g, m2p.outputs[0], k), dup.inputs["Geometry"])
    rvv = N.new("FunctionNodeRandomValue")
    rvv.data_type = "FLOAT_VECTOR"
    # (14:45: strung straight down, the duplicates of a wide sheet read as combed strands, "a woven scarf": they are
    # scattered sideways as much as down)
    en(rvv.inputs, "Min").default_value = (-0.0045, -0.0045, -float(LOOK.get("spray_len", 0.009)))
    en(rvv.inputs, "Max").default_value = (0.0045, 0.0045, 0.0)
    en(rvv.inputs, "Seed").default_value = 7
    sc_ = N.new("ShaderNodeVectorMath")
    sc_.operation = "SCALE"
    # kind 1 (the front rolling ahead of the bristles) is not falling: its specks are scattered, not strung out
    rv1 = N.new("FunctionNodeRandomValue")
    rv1.data_type = "FLOAT_VECTOR"
    en(rv1.inputs, "Min").default_value = (-0.004, -0.004, -0.001)
    en(rv1.inputs, "Max").default_value = (0.004, 0.004, 0.004)
    en(rv1.inputs, "Seed").default_value = 11
    kn = N.new("GeometryNodeInputNamedAttribute")
    kn.data_type = "FLOAT"
    kn.inputs["Name"].default_value = "kind"
    is1 = N.new("FunctionNodeCompare")
    is1.data_type, is1.operation = "FLOAT", "EQUAL"
    K.new(next(o for o in kn.outputs if o.name == "Attribute" and o.enabled), is1.inputs[0])
    is1.inputs[1].default_value = 1.0
    is1.inputs["Epsilon"].default_value = 0.25
    swv = N.new("GeometryNodeSwitch")
    swv.input_type = "VECTOR"
    K.new(is1.outputs[0], swv.inputs["Switch"])
    rv2 = N.new("FunctionNodeRandomValue")
    rv2.data_type = "FLOAT_VECTOR"
    en(rv2.inputs, "Min").default_value = (-0.0012, -0.0012, -0.014)
    en(rv2.inputs, "Max").default_value = (0.0012, 0.0012, 0.0)
    en(rv2.inputs, "Seed").default_value = 7
    is2g = N.new("FunctionNodeCompare")
    is2g.data_type, is2g.operation = "FLOAT", "EQUAL"
    K.new(next(o for o in kn.outputs if o.name == "Attribute" and o.enabled), is2g.inputs[0])
    is2g.inputs[1].default_value = 2.0
    is2g.inputs["Epsilon"].default_value = 0.25
    sw2 = N.new("GeometryNodeSwitch")
    sw2.input_type = "VECTOR"
    K.new(is2g.outputs[0], sw2.inputs["Switch"])
    K.new(en(rvv.outputs, "Value"), sw2.inputs["False"])
    K.new(en(rv2.outputs, "Value"), sw2.inputs["True"])
    K.new(sw2.outputs[0], swv.inputs["False"])
    K.new(en(rv1.outputs, "Value"), swv.inputs["True"])
    K.new(swv.outputs[0], sc_.inputs[0])
    inv = N.new("ShaderNodeMath")
    inv.operation = "DIVIDE"
    inv.inputs[0].default_value = 1.0
    K.new(sv.outputs[0], inv.inputs[1])
    K.new(inv.outputs[0], sc_.inputs["Scale"])
    spo = N.new("GeometryNodeSetPosition")
    K.new(dup.outputs["Geometry"], spo.inputs["Geometry"])
    K.new(sc_.outputs[0], spo.inputs["Offset"])
    iop = N.new("GeometryNodeInstanceOnPoints")
    K.new(spo.outputs[0], iop.inputs["Points"])
    K.new(ico.outputs["Mesh"], iop.inputs["Instance"])
    pz = N.new("GeometryNodeInputPosition")
    sx = N.new("ShaderNodeSeparateXYZ")
    if abs(C.LIP_ANGLE) > 1e-9:
        # the rules below are written in the lip frame (lip along X at y = LIP_BACK, mouth at NEXT_MOLD_LIP; as
        # delivered the pocket's frame): the points are in the station's, so they are moved by -LIP_ORIGIN and
        # turned by -LIP_ANGLE first
        mv = N.new("ShaderNodeVectorMath")
        mv.operation = "SUBTRACT"
        K.new(pz.outputs[0], mv.inputs[0])
        mv.inputs[1].default_value = (C.LIP_ORIGIN[0], C.LIP_ORIGIN[1], 0.0)
        vr = N.new("ShaderNodeVectorRotate")
        vr.rotation_type = "Z_AXIS"
        vr.invert = False
        K.new(mv.outputs[0], vr.inputs["Vector"])
        vr.inputs["Center"].default_value = (0.0, 0.0, 0.0)
        vr.inputs["Angle"].default_value = -C.LIP_ANGLE
        K.new(vr.outputs[0], sx.inputs[0])
    else:
        K.new(pz.outputs[0], sx.inputs[0])
    low = N.new("ShaderNodeMath")
    low.operation = "LESS_THAN"
    K.new(sx.outputs["Z"], low.inputs[0])
    low.inputs[1].default_value = C.Z_FLOOR - 0.002
    dxy = N.new("ShaderNodeVectorMath")
    dxy.operation = "DISTANCE"
    cxy = N.new("ShaderNodeCombineXYZ")
    K.new(sx.outputs["X"], cxy.inputs[0])
    K.new(sx.outputs["Y"], cxy.inputs[1])
    K.new(cxy.outputs[0], dxy.inputs[0])
    dxy.inputs[1].default_value = (C.NEXT_MOLD_LIP[0], C.NEXT_MOLD_LIP[1], 0.0)
    far = N.new("ShaderNodeMath")
    far.operation = "GREATER_THAN"
    K.new(dxy.outputs["Value"], far.inputs[0])
    far.inputs[1].default_value = 0.075
    hid = N.new("ShaderNodeMath")
    hid.operation = "MULTIPLY"
    K.new(low.outputs[0], hid.inputs[0])
    K.new(far.outputs[0], hid.inputs[1])
    # ... nor is anything drawn past the kerb's line outside the gate (points parked at the foot of the kerb)
    pk = N.new("ShaderNodeMath")
    pk.operation = "LESS_THAN"
    K.new(sx.outputs["Y"], pk.inputs[0])
    pk.inputs[1].default_value = C.LIP_BACK + getattr(C, "KERB_T", 0.006)
    gx_ = N.new("ShaderNodeMath")                  # across the gate, measured from the mouth's x (0 as delivered)
    gx_.operation = "SUBTRACT"
    K.new(sx.outputs["X"], gx_.inputs[0])
    gx_.inputs[1].default_value = C.NEXT_MOLD_LIP[0]
    ax = N.new("ShaderNodeMath")
    ax.operation = "ABSOLUTE"
    K.new(gx_.outputs[0], ax.inputs[0])
    og = N.new("ShaderNodeMath")
    og.operation = "GREATER_THAN"
    K.new(ax.outputs[0], og.inputs[0])
    og.inputs[1].default_value = getattr(C, "GATE_HALF", 0.05) + 0.012
    h2 = N.new("ShaderNodeMath")
    h2.operation = "MULTIPLY"
    K.new(pk.outputs[0], h2.inputs[0])
    K.new(og.outputs[0], h2.inputs[1])
    hmax_ = N.new("ShaderNodeMath")
    hmax_.operation = "MAXIMUM"
    K.new(hid.outputs[0], hmax_.inputs[0])
    K.new(h2.outputs[0], hmax_.inputs[1])
    # ... and the slides' points (kind 0) are drawn only while slides run: before the first one and after the last
    # has landed, a point waiting in the wall (or left on it) could show as a bright speck
    stm = N.new("GeometryNodeInputSceneTime")
    f0_, f1_ = C.EV["fall"][0] * C.FPS - 1.0, C.EV["fall"][1] * C.FPS + 32.0      # (to f134: with f14's scatter at the foot the last grain lands f132; at f120 94 were cut in the air)
    early = N.new("ShaderNodeMath")
    early.operation = "LESS_THAN"
    K.new(stm.outputs["Frame"], early.inputs[0])
    early.inputs[1].default_value = f0_
    tn = N.new("GeometryNodeInputNamedAttribute")
    tn.data_type = "FLOAT"
    tn.inputs["Name"].default_value = "tend"
    tl = N.new("ShaderNodeMath")
    tl.operation = "ADD"
    K.new(next(o for o in tn.outputs if o.name == "Attribute" and o.enabled), tl.inputs[0])
    tl.inputs[1].default_value = float(LOOK.get("rest_hold", 1.5))
    late = N.new("ShaderNodeMath")
    late.operation = "GREATER_THAN"
    K.new(stm.outputs["Frame"], late.inputs[0])
    K.new(tl.outputs[0], late.inputs[1])
    off0 = N.new("ShaderNodeMath")
    off0.operation = "MAXIMUM"
    K.new(early.outputs[0], off0.inputs[0])
    K.new(late.outputs[0], off0.inputs[1])
    if k != 0:
        # (Astra, 17:20, starfish: a pale speck on the terrace nose from f44, the grains parked at the source before
        # their turn.  The castle's are hidden behind its tooth's foot and its scene stays as approved.)
        tbn = N.new("GeometryNodeInputNamedAttribute")
        tbn.data_type = "FLOAT"
        tbn.inputs["Name"].default_value = "tbeg"
        tb_ = N.new("ShaderNodeMath")
        tb_.operation = "SUBTRACT"
        K.new(next(o for o in tbn.outputs if o.name == "Attribute" and o.enabled), tb_.inputs[0])
        tb_.inputs[1].default_value = 0.25
        e2 = N.new("ShaderNodeMath")
        e2.operation = "LESS_THAN"
        K.new(stm.outputs["Frame"], e2.inputs[0])
        K.new(tb_.outputs[0], e2.inputs[1])
        o2 = N.new("ShaderNodeMath")
        o2.operation = "MAXIMUM"
        K.new(off0.outputs[0], o2.inputs[0])
        K.new(e2.outputs[0], o2.inputs[1])
        off0 = o2
    is0 = N.new("FunctionNodeCompare")
    is0.data_type, is0.operation = "FLOAT", "EQUAL"
    K.new(next(o for o in kn.outputs if o.name == "Attribute" and o.enabled), is0.inputs[0])
    is0.inputs[1].default_value = 0.0
    is0.inputs["Epsilon"].default_value = 0.25
    h0 = N.new("ShaderNodeMath")
    h0.operation = "MULTIPLY"
    K.new(off0.outputs[0], h0.inputs[0])
    K.new(is0.outputs[0], h0.inputs[1])
    hall0 = N.new("ShaderNodeMath")
    hall0.operation = "MAXIMUM"
    K.new(hmax_.outputs[0], hall0.inputs[0])
    K.new(h0.outputs[0], hall0.inputs[1])
    # ... and nothing is drawn within 0.012 of the cavity's bottom: a point that sinks where it lands on the empty
    # mold's floor would show through the thin plastic for a frame (Astra, f169 of the Short)
    deep = N.new("ShaderNodeMath")
    deep.operation = "LESS_THAN"
    K.new(sx.outputs["Z"], deep.inputs[0])
    deep.inputs[1].default_value = C.Z_FLOOR - C.HS / C.SCALE + 0.012
    hall1 = N.new("ShaderNodeMath")
    hall1.operation = "MAXIMUM"
    K.new(hall0.outputs[0], hall1.inputs[0])
    K.new(deep.outputs[0], hall1.inputs[1])
    # ... nor in the lower half of the cup away from its axis: a stepped mold is narrower down there, and a point
    # that sinks past the step would be outside the plastic (Astra, p8: one frame, f169)
    mid = N.new("ShaderNodeMath")
    mid.operation = "LESS_THAN"
    K.new(sx.outputs["Z"], mid.inputs[0])
    mid.inputs[1].default_value = C.Z_FLOOR - 0.046
    off_ax = N.new("ShaderNodeMath")
    off_ax.operation = "GREATER_THAN"
    K.new(dxy.outputs["Value"], off_ax.inputs[0])
    off_ax.inputs[1].default_value = 0.017
    stepd = N.new("ShaderNodeMath")
    stepd.operation = "MULTIPLY"
    K.new(mid.outputs[0], stepd.inputs[0])
    K.new(off_ax.outputs[0], stepd.inputs[1])
    hall = N.new("ShaderNodeMath")
    hall.operation = "MAXIMUM"
    K.new(hall1.outputs[0], hall.inputs[0])
    K.new(stepd.outputs[0], hall.inputs[1])
    shw = N.new("ShaderNodeMath")
    shw.operation = "SUBTRACT"
    shw.inputs[0].default_value = 1.0
    K.new(hall.outputs[0], shw.inputs[1])
    k1s = N.new("ShaderNodeMapRange")                # kind 1 -> 0.7 of the size
    k1s.inputs["From Min"].default_value, k1s.inputs["From Max"].default_value = 0.0, 1.0
    k1s.inputs["To Min"].default_value, k1s.inputs["To Max"].default_value = 1.0, float(LOOK.get("front_r", 0.7))
    K.new(is1.outputs[0], k1s.inputs["Value"])
    mu2 = N.new("ShaderNodeMath")
    mu2.operation = "MULTIPLY"
    K.new(mu.outputs[0], mu2.inputs[0])
    K.new(shw.outputs[0], mu2.inputs[1])
    mu3 = N.new("ShaderNodeMath")
    mu3.operation = "MULTIPLY"
    K.new(mu2.outputs[0], mu3.inputs[0])
    K.new(k1s.outputs["Result"], mu3.inputs[1])
    is2 = N.new("FunctionNodeCompare")
    is2.data_type, is2.operation = "FLOAT", "EQUAL"
    K.new(next(o for o in kn.outputs if o.name == "Attribute" and o.enabled), is2.inputs[0])
    is2.inputs[1].default_value = 2.0
    is2.inputs["Epsilon"].default_value = 0.25
    k2s = N.new("ShaderNodeMapRange")
    k2s.inputs["From Min"].default_value, k2s.inputs["From Max"].default_value = 0.0, 1.0
    k2s.inputs["To Min"].default_value, k2s.inputs["To Max"].default_value = 1.0, float(LOOK.get("curtain_r", 1.5))
    K.new(is2.outputs[0], k2s.inputs["Value"])
    mu4 = N.new("ShaderNodeMath")
    mu4.operation = "MULTIPLY"
    K.new(mu3.outputs[0], mu4.inputs[0])
    K.new(k2s.outputs["Result"], mu4.inputs[1])
    # kind 0 (the sand leaving the sculpture): since the second proof it is ONE sheet off one tooth, seen nearly
    # edge-on along the castle's outline; its specks are drawn larger so it reads as a ribbon of falling sand
    k0s = N.new("ShaderNodeMapRange")
    k0s.inputs["From Min"].default_value, k0s.inputs["From Max"].default_value = 0.0, 1.0
    k0s.inputs["To Min"].default_value, k0s.inputs["To Max"].default_value = 1.0, float(LOOK.get("slide_r", 1.0))
    K.new(is0.outputs[0], k0s.inputs["Value"])
    mu5 = N.new("ShaderNodeMath")
    mu5.operation = "MULTIPLY"
    K.new(mu4.outputs[0], mu5.inputs[0])
    K.new(k0s.outputs["Result"], mu5.inputs[1])
    K.new(mu5.outputs[0], iop.inputs["Scale"])
    rl = N.new("GeometryNodeRealizeInstances")
    K.new(iop.outputs[0], rl.inputs[0])
    sm_ = N.new("GeometryNodeSetShadeSmooth")
    K.new(rl.outputs[0], sm_.inputs[0])
    smat = N.new("GeometryNodeSetMaterial")
    smat.inputs["Material"].default_value = mat
    K.new(sm_.outputs[0], smat.inputs[0])
    K.new(smat.outputs[0], go.inputs[0])
    md = ob.modifiers.new("spray", "NODES")
    md.node_group = g
    print(f"[build] sand spray: {n} points, {nf} frames")
    return ob


def wall_scars(sp, k, tag):
    """Where a slide of sand leaves the sculpture it loses a little: a shallow, slightly darker (freshly damp)
    patch forms on the wall as the stream starts, so the eye can see where each drift came from.  The simulation
    lists the places (sources: x, y, z on the surface in the station frame, ., t0, t1, volume, patch radius)."""
    d = np.load(os.path.join(ROOT, "cache", f"sandf_{k}_{tag}.npz"))
    if "sources" not in d.files or len(d["sources"]) == 0 or not LOOK.get("scars", 1):
        return
    src = np.asarray(d["sources"], float)
    g = bpy.data.node_groups.new("FABLE_scars", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, K = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    pos, nrm, tm = N.new("GeometryNodeInputPosition"), N.new("GeometryNodeInputNormal"), N.new("GeometryNodeInputSceneTime")

    def math_(op, a_, b_=None, clamp=False):
        n = N.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        for i, v in enumerate((a_, b_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                K.new(v, n.inputs[i])
        return n.outputs[0]

    def lin(v, f0, f1):
        n = N.new("ShaderNodeMapRange")
        n.clamp = True
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = f0, f1
        K.new(v, n.inputs["Value"])
        return n.outputs["Result"]
    scar = None
    track = None
    gain_r = float(LOOK.get("scar_r", 1.0))
    for row in src:
        x, y, z, t0, t1, rad = row[0], row[1], row[2], row[4], row[5], max(0.02, float(row[7])) * gain_r
        dn = N.new("ShaderNodeVectorMath")
        dn.operation = "DISTANCE"
        K.new(pos.outputs[0], dn.inputs[0])
        dn.inputs[1].default_value = (x - C.SCULPT_POS[0], y - C.SCULPT_POS[1], z - C.SCULPT_POS[2])
        m = lin(dn.outputs["Value"], rad * 1.25, rad * 0.35)
        m = math_("MULTIPLY", m, lin(tm.outputs["Frame"], t0 * C.FPS, (t0 + min(0.7, max(0.2, t1 - t0))) * C.FPS))
        scar = m if scar is None else math_("MAXIMUM", scar, m)
        # the track below it
        az = float(row[3])
        px_, py_, pz_ = x - C.SCULPT_POS[0], y - C.SCULPT_POS[1], z - C.SCULPT_POS[2]
        sub = N.new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"
        K.new(pos.outputs[0], sub.inputs[0])
        sub.inputs[1].default_value = (px_, py_, pz_)

        def dot(v):
            n = N.new("ShaderNodeVectorMath")
            n.operation = "DOT_PRODUCT"
            K.new(sub.outputs[0], n.inputs[0])
            n.inputs[1].default_value = v
            return n.outputs["Value"]
        lat = math_("ABSOLUTE", dot((-math.sin(az), math.cos(az), 0.0)))
        wt = float(LOOK.get("track_w", 0.045))
        m_lat = lin(lat, wt, wt * 0.45)
        m_face = lin(dot((math.cos(az), math.sin(az), 0.0)), -0.20, -0.12)
        dz = dot((0.0, 0.0, 1.0))                                   # height above the source (negative below it)
        m_top = lin(dz, 0.02, -0.01)
        prog = lin(tm.outputs["Frame"], t0 * C.FPS, (t0 + 0.6) * C.FPS)
        head = math_("MULTIPLY", math_("POWER", prog, 1.6), -pz_)      # how far down the head has come (<= 0)
        m_head = lin(math_("SUBTRACT", dz, head), -0.01, 0.03)
        tr_ = math_("MULTIPLY", math_("MULTIPLY", m_lat, m_face), math_("MULTIPLY", m_top, m_head))
        track = tr_ if track is None else math_("MAXIMUM", track, tr_)
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 55.0
    K.new(pos.outputs[0], nz.inputs["Vector"])
    dep = math_("MULTIPLY", math_("MULTIPLY", scar, -float(LOOK.get("scar_d", 0.007))),
                math_("ADD", math_("MULTIPLY", nz.outputs["Fac"], 0.9), 0.55))
    off = N.new("ShaderNodeVectorMath")
    off.operation = "SCALE"
    K.new(nrm.outputs[0], off.inputs[0])
    K.new(dep, off.inputs["Scale"])
    sp_ = N.new("GeometryNodeSetPosition")
    K.new(gi.outputs[0], sp_.inputs["Geometry"])
    K.new(off.outputs[0], sp_.inputs["Offset"])
    na = N.new("GeometryNodeInputNamedAttribute")
    na.data_type = "FLOAT"
    na.inputs["Name"].default_value = "sand_cavity"
    st = N.new("GeometryNodeStoreNamedAttribute")
    st.data_type, st.domain = "FLOAT", "POINT"
    st.inputs["Name"].default_value = "sand_cavity"
    K.new(sp_.outputs[0], st.inputs["Geometry"])
    old = next(o for o in na.outputs if o.name == "Attribute" and o.enabled)
    val = next(i for i in st.inputs if i.name == "Value" and i.enabled)
    dark = math_("ADD", math_("MULTIPLY", scar, float(LOOK.get("scar_dark", 1.6))),
                 math_("MULTIPLY", track, float(LOOK.get("track", 1.5))))
    K.new(math_("ADD", old, dark), val)
    K.new(st.outputs[0], go.inputs[0])
    md = sp.modifiers.new("scars", "NODES")
    md.node_group = g
    print(f"[build] wall scars: {len(src)} places on the sculpture")


def delay_fill(k):
    """The simulation raises the level in the mold when sand LEAVES the edge; the sheet then takes a few frames
    to arc into the mouth.  Astra measured the drawn level ahead of what had crossed the rim plane (worst at f167:
    18 % drawn, 9 % crossed).  The level's keys are read back and written 4 frames later through the pour
    (tapering to none by f190, so the 92 % hold, the mound and the strike keep their times)."""
    D = float(LOOK.get("filldelay", 4.0))
    ob = bpy.data.objects.get(f"SandFillLevel_{k}")
    if ob is None or D <= 0:
        return
    n = 0
    for fc in fcurves_of(ob):
        pts = sorted(fc.keyframe_points, key=lambda p_: p_.co.x)
        xs, ys = [p_.co.x for p_ in pts], [p_.co.y for p_ in pts]
        if max(ys) - min(ys) < 1e-6:
            continue
        for p_ in pts:
            f = p_.co.x
            kk = D if f <= 180 else D * max(0.0, (190.0 - f) / 10.0)
            p_.co.y = float(np.interp(f - kk, xs, ys))
            p_.interpolation = "LINEAR"
            n += 1
        fc.update()
    print(f"[build] fill level delayed by {D:g} frames through the pour ({n} keys)")


def crumble_slump(sp, k, spec):
    """Version C of the loss (13:55).  A wedge of exactly the star's volume was one chamfered shoulder among eight
    teeth: too small to notice at phone size.  So the SHAPE that is lost is the whole tooth, while the SAND that is
    lost stays exactly the stock: the tooth cracks at its base and collapses, outer side first; about a third of it
    pours off the outer face (the simulation's stream); the rest slumps where it stood into a low rounded heap on
    the wall top, spreading into the gaps beside it (z = gap floor + hp * (1 - (u/hs)^2) * radial profile).  The
    mesh is subdivided so the wall top has points to rise; every point of the tooth above that heap comes down to
    it, every point of the wall top under it rises to it.  hp is calibrated so the castle's mesh loses the cast."""
    a0, a1 = [math.radians(v_) for v_ in spec["tooth"]["az_deg"]]
    ac = 0.5 * (a0 + a1)
    rin, rout, ztop = float(spec["tooth"]["r"][0]), float(spec["tooth"]["r"][1]), float(spec["tooth"]["z_top"])
    zgap = float(spec["tooth"]["z_gap_floor"])
    hs = float(LOOK.get("hs", spec["mound"].get("hs", 0.17)))          # version C's dome, unused since C2
    hp = float(LOOK.get("hp", spec["mound"].get("hp", 0.0775)))
    vtab = {int(r_[0]): float(r_[1]) for r_ in spec["per_frame"]["rows"]}
    T_ = spec["times"]
    # The feature's own measures.  The defaults are the castle's tooth (station 0 has no "geometry" in its spec and
    # builds exactly as it did for the proofs); another sculpture's block-on-a-ledge feature (a star's arm point, a
    # pyramid's top-step corner) gives its own in cache/crumble_<k>.json under "geometry".
    G_ = dict(r_arc=0.35,          # radius at which azimuth is measured as a length (u)
              half_u=0.084,        # the feature's half width in u, its flared foot included
              r_in_margin=0.014,   # how far inside r[0] the feature's points still count
              edge_r0=0.322, edge_r1=0.358, edge_drop=0.05,   # the talus falls away to nothing toward the outer edge
              other_u=0.33, other_z_below=0.045, other_r_min=0.07, other_r_out=0.002,   # the ledge that rises to the talus
              lean_h=ztop - zgap,  # height over which the lean grows
              crack_dz=0.016, crack_h=0.034, crack_u=0.066,   # the crack line round the feature's foot
              cart=0.0,            # 1: measure along (s) and across (u) the feature's azimuth as straight lengths
              feat_ku=0.0,         # the feature's inner bound is s - feat_ku * |u| (1: a square corner at 45 deg)
              edge_ku=0.0,         # the ledge's outer edge is s + edge_ku * |u|
              crack_s=0.0,         # half width of a crack line across the top along the inner bound (0: none)
              lean_amp=0.009,      # how far the feature's top leans out before it gives
              gamma=1.0,           # the feature comes down as shed^gamma (<1: the piece lets go FIRST, the sand leaves
                                   # after; the talus builds to match, so come-down minus talus = sand shed)
              feather=0.0)         # half width of the band over which the feature parts from what stays (0: a clean cut;
                                   # >0: a sloping rough scarp instead of a sheer cut face)
    G_.update({k_: float(v_) for k_, v_ in spec.get("geometry", {}).items() if isinstance(v_, (int, float))})
    for k_ in list(G_):                                  # --set g_<name>=.. for the calibration probe
        if "g_" + k_ in LOOK:
            G_[k_] = float(LOOK["g_" + k_])
    rin = float(LOOK.get("g_rin", rin))
    g = bpy.data.node_groups.new("FABLE_crumble", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, K = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    sub = N.new("GeometryNodeSubdivideMesh")
    sub.inputs["Level"].default_value = int(LOOK.get("crumble_sub", 2))
    K.new(gi.outputs[0], sub.inputs["Mesh"])
    pos = N.new("GeometryNodeInputPosition")
    sx = N.new("ShaderNodeSeparateXYZ")
    K.new(pos.outputs[0], sx.inputs[0])

    def m(op, a_, b_=None, c_=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a_, b_, c_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                K.new(v, n.inputs[i])
        return n.outputs[0]

    def keyed(name, fn):
        v = N.new("ShaderNodeValue")
        v.name = name
        for f in FR:
            v.outputs[0].default_value = fn(f)
            v.outputs[0].keyframe_insert("default_value", frame=f)
        return v.outputs[0]

    def clamp01(v):
        n = N.new("ShaderNodeClamp")
        K.new(v, n.inputs["Value"])
        return n.outputs[0]
    pv = keyed("shed", lambda f: vtab.get(f, 0.0 if f < 0 else 1.0) ** G_["gamma"])
    crv = keyed("crack", lambda f: sm((f / C.FPS - T_["crack"][0]) / (T_["crack"][1] - T_["crack"][0])))
    set_interp(g, "LINEAR")
    x, y, z = sx.outputs[0], sx.outputs[1], sx.outputs[2]
    r = m("SQRT", m("ADD", m("MULTIPLY", x, x), m("MULTIPLY", y, y)))
    u = m("MULTIPLY", m("SUBTRACT", m("ARCTAN2", y, x), ac), G_["r_arc"])
    ca_, sa_ = math.cos(ac), math.sin(ac)
    if G_["cart"]:
        r = m("ADD", m("MULTIPLY", x, ca_), m("MULTIPLY", y, sa_))        # along the feature's axis
        u = m("SUBTRACT", m("MULTIPLY", y, ca_), m("MULTIPLY", x, sa_))   # across it
    rf = m("SUBTRACT", r, m("MULTIPLY", m("ABSOLUTE", u), G_["feat_ku"])) if G_["feat_ku"] else r
    # Version C2 (Neon's read of C: "a melted-wax thumb", and a shard left on the outer rim): what stays of the
    # tooth is a TALUS: a cone of loose sand at its angle of repose, its top over the inner part of the wall, running
    # down INTO the castle's top dish (which lies 0.032 below the wall top) and down to nothing at the outer edge,
    # so the outline outside drops clean to the wall top.  Every point of the tooth comes down onto it; every point
    # of the wall top and the dish under it rises to it.  zpk (the cone's top) is calibrated on the mesh.
    zpk = float(LOOK.get("zpk", spec["mound"].get("zpk", 0.71)))
    slope = float(LOOK.get("talus", spec["mound"].get("slope", 0.55)))
    rpk = float(LOOK.get("rpk", spec["mound"].get("rpk", 0.275)))
    dist = m("SQRT", m("ADD", m("MULTIPLY", u, u), m("POWER", m("SUBTRACT", r, rpk), 2.0)))
    edge = N.new("ShaderNodeMapRange")
    edge.interpolation_type = "SMOOTHSTEP"
    edge.inputs["From Min"].default_value, edge.inputs["From Max"].default_value = G_["edge_r0"], G_["edge_r1"]
    edge.inputs["To Min"].default_value, edge.inputs["To Max"].default_value = 0.0, G_["edge_drop"]
    K.new(m("ADD", r, m("MULTIPLY", m("ABSOLUTE", u), G_["edge_ku"])) if G_["edge_ku"] else r, edge.inputs["Value"])
    zm = m("SUBTRACT", m("SUBTRACT", zpk, m("MULTIPLY", dist, slope)), edge.outputs["Result"])     # the talus
    is_tooth = m("MULTIPLY", m("MULTIPLY", m("GREATER_THAN", z, zgap + 0.0015), m("LESS_THAN", m("ABSOLUTE", u), G_["half_u"])),
                 m("GREATER_THAN", rf, rin - G_["r_in_margin"]))        # 0.084 / 0.014: the tooth's flared foot too (Neon: side flaps left standing)
    if G_["feather"]:
        fe = N.new("ShaderNodeMapRange")
        fe.interpolation_type = "SMOOTHSTEP"
        fe.inputs["From Min"].default_value, fe.inputs["From Max"].default_value = rin - G_["feather"], rin + G_["feather"]
        K.new(rf, fe.inputs["Value"])
        is_tooth = m("MULTIPLY", m("MULTIPLY", m("GREATER_THAN", z, zgap + 0.0015), m("LESS_THAN", m("ABSOLUTE", u), G_["half_u"])),
                     fe.outputs["Result"])
    other = m("MULTIPLY", m("MULTIPLY", m("SUBTRACT", 1.0, is_tooth), m("LESS_THAN", m("ABSOLUTE", u), G_["other_u"])),
              m("MULTIPLY", m("MULTIPLY", m("GREATER_THAN", z, zgap - G_["other_z_below"]), m("GREATER_THAN", r, G_["other_r_min"])),
                m("LESS_THAN", r, rout + G_["other_r_out"])))
    region = m("MAXIMUM", is_tooth, other)
    q = clamp01(m("DIVIDE", m("SUBTRACT", rout, r), rout - rin))             # 0 on the outer face .. 1 on the inner
    P = clamp01(m("SUBTRACT", m("MULTIPLY", pv, 1.5), m("MULTIPLY", q, 0.5)))  # the outer side goes first
    # the talus builds in step, so that on every frame (tooth come down) - (talus built) = (sand the stream has
    # carried off): with the tooth's volume Vt, the talus's Vm and the stock Vc (Vt - Vm = Vc), and Pavg the mean of
    # P across the tooth's thickness, P2 = (Vt * Pavg - Vc * shed) / Vm.  (Astra, 14:03: with a simple ramp the
    # castle had lost 127 % of a star at f82 while the stream had carried off 76 %.)
    def _pavg(pv_):
        a_ = 1.5 * pv_
        if a_ <= 0.5:
            return a_ * a_
        if a_ <= 1.0:
            return a_ - 0.25
        q0 = (a_ - 1.0) / 0.5
        return q0 + a_ * (1.0 - q0) - 0.25 * (1.0 - q0 * q0)
    Vc_ = float(spec.get("packed_volume_target", 0.0003834))
    Vt_ = float(LOOK.get("tooth_vol", spec["mound"].get("tooth_vol", 0.00160)))
    Vm_ = Vt_ - Vc_
    P2 = keyed("talus", lambda f: min(1.0, max(0.0, (Vt_ * _pavg(vtab.get(f, 0.0 if f < 0 else 1.0) ** G_["gamma"])
                                                    - Vc_ * vtab.get(f, 0.0 if f < 0 else 1.0)) / Vm_)))
    set_interp(g, "LINEAR")
    above = m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", z, m("MAXIMUM", zm, zgap)), 0.0), is_tooth)
    below = m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", zm, z), 0.0), other)
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 46.0
    nz.inputs["Detail"].default_value = 3.0
    K.new(pos.outputs[0], nz.inputs["Vector"])
    moved = m("MINIMUM", m("MULTIPLY", m("ADD", m("MULTIPLY", above, P), m("MULTIPLY", below, P2)), 60.0), 1.0)
    rough = m("MULTIPLY", m("SUBTRACT", nz.outputs["Fac"], 0.5), m("MULTIPLY", moved, float(LOOK.get("break_rough", 0.012))))
    dz = m("MULTIPLY", m("ADD", m("SUBTRACT", m("MULTIPLY", below, P2), m("MULTIPLY", above, P)), rough), region)
    cz = N.new("ShaderNodeCombineXYZ")
    K.new(dz, cz.inputs[2])
    # "the crack first, a beat, then it gives" (the director): after the crack the tooth LEANS outward as one
    # block, a shear that grows with height above its foot (0.014 at its top): no volume changes, the eye is
    # told which piece is about to go; then it comes down
    lean = keyed("lean", lambda f: sm((f / C.FPS - (T_["crack"][1] - 0.22)) / 0.16))
    set_interp(g, "LINEAR")
    lw = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", is_tooth, lean), m("SUBTRACT", 1.0, P)),      # gone as the point comes down
           m("MULTIPLY", clamp01(m("DIVIDE", m("SUBTRACT", z, zgap), G_["lean_h"])), float(LOOK.get("lean", G_["lean_amp"]))))
    if G_["cart"]:
        K.new(m("MULTIPLY", lw, ca_), cz.inputs[0])
        K.new(m("MULTIPLY", lw, sa_), cz.inputs[1])
    else:
        K.new(m("MULTIPLY", m("DIVIDE", x, r), lw), cz.inputs[0])
        K.new(m("MULTIPLY", m("DIVIDE", y, r), lw), cz.inputs[1])
    spn = N.new("GeometryNodeSetPosition")
    K.new(sub.outputs[0], spn.inputs["Geometry"])
    K.new(cz.outputs[0], spn.inputs["Offset"])
    # the crack round the tooth's foot on its outer face, then the slumped sand a little darker (damp)
    band = m("MULTIPLY", m("MULTIPLY", region, crv),
             m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", 1.0, m("DIVIDE", m("ABSOLUTE", m("SUBTRACT", z, zgap + G_["crack_dz"])), G_["crack_h"])), 0.0),
               m("LESS_THAN", m("ABSOLUTE", u), G_["crack_u"])))
    if G_["crack_s"]:
        # the crack across the feature's top, where it will part from what stays
        band = m("MAXIMUM", band, m("MULTIPLY", m("MULTIPLY", crv, m("GREATER_THAN", z, zgap + 0.0015)),
                                    m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", 1.0, m("DIVIDE", m("ABSOLUTE", m("SUBTRACT", rf, rin)), G_["crack_s"])), 0.0),
                                      m("LESS_THAN", m("ABSOLUTE", u), G_["half_u"]))))
    dark = m("ADD", m("MULTIPLY", band, float(LOOK.get("crack_dark", 4.0))),
             m("MULTIPLY", m("MULTIPLY", moved, region), float(LOOK.get("break_dark", 1.7))))
    geo = spn.outputs[0]
    for nm, add_, mul_ in (("sand_cavity", dark, None), ("sand_edge", None, m("SUBTRACT", 1.0, m("MULTIPLY", moved, region)))):
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = "FLOAT"
        na.inputs["Name"].default_value = nm
        st = N.new("GeometryNodeStoreNamedAttribute")
        st.data_type, st.domain = "FLOAT", "POINT"
        st.inputs["Name"].default_value = nm
        K.new(geo, st.inputs["Geometry"])
        old = next(o for o in na.outputs if o.name == "Attribute" and o.enabled)
        val = next(i for i in st.inputs if i.name == "Value" and i.enabled)
        K.new(m("ADD", old, add_) if add_ is not None else m("MULTIPLY", old, mul_), val)
        geo = st.outputs[0]
    K.new(geo, go.inputs[0])
    md = sp.modifiers.new("crumble", "NODES")
    md.node_group = g
    print(f"[build] crumble (slump): station {k}: one tooth collapses to a heap hp {hp} / hs {hs}, {T_['crumble'][0]}-{T_['crumble'][1]} s")
    return True


def crumble_scoop(sp, k, spec):
    """The loss on a DOME (the fluted shell's rib, the turtle's scute): there is no block standing on a ledge, the
    feature is part of a steep curved flank.  So it gives way as a slide: inside a mask on the surface (an azimuth
    window times a height window; a hexagon for the scute) the surface sinks inward along the dome's own normal by
    D, top first, leaving a scar with a scarp at its upper edge; below it a part of what slid comes to rest as a low
    rough apron (the toe: the surface swells outward by B).  Scar minus apron = the next cast, measured on the mesh
    (tools/calib.py).  The same crack / lean / rough / damp-dark language as the castle's tooth."""
    S_ = dict(az=-51.4, ha=12.0, z0=0.40, z1=0.742, D=0.04, soft=0.25, hex=0.0, top=0.10, bot=0.5, pw=0.7,
              a=0.46, c=0.65, zc=0.09, toe_ha=16.0, toe_z0=0.12, toe_z1=0.42, B=0.0, vol=0.0, lean=0.006,
              dark=float(LOOK.get("break_dark", 1.7)),
              order=0.5,           # how much the scar's top runs ahead of its foot (0: all of it together, see gamma)
              gamma=1.0)           # with order 0: the scar opens as shed^gamma (0.5: the piece lets go FIRST, the sand
                                   # leaves it after; the apron swells to match, so scar - apron = sand shed on every frame)
    S_.update({k_: float(v_) for k_, v_ in spec["scoop"].items() if isinstance(v_, (int, float))})
    for k_ in list(S_):
        if "sc_" + k_ in LOOK:
            S_[k_] = float(LOOK["sc_" + k_])
    ac, ha, tha = math.radians(S_["az"]), math.radians(S_["ha"]), math.radians(S_["toe_ha"])
    z0, z1 = S_["z0"], S_["z1"]
    vtab = {int(r_[0]): float(r_[1]) for r_ in spec["per_frame"]["rows"]}
    T_ = spec["times"]
    g = bpy.data.node_groups.new("FABLE_crumble", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, K = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    sub = N.new("GeometryNodeSubdivideMesh")
    sub.inputs["Level"].default_value = int(LOOK.get("crumble_sub", 2))
    K.new(gi.outputs[0], sub.inputs["Mesh"])
    pos = N.new("GeometryNodeInputPosition")
    sx = N.new("ShaderNodeSeparateXYZ")
    K.new(pos.outputs[0], sx.inputs[0])

    def m(op, a_, b_=None, c_=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a_, b_, c_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                K.new(v, n.inputs[i])
        return n.outputs[0]

    def keyed(name, fn):
        v = N.new("ShaderNodeValue")
        v.name = name
        for f in FR:
            v.outputs[0].default_value = fn(f)
            v.outputs[0].keyframe_insert("default_value", frame=f)
        return v.outputs[0]

    def ss(v, a_, b_):                                   # smoothstep(a_, b_, v), 0..1
        n = N.new("ShaderNodeMapRange")
        n.interpolation_type = "SMOOTHSTEP"
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a_, b_
        n.inputs["To Min"].default_value, n.inputs["To Max"].default_value = 0.0, 1.0
        K.new(v, n.inputs["Value"])
        return n.outputs["Result"]

    def clamp01(v):
        n = N.new("ShaderNodeClamp")
        K.new(v, n.inputs["Value"])
        return n.outputs[0]
    shed = lambda f: vtab.get(f, 0.0 if f < 0 else 1.0)
    pv = keyed("shed", shed)
    crv = keyed("crack", lambda f: sm((f / C.FPS - T_["crack"][0]) / (T_["crack"][1] - T_["crack"][0])))
    lean = keyed("lean", lambda f: sm((f / C.FPS - (T_["crack"][1] - 0.22)) / 0.16))

    def _pavg(pv_):
        a_ = 1.5 * pv_
        if a_ <= 0.5:
            return a_ * a_
        if a_ <= 1.0:
            return a_ - 0.25
        q0 = (a_ - 1.0) / 0.5
        return q0 + a_ * (1.0 - q0) - 0.25 * (1.0 - q0 * q0)
    Vc_ = float(spec["packed_volume_target"])
    Vt_ = max(S_["vol"], Vc_)
    Vm_ = Vt_ - Vc_
    scar_ = lambda f: shed(f) ** S_["gamma"]
    Pk = keyed("scar", scar_)
    P2 = keyed("toe", lambda f: shed(f) if Vm_ < 1e-7 else min(1.0, max(0.0, (Vt_ * scar_(f) - Vc_ * shed(f)) / Vm_)) if not S_["order"] else min(1.0, max(0.0, (Vt_ * _pavg(shed(f)) - Vc_ * shed(f)) / Vm_)))
    set_interp(g, "LINEAR")
    x, y, z = sx.outputs[0], sx.outputs[1], sx.outputs[2]
    daz = m("ABSOLUTE", m("SUBTRACT", m("ARCTAN2", y, x), ac))
    an = m("DIVIDE", daz, ha)
    zmid, hz = 0.5 * (z0 + z1), 0.5 * (z1 - z0)
    zn = m("ABSOLUTE", m("DIVIDE", m("SUBTRACT", z, zmid), hz))
    if S_["hex"]:
        e = m("MAXIMUM", an, zn) if S_["hex"] == 2 else m("MAXIMUM", an, m("ADD", m("MULTIPLY", an, 0.5), m("MULTIPLY", zn, 0.866)))
        W = m("SUBTRACT", 1.0, ss(e, 1.0 - S_["soft"], 1.0))
        ring = m("MAXIMUM", m("SUBTRACT", 1.0, m("DIVIDE", m("ABSOLUTE", m("SUBTRACT", e, 1.0 - 0.5 * S_["soft"])), 0.5 * S_["soft"] + 0.05)), 0.0)
    else:
        Wa = m("POWER", m("MAXIMUM", m("COSINE", m("MULTIPLY", m("MINIMUM", an, 1.0), 0.5 * PI)), 0.0), S_["pw"])
        Wz = m("MULTIPLY", ss(z, z0, z0 + S_["bot"] * (z1 - z0)), m("SUBTRACT", 1.0, ss(z, z1 - S_["top"] * (z1 - z0), z1)))
        W = m("MULTIPLY", Wa, Wz)
        ring = m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", 1.0, m("DIVIDE", m("ABSOLUTE", m("SUBTRACT", W, 0.3)), 0.3)), 0.0),
                 ss(z, z0 + 0.3 * (z1 - z0), z0 + 0.6 * (z1 - z0)))
    tt = clamp01(m("DIVIDE", m("SUBTRACT", z, S_["toe_z0"]), S_["toe_z1"] - S_["toe_z0"]))
    Wt = m("MULTIPLY", m("SUBTRACT", 1.0, ss(m("DIVIDE", daz, tha), 0.45, 1.0)),
           m("MULTIPLY", m("MULTIPLY", tt, m("SUBTRACT", 1.0, tt)), 4.0))
    q = clamp01(m("DIVIDE", m("SUBTRACT", z1, z), z1 - z0))                    # 0 at the scar's top .. 1 at its foot
    P = clamp01(m("SUBTRACT", m("MULTIPLY", pv, 1.0 + S_["order"]), m("MULTIPLY", q, S_["order"])))  # the top goes first
    if not S_["order"]:
        P = Pk
    dn = m("MULTIPLY", m("MULTIPLY", W, P), S_["D"])                           # sunk, along the normal
    up = m("MULTIPLY", m("MULTIPLY", Wt, P2), S_["B"])                         # swollen
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 46.0
    nz.inputs["Detail"].default_value = 3.0
    K.new(pos.outputs[0], nz.inputs["Vector"])
    moved = m("MINIMUM", m("MULTIPLY", m("ADD", dn, up), 60.0), 1.0)
    rough = m("MULTIPLY", m("SUBTRACT", nz.outputs["Fac"], 0.5), m("MULTIPLY", moved, float(LOOK.get("break_rough", 0.012))))
    lw = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", W, lean), m("SUBTRACT", 1.0, P)), S_["lean"])   # the piece bulges, then goes
    amt = m("ADD", m("ADD", m("SUBTRACT", up, dn), rough), lw)
    nxr, nyr = m("DIVIDE", x, S_["a"] ** 2), m("DIVIDE", y, S_["a"] ** 2)
    nzr = m("DIVIDE", m("SUBTRACT", z, S_["zc"]), S_["c"] ** 2)
    ln = m("SQRT", m("ADD", m("ADD", m("MULTIPLY", nxr, nxr), m("MULTIPLY", nyr, nyr)), m("MULTIPLY", nzr, nzr)))
    cz = N.new("ShaderNodeCombineXYZ")
    for i_, c_ in enumerate((nxr, nyr, nzr)):
        K.new(m("MULTIPLY", m("DIVIDE", c_, ln), amt), cz.inputs[i_])
    spn = N.new("GeometryNodeSetPosition")
    K.new(sub.outputs[0], spn.inputs["Geometry"])
    K.new(cz.outputs[0], spn.inputs["Offset"])
    dark = m("ADD", m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", ring, crv), m("SUBTRACT", 1.0, m("MULTIPLY", pv, 0.8))),   # the crack line fades as the piece goes
                      float(LOOK.get("crack_dark", 4.0))),
             m("MULTIPLY", moved, S_["dark"]))
    geo = spn.outputs[0]
    for nm, add_, mul_ in (("sand_cavity", dark, None), ("sand_edge", None, m("SUBTRACT", 1.0, moved))):
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = "FLOAT"
        na.inputs["Name"].default_value = nm
        st = N.new("GeometryNodeStoreNamedAttribute")
        st.data_type, st.domain = "FLOAT", "POINT"
        st.inputs["Name"].default_value = nm
        K.new(geo, st.inputs["Geometry"])
        old = next(o for o in na.outputs if o.name == "Attribute" and o.enabled)
        val = next(i for i in st.inputs if i.name == "Value" and i.enabled)
        K.new(m("ADD", old, add_) if add_ is not None else m("MULTIPLY", old, mul_), val)
        geo = st.outputs[0]
    K.new(geo, go.inputs[0])
    md = sp.modifiers.new("crumble", "NODES")
    md.node_group = g
    print(f"[build] crumble (scoop): station {k}: az {S_['az']} +-{S_['ha']}, z {z0}-{z1}, D {S_['D']}, toe B {S_['B']}")
    return True


def crumble(sp, k):
    """His word on the first proof: "it still feels like it generates rather than actually seeing missing bits from
    the sculpture".  So the sand of a station is a PART of its sculpture that gives way and stays missing.
    cache/crumble_K.json (written by the lead, read by the simulation too) names the part.  For the castle (version
    B): the outer top of ONE battlement tooth along its whole width, the tooth on the castle's lit outline.  With
    w = inward from the tooth's outer face and v = down from its top, the lost part is w/W0 + v/V0 < 1.  Here the
    sculpture's mesh is moved: a crack darkens along the break line; then everything with w/W0 + v/V0 < g(t) is
    gone (its points lie on the surface = g, uneven along the tooth, rough, and darker: freshly broken damp sand),
    g running 0 -> 1 with the square root of the volume the simulation has shed, so the tooth is never more whole
    or more broken than the sand that has left it.  The break slopes outward: the sand slides off the outer face.
    Nothing heals.  (Version A, one corner of the lens-facing tooth with a sag, read as a cut with horns.)"""
    import json
    fp = os.path.join(ROOT, "cache", f"crumble_{k}.json")
    if not os.path.exists(fp) or not LOOK.get("crumble", 1):
        return False
    spec = json.load(open(fp))
    gp = os.path.join(ROOT, "cache", f"crumble_{k}_geom.json")       # the lead's mesh-side numbers (the spec file is the sim's)
    if os.path.exists(gp):
        for k_, v_ in json.load(open(gp)).items():
            if isinstance(v_, dict) and isinstance(spec.get(k_), dict):
                spec[k_].update(v_)
            else:
                spec[k_] = v_
    if A.grains:
        # Revision 3: the piece and its sand are one event: the shape's loss follows the grains' own births (the share
        # of the one population born by each frame), not the old simulation's table.
        gp_ = os.path.join(ROOT, "cache", f"sandg_{k}_{A.grains}.npz")
        if os.path.exists(gp_):
            gd_ = np.load(gp_, allow_pickle=True)
            if "tbeg" in gd_.files:
                tb_ = np.sort(np.asarray(gd_["tbeg"], np.float64))
                tb_ = tb_[tb_ < 1.0e8]
                spec["per_frame"] = {"rows": [[int(f_), float(np.searchsorted(tb_, f_, side="right")) / max(len(tb_), 1)]
                                              for f_ in FR]}
                print(f"[build] crumble: station {k}'s loss follows the grains' births f{tb_[0]:.0f}..f{tb_[-1]:.0f}")
    if "scoop" in spec:
        return crumble_scoop(sp, k, spec)
    if "mound" in spec and LOOK.get("crumble_mode", "slump") == "slump":
        return crumble_slump(sp, k, spec)
    if "wedge" not in spec:
        print("[build] crumble: spec has no 'wedge' (old version); skipped")
        return False
    a0, a1 = [math.radians(v_) for v_ in spec["tooth"]["az_deg"]]
    rin, rout, ztop = float(spec["tooth"]["r"][0]), float(spec["tooth"]["r"][1]), float(spec["tooth"]["z_top"])
    W0 = float(LOOK.get("W0", spec["wedge"]["W0"]))
    V0 = float(LOOK.get("V0", spec["wedge"]["V0"]))
    gtab = {int(r_[0]): float(r_[2]) for r_ in spec["per_frame"]["rows"]}
    T_ = spec["times"]
    g = bpy.data.node_groups.new("FABLE_crumble", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, K = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    pos = N.new("GeometryNodeInputPosition")
    sx = N.new("ShaderNodeSeparateXYZ")
    K.new(pos.outputs[0], sx.inputs[0])

    def m(op, a_, b_=None, c_=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a_, b_, c_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                K.new(v, n.inputs[i])
        return n.outputs[0]

    def keyed(name, fn):
        v = N.new("ShaderNodeValue")
        v.name = name
        for f in FR:
            v.outputs[0].default_value = fn(f)
            v.outputs[0].keyframe_insert("default_value", frame=f)
        return v.outputs[0]

    def lin(v, f0, f1):
        n = N.new("ShaderNodeMapRange")
        n.clamp = True
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = f0, f1
        K.new(v, n.inputs["Value"])
        return n.outputs["Result"]

    def vec(a_, b_, c_):
        n = N.new("ShaderNodeCombineXYZ")
        for i, q in enumerate((a_, b_, c_)):
            if isinstance(q, (int, float)):
                n.inputs[i].default_value = q
            else:
                K.new(q, n.inputs[i])
        return n.outputs[0]

    def vadd(a_, b_):
        n = N.new("ShaderNodeVectorMath")
        n.operation = "ADD"
        K.new(a_, n.inputs[0])
        K.new(b_, n.inputs[1])
        return n.outputs[0]
    gv = keyed("g", lambda f: gtab.get(f, 0.0 if f < 0 else 1.0))
    crv = keyed("crack", lambda f: sm((f / C.FPS - T_["crack"][0]) / (T_["crack"][1] - T_["crack"][0])))
    set_interp(g, "LINEAR")
    x, y, z = sx.outputs[0], sx.outputs[1], sx.outputs[2]
    r = m("SQRT", m("ADD", m("MULTIPLY", x, x), m("MULTIPLY", y, y)))
    az = m("ARCTAN2", y, x)
    w = m("SUBTRACT", rout, r)                       # inward from the outer face
    v = m("SUBTRACT", ztop, z)                       # down from the top
    s_ = m("ADD", m("DIVIDE", w, W0), m("DIVIDE", v, V0))
    eps = math.radians(0.35)
    inside = m("MULTIPLY", m("MULTIPLY", m("GREATER_THAN", az, a0 - eps), m("LESS_THAN", az, a1 + eps)),
               m("GREATER_THAN", r, rin - 0.012))
    # the front is uneven along the tooth: it eats a little deeper here, a little less there
    nu = N.new("ShaderNodeTexNoise")
    nu.inputs["Scale"].default_value = 17.0
    nu.inputs["Detail"].default_value = 2.0
    K.new(vec(m("MULTIPLY", az, 0.35), 0.0, 3.1), nu.inputs["Vector"])
    ge = m("MULTIPLY", gv, m("ADD", 1.0, m("MULTIPLY", m("SUBTRACT", nu.outputs["Fac"], 0.5), float(LOOK.get("front_uneven", 0.22)))))
    d = m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", ge, s_), 0.0), inside)          # how far inside the lost part
    K2 = 1.0 / (1.0 / W0 ** 2 + 1.0 / V0 ** 2)
    dw, dv = m("MULTIPLY", d, K2 / W0), m("MULTIPLY", d, K2 / V0)
    rx, ry = m("DIVIDE", x, r), m("DIVIDE", y, r)                                # unit radial (outward)
    off = vec(m("MULTIPLY", rx, m("MULTIPLY", dw, -1.0)), m("MULTIPLY", ry, m("MULTIPLY", dw, -1.0)), m("MULTIPLY", dv, -1.0))
    # the break is rough, not a cut: noise along the break's own normal (outward and up) on what is exposed
    expo = m("MULTIPLY", lin(d, 0.0, 0.05), inside)
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 42.0
    nz.inputs["Detail"].default_value = 3.0
    K.new(pos.outputs[0], nz.inputs["Vector"])
    amp = m("MULTIPLY", m("SUBTRACT", nz.outputs["Fac"], 0.60), m("MULTIPLY", expo, float(LOOK.get("break_rough", 0.016))))
    nn = math.hypot(1.0 / W0, 1.0 / V0)
    rough_v = vec(m("MULTIPLY", rx, m("MULTIPLY", amp, 1.0 / W0 / nn)), m("MULTIPLY", ry, m("MULTIPLY", amp, 1.0 / W0 / nn)),
                  m("MULTIPLY", amp, 1.0 / V0 / nn))
    spn = N.new("GeometryNodeSetPosition")
    K.new(gi.outputs[0], spn.inputs["Geometry"])
    K.new(vadd(off, rough_v), spn.inputs["Offset"])
    band = m("MULTIPLY", m("MULTIPLY", inside, m("MAXIMUM", m("SUBTRACT", 1.0, m("DIVIDE", m("ABSOLUTE", m("SUBTRACT", s_, 1.0)), 0.04)), 0.0)), crv)
    dark = m("ADD", m("MULTIPLY", band, float(LOOK.get("crack_dark", 2.6))), m("MULTIPLY", expo, float(LOOK.get("break_dark", 2.2))))
    geo = spn.outputs[0]
    for nm, add_, mul_ in (("sand_cavity", dark, None), ("sand_edge", None, m("SUBTRACT", 1.0, expo))):
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = "FLOAT"
        na.inputs["Name"].default_value = nm
        st = N.new("GeometryNodeStoreNamedAttribute")
        st.data_type, st.domain = "FLOAT", "POINT"
        st.inputs["Name"].default_value = nm
        K.new(geo, st.inputs["Geometry"])
        old = next(o for o in na.outputs if o.name == "Attribute" and o.enabled)
        val = next(i for i in st.inputs if i.name == "Value" and i.enabled)
        K.new(m("ADD", old, add_) if add_ is not None else m("MULTIPLY", old, mul_), val)
        geo = st.outputs[0]
    K.new(geo, go.inputs[0])
    md = sp.modifiers.new("crumble", "NODES")
    md.node_group = g
    print(f"[build] crumble: station {k} loses the outer top of one tooth (W0 {W0}, V0 {V0}), {T_['crumble'][0]}-{T_['crumble'][1]} s")
    return True


def sand_grains(station, k, gtag, path):
    """Revision 3 (his note of 29 Nov: "sand grains seem to disappear ... you chose to have a set amount on the
    ground").  ONE population of grains from the break to the mold: cache/sandg_<k>_<tag>.pc2 holds every grain's
    position on every frame (Opus's solve: contacts with the floor, each other, the bristles, the edge and the mold),
    the .npz its radius r and, optionally, tbeg (first frame it is drawn: its birth at the break, or, for a child of
    a grain that breaks finer in the churn, the split) and tdie (the frame a parent stops being drawn: the split).
    A grain is drawn from tbeg on EVERY frame: no sink, no fade, no cull.  It is drawn as a speck of the sculpture's
    sand at its own radius, drawn out along the way it travels during the shutter (its position half a shutter
    before and after the frame, from the same cache): motion blur of the grain itself, not extra points.
    Under grains that lie more than one deep a bed is drawn so the floor does not show through a heap: it is derived
    on every frame FROM the grains (the top of each column of grains, lowered by a radius), never the other way."""
    base = os.path.join(ROOT, "cache", f"sandg_{k}_{gtag}")
    d = np.load(base + ".npz", allow_pickle=True)
    pc2 = base + ".pc2"
    n, nf, start, p0 = _pc2_head(pc2)
    P = np.memmap(pc2, dtype="<f4", mode="r", offset=32, shape=(nf, n, 3))
    r = np.broadcast_to(np.asarray(d["r"], np.float32), (n,)).copy() if "r" in d.files else np.full(n, 0.0012, np.float32)
    if "tbeg" in d.files:
        tb = np.asarray(d["tbeg"], np.float32).copy()
    else:
        tb = np.full(n, 1.0e9, np.float32)
        prev = np.array(P[0])
        for j in range(1, nf):
            cur = np.array(P[j])
            mv_ = np.abs(cur - prev).max(axis=1) > 1e-6
            tb[mv_ & (tb > 1.0e8)] = start + j - 1
            prev = cur
    td = np.asarray(d["tdie"], np.float32).copy() if "tdie" in d.files else np.full(n, 1.0e9, np.float32)
    # When does a grain stop being "in the fall"?  The first frame after its birth on which it is within two radii of
    # the floor, or all but still (on a ledge, on the heap).  Until then it is drawn by the FALL object, after by the
    # REST object: same grain, same place, same size; only how it is lit differs (below).
    tl = np.full(n, 1.0e9, np.float32)
    zf_ = C.Z_FLOOR
    prev = np.array(P[0])
    for j in range(1, nf):
        cur = np.array(P[j])
        f_ = start + j
        sp_ = np.abs(cur - prev).max(axis=1)
        hit = (tb <= f_ - 1) & (tl > 1.0e8) & ((cur[:, 2] - zf_ < 2.0 * r) | (sp_ < 0.004))
        tl[hit] = f_
        prev = cur
    me = bpy.data.meshes.new("SAND_GRAINS")
    me.vertices.add(n)
    me.vertices.foreach_set("co", p0.ravel())
    me.update()
    me.attributes.new("gr", "FLOAT", "POINT").data.foreach_set("value", r)
    for nm_, v_ in (("tbeg", tb), ("tdie", td), ("tland", tl)):
        me.attributes.new(nm_, "FLOAT", "POINT").data.foreach_set("value", v_)

    def grain_mat(name, gain, glow, wrap):
        mat = sand_loose_material(name, dust=False)
        if mat.get("grained"):
            return mat
        nt_ = mat.node_tree
        bs = next(n_ for n_ in nt_.nodes if n_.type == "BSDF_PRINCIPLED")
        mul = nt_.nodes.new("ShaderNodeVectorMath")
        mul.operation = "SCALE"
        # each grain its own tone (sand is not one colour grain to grain): without it a mass of grains lit like the
        # wall could not be told from the wall at phone size, and a pile read as a pale smear
        ta = nt_.nodes.new("ShaderNodeAttribute")
        ta.attribute_type = "INSTANCER"
        ta.attribute_name = "gtone"
        tm = nt_.nodes.new("ShaderNodeMath")
        tm.operation = "MULTIPLY"
        nt_.links.new(ta.outputs["Fac"], tm.inputs[0])
        tm.inputs[1].default_value = gain
        nt_.links.new(tm.outputs[0], mul.inputs["Scale"])
        nt_.links.new(bs.inputs["Base Color"].links[0].from_socket, mul.inputs[0])
        nt_.links.new(mul.outputs[0], bs.inputs["Base Color"])
        nt_.links.new(mul.outputs[0], bs.inputs["Emission Color"])
        bs.inputs["Emission Strength"].default_value = glow
        if wrap > 0:
            from mathutils import Euler
            sun_az_ = path.yaw0 + math.radians(LOOK["sun_left"])          # as the sun is set in the world's build
            Ls = Euler((PI / 2 - math.radians(LOOK["elev"]), 0.0, sun_az_ + PI / 2), "XYZ").to_matrix() @ Vector((0.0, 0.0, 1.0))
            ge = nt_.nodes.new("ShaderNodeNewGeometry")
            ad = nt_.nodes.new("ShaderNodeVectorMath")
            ad.operation = "ADD"
            nt_.links.new(ge.outputs["Normal"], ad.inputs[0])
            ad.inputs[1].default_value = (Ls[0] * wrap, Ls[1] * wrap, Ls[2] * wrap)
            nz_ = nt_.nodes.new("ShaderNodeVectorMath")
            nz_.operation = "NORMALIZE"
            nt_.links.new(ad.outputs[0], nz_.inputs[0])
            nt_.links.new(nz_.outputs[0], bs.inputs["Normal"])
        mat["grained"] = 1
        return mat

    def grain_tree(lo, hi, mat):
        g = bpy.data.node_groups.new("FABLE_grains", "GeometryNodeTree")
        g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        N, K = g.nodes, g.links
        en = lambda socks, name: next(s_ for s_ in socks if s_.name == name and s_.enabled)

        def m(op, a_, b_=None):
            nd = N.new("ShaderNodeMath")
            nd.operation = op
            for i, v in enumerate((a_, b_)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    nd.inputs[i].default_value = v
                else:
                    K.new(v, nd.inputs[i])
            return nd.outputs[0]

        def attr(name):
            na = N.new("GeometryNodeInputNamedAttribute")
            na.data_type = "FLOAT"
            na.inputs["Name"].default_value = name
            return en(na.outputs, "Attribute")
        gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
        idx_ = N.new("GeometryNodeInputIndex")
        m2p = N.new("GeometryNodeMeshToPoints")
        K.new(gi.outputs[0], m2p.inputs["Mesh"])
        # on the domes the solve's grains slide down the ORIGINAL wall: they ride the scar and the apron with the
        # very field the mesh is moved by, as the delivered stream did (a no-op on the other stations)
        pts = _spray_apron(g, m2p.outputs[0], k)
        fr = N.new("GeometryNodeInputSceneTime").outputs["Frame"]
        on = m("MULTIPLY", m("GREATER_THAN", fr, m("SUBTRACT", attr(lo), 0.5)), m("LESS_THAN", fr, m("SUBTRACT", attr(hi), 0.5)))
        rv = N.new("FunctionNodeRandomValue")
        rv.data_type = "FLOAT"
        en(rv.inputs, "Min").default_value = 0.82
        en(rv.inputs, "Max").default_value = 1.18
        rr = m("MULTIPLY", m("MULTIPLY", attr("gr"), en(rv.outputs, "Value")), float(LOOK.get("grain_scale", 1.0)))
        rr = m("MULTIPLY", rr, on)                         # outside its time in this object: no size (indices stay put)
        ico = N.new("GeometryNodeMeshIcoSphere")
        ico.inputs["Radius"].default_value = 1.0
        ico.inputs["Subdivisions"].default_value = int(LOOK.get("grain_sub", 1))
        rot = N.new("FunctionNodeRandomValue")             # each grain turned its own way: no two facets glint alike
        rot.data_type = "FLOAT_VECTOR"
        en(rot.inputs, "Max").default_value = (6.283, 6.283, 6.283)
        iop = N.new("GeometryNodeInstanceOnPoints")
        K.new(pts, iop.inputs["Points"])
        K.new(ico.outputs["Mesh"], iop.inputs["Instance"])
        K.new(en(rot.outputs, "Value"), iop.inputs["Rotation"])
        K.new(rr, iop.inputs["Scale"])
        tn = N.new("FunctionNodeRandomValue")
        tn.data_type = "FLOAT"
        en(tn.inputs, "Min").default_value = float(LOOK.get("grain_tone0", 0.72))
        en(tn.inputs, "Max").default_value = float(LOOK.get("grain_tone1", 1.10))
        en(tn.inputs, "Seed").default_value = 3
        K.new(idx_.outputs[0], en(tn.inputs, "ID"))
        st_ = N.new("GeometryNodeStoreNamedAttribute")
        st_.data_type, st_.domain = "FLOAT", "INSTANCE"
        st_.inputs["Name"].default_value = "gtone"
        K.new(iop.outputs[0], st_.inputs["Geometry"])
        K.new(en(tn.outputs, "Value"), en(st_.inputs, "Value"))
        sm_ = N.new("GeometryNodeSetMaterial")
        K.new(st_.outputs[0], sm_.inputs["Geometry"])
        sm_.inputs["Material"].default_value = mat
        K.new(sm_.outputs[0], go.inputs[0])
        return g
    # FALL: from the break to the first touch.  Lit across its whole face (normal leaned to the sun) and casting no
    # shadow: in the air before a sunlit wall the grains' own shadows and dark sides speckled the band "darker than
    # the wall ... reads as hair" (the director, first preview); the fall he passed took the wall's own shade.
    # REST: from the first touch on.  Ordinary light and shadow: a pile of grains with its own modelling.
    # The renderer's own motion blur follows each grain between the shutter's ends, as it did the delivered points.
    gain_, glow_ = float(LOOK.get("grain_gain", 1.06)), float(LOOK.get("grain_glow", 0.03))     # the delivered points' own values
    obs = []
    for nm, lo, hi, mat, shadow in (
            ("SAND_GRAINS_FALL", "tbeg", "tland", grain_mat("SandGrainFall", gain_, glow_, float(LOOK.get("grain_wrap", 0.25))), bool(LOOK.get("grain_shadow", 1))),
            ("SAND_GRAINS", "tland", "tdie", grain_mat("SandGrain", float(LOOK.get("rest_gain", 1.0)),
                                                         float(LOOK.get("rest_glow", 0.0)), float(LOOK.get("rest_wrap", 0.0))), True)):
        o_ = bpy.data.objects.new(nm, me)
        bpy.context.scene.collection.objects.link(o_)
        o_.parent = station
        _meshcache(o_, pc2, start=start)
        o_.visible_shadow = shadow
        md = o_.modifiers.new("grains", "NODES")
        md.node_group = grain_tree(lo, hi, mat)
        obs.append(o_)
    ob = obs[1]
    print(f"[build] grains: first touch f{float(tl[tl < 1e8].min()):.0f}..{float(tl[tl < 1e8].max()):.0f}; never touched down {int((tl > 1e8).sum())}")
    print(f"[build] grains: {n} grains (r {float(r.min()):.5f}..{float(r.max()):.5f}), {nf} frames from {start:.0f}; "
          f"born f{float(tb[tb < 1e8].min()):.0f}..{float(tb[tb < 1e8].max()):.0f}; never drawn {int((tb > 1e8).sum())}; "
          f"stop being drawn (engulfed / break finer) {int((td < 1e8).sum())}")
    bed = None
    if LOOK.get("grain_bed", 1):
        bed = _grain_bed(station, k, gtag, P, r, tb, td, start)
    del P
    return ob, bed


def _grain_brush(k, parent, gtag):
    """The brush alone, keyed from the grain solve's npz (brush = x, y, z, yaw, tilt per frame; seg = labels), as
    sand_field.build keys it: used only while the solve's own build() is not there."""
    BR, SD = _try("brush"), _try("sand")
    d = np.load(os.path.join(ROOT, "cache", f"sandg_{k}_{gtag}.npz"), allow_pickle=True)
    if BR is None or "brush" not in d.files:
        print("[build] grain cache has no brush; none built")
        return None
    frames = d["frames"]
    root = BR.make_brush(f"Brush_{k}", parent, seed=k)["root"]
    root.rotation_mode = "XYZ"
    poses = np.array(d["brush"], dtype=float)
    poses[:, 3] = np.unwrap(poses[:, 3])
    for f, p_ in zip(frames, poses):
        root.location = (p_[0], p_[1], p_[2])
        root.rotation_euler = (p_[4], 0.0, p_[3])
        root.keyframe_insert("location", frame=int(f))
        root.keyframe_insert("rotation_euler", frame=int(f))
    SD._interp(root, "LINEAR")
    if "seg" in d.files:
        vis = {int(f): str(sg) not in ("park", "gone") for f, sg in zip(frames, d["seg"])}
        SD._key_visibility([root] + list(root.children_recursive),
                           lambda s_: vis.get(int(round(s_ * C.FPS)), False))
    return root


def _grain_bed(station, k, gtag, P, r, tb, td, start):
    """The bed under grains that lie more than one deep, derived from the grains on every frame: per cell the top of
    the grains in it; where that stands more than `deep` radii above the floor the bed is that top lowered by a
    radius (the top grains stand proud of it), else there is no bed and the floor shows between single grains."""
    nf, n = P.shape[0], P.shape[1]
    dx = float(LOOK.get("bed_dx", 0.004))
    rm = float(np.median(r))
    deep = float(LOOK.get("bed_deep", 2.6)) * rm
    zf = C.Z_FLOOR
    # cells any grain ever lies in on the floor (within the station's floor: not past the pocket's edge)
    lo, hi = np.array([1e9, 1e9]), np.array([-1e9, -1e9])
    fend = float(LOOK.get("grain_end", 1e9))          # the film's cut: nothing of the solve after it is drawn from
    for j in range(0, nf, 6):
        a = np.array(P[j])
        f_ = start + j
        if f_ > fend:
            break
        ok = (tb <= f_) & (td > f_) & (a[:, 2] < zf + 0.2) & (a[:, 2] > zf - 0.002)
        if ok.any():
            lo, hi = np.minimum(lo, a[ok, :2].min(0)), np.maximum(hi, a[ok, :2].max(0))
    if hi[0] < lo[0]:
        return None
    x0, y0 = math.floor(lo[0] / dx) * dx - 4 * dx, math.floor(lo[1] / dx) * dx - 4 * dx
    nx, ny = int(math.ceil((hi[0] - x0) / dx)) + 5, int(math.ceil((hi[1] - y0) / dx)) + 5
    X, Y = np.meshgrid(x0 + dx * np.arange(nx), y0 + dx * np.arange(ny))
    # the floor ends at the pocket's edge (the lip): no bed past it (the grains there are falling)
    sx_, sy_ = [], []
    for xx, yy in zip(X.ravel(), Y.ravel()):
        q = C.station_to_sand((float(xx), float(yy), zf))
        sx_.append(q[0]); sy_.append(q[1])
    on_floor = (np.array(sy_).reshape(ny, nx) > C.POCKET_BACK + 0.006 + 0.7 * dx) | \
               (np.abs(np.array(sx_).reshape(ny, nx)) > C.POCKET_HALF_W + 0.006 + 0.7 * dx)
    H = np.zeros((nf, ny, nx), np.float32)
    zprev = np.array(P[0][:, 2])
    for j in range(nf):
        a = np.array(P[j])
        f_ = start + j
        # only grains that LIE (not falling, not hopping: less than 0.004 up or down since the last frame) make a bed:
        # counting the stream's own column over the landing place raised spikes there (05:19, the fallback's frames)
        ok = (tb <= f_) & (td > f_) & (a[:, 2] < zf + 0.25) & (a[:, 2] > zf - 0.002) & (np.abs(a[:, 2] - zprev) < 0.004)
        zprev = a[:, 2].copy()
        if not ok.any() or f_ > fend:
            continue
        ci = np.clip(((a[ok, 0] - x0) / dx + 0.5).astype(np.int64), 0, nx - 1)
        cj = np.clip(((a[ok, 1] - y0) / dx + 0.5).astype(np.int64), 0, ny - 1)
        cell = cj * nx + ci
        top = np.zeros(ny * nx, np.float32)
        np.maximum.at(top, cell, (a[ok, 2] - zf + r[ok]).astype(np.float32))
        top = top.reshape(ny, nx)
        # ... and how high the grains in each column would stand if they lay packed (their own volume over the cell):
        # grains in the AIR over a cell have a top but no such column, so the falling stream raises no bed
        # (04:10: without this the bed stood up to 0.25 high in spikes under the stream: dark dashes on the wall)
        vol = np.bincount(cell, weights=(4.18879 * r[ok].astype(np.float64) ** 3), minlength=ny * nx).reshape(ny, nx)
        hv = _blur((vol / (dx * dx * 0.60)).astype(np.float32), 1.0)
        h = np.where((top > deep) & (hv > 0.5 * deep), np.minimum(top - rm, 1.15 * hv), 0.0)
        hb = _blur(h, 0.8)
        h = np.where(h > 0, np.minimum(h, np.maximum(hb, h - 0.6 * rm)), 0.0)     # soften, never above the grains
        H[j] = np.where(on_floor, h, 0.0)
    keep = (H > 0).any(axis=0)
    if not keep.any():
        return None
    jj, ii = np.where(keep)
    j0, j1, i0, i1 = max(jj.min() - 2, 0), min(jj.max() + 3, ny), max(ii.min() - 2, 0), min(ii.max() + 3, nx)
    H, X, Y, on_floor = H[:, j0:j1, i0:i1], X[j0:j1, i0:i1], Y[j0:j1, i0:i1], on_floor[j0:j1, i0:i1]
    ny, nx = X.shape
    Pb = np.empty((nf, ny * nx, 3), np.float32)
    Pb[:, :, 0] = X.ravel()
    Pb[:, :, 1] = Y.ravel()
    Pb[:, :, 2] = (zf + H - SAND_SINK).reshape(nf, -1)
    pc2 = os.path.join(ROOT, "cache", f"sandg_{k}_{gtag}_bed.pc2")
    _pc2_write(pc2, Pb, start=start)
    me = bpy.data.meshes.new("SAND_BED")
    nv, nq = nx * ny, (nx - 1) * (ny - 1)
    me.vertices.add(nv)
    me.vertices.foreach_set("co", Pb[0].ravel())
    idx = np.arange(nv, dtype=np.int32).reshape(ny, nx)
    quads = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1)
    # only over the station's floor, and only where a bed ever stands: no sheet over the pocket, none on bare floor
    kq = keep[j0:j1, i0:i1] & on_floor
    kq = kq[:-1, :-1] | kq[:-1, 1:] | kq[1:, 1:] | kq[1:, :-1]
    fq = on_floor[:-1, :-1] & on_floor[:-1, 1:] & on_floor[1:, 1:] & on_floor[1:, :-1]
    quads = quads[kq & fq].reshape(-1)
    nq = quads.size // 4
    me.loops.add(nq * 4)
    me.loops.foreach_set("vertex_index", quads)
    me.polygons.add(nq)
    me.polygons.foreach_set("loop_start", np.arange(0, nq * 4, 4, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(nq, 4, np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(nq, bool))
    me.update(calc_edges=True)
    me.materials.append(sand_loose_material())          # the delivered loose-sand surface's own material
    ob = bpy.data.objects.new("SAND_BED", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = station
    _meshcache(ob, pc2, start=start)
    print(f"[build] grain bed: {nx}x{ny} cells of {dx}, deepest {float(H.max()):.4f}, cells ever under it {int(keep.sum())}")
    return ob


def tint_body():
    """The engulf line draws grains and the body side by side, so they must be ONE sand.  Measured on the floor at f118
    (delivered body against the solve's grains, same light): body mean RGB 221 / 173 / 131, saturation 0.41; grains
    216 / 158 / 106, saturation 0.51; and at 3x the body read as a smooth pale skin beside a mosaic of grains.  So
    the body (and the bed, which shares its material) is drawn as packed grains of the solve's own size: object-space
    cells of one grain's diameter, each its own tone in the grains' range (0.72-1.10, as the drawn grains), a darker
    seam between cells (the shadowed gaps between real grains), each cell a little dome (a grain's round top, shaded
    by the sun), and the grains' hue.  Measured in the 3x crop at f134 (h4): body mean RGB 220 / 152 / 93, saturation
    0.59, luma p10/50/90 113 / 160 / 189; grains beside it 211 / 147 / 88, 0.60, 106 / 151 / 187."""
    t = [float(LOOK.get("body_tr", 0.95)), float(LOOK.get("body_tg", 0.78)), float(LOOK.get("body_tb", 0.53))]
    dg = float(LOOK.get("body_grain_d", 0.00222))         # the solve's grain diameter (cache r 0.00111)
    for nm in ("SandLoose",):
        mat = bpy.data.materials.get(nm)
        if mat is None or mat.get("tinted"):
            continue
        nt_ = mat.node_tree
        N, K = nt_.nodes, nt_.links
        bs = next(n_ for n_ in N if n_.type == "BSDF_PRINCIPLED")
        if not bs.inputs["Base Color"].links:
            continue
        tc = N.new("ShaderNodeTexCoord")
        v1 = N.new("ShaderNodeTexVoronoi")                 # one cell per grain: its own tone
        v1.voronoi_dimensions = "3D"
        v1.inputs["Scale"].default_value = 1.0 / dg
        K.new(tc.outputs["Object"], v1.inputs["Vector"])
        sep = N.new("ShaderNodeSeparateColor")
        K.new(v1.outputs["Color"], sep.inputs[0])
        tone = N.new("ShaderNodeMapRange")
        tone.inputs["To Min"].default_value = float(LOOK.get("body_tone0", 0.48))
        tone.inputs["To Max"].default_value = float(LOOK.get("body_tone1", LOOK.get("grain_tone1", 1.10)))
        K.new(sep.outputs["Red"], tone.inputs["Value"])
        v2 = N.new("ShaderNodeTexVoronoi")                 # the gaps between grains
        v2.voronoi_dimensions = "3D"
        v2.feature = "DISTANCE_TO_EDGE"
        v2.inputs["Scale"].default_value = 1.0 / dg
        K.new(tc.outputs["Object"], v2.inputs["Vector"])
        gap = N.new("ShaderNodeMapRange")
        gap.inputs["From Min"].default_value, gap.inputs["From Max"].default_value = 0.0, 0.16
        gap.inputs["To Min"].default_value = float(LOOK.get("body_gap", 0.30))
        gap.inputs["To Max"].default_value = 1.0
        K.new(v2.outputs["Distance"], gap.inputs["Value"])
        f_ = N.new("ShaderNodeMath")
        f_.operation = "MULTIPLY"
        K.new(tone.outputs["Result"], f_.inputs[0])
        K.new(gap.outputs["Result"], f_.inputs[1])
        mul = N.new("ShaderNodeVectorMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = t
        src = bs.inputs["Base Color"].links[0].from_socket
        K.new(src, mul.inputs[0])
        sc_ = N.new("ShaderNodeVectorMath")
        sc_.operation = "SCALE"
        K.new(mul.outputs[0], sc_.inputs[0])
        K.new(f_.outputs[0], sc_.inputs["Scale"])
        K.new(sc_.outputs[0], bs.inputs["Base Color"])
        # ... and each cell a little dome (a grain's round top), so the low sun shades it as it shades the drawn
        # grains: lit on the sun's side, dark on the other (a flat cell read as crazy paving at 3x)
        d1 = N.new("ShaderNodeMath")
        d1.operation = "DIVIDE"
        K.new(v1.outputs["Distance"], d1.inputs[0])
        d1.inputs[1].default_value = float(LOOK.get("body_dome_r", 0.5))
        sq = N.new("ShaderNodeMath")
        sq.operation = "POWER"
        K.new(d1.outputs[0], sq.inputs[0])
        sq.inputs[1].default_value = 2.0
        om = N.new("ShaderNodeMath")
        om.operation = "SUBTRACT"
        om.inputs[0].default_value = 1.0
        K.new(sq.outputs[0], om.inputs[1])
        om.use_clamp = True
        dome = N.new("ShaderNodeMath")
        dome.operation = "SQRT"
        K.new(om.outputs[0], dome.inputs[0])
        vt_ = N.new("ShaderNodeVectorTransform")             # the object's scale in the world: a grain's radius there
        vt_.vector_type, vt_.convert_from, vt_.convert_to = "VECTOR", "OBJECT", "WORLD"
        vt_.inputs[0].default_value = (1.0, 0.0, 0.0)
        lnS = N.new("ShaderNodeVectorMath")
        lnS.operation = "LENGTH"
        K.new(vt_.outputs[0], lnS.inputs[0])
        dist = N.new("ShaderNodeMath")
        dist.operation = "MULTIPLY"
        K.new(lnS.outputs["Value"], dist.inputs[0])
        dist.inputs[1].default_value = float(LOOK.get("body_dome_h", 1.4)) * 0.5 * dg
        bp = N.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = float(LOOK.get("body_dome_s", 1.0))
        K.new(dist.outputs[0], bp.inputs["Distance"])
        K.new(dome.outputs[0], bp.inputs["Height"])
        if bs.inputs["Normal"].links:
            K.new(bs.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
        K.new(bp.outputs[0], bs.inputs["Normal"])
        gap.inputs["From Max"].default_value = float(LOOK.get("body_gap_w", 0.08))
        mat["tinted"] = 1
        print(f"[build] body drawn as packed grains of {dg} (tone {tone.inputs['To Min'].default_value}-"
              f"{tone.inputs['To Max'].default_value}, gaps {gap.inputs['To Min'].default_value}), hue {t} on {nm}")


def bend_bristles(k, castle):
    """Revision 3: the arc's inner end runs 0.012 INTO the castle's foot so the bristles sweep the corner.  The drawn
    bristles must not cut into the castle: where a bristle's point would lie inside the wall, it is set on the wall
    (plus a hair's margin), measured along the castle's own radius at that height (a ray from outside toward the axis,
    so the foot's bottom face never counts): the bristles splay against the wall as real ones do."""
    br = next((o for o in bpy.data.objects if o.name.startswith(f"Brush_{k}") and o.name.endswith("_bristles")), None)
    if br is None or castle is None:
        print("[build] bend_bristles: no bristles or no castle; skipped")
        return
    g = bpy.data.node_groups.new("FABLE_bend", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, K = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    oi = N.new("GeometryNodeObjectInfo")
    oi.transform_space = "RELATIVE"
    oi.inputs["Object"].default_value = castle
    pos = N.new("GeometryNodeInputPosition")
    geo_in = gi.outputs[0]
    # Revision 3, h7 on (Opus's FLEX_IN, stations 2-4): while the head is on the floor the bristles at its INNER end
    # run on along the head's long axis into the open hollow of the foot (a flute, a re-entrant corner) by `splay`
    # (station units, per frame in the body cache), at the end `splay_end` (+1 = the handle's end, local +x).  Drawn:
    # the tips of the end tufts bend outward along the axis by up to that much, most at the tips.
    import json as _json
    sp_path = os.path.join(ROOT, "cache", f"sandf_{k}_{A.bodytag}.npz") if getattr(A, "bodytag", None) else None
    if sp_path and os.path.exists(sp_path):
        _d = np.load(sp_path, allow_pickle=True)
        if "splay" in _d.files and float(np.abs(_d["splay"]).max()) > 0:
            frs_ = np.asarray(_d["frames"]).astype(int)
            spl, sen = np.asarray(_d["splay"], float), np.asarray(_d["splay_end"], float)
            vs = N.new("ShaderNodeValue")
            vs.name = "splay"
            for f_, v_, e_ in zip(frs_, spl, sen):
                vs.outputs[0].default_value = float(v_ * (e_ if e_ != 0 else 1.0))     # signed: toward that end
                vs.outputs[0].keyframe_insert("default_value", frame=int(f_))
            set_interp(g, "LINEAR")
            sep_ = N.new("ShaderNodeSeparateXYZ")
            K.new(pos.outputs[0], sep_.inputs[0])
            # how far out toward the splaying end a point's tuft stands: 0 inside, 1 for the last tufts
            ax_ = N.new("ShaderNodeMath")
            ax_.operation = "MULTIPLY"
            K.new(sep_.outputs["X"], ax_.inputs[0])
            sgn = N.new("ShaderNodeMath")
            sgn.operation = "SIGN"
            K.new(vs.outputs[0], sgn.inputs[0])
            K.new(sgn.outputs[0], ax_.inputs[1])
            zone = N.new("ShaderNodeMapRange")
            zone.interpolation_type = "SMOOTHSTEP"
            zone.inputs["From Min"].default_value = float(LOOK.get("splay_zone0", 0.100))
            zone.inputs["From Max"].default_value = float(LOOK.get("splay_zone1", 0.132))
            K.new(ax_.outputs[0], zone.inputs["Value"])
            al_ = N.new("GeometryNodeInputNamedAttribute")
            al_.data_type = "FLOAT"
            al_.inputs["Name"].default_value = "along"
            alo = next(o_ for o_ in al_.outputs if o_.name == "Attribute" and o_.enabled)
            pw_ = N.new("ShaderNodeMath")
            pw_.operation = "POWER"
            K.new(alo, pw_.inputs[0])
            pw_.inputs[1].default_value = 1.6
            w_ = N.new("ShaderNodeMath")
            w_.operation = "MULTIPLY"
            K.new(zone.outputs["Result"], w_.inputs[0])
            K.new(pw_.outputs[0], w_.inputs[1])
            dx_ = N.new("ShaderNodeMath")
            dx_.operation = "MULTIPLY"
            K.new(w_.outputs[0], dx_.inputs[0])
            K.new(vs.outputs[0], dx_.inputs[1])
            cz_ = N.new("ShaderNodeCombineXYZ")
            K.new(dx_.outputs[0], cz_.inputs["X"])
            spo = N.new("GeometryNodeSetPosition")
            K.new(geo_in, spo.inputs["Geometry"])
            K.new(cz_.outputs[0], spo.inputs["Offset"])
            geo_in = spo.outputs[0]
            print(f"[build] bend_bristles: splay into the foot's hollows from the body cache (max {float(np.abs(spl).max()):.3f})")

    def vm(op, a_, b_=None, sc_=None):
        n = N.new("ShaderNodeVectorMath")
        n.operation = op
        K.new(a_, n.inputs[0])
        if b_ is not None:
            if isinstance(b_, tuple):
                n.inputs[1].default_value = b_
            else:
                K.new(b_, n.inputs[1])
        if sc_ is not None:
            if isinstance(sc_, (int, float)):
                n.inputs["Scale"].default_value = sc_
            else:
                K.new(sc_, n.inputs["Scale"])
        return n
    rv = N.new("FunctionNodeRotateVector")              # the castle's axis in the bristles' space
    rv.inputs["Vector"].default_value = (0.0, 0.0, 1.0)
    K.new(oi.outputs["Rotation"], rv.inputs["Rotation"])
    ax = vm("NORMALIZE", rv.outputs[0]).outputs[0]
    d = vm("SUBTRACT", pos.outputs[0], oi.outputs["Location"]).outputs[0]
    h = vm("DOT_PRODUCT", d, ax).outputs["Value"]
    hax = vm("SCALE", ax, None, h).outputs[0]
    rad = vm("SUBTRACT", d, hax).outputs[0]
    u = vm("NORMALIZE", rad).outputs[0]
    rlen = vm("LENGTH", rad).outputs["Value"]
    base = vm("ADD", oi.outputs["Location"], hax).outputs[0]               # the axis point at the vertex's height
    # the wall is measured no lower than bend_h0 above the floor: a tip lying ON the floor (h a hair below the
    # sculpture's bottom face, where a ray at its own height passes under the sculpture) is pushed out by the foot's
    # own radius (29 Nov 11:18: splayed tips lay 0.03-0.05 under the pyramid's, the dome's and the turtle's foot)
    hr = N.new("ShaderNodeMath")
    hr.operation = "MAXIMUM"
    K.new(h, hr.inputs[0])
    hr.inputs[1].default_value = float(LOOK.get("bend_h0", 0.0004))
    base_r = vm("ADD", oi.outputs["Location"], vm("SCALE", ax, None, hr.outputs[0]).outputs[0]).outputs[0]
    src = vm("ADD", base_r, vm("SCALE", u, None, 1.5).outputs[0]).outputs[0]
    ray = N.new("GeometryNodeRaycast")
    K.new(oi.outputs["Geometry"], ray.inputs["Target Geometry"])
    K.new(src, ray.inputs["Source Position"])
    K.new(vm("SCALE", u, None, -1.0).outputs[0], ray.inputs["Ray Direction"])
    ray.inputs["Ray Length"].default_value = 1.5
    hitp = next(o_ for o_ in ray.outputs if o_.name == "Hit Position")
    hit = next(o_ for o_ in ray.outputs if o_.name == "Is Hit")
    rwall = vm("DOT_PRODUCT", vm("SUBTRACT", hitp, base_r).outputs[0], u).outputs["Value"]
    mg = float(LOOK.get("bend_margin", 0.0015))
    inside = N.new("FunctionNodeCompare")
    inside.data_type, inside.operation = "FLOAT", "LESS_THAN"
    K.new(rlen, inside.inputs[0])
    mth = N.new("ShaderNodeMath")
    mth.operation = "ADD"
    K.new(rwall, mth.inputs[0])
    mth.inputs[1].default_value = mg
    K.new(mth.outputs[0], inside.inputs[1])
    low = N.new("FunctionNodeCompare")                  # only near the foot (the bristles never reach higher)
    low.data_type, low.operation = "FLOAT", "LESS_THAN"
    K.new(h, low.inputs[0])
    low.inputs[1].default_value = float(LOOK.get("bend_h", 0.25))
    sel = N.new("FunctionNodeBooleanMath")
    sel.operation = "AND"
    K.new(inside.outputs[0], sel.inputs[0])
    sel2 = N.new("FunctionNodeBooleanMath")
    sel2.operation = "AND"
    K.new(sel.outputs[0], sel2.inputs[0])
    K.new(hit, sel2.inputs[1])
    K.new(low.outputs[0], sel.inputs[1])
    newp = vm("ADD", base, vm("SCALE", u, None, mth.outputs[0]).outputs[0]).outputs[0]
    sp = N.new("GeometryNodeSetPosition")
    K.new(geo_in, sp.inputs["Geometry"])
    K.new(sel2.outputs[0], sp.inputs["Selection"])
    K.new(newp, sp.inputs["Position"])
    K.new(sp.outputs[0], go.inputs[0])
    md = br.modifiers.new("bend", "NODES")
    md.node_group = g
    br.modifiers.move(len(br.modifiers) - 1, 0)         # before the bristles are turned into tubes
    print(f"[build] bend_bristles: {br.name} splays against {castle.name} (margin {mg})")


def apron_final(k, P):
    """The scar-and-apron move of station k's grains (_spray_apron) in its FINAL state (every grain shed), in numpy:
    for grains resting on a dome carried into the next station, where the keyed field of this station does not apply."""
    S_, spec = _scoop_numbers(k)
    out = np.zeros_like(P)
    if S_ is None or S_["B"] <= 0.0 or S_["order"]:
        return out
    ss = lambda v, a_, b_: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a_) / (b_ - a_), 0.0, 1.0))
    x, y, z = P[:, 0] - C.SCULPT_POS[0], P[:, 1] - C.SCULPT_POS[1], P[:, 2] - C.Z_FLOOR
    daz = np.abs(np.arctan2(y, x) - math.radians(S_["az"]))
    tt = np.clip((z - S_["toe_z0"]) / (S_["toe_z1"] - S_["toe_z0"]), 0.0, 1.0)
    Wt = (1.0 - ss(daz / math.radians(S_["toe_ha"]), 0.45, 1.0)) * tt * (1.0 - tt) * 4.0
    amt = Wt * (S_["B"] + 0.004)
    if not S_["hex"]:
        z0, z1 = S_["z0"], S_["z1"]
        an = daz / math.radians(S_["ha"])
        Wa = np.maximum(np.cos(np.minimum(an, 1.0) * 0.5 * PI), 0.0) ** S_["pw"]
        Wz = ss(z, z0, z0 + S_["bot"] * (z1 - z0)) * (1.0 - ss(z, z1 - S_["top"] * (z1 - z0), z1))
        amt = amt - Wa * Wz * max(0.0, S_["D"] - 0.004)
    n_ = np.stack([x / S_["a"] ** 2, y / S_["a"] ** 2, (z - S_["zc"]) / S_["c"] ** 2], 1)
    n_ /= np.linalg.norm(n_, axis=1, keepdims=True)
    return n_ * amt[:, None]


def carry_resting(seg, L, path):
    """The director, 29 Nov 11:12: a grain resting at the end of station k-1 (on its sculpture, or a floor grain never
    taken) that is in either shape's picture at that station's last frame must not vanish at the hand-off: at station
    k that sculpture is the giant at level -1, drawn whole without loose sand.  So those grains are drawn here at level
    -1, static at their rest places (the same local coordinates: level -1 here IS level 0 there, to 6e-8), each until
    the frame it has left both pictures.  The count in either picture at f0 here = the count at f239 there."""
    import json
    k = seg % C.N_STATIONS
    p = (k - 1) % C.N_STATIONS
    ptag = A.carrytag or A.grains
    base = os.path.join(ROOT, "cache", f"sandg_{p}_{ptag}")
    if not os.path.exists(base + ".npz") or -1 not in L:
        print(f"[build] carry: no grain cache for station {p}; nothing carried")
        return None
    meta = np.load(base + ".npz", allow_pickle=True)
    if C.LAYOUT and str(meta["layout"]) != C.LAYOUT if "layout" in meta.files else C.LAYOUT and not ptag.endswith("s"):
        # the side set's grains rest in the side station frame: a 16:9 cache would put them in the wrong places
        print(f"[build] carry: REFUSED, station {p}'s cache {ptag} is not a {C.LAYOUT} cache (pass --carrytag n3s)")
        return None
    n, nf, start, _ = _pc2_head(base + ".pc2")
    P = np.memmap(base + ".pc2", dtype="<f4", mode="r", offset=32, shape=(nf, n, 3))
    tb, td = np.asarray(meta["tbeg"], np.float64), np.asarray(meta["tdie"], np.float64)
    last_f = int(round(start)) + nf - 1
    end = min(C.SEG_FRAMES - 1, last_f)
    idx = np.flatnonzero((tb < 1e8) & (td > end))
    pos = np.array(P[end - int(round(start))], np.float64)[idx]
    pos = pos + apron_final(p, pos)
    r = np.broadcast_to(np.asarray(meta["r"], np.float32), (n,))[idx]
    sc = bpy.context.scene
    shapes = [("9x16", 1080, 1920)] if C.LAYOUT else [("16x9", 1920, 1080), ("9x16", 1080, 1920)]   # the side set: its lens
    cams = [(bpy.data.objects["CAM" + s_], w_, h_) for s_, w_, h_ in shapes]
    first_in = None
    last_in = np.full(len(idx), -1)
    counts0, countsm1 = {}, {}
    # from the frame BEFORE f0 (= f239 of station p): a grain in the picture at p's last frame is carried even if it
    # leaves the picture on the cut (motion blur, and the count the director asked for: in frame at f239 = drawn here)
    for f in range(-1, C.SEG_FRAMES):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        Mw = np.array(L[-1].matrix_world)
        W_ = pos @ Mw[:3, :3].T + Mw[:3, 3]
        Wh = np.c_[W_, np.ones(len(W_))]
        any_in = np.zeros(len(idx), bool)
        for (cam, w_, h_), (s_, _, _) in zip(cams, shapes):
            Pm = np.array(cam.calc_matrix_camera(dg, x=w_, y=h_)) @ np.array(cam.matrix_world.inverted())
            q = Wh @ Pm.T
            ok = q[:, 3] > 1e-6
            nx_, ny_ = q[:, 0] / np.where(ok, q[:, 3], 1), q[:, 1] / np.where(ok, q[:, 3], 1)
            inside = ok & (np.abs(nx_) <= 1.0) & (np.abs(ny_) <= 1.0)
            if f == 0:
                counts0[s_] = int(inside.sum())
            if f == -1:
                countsm1[s_] = int(inside.sum())
            any_in |= inside
        if f == -1:
            first_in = any_in.copy()
            continue
        if f == 0:
            first_in |= any_in
        any_in &= first_in
        last_in[any_in] = f
        if f > 0 and not any_in.any():
            break
    keep = np.flatnonzero(first_in)
    rep_ = dict(from_station=p, from_tag=ptag, to_station=k, resting=int(len(idx)), in_frame_at_f0=counts0,
                in_frame_at_fm1=countsm1, carried=int(len(keep)),
                last_frame=int(last_in[keep].max()) if len(keep) else None,
                grains=[int(i) for i in idx[keep]], local=[[round(float(v), 6) for v in pos[i]] for i in keep])
    os.makedirs(os.path.join(ROOT, "scratch", "r9"), exist_ok=True)
    json.dump(rep_, open(os.path.join(ROOT, "scratch", "r9", f"carry_{p}to{k}_{A.grains}{LOOK.get('carry_suffix', '')}.json"), "w"))
    print(f"[build] carry: station {p}'s ({ptag}) resting grains {len(idx)}; in the picture at f0 here "
          + ", ".join(f"{s_} {counts0[s_]} (at f-1: {countsm1[s_]})" for s_ in counts0)
          + f"; carried {len(keep)}, drawn until f{rep_['last_frame']}")
    if not len(keep):
        return None
    me = bpy.data.meshes.new("SAND_CARRIED")
    me.vertices.add(len(keep))
    me.vertices.foreach_set("co", pos[keep].astype(np.float32).ravel())
    me.update()
    me.attributes.new("gr", "FLOAT", "POINT").data.foreach_set("value", r[keep].astype(np.float32))
    me.attributes.new("tdie", "FLOAT", "POINT").data.foreach_set("value", (last_in[keep] + 1).astype(np.float32))
    ob = bpy.data.objects.new("SAND_CARRIED", me)
    sc.collection.objects.link(ob)
    ob.parent = L[-1]
    mat = bpy.data.materials.get("SandGrain") or sand_loose_material("SandGrain", dust=False)
    g = bpy.data.node_groups.new("FABLE_carried", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, K = g.nodes, g.links
    en = lambda socks, name: next(s_ for s_ in socks if s_.name == name and s_.enabled)
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    m2p = N.new("GeometryNodeMeshToPoints")
    K.new(gi.outputs[0], m2p.inputs["Mesh"])

    def attr(name):
        na = N.new("GeometryNodeInputNamedAttribute")
        na.data_type = "FLOAT"
        na.inputs["Name"].default_value = name
        return en(na.outputs, "Attribute")
    lt = N.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    K.new(N.new("GeometryNodeInputSceneTime").outputs["Frame"], lt.inputs[0])
    K.new(attr("tdie"), lt.inputs[1])
    rv = N.new("FunctionNodeRandomValue")
    rv.data_type = "FLOAT"
    en(rv.inputs, "Min").default_value, en(rv.inputs, "Max").default_value = 0.82, 1.18
    sz = N.new("ShaderNodeMath")
    sz.operation = "MULTIPLY"
    K.new(attr("gr"), sz.inputs[0])
    K.new(en(rv.outputs, "Value"), sz.inputs[1])
    sz2 = N.new("ShaderNodeMath")
    sz2.operation = "MULTIPLY"
    K.new(sz.outputs[0], sz2.inputs[0])
    K.new(lt.outputs[0], sz2.inputs[1])
    ico = N.new("GeometryNodeMeshIcoSphere")
    ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Subdivisions"].default_value = int(LOOK.get("grain_sub", 1))
    rot = N.new("FunctionNodeRandomValue")
    rot.data_type = "FLOAT_VECTOR"
    en(rot.inputs, "Max").default_value = (6.283, 6.283, 6.283)
    iop = N.new("GeometryNodeInstanceOnPoints")
    K.new(m2p.outputs[0], iop.inputs["Points"])
    K.new(ico.outputs["Mesh"], iop.inputs["Instance"])
    K.new(en(rot.outputs, "Value"), iop.inputs["Rotation"])
    K.new(sz2.outputs[0], iop.inputs["Scale"])
    tn = N.new("FunctionNodeRandomValue")
    tn.data_type = "FLOAT"
    en(tn.inputs, "Min").default_value = float(LOOK.get("grain_tone0", 0.72))
    en(tn.inputs, "Max").default_value = float(LOOK.get("grain_tone1", 1.10))
    en(tn.inputs, "Seed").default_value = 3
    st_ = N.new("GeometryNodeStoreNamedAttribute")
    st_.data_type, st_.domain = "FLOAT", "INSTANCE"
    st_.inputs["Name"].default_value = "gtone"
    K.new(iop.outputs[0], st_.inputs["Geometry"])
    K.new(en(tn.outputs, "Value"), en(st_.inputs, "Value"))
    sm_ = N.new("GeometryNodeSetMaterial")
    K.new(st_.outputs[0], sm_.inputs["Geometry"])
    sm_.inputs["Material"].default_value = mat
    K.new(sm_.outputs[0], go.inputs[0])
    ob.modifiers.new("grains", "NODES").node_group = g
    return ob


def loose_sand(seg, L0, made, path):
    """Everything of revision 2's sand for station seg: Opus's brush and fill (sand_field.build), the surface, the
    points."""
    k = seg % C.N_STATIONS
    tag = A.sandtag
    if tag is None:
        fp = os.path.join(ROOT, "cache", f"sandf_{k}_latest.txt")
        tag = open(fp).read().strip() if os.path.exists(fp) else None
    if tag is None:
        print("[build] no sandf cache for station", k)
        return
    engulf = bool(A.grains and A.bodytag)
    sf = _try("sand_grains" if (A.grains and not engulf) else "sand_field")
    if A.grains and not engulf and not (sf is not None and hasattr(sf, "build")):
        _grain_brush(k, L0, A.grains)               # (until the solve's own build() exists: the brush only)
        sf = None
    if sf is not None and hasattr(sf, "build"):
        try:
            nxt = template("sculpture", (seg + 1) % C.N_STATIONS)
            made["sand"] = sf.build(k, L0, sculpture_obj=made["sculpture"], next_sculpture_obj=nxt,
                                    next_mold_obj=made["next_mold"], tag=A.bodytag if engulf else (A.grains or tag))
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"[build] sand_field.build failed: {e!r}")
    delay_fill(k)
    try:
        if crumble(made["sculpture"], k):
            LOOK.setdefault("scar_d", 0.0)          # the lost corner is the loss: no separate notch, only the
            LOOK.setdefault("scar_dark", 0.0)       # darker track where the stream ran down the wall
        wall_scars(made["sculpture"], k, tag)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"[build] wall_scars failed: {e!r}")
    if engulf:
        # Revision 3, the engulf line (the director, 29 Nov): the grains are real until the heap takes them; from
        # the first bristle contact the swept sand is ONE body that starts empty and grows only by engulfing grains.
        # Both are drawn: every grain until its engulf frame (tdie), the body from the delivered drawing.
        made["sand_grains"], made["sand_bed"] = sand_grains(L0, k, A.grains, path)
        if "body_grain_d" not in LOOK:                # the body's cells are the solve's own grains (per station)
            _gr = np.load(os.path.join(ROOT, "cache", f"sandg_{k}_{A.grains}.npz"), allow_pickle=True)["r"]
            LOOK["body_grain_d"] = 2.0 * float(np.median(np.asarray(_gr, np.float64)))
        made["sand_surface"] = sand_surface(L0, k, A.bodytag, path)
        made["sand_spray"] = sand_spray(L0, k, A.bodytag, path)
        tint_body()
        bend_bristles(k, made["sculpture"])
        # (the grains are NOT hidden at the flip: those that came to rest on the sculpture itself, never engulfed,
        # stay there to the station's end; every floor grain has gone under the body long before)
        if made["sand_bed"] is not None:
            key_vis(made["sand_bed"], [(-1, C.EV["flip0"])], children=False)
    elif A.grains:
        made["sand_spray"], made["sand_surface"] = sand_grains(L0, k, A.grains, path)
        bend_bristles(k, made["sculpture"])
    else:
        made["sand_surface"] = sand_surface(L0, k, tag, path)
        made["sand_spray"] = sand_spray(L0, k, tag, path)
    # by the flip the floor is clean and nothing is in the air: neither object is drawn from then on (points that
    # ended inside the mold would otherwise be left hanging where the mold stood)
    for ob in (made["sand_surface"], made["sand_spray"]):
        if ob is not None:
            key_vis(ob, [(-1, C.EV["flip0"])], children=False)


def add_haze():
    """Every material fades into the sky with distance from the lens: out = mix(surface, sky(direction), 1 -
    exp(-fog * distance)).  Done in the shaders (EEVEE's world volume blocks the sun), so it costs nothing."""
    lk = LOOK
    if lk["fog"] <= 0:
        return
    g = bpy.data.node_groups["SKY_COLOR"]
    n = 0
    for m in bpy.data.materials:
        nt = m.node_tree
        if nt is None or m.get("hazed"):
            continue
        out = next((x for x in nt.nodes if x.type == "OUTPUT_MATERIAL" and x.is_active_output), None)
        if out is None or not out.inputs["Surface"].links:
            continue
        src = out.inputs["Surface"].links[0].from_socket
        cam = nt.nodes.new("ShaderNodeCameraData")
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = -lk["fog"]
        ex = nt.nodes.new("ShaderNodeMath")
        ex.operation = "EXPONENT"
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        neg = nt.nodes.new("ShaderNodeVectorMath")
        neg.operation = "SCALE"
        neg.inputs["Scale"].default_value = -1.0
        grp = nt.nodes.new("ShaderNodeGroup")
        grp.node_tree = g
        em = nt.nodes.new("ShaderNodeEmission")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(cam.outputs["View Distance"], mul.inputs[0])
        nt.links.new(mul.outputs[0], ex.inputs[0])
        nt.links.new(ex.outputs[0], inv.inputs[1])
        nt.links.new(geo.outputs["Incoming"], neg.inputs[0])
        nt.links.new(neg.outputs[0], grp.inputs[0])
        nt.links.new(grp.outputs[0], em.inputs["Color"])
        nt.links.new(inv.outputs[0], mix.inputs[0])
        nt.links.new(src, mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
        m["hazed"] = 1
        n += 1
    print(f"[build] haze added to {n} materials (fog {lk['fog']})")


def setup_cameras(path16):
    sc = bpy.context.scene
    for name in ("16x9", "9x16"):
        # the world animation (ROOT) is the 16x9 path's; a shape differs only by lens and small aim offsets
        path = CamPath(name)
        sh = SHAPES[name]
        cam_d = bpy.data.cameras.new("CAM" + name)
        cam = bpy.data.objects.new("CAM" + name, cam_d)
        sc.collection.objects.link(cam)
        foc = empty("FOCUS" + name)
        cam.rotation_mode = "QUATERNION"
        prev = None
        for f in FR:
            pos, yaw, pit, fp = path.cam(f / C.FPS)
            d = Vector((math.cos(pit) * math.cos(yaw), math.cos(pit) * math.sin(yaw), math.sin(pit)))
            q = d.to_track_quat("-Z", "Y")
            if prev is not None and q.dot(prev) < 0:
                q = -q
            prev = q.copy()
            cam.location = pos
            cam.rotation_quaternion = q
            cam.keyframe_insert("location", frame=f)
            cam.keyframe_insert("rotation_quaternion", frame=f)
            foc.location = fp
            foc.keyframe_insert("location", frame=f)
        set_interp(cam, "LINEAR")
        set_interp(foc, "LINEAR")
        cam_d.sensor_fit = "HORIZONTAL" if name == "16x9" else "VERTICAL"
        cam_d.sensor_width = 36.0
        cam_d.sensor_height = 36.0
        cam_d.lens = sh["lens"]
        cam_d.clip_start = 0.02
        cam_d.clip_end = 1500.0
        cam_d.dof.use_dof = True
        cam_d.dof.focus_object = foc
        cam_d.dof.aperture_fstop = sh["fstop"]
        cam_d.dof.aperture_blades = 0
    pick_shape(A.shape)


def pick_shape(shape):
    sc = bpy.context.scene
    sc.camera = bpy.data.objects["CAM" + shape]
    w, h = (1920, 1080) if shape == "16x9" else (1080, 1920)
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = A.res


def setup_render():
    sc = bpy.context.scene
    lk = LOOK
    sc.render.engine = "BLENDER_EEVEE"
    ee = sc.eevee
    opts = dict(taa_render_samples=A.samples or 32, use_raytracing=True, ray_tracing_method="SCREEN",
                use_shadows=True, shadow_ray_count=2, shadow_step_count=6, use_fast_gi=False,
                bokeh_max_size=60.0, bokeh_threshold=1.0, use_bokeh_jittered=False,
                use_volumetric_shadows=False, light_threshold=0.01, use_overscan=True, overscan_size=6.0,
                motion_blur_steps=1, motion_blur_depth_scale=100.0, motion_blur_max=96)
    opts.update(EEV)
    for k, v in opts.items():
        try:
            setattr(ee, k, v)
        except Exception as e:
            print("[eevee]", k, e)
    try:
        rt = ee.ray_tracing_options
        rt.resolution_scale = "1"
        rt.use_denoise = True
        rt.screen_trace_quality = 0.5
        rt.trace_max_roughness = 0.4
    except Exception as e:
        print("[eevee rt]", e)
    sc.render.use_motion_blur = bool(A.mblur)
    try:
        sc.render.motion_blur_shutter = 0.4
    except Exception:
        pass
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.compression = 15
    sc.view_settings.view_transform = lk["view"]
    try:
        sc.view_settings.look = lk["look"]
    except Exception as e:
        print("[look]", e)
    sc.view_settings.exposure = lk["exposure"]
    sc.render.use_file_extension = True


# ------------------------------------------------------------------ probe (no GPU): what the lens sees, by the numbers
def probe():
    from bpy_extras.object_utils import world_to_camera_view as w2c
    sc = bpy.context.scene
    L0 = bpy.data.objects.get("L0_st%d" % (A.seg % C.N_STATIONS))
    L1 = next(o for o in bpy.data.objects if o.name.startswith("L1_"))
    pts0 = {"S.mid": (0, C.SCULPT_Y, C.Z_FLOOR + 0.39), "S.top": (0, C.SCULPT_Y, C.Z_FLOOR + C.HS),
            "S.base": (0, C.SCULPT_Y, C.Z_FLOOR), "cup": CUP}
    for shape in ("16x9", "9x16"):
        pick_shape(shape)
        cam = sc.camera
        path = CamPath(shape)
        print(f"\n[probe] {shape}  lens {SHAPES[shape]['lens']} mm   (x: 0 left .. 1 right, y: 0 top .. 1 bottom)")
        print("   s   | station pos (x, y, z)    head  pitch | speed  turn | S.mid x,y   S h%  | cup x,y     | next-S x,y | u")
        prev = None
        for f in list(range(0, NF + 1, 6)):
            s = f / C.FPS
            sc.frame_set(f)
            sp, yaw, pit = path.station(s)
            mw0 = L0.matrix_world
            scr = {k: w2c(sc, cam, mw0 @ Vector(v)) for k, v in pts0.items()}
            ns = w2c(sc, cam, L1.matrix_world @ Vector((0, C.SCULPT_Y, C.Z_FLOOR + 0.39)))
            hgt = abs(scr["S.top"].y - scr["S.base"].y) * 100
            vis = lambda p: f"{p.x:5.2f},{1 - p.y:5.2f}" if p.z > 0 else "  behind  "
            sp8, tr = "", ""
            if prev is not None:
                dt = s - prev[0]
                rp, _, _, _ = path.cam(s)
                sp8 = f"{(rp - prev[1]).length / dt:5.2f}"
                tr = f"{math.degrees(yaw - prev[2]) / dt:5.1f}"
            prev = (s, path.cam(s)[0].copy(), yaw)
            print(f" {s:5.2f} | {sp.x:6.2f} {sp.y:6.2f} {sp.z:6.3f}  {math.degrees(yaw):6.1f} {math.degrees(pit):6.1f} |"
                  f" {sp8:>5} {tr:>5} | {vis(scr['S.mid'])} {hgt:5.0f} | {vis(scr['cup'])} | {vis(ns)} | {path.f_u(s):.2f}")
    pick_shape(A.shape)


def action_centres(path_json):
    """Per frame and shape: where the action is on screen (0..1, y from the top) — used to crop the proof strip."""
    import json
    from bpy_extras.object_utils import world_to_camera_view as w2c
    sc = bpy.context.scene
    L0 = next(o for o in bpy.data.objects if o.name.startswith("L0_"))
    E = C.EV

    def target(s):
        a = Vector((0, C.SCULPT_Y, C.Z_FLOOR + 0.20))        # the sculpture's lower half and the floor round it
        b = Vector((0, 0.85, C.Z_FLOOR + 0.05))               # the ridge in front
        d = Vector(CUP) + Vector((0, 0.02, 0.01))             # the cup, with the lip above it
        if s < E["sweep1"][0]:
            return a
        if s < E["push"][0]:
            return a.lerp(b, sm((s - E["sweep1"][0]) / (E["push"][0] - E["sweep1"][0])))
        return b.lerp(d, sm((s - E["push"][0]) / 0.55))
    out = {}
    for shape in ("16x9", "9x16"):
        pick_shape(shape)
        res = []
        for f in range(0, NF):
            sc.frame_set(f)
            p = w2c(sc, sc.camera, L0.matrix_world @ target(f / C.FPS))
            res.append([round(p.x, 4), round(1 - p.y, 4)])
        out[shape] = res
    json.dump(out, open(path_json, "w"))
    pick_shape(A.shape)
    print("[build] action centres ->", path_json)


def main():
    _overrides()
    if A.load:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(A.load))
        sc = bpy.context.scene
        pick_shape(A.shape)
        if A.samples:
            sc.eevee.taa_render_samples = A.samples
        for k, v in EEV.items():
            setattr(sc.eevee, k, v)
        sc.render.use_motion_blur = bool(A.mblur)
    else:
        build(A.seg)
    sc = bpy.context.scene
    print(f"[build] seg {A.seg} built in {time.time() - T0:.1f}s; objects={len(bpy.data.objects)}")
    if A.probe:
        probe()
    if A.centres:
        action_centres(os.path.abspath(A.centres))
    if A.step:
        sc.frame_set(int(LOOK.get("stepframe", 66)))
        print("[build] step ->", C.save_step(A.step, who="fable"))
    if A.save:
        os.makedirs(os.path.dirname(os.path.abspath(A.save)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(A.save), compress=True)
    if A.still is not None:
        f = int(A.still)
        sc.frame_set(f)
        out = A.out or os.path.join(ROOT, "renders", A.tag, f"seg{A.seg}_{A.shape}_{f:04d}.png")
        sc.render.filepath = os.path.abspath(out)
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[build] still f{f} -> {out}  render {time.time() - t:.2f}s")
    if A.frames:
        a, b = A.frames[0], A.frames[1]
        sc.frame_start, sc.frame_end = a, b
        sc.frame_step = A.frames[2] if len(A.frames) > 2 else 1
        d = A.out or os.path.join(ROOT, "renders", A.tag, A.shape)
        os.makedirs(d, exist_ok=True)
        sc.render.filepath = os.path.join(os.path.abspath(d), f"seg{A.seg}_")
        sc.render.use_overwrite = not A.resume
        sc.render.use_placeholder = False
        t = time.time()
        if LOOK.get("hide_grains"):                 # the clean-floor plate of the same frames: everything but the sand
            for o_ in bpy.data.objects:
                if o_.name.startswith(("SAND_GRAINS", "SAND_BED", "SAND_FIELD", "SAND_SPRAY")):
                    o_.animation_data_clear()        # (their visibility is keyed: the keys would bring them back)
                    o_.hide_render = True
        if LOOK.get("cropw"):
            # a close crop that follows one point of the station's floor (--set cropx= cropy= cropw=0.5, with --res 200
            # it is a 1920x1080 window at twice the film's scale): for following single grains, same lens, same path
            from bpy_extras.object_utils import world_to_camera_view as _w2c
            L0_ = next(o_ for o_ in bpy.data.objects if o_.name.startswith("L0_"))
            cw = float(LOOK["cropw"])
            tgt = Vector((float(LOOK.get("cropx", C.SCULPT_POS[0])), float(LOOK.get("cropy", C.SCULPT_POS[1])),
                          C.Z_FLOOR + float(LOOK.get("cropz", 0.0))))
            W_ = sc.render.resolution_x * sc.render.resolution_percentage / 100.0
            H_ = sc.render.resolution_y * sc.render.resolution_percentage / 100.0
            sc.render.use_border = True
            sc.render.use_crop_to_border = True
            for f in range(a, b + 1, sc.frame_step):
                fp_ = os.path.join(os.path.abspath(d), f"seg{A.seg}_{f:04d}.png")
                if A.resume and os.path.exists(fp_):
                    continue
                sc.frame_set(f)
                pp = _w2c(sc, sc.camera, L0_.matrix_world @ tgt)
                x0_ = round(min(max(pp.x - 0.5 * cw, 0.0), 1.0 - cw) * W_) / W_
                y0_ = round(min(max(pp.y - 0.5 * cw, 0.0), 1.0 - cw) * H_) / H_
                sc.render.border_min_x, sc.render.border_max_x = x0_, x0_ + round(cw * W_) / W_
                sc.render.border_min_y, sc.render.border_max_y = y0_, y0_ + round(cw * H_) / H_
                sc.render.filepath = fp_
                bpy.ops.render.render(write_still=True)
        else:
            bpy.ops.render.render(animation=True)
        n = len(range(a, b + 1, sc.frame_step))
        print(f"[build] frames {a}..{b} step {sc.frame_step}: {time.time() - t:.1f}s total, "
              f"{(time.time() - t) / n:.2f}s/frame")


main()
