"""Revision 2 sand, station 0: ONE continuous body of fine sand as a height field, plus fine points where it moves.

    python3 sand_field.py --tag f1            -> cache/sandf_0_f1.npz, cache/sandf_0_f1_spray.pc2,
                                               cache/sandf_0_f1_events.json   (and cache/sandf_0_latest.txt with --latest)

Story (common.py v3 times):
  s < 1.5      nothing on the floor; the mold lifts straight off (no twist), the sculpture stands whole.
  1.5 .. 3.4   10-14 thin trickles / small slides let go from the walls and edges on the faces the camera sees
               (outward normal between 45 deg left of -Y and 80 deg round toward +X), run DOWN the wall as fine points
               (spray kind 0) and build a soft drift (angle of repose 32 deg) at the foot under each.
  3.3 .. 5.1   the brush gathers the drifts in two calm floor strokes (a blade bulldozing the height field; no hop,
               no lift over sand; it moves between strokes edge-on around the outside of the drifts).
  5.05 .. 6.45 one straight push along -Y: the heap rolls ahead of the bristles (spray kind 1) and runs over the
               pour edge y = POCKET_BACK as a curtain (spray kind 2) into the next mold; fill by volume.
  6.55 .. 6.90 the strike: the level is held at 92 % until then (the rest a loose mound), struck flush.
  floor ends clean.

Field: h(x, y) = height of loose sand above the floor (z = Z_FLOOR + h), cell size DX, frames f = -3 .. 243.
Volume bookkeeping (station units^3, LOOSE sand; packed = loose / BULK): exported per frame for the checkers.
"""
import json
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if os.environ.get("LOOP_LAYOUT") == "side" and "common" not in sys.modules:
    # the 9:16's own set (the lead, 29 Nov 16:07): until the team's common.py carries LOOP_LAYOUT=side, the lead's
    # copy in scratch/r10/side is the layout
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "common.py")) as _fh:
        if "LAYOUT_F" not in _fh.read():
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scratch", "r10", "side"))
import common as C          # noqa: E402
SIDE = getattr(C, "LAYOUT", "") == "side"
# side layout: the push line runs from this point (an offset from the sculpture's centre, station) to the next mold's
# mouth.  (0, 0): straight from the centre, as every delivered push (left and 29 deg toward the lens; the lip is crossed
# at 54 deg).  An off-centre line (the lead's sketch, (-0.40, -0.45)) leaves the gathered heap partly beside the blade's
# span and behind its back edge at the start of the push (29 Nov 18:07), so it is not used.
SIDE_PUSH_FROM = (0.0, 0.0)
SIDE_PARK = (1.5, -0.25)     # side: where the brush waits before the arc (offset from the sculpture's centre, station)
import sand_sim as S        # noqa: E402  (height maps, the next mold's cavity / level geometry)

FPS = C.FPS
FRAMES = np.arange(-3, 244)                  # 247 frames
NFR = len(FRAMES)
DX = 0.005
X0, X1 = -1.0, 1.0
Y0, Y1 = 0.30, 1.55
NX = int(round((X1 - X0) / DX)) + 1
NY = int(round((Y1 - Y0) / DX)) + 1
TAN_REPOSE = math.tan(math.radians(32.0))
BULK = 1.15                                   # loose volume / packed (cast) volume
CX, CY = C.SCULPT_POS[0], C.SCULPT_POS[1]
EDGE_Y = C.POCKET_BACK
# The layout (camera B's loop: a nesting turned by THETA per level).  The sim runs in a POUR FRAME: the station frame
# turned so the push runs along -Y from the sculpture's centre straight to the next mold's mouth, the mouth on x = 0
# and the pour edge crossing x = 0 at y = POCKET_BACK.  With THETA = 0 the pour frame IS the station frame (nothing is
# transformed: f13 bit for bit).  When turned, the pour edge is slanted in the pour frame by TAN_SKEW, the sculpture's
# height map is read turned, the next cup is read through its true (turned) place, and every output except the height
# grid goes back to station coordinates (the grid's turn is written into the npz: station = R(PHI)(pour - (OX, OY))).
TURNED = False
PHI, PC, PS, OX, OY, TAN_SKEW = 0.0, 1.0, 0.0, 0.0, 0.0, 0.0
MOUTH_X, MOUTH_Y = C.NEXT_MOLD_POS[0], C.NEXT_MOLD_POS[1]


def _to_parent_t(p, theta):
    c, s_ = math.cos(theta), math.sin(theta)
    if SIDE:                                      # the side layout nests about LAYOUT_F, not the origin
        F = C.LAYOUT_F
        x, y = p[0] - F[0], p[1] - F[1]
        return ((c * x - s_ * y) / C.SCALE + F[0], (s_ * x + c * y) / C.SCALE + F[1], p[2] / C.SCALE)
    return ((c * p[0] - s_ * p[1]) / C.SCALE, (s_ * p[0] + c * p[1]) / C.SCALE, p[2] / C.SCALE)


def configure_layout(theta=None):
    """the pour frame for a nesting turned by theta (radians; default common.THETA)"""
    global TURNED, PHI, PC, PS, OX, OY, TAN_SKEW, MOUTH_X, MOUTH_Y, CX, CY, X0, X1, Y0, Y1, NX, NY, THETA_USED
    th = C.THETA if theta is None else float(theta)
    THETA_USED = th
    if th == 0.0:
        TURNED = False
        PHI, PC, PS, OX, OY, TAN_SKEW = 0.0, 1.0, 0.0, 0.0, 0.0, 0.0
        MOUTH_X, MOUTH_Y = C.NEXT_MOLD_POS[0], C.NEXT_MOLD_POS[1]
        CX, CY = C.SCULPT_POS[0], C.SCULPT_POS[1]
        X0, X1, Y0, Y1 = -1.0, 1.0, 0.30, 1.55
    elif SIDE:
        # the 9:16's side layout: the next court lies LEFT of the sculpture and the pour edge is the pocket's +X side
        # (sand frame).  The push runs from SIDE_PUSH_FROM beside the foot to the mouth; the pour frame puts it along
        # -Y with the mouth on x = 0 (so the sculpture's centre is off the push line: CX != 0); the edge is slanted.
        assert abs(th - C.THETA) < 1e-12, "the side layout's common.THETA (LOOP_THETA_DEG) must be the sim's theta"
        TURNED = True
        M = _to_parent_t(C.wait_local_to_level((0.0, 0.0, 0.0)), th)          # the next mold's mouth (station)
        Sx, Sy = C.SCULPT_POS[0], C.SCULPT_POS[1]
        Qx, Qy = Sx + SIDE_PUSH_FROM[0], Sy + SIDE_PUSH_FROM[1]
        px_, py_ = M[0] - Qx, M[1] - Qy
        n_ = math.hypot(px_, py_)
        px_, py_ = px_ / n_, py_ / n_
        PHI = math.atan2(px_, -py_)
        PC, PS = math.cos(PHI), math.sin(PHI)
        OX = -(PC * M[0] + PS * M[1])
        E0 = C.sand_to_station((C.POUR_EDGE_X, C.NEXT_MOLD_SAND[1], 0.0))       # a point of the pour edge (station)
        TAN_SKEW = math.tan(th + math.pi / 2 - PHI)                             # the edge runs along the sand frame's y
        e0x = PC * E0[0] + PS * E0[1] + OX
        e0y = -PS * E0[0] + PC * E0[1]
        OY = EDGE_Y - (e0y - e0x * TAN_SKEW)
        MOUTH_X, MOUTH_Y = 0.0, -PS * M[0] + PC * M[1] + OY
        CX, CY = PC * Sx + PS * Sy + OX, -PS * Sx + PC * Sy + OY
        X0, X1 = min(-1.0, CX - 0.9), max(1.0, CX + 0.9)
        Y0 = min(0.30, EDGE_Y - LANE * abs(TAN_SKEW) - 0.035)
        Y1 = CY + 0.85
    else:
        TURNED = True
        M = _to_parent_t(C.wait_local_to_level((0.0, 0.0, 0.0)), th)          # the next mold's mouth (station)
        Sx, Sy = C.SCULPT_POS[0], C.SCULPT_POS[1]
        px_, py_ = M[0] - Sx, M[1] - Sy
        n_ = math.hypot(px_, py_)
        px_, py_ = px_ / n_, py_ / n_                                           # the push axis
        PHI = math.atan2(px_, -py_)
        PC, PS = math.cos(PHI), math.sin(PHI)
        OX = -(PC * M[0] + PS * M[1])
        E0 = (-math.sin(th) * C.POCKET_BACK, math.cos(th) * C.POCKET_BACK)      # the pour edge (station), and its
        TAN_SKEW = math.tan(th - PHI)                                           # slant in the pour frame
        e0x = PC * E0[0] + PS * E0[1] + OX
        e0y = -PS * E0[0] + PC * E0[1]
        OY = EDGE_Y - (e0y - e0x * TAN_SKEW)
        MOUTH_X, MOUTH_Y = 0.0, -PS * M[0] + PC * M[1] + OY
        CX, CY = PC * Sx + PS * Sy + OX, -PS * Sx + PC * Sy + OY
        X0, X1 = -1.0, 1.0
        Y0 = min(0.30, EDGE_Y - LANE * abs(TAN_SKEW) - 0.035)
        Y1 = max(1.55, CY + 0.1357)
    NX = int(round((X1 - X0) / DX)) + 1
    NY = int(round((Y1 - Y0) / DX)) + 1


def to_pour(x, y):
    if not TURNED:
        return x, y
    return PC * np.asarray(x) + PS * np.asarray(y) + OX, -PS * np.asarray(x) + PC * np.asarray(y) + OY


def to_station(x, y):
    if not TURNED:
        return x, y
    x_, y_ = np.asarray(x) - OX, np.asarray(y) - OY
    return PC * x_ - PS * y_, PS * x_ + PC * y_


def edge_at(x):
    """the pour edge's y (pour frame) at x"""
    return EDGE_Y + np.asarray(x) * TAN_SKEW if TURNED else EDGE_Y


class RotHMap:
    """a sculpture's height map read in the pour frame (the sculpture keeps its station orientation)"""
    def __init__(self, hm):
        self.hm, self.ext, self.n, self.H = hm, hm.ext, hm.n, hm.H

    def sample(self, px, py):
        px, py = np.asarray(px), np.asarray(py)
        return self.hm.sample(PC * px - PS * py, PS * px + PC * py)

    def foot_radius(self, theta, z):
        return self.hm.foot_radius(theta + PHI, z)


def hull_solid(px, py):
    """loop, stations 1-4: True inside the footprint's convex hull (pour-frame offsets from the sculpture's centre):
    the sand never enters a star's valleys or a flute's hollow, where the blade cannot reach"""
    px, py = np.asarray(px, float), np.asarray(py, float)
    r = np.hypot(px, py)
    a = np.arctan2(py, px)
    th = np.linspace(-math.pi, math.pi, 1441)
    rr = np.array([float(FOOT_HULL(t)) for t in th])
    return r < np.interp(a, th, rr)


def sculpt_hmap(k):
    hm = S.HMap(k)
    return RotHMap(hm) if TURNED else hm


class Cup:
    """the next mold's cavity at its true place for a turned nesting (sand_sim.Ground's geometry with the mouth where
    the turned layout puts it), read in the pour frame.  Used only when TURNED; straight layouts use sand_sim.Ground."""
    def __init__(self, k, theta):
        no = np.array(_to_parent_t(C.wait_local_to_level((0.0, 0.0, 0.0)), theta))
        nax = np.array(_to_parent_t(C.wait_local_to_level((1.0, 0.0, 0.0)), theta)) - no
        nay = np.array(_to_parent_t(C.wait_local_to_level((0.0, 1.0, 0.0)), theta)) - no
        self._no = no
        self._nainv = np.linalg.inv(np.array([[nax[0], nay[0]], [nax[1], nay[1]]]))
        self.hn = S.HMap((k + 1) % C.N_STATIONS)
        mh = S.HMap((k + 1) % C.N_STATIONS, "sand_mhmap")
        self._sth = np.linspace(-math.pi, math.pi, 1441)
        self._srad = np.array([mh.foot_radius(t, 0.001) for t in self._sth])
        MX, MY = float(no[0]), float(no[1])
        NG, ge = 80, S.MOLD_R
        g = np.linspace(MX - ge, MX + ge, NG)
        gy = np.linspace(MY - ge, MY + ge, NG)
        X, Y = np.meshgrid(g, gy)
        Hc = self._cav_h_st(X, Y)
        cav = (Hc > 0.0004) & self._support_st(X, Y)
        cell = g[1] - g[0]
        self.cav_volume = float(np.sum(np.where(cav, Hc, 0)) * cell ** 2)
        fl = (C.Z_FLOOR - Hc)[cav]
        self.level = float(fl.min()) - 0.0004
        self._hs = np.linspace(float(fl.min()), C.Z_FLOOR, 600)
        self._vs = np.array([float(np.sum(np.clip(h - fl, 0, None))) * cell ** 2 for h in self._hs])

    def to_local_st(self, x, y):
        dx = np.asarray(x) - self._no[0]
        dy = np.asarray(y) - self._no[1]
        return self._nainv[0, 0] * dx + self._nainv[0, 1] * dy, self._nainv[1, 0] * dx + self._nainv[1, 1] * dy

    def _cav_h_st(self, x, y):
        lx, ly = self.to_local_st(x, y)
        return self.hn.sample(lx, ly) / C.SCALE

    def _support_st(self, x, y):
        lx, ly = self.to_local_st(np.asarray(x, float), np.asarray(y, float))
        return np.hypot(lx, ly) <= np.interp(np.arctan2(ly, lx), self._sth, self._srad)

    # the pour-frame interface used by the sim
    def _cav_h(self, x, y):
        return self._cav_h_st(*to_station(x, y))

    def support(self, x, y):
        return self._support_st(*to_station(x, y))

    def in_cavity(self, x, y):
        sx, sy = to_station(x, y)
        return self._support_st(sx, sy) & (self._cav_h_st(sx, sy) > 0.0004)

    def level_for(self, v):
        return float(np.interp(v, self._vs, self._hs))


def next_cup(k):
    return Cup(k, THETA_USED) if TURNED else S.Ground(k)


def next_local_xy(x, y):
    """pour-frame (x, y) -> the next mold's local (x, y)"""
    if TURNED:
        return Cup.to_local_st(_CUP_MAP, *to_station(x, y))
    return S.station_to_next_local_xy(x, y)
ZF = C.Z_FLOOR
import brush as _BR
HEAD_L = _BR.HEAD_L          # 0.30 (revision 2: smaller brush)
HEAD_W = _BR.HEAD_W
SUB = 4                                       # substeps per frame
STRIKE = (6.63, 6.92)                         # the pull-back strike (the lift over the mold is 6.33-6.63)
POUR_END = 6.33
LANE = C.FUNNEL_THROAT                        # the funnel's throat over the mold's mouth (the free edge)
# f10: no rails.  The sand still leaves the floor only over the mouth, so the sim keeps a GUIDE: a soft, curved limit
# (the bristles working the flanks in), half-width w = 0.05 at the edge opening like a bell (0.05 + 0.12 t^1.6,
# t = distance back / 0.13, so 0.17 at 0.13 back and wider beyond), wavy by +-0.006 so no edge is geometric.  It is
# not a wall: the sand's height limit eases in from 0 at the limit over GUIDE_EASE, so the toe thins to nothing.
GUIDE_OPEN, GUIDE_LEN, GUIDE_POW = 0.12, 0.13, 1.6
GUIDE_WAVE, GUIDE_WAVELEN = 0.006, 0.047
GUIDE_EASE = 0.03
GUIDE_STEEP = 1.0                               # the limit's slope once eased in (45 deg: steeper than the sand's own
                                                # 32, so inside the guide the sand only ever lies at its own angle)
MOUND_MAX = 0.045                               # f13: the held-back tongue's ceiling
LIP_CAP = 0.052               # loop st2-4: nothing within HOLD_BACK_LEN of the brink stands higher (the castle's peak)
HOLD_BACK_LEN = 0.10                            # f13: how far back from the edge held-back sand may lie
LIP_DROP = 0.02                                 # beyond the free edge there is nothing to lean on: sand on the lip row
                                                # runs over (the relaxation sees the drop)
PUSH_M_Y = C.POCKET_BACK + 0.006 + 0.085        # where the steady push toward the edge starts (the blade's face)
# f11 (his word 11:30): the castle LOSES ONE PART and that part is the station's sand.  The lead's spec
# cache/crumble_<k>.json: the crumble window, the per-frame volume fraction and the source point (the lower end of the
# eroding front on the tooth's side face), the gap floor and where the stream lands.  ONE stream, ONE pile, ONE arc.
SPEC_PATH = None             # --spec: read the loss spec from here instead of cache/crumble_<k>.json (tests, drafts)


def _crumble(k=0):
    with open(SPEC_PATH or os.path.join(C.ROOT, "cache", f"crumble_{k}.json")) as fh:
        d = json.load(fh)
    rows = np.array(d["per_frame"]["rows"], float)
    return d, rows


A_DROP = 4.0                 # (spec A) the drop down the tooth's side face to the gap floor
V_RIM = 0.30                 # (spec A) the run across the gap floor to the outer rim
STREAM_N = 40000             # f13: the sheet on the wall (seen face-on now): denser
RIVULETS = True              # f14: the sheet breaks into 4-6 rivulets (uneven, wandering, ragged front, bounce)
SHEET_GATHER = 0.75          # f13: how much of its width the sheet keeps at the foot (f12: 0.55)
ARC_T = (4.12, 4.88)         # the one arc's times (an arc longer than 68 deg starts earlier, at 90 deg/s)
ARC_CLEAR = 30.0             # the arc starts this many degrees beyond the pile's centre, on its far side
ARC_SHORT = 10.0             # and ends this many degrees short of the front, so the heap ahead of it is centred


def configure(station=0, theta=None):
    """set this module up for station k from its LOSS SPEC cache/crumble_<k>.json (see scratch/opus/rev/LOSS-SPEC.md):
    the sculpture that loses the part (HMap(k)), the cup it fills (the next mold, Ground(k)), the crumble's times and
    per-frame source, the kind of source (a LINE along the outer surface, a PATCH, or spec A's castle CORNER), where
    the pile lands, and from that the one arc (it comes from the pile's side)"""
    global STATION, CR, CR_ROWS, CR_T0, CR_T1, Z_GAP, TOOTH_R0, TOOTH_R1, LAND_AZ, SRC_KIND, LINE, LINE_AZ, R_LINE
    global PATCH_SPREAD, ARC_R, PARK_IN, FOOT_HULL, _CUP_MAP, LAND_R, HULL_FILL, CR_VF_TABLE, SRC_ZR, LOOSE_LIP
    configure_layout(theta)
    STATION = int(station)
    CR, CR_ROWS = _crumble(STATION)
    CR_T0, CR_T1 = CR["times"]["crumble"]
    # loop (director 18:06): on the big cups (stations 2-4, 2-2.3x the castle's sand) the tongue at the lip must read
    # as LOOSE SAND: flanks at repose (no wavy guide folds), a repose wedge falling away from the brink, the held-back
    # sand under a rough repose surface (no flat-topped loaf), everything within HOLD_BACK_LEN of the lip <= LIP_CAP
    LOOSE_LIP = int(station) in (2, 3, 4)
    # loop: a spec may carry the MESH's own loss curve in its per-frame volume_fraction column (measured on the lead's
    # animated sculpture): then the sand leaves exactly as the part visibly goes, not on the smoothstep
    CR_VF_TABLE = bool(CR.get("volume_fraction_from_table", False))
    tooth = CR.get("tooth", {})
    Z_GAP = float(tooth.get("z_gap_floor", 0.0))           # (spec A) the gap floor (sculpture-local z)
    TOOTH_R0, TOOTH_R1 = tooth.get("r", (0.0, 0.0))
    LAND_AZ = math.radians(CR["landing"]["az_deg"]) - PHI if TURNED else math.radians(CR["landing"]["az_deg"])
    src = CR.get("source")
    PATCH_SPREAD = 0.012
    # loop (lead 17:40): a source may give a height BAND (sculpture-local z) the grains are born over, staggered along a
    # ragged break edge (the domes: born at the upper break and running down the whole face)
    SRC_ZR = tuple(float(v_) for v_ in src["z_range"]) if isinstance(src, dict) and "z_range" in src else None
    if isinstance(src, dict):                              # the general form
        SRC_KIND = src["kind"]
        if SRC_KIND == "line":
            LINE_AZ = tuple(math.radians(a_) - PHI if TURNED else math.radians(a_) for a_ in src["az_deg"])
            R_LINE = float(src["r"])
        else:
            LINE_AZ, R_LINE = (LAND_AZ, LAND_AZ), 0.0
            PATCH_SPREAD = float(src.get("spread", 0.012))
    elif "wedge" in CR:                                    # spec B (f12): the line along the tooth's outer face
        SRC_KIND = "line"
        LINE_AZ = tuple(math.radians(a_) - PHI if TURNED else math.radians(a_) for a_ in tooth["az_deg"])
        R_LINE = float(TOOTH_R1) + 0.004
    elif "corner" in CR:                                   # spec A (f11): the corner of a tooth, via the gap floor
        SRC_KIND = "corner"
        LINE_AZ, R_LINE = (LAND_AZ, LAND_AZ), 0.0
    else:
        SRC_KIND = "patch"
        LINE_AZ, R_LINE = (LAND_AZ, LAND_AZ), 0.0
    LINE = SRC_KIND == "line"
    # the one arc, from the side the pile is on, round the foot to the front (-90 deg: the push goes along -Y)
    land_deg = float(CR["landing"]["az_deg"]) - math.degrees(PHI) if TURNED else float(CR["landing"]["az_deg"])
    if LAND_AZ > -math.pi / 2:
        a0, a1 = land_deg + ARC_CLEAR, -90.0 + ARC_SHORT
        PARK_IN = (1.9, 1.2, math.radians(-10))
    else:
        a0, a1 = land_deg - ARC_CLEAR, -90.0 - ARC_SHORT
        PARK_IN = (-1.9, 1.2, math.radians(-170))
    ext = abs(a1 - a0)
    t0 = ARC_T[0] if ext <= 68.4 else ARC_T[1] - ext / 90.0
    if SIDE:
        # the side layout: the pile lies ~105 deg round the foot from the push line; the arc keeps the delivered cue
        # frames (sweep1 f124-146) and is faster instead; the brush waits beside the sculpture, turned toward the arc
        t0 = ARC_T[0]
        kx_, ky_ = C.SCULPT_POS[0] + SIDE_PARK[0], C.SCULPT_POS[1] + SIDE_PARK[1]
        PARK_IN = (float(to_pour(kx_, ky_)[0]), float(to_pour(kx_, ky_)[1]), math.radians(a0 + (11.0 if a0 > a1 else -11.0)))
    ARC_R = (t0, ARC_T[1], math.radians(a0), math.radians(a1))
    # a round sculpture's foot is followed as it is; a star's or a stepped one's by its convex hull (no plunging in
    # and out of the gaps between arms)
    if STATION == 0:
        FOOT_HULL = None
    else:
        hull_ = S.hull_radius_fn(S.HMap(STATION))
        FOOT_HULL = (lambda a_: hull_(a_ + PHI)) if TURNED else hull_
    # loop: only a footprint with deep valleys (the star: up to 0.14 inside its hull) is filled to its hull for the
    # sand and the blade; shallow hollows (the fluted dome's flutes, 0.03) stay open floor the blade reaches
    HULL_FILL = False
    if FOOT_HULL is not None:
        hm0_ = S.HMap(STATION)
        HULL_FILL = max(hull_(t_) - hm0_.foot_radius(t_, 0.002) for t_ in np.radians(np.arange(-180.0, 180.0, 2.0))) > 0.04
    # loop (stations 1-4): the pile's centre radius from the spec's landing xy (station), so a star's pile lies
    # OUTSIDE the footprint's hull and its toe does not run into the valleys between the arms (the blade keeps off
    # the hull and would leave it there); the castle keeps its foot + 0.02..0.06
    LAND_R = None
    if FOOT_HULL is not None and "xy_station" in CR["landing"]:
        lx_, ly_ = CR["landing"]["xy_station"]
        LAND_R = math.hypot(lx_ - C.SCULPT_POS[0], ly_ - C.SCULPT_POS[1])
    _CUP_MAP = Cup(STATION, THETA_USED) if TURNED else None


def foot_r(hm, az, z=0.002):
    """the radius the blade keeps off: the foot (station 0's round castle) or the footprint's convex hull"""
    if FOOT_HULL is None:
        return hm.foot_radius(az, z)
    return float(FOOT_HULL(az))


def patch_az(t, rng):
    """a patch source: the azimuth of the spec's source point at time t, spread by PATCH_SPREAD along the surface"""
    sx_, sy_, _ = crumble_src(t)
    az = np.arctan2(sy_ - CY, sx_ - CX)
    r = np.maximum(np.hypot(sx_ - CX, sy_ - CY), 0.05)
    return az + rng.normal(0.0, 1.0, np.shape(az)) * PATCH_SPREAD / r


def crumble_vf(t):
    """volume fraction of the part gone by time t (the spec's smoothstep over the crumble window, or its table)"""
    if CR_VF_TABLE:
        return np.interp(np.asarray(t, float) * FPS, CR_ROWS[:, 0], CR_ROWS[:, 1])
    return smooth((np.asarray(t, float) - CR_T0) / (CR_T1 - CR_T0))


def crumble_src(t):
    """the source point (station x, y, z) at time t: the spec's per-frame table"""
    fr_ = np.asarray(t, float) * FPS
    x, y, z = (np.interp(fr_, CR_ROWS[:, 0], CR_ROWS[:, 3]), np.interp(fr_, CR_ROWS[:, 0], CR_ROWS[:, 4]),
               np.interp(fr_, CR_ROWS[:, 0], CR_ROWS[:, 5]))
    if TURNED:
        x, y = to_pour(x, y)
    return x, y, z


YAW_WORK = math.radians(8.0)
SETTLE_ON = False            # f12: one arc, nothing parked (the f10 slump of parked heaps stays in the code)
# f10: the lip passes the sand at f9's pace (the owner saw that pour): the fraction of the stock over the edge by time s
# (f9's own release, frames 160-190).  More than that waiting at the edge stays on the floor as the tongue in the throat.
POUR_CURVE_F = np.arange(160, 191)
POUR_CURVE = np.array([0.0, 0.0641, 0.1287, 0.1659, 0.2115, 0.257, 0.2919, 0.3438, 0.3961, 0.4376, 0.492, 0.5259,
                       0.5721, 0.6186, 0.6501, 0.689, 0.7258, 0.7534, 0.7853, 0.8073, 0.8356, 0.8634, 0.8827, 0.9045,
                       0.9259, 0.9427, 0.9602, 0.9696, 0.9837, 0.99, 0.9902]) / 0.9902


POUR_TARGET = None   # side layout (29 Nov): (times s, fraction released) of the DELIVERED 16:9 cache, so the pour per
                     # frame is the one loop.wav was made on (set by sand_grains --pour-like; None: the curve below)
T_DROP = math.sqrt(2 * 0.06 / 6.0)   # the curtain's fall from the lip into the cup (s): poured = released T_DROP earlier


def set_pour_target(sandf_npz):
    """the released fraction by time of a delivered body cache (its poured volume, T_DROP earlier)"""
    global POUR_TARGET
    z_ = np.load(sandf_npz, allow_pickle=True)
    cum = np.asarray(z_["vol_poured_cum"], float)
    POUR_TARGET = (np.asarray(z_["frames"], float) / FPS - T_DROP, cum / max(float(cum[-1]), 1e-18))


def pour_allowed(t):
    """fraction of the stock that may have gone over the edge by time t (1 after the pour)"""
    if POUR_TARGET is not None:
        # a step, not a ramp: sand may go over only once the delivered pour's sand of that frame had (a linear ramp
        # let part of a frame's slug go one frame early: 30-40 % of the domes' stock landed on f164, not f165)
        i_ = int(np.searchsorted(POUR_TARGET[0], t + 1e-9, side="right")) - 1
        return float(POUR_TARGET[1][i_]) if i_ >= 0 else 0.0
    if t >= POUR_END:
        return 1.0
    return float(np.interp(t * FPS, POUR_CURVE_F, POUR_CURVE))                    # the blade works the sand through the push: +-8 deg, twice


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


configure(0)


class Field:
    def __init__(self):
        self.xs = X0 + DX * np.arange(NX)
        self.ys = Y0 + DX * np.arange(NY)
        self.X, self.Y = np.meshgrid(self.xs, self.ys)          # [NY, NX]
        self.hm = sculpt_hmap(STATION)
        sh = self.hm.sample(self.X - CX, self.Y - CY)
        self.solid = sh > 0.002                                   # the sculpture's footprint: no loose sand there
        if HULL_FILL:
            near = np.hypot(self.X - CX, self.Y - CY) < 0.80
            hs_ = np.zeros_like(self.solid)
            hs_[near] = hull_solid(self.X[near] - CX, self.Y[near] - CY)
            self.solid = self.solid | hs_
        self.edge_y = edge_at(self.X)                                 # (EDGE_Y itself when not turned)
        gate = np.abs(self.X - MOUTH_X) < LANE + 1e-9                 # f15: symmetric (x = +-0.05 both in)
        self.past = (self.Y < self.edge_y) & gate                     # over the mold's mouth, past the free edge
        # the guide (see GUIDE_*): dg = how far inside the limit a cell is
        yb = self.Y - self.edge_y
        if SIDE:
            # side layout (29 Nov 18:15): the lip is slanted 54 deg in the pour frame; measured back from the slanted
            # line the bell opened a pocket of floor beside the throat where the blade's end left sand (0.006 high);
            # measured back from the THROAT's own brink, that corner is outside the guide
            t_ = np.clip(self.Y - edge_at(np.clip(self.X, MOUTH_X - LANE, MOUTH_X + LANE)), 0.0, None) / GUIDE_LEN
        else:
            t_ = np.clip(yb, 0.0, None) / GUIDE_LEN
        right = self.X >= MOUTH_X
        gw_ = 0.0 if LOOSE_LIP else GUIDE_WAVE              # loop st2-4: no wavy folds in the tongue's flanks
        wav = gw_ * smooth(yb / 0.03) * np.sin(2 * math.pi * yb / GUIDE_WAVELEN + np.where(right, 0.0, 2.1)) \
            + 0.5 * gw_ * smooth(yb / 0.03) * np.sin(2 * math.pi * yb / (2.7 * GUIDE_WAVELEN) + np.where(right, 1.3, 4.0))
        self.guide_w = LANE + GUIDE_OPEN * t_ ** GUIDE_POW + wav
        dg = self.guide_w - np.abs(self.X - MOUTH_X)
        self.dg = dg
        inside = dg > 0
        self.kerb = ((self.Y >= self.edge_y) & ~inside) | ((self.Y < self.edge_y) & ~gate)
        # the height limit eases in from 0 at the limit (slope 0) to GUIDE_STEEP over GUIDE_EASE inside it
        c_ = TAN_REPOSE if LOOSE_LIP else GUIDE_STEEP       # loop st2-4: the flanks never steeper than repose
        if LOOSE_LIP:
            # the TRUE distance to the guide's limit (dg grows faster than distance where the funnel flares)
            from scipy.ndimage import distance_transform_edt
            dg = np.where(inside, distance_transform_edt(~self.kerb) * DX, dg)
            self.dk = dg
        capd = np.where(dg < GUIDE_EASE, c_ * np.clip(dg, 0, None) ** 2 / (2 * GUIDE_EASE), c_ * (dg - GUIDE_EASE / 2))
        self.cap = np.where(inside, capd, np.inf)
        self.open = ~self.solid & (self.Y >= self.edge_y) & ~self.kerb
        self.h = np.zeros((NY, NX))
        self.dist_t = np.full((NY, NX), -9.0)
        if LOOSE_LIP:
            # distance to the open lip (the throat's brink segment), the repose wedge it allows, a rough top
            # the TRUE distance to the open lip: the (slanted, turned) brink segment over the throat
            xa_, xb_ = MOUTH_X - LANE, MOUTH_X + LANE
            pa_ = np.array([xa_, float(edge_at(xa_))]); pb_ = np.array([xb_, float(edge_at(xb_))])
            e_ = pb_ - pa_
            u_ = np.clip(((self.X - pa_[0]) * e_[0] + (self.Y - pa_[1]) * e_[1]) / float(e_ @ e_), 0.0, 1.0)
            self.d_lip = np.where(yb >= 0, np.hypot(self.X - (pa_[0] + u_ * e_[0]), self.Y - (pa_[1] + u_ * e_[1])), 0.0)
            self.lip_wedge = TAN_REPOSE * (self.d_lip + 0.5 * DX)
            from scipy.ndimage import gaussian_filter
            nz_ = gaussian_filter(np.random.default_rng(99 + STATION).normal(0.0, 1.0, self.h.shape), 1.2)
            self.rough = 1.0 + 0.06 * nz_ / max(float(nz_.std()), 1e-9)

    def ij(self, x, y):
        i = np.clip(np.round((np.asarray(x) - X0) / DX).astype(int), 0, NX - 1)
        j = np.clip(np.round((np.asarray(y) - Y0) / DX).astype(int), 0, NY - 1)
        return j, i

    def height_at(self, x, y):
        j, i = self.ij(x, y)
        return self.h[j, i]

    def deposit(self, x, y, vol, rad):
        """add loose volume around (x, y) as a small gaussian patch (on open cells only)"""
        d2 = (self.X - x) ** 2 + (self.Y - y) ** 2
        w = np.exp(-d2 / (2 * rad * rad)) * self.open * (d2 < (2.5 * rad) ** 2)
        sw = w.sum()
        if sw > 0:
            self.h += w * (vol / (sw * DX * DX))

    def relax_box(self, max_iter=400, tol=2e-5, allow_past=True):
        """angle of repose everywhere sand is: iterate on the sand's bounding box until no cell stands steeper
        than 32 deg over any of its 8 neighbours (walls: the sculpture's footprint and the pocket edge block)"""
        nz = np.nonzero(self.h > 1e-7)
        if len(nz[0]) == 0:
            return
        m = 12
        j0, j1 = max(int(nz[0].min()) - m, 1), min(int(nz[0].max()) + m, NY - 2)
        i0, i1 = max(int(nz[1].min()) - m, 1), min(int(nz[1].max()) + m, NX - 2)
        h = self.h[j0 - 1:j1 + 2, i0 - 1:i1 + 2].copy()
        op = self.open[j0 - 1:j1 + 2, i0 - 1:i1 + 2]
        drop = np.where(self.past[j0 - 1:j1 + 2, i0 - 1:i1 + 2], LIP_DROP, 0.0) if allow_past else 0.0
        if getattr(self, "blocked", None) is not None:
            op = op & ~self.blocked[j0 - 1:j1 + 2, i0 - 1:i1 + 2]
        if allow_past:
            op = op | self.past[j0 - 1:j1 + 2, i0 - 1:i1 + 2]
        # f15: np.roll wraps round the box: its outer ring takes no part, or sand at one edge reappears at the other
        op = op.copy()
        op[0, :] = op[-1, :] = op[:, 0] = op[:, -1] = False
        lim1 = TAN_REPOSE * DX
        lim2 = TAN_REPOSE * DX * math.sqrt(2)
        nbrs = [((0, 1), lim1), ((0, -1), lim1), ((1, 0), lim1), ((-1, 0), lim1),
                ((1, 1), lim2), ((1, -1), lim2), ((-1, 1), lim2), ((-1, -1), lim2)]
        for it in range(max_iter):
            worst = 0.0
            dh = np.zeros_like(h)
            for (dj, di), lim in nbrs:
                hn = np.roll(np.roll(h - drop, dj, 0), di, 1)
                on = np.roll(np.roll(op, dj, 0), di, 1)
                d = h - drop - hn - lim
                q = np.where(op & on & (d > 0), np.minimum(d, h + 1e-30), 0.0) * (0.5 / 8.0)
                worst = max(worst, float(d[op & on].max()) if np.any(op & on) else 0.0)
                dh -= q
                dh += np.roll(np.roll(q, -dj, 0), -di, 1)
            h = np.maximum(h + dh, 0.0)
            if worst < tol:
                break
        sub_ = self.h[j0 - 1:j1 + 2, i0 - 1:i1 + 2]
        sub_[op] = h[op]

    def relax(self, iters=6):
        """angle of repose: sand above the slope limit runs to the lower neighbour (walls and the edge block)"""
        lim = TAN_REPOSE * DX
        h = self.h
        op = self.open
        for _ in range(iters):
            moved = 0.0
            for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)):
                hn = np.roll(h, sh, axis=ax)
                on = np.roll(op, sh, axis=ax)
                # flow from a cell to its neighbour in direction -sh along ax
                d = h - hn
                q = np.where(op & on & (d > lim), 0.24 * (d - lim), 0.0)
                h = h - q + np.roll(q, -sh, axis=ax)
                moved += float(q.sum())
            if moved < 1e-9:
                break
        self.h = np.where(op, h, self.h)          # cells off the open floor (over the edge) keep what they hold

    def apply_cap(self, iters=80, forward=True):
        """above the guide's limit the sand runs on toward the throat (one row nearer the edge if that cell takes sand,
        else one column toward the middle)"""
        for _ in range(iters):
            ex = np.clip(self.h - self.cap, 0.0, None)
            if ex.max() <= 1e-7:
                return
            ok_t = self.open
            jj, ii = np.nonzero(ex > 1e-9)
            q = ex[jj, ii]
            # one row closer to the edge if that cell takes sand, else one column toward the centre line
            j1, i1 = jj - 1, ii
            fwd = (j1 >= 0) & ok_t[np.clip(j1, 0, NY - 1), i1] & forward
            i2 = ii - np.sign(self.X[jj, ii]).astype(int)
            side = ~fwd & ok_t[jj, np.clip(i2, 0, NX - 1)]
            tj = np.where(fwd, j1, jj)
            ti = np.where(fwd, i1, np.where(side, i2, ii))
            go = fwd | side
            self.h[jj[go], ii[go]] -= q[go]
            np.add.at(self.h, (tj[go], ti[go]), q[go])

    def slump(self, s, iters=4, kappa=0.04):
        """sand the bristles have just left (0.03-0.30 s ago) settles: a soft crest (mass-conserving diffusion between
        open cells) toward a lower angle (26 deg)"""
        age = s - self.dist_t
        m = self.open & (age > 0.03) & (age < 0.30) & (self.h > 1e-6)
        if not m.any():
            return
        jj, ii = np.nonzero(m)
        j0, j1 = max(jj.min() - 3, 1), min(jj.max() + 3, NY - 2)
        i0, i1 = max(ii.min() - 3, 1), min(ii.max() + 3, NX - 2)
        h = self.h[j0 - 1:j1 + 2, i0 - 1:i1 + 2].copy()
        op = self.open[j0 - 1:j1 + 2, i0 - 1:i1 + 2]
        mm = m[j0 - 1:j1 + 2, i0 - 1:i1 + 2]
        lim = math.tan(math.radians(26.0)) * DX
        dirs = ((0, 1), (0, -1), (1, 0), (-1, 0))
        for _ in range(iters):
            qs = []
            for dj, di in dirs:
                hn = np.roll(np.roll(h, dj, 0), di, 1)
                on = np.roll(np.roll(op, dj, 0), di, 1)
                mn = np.roll(np.roll(mm, dj, 0), di, 1)
                act = op & on & (mm | mn)
                d = h - hn
                qs.append(np.where(act & (d > 0), kappa * 0.25 * d + 0.25 * np.clip(d - lim, 0, None), 0.0) / 2.0)
            out = sum(qs)
            sc = np.where(out > h, h / np.maximum(out, 1e-30), 1.0)
            dh = np.zeros_like(h)
            for (dj, di), q in zip(dirs, qs):
                q = q * sc
                dh -= q
                dh += np.roll(np.roll(q, -dj, 0), -di, 1)
            h = h + dh
        sub_ = self.h[j0 - 1:j1 + 2, i0 - 1:i1 + 2]
        sub_[op] = h[op]

    # f10: what the bristles park slumps into a low, wide, rounded drift within three frames of their leaving it
    SETTLE_DEG = (24.0, 18.0, 13.0)          # the steepest slope 1, 2 and 3 frames after the bristles left
    SETTLE_R = 0.14                          # how far round a parked heap the sand may spread
    SETTLE_ROUND = 160                       # crest rounding (mass-conserving diffusion steps) on the third frame

    def settle_parked(self, t_now):
        """cells the blade has touched and left (half a frame to 0.6 s ago) and everything within SETTLE_R of them
        (open floor, not under the bristles now) relax to a lower angle that steps down each frame after the
        bristles leave; on the third frame the crest is rounded; after that they are still.  Mass is conserved."""
        from scipy import ndimage as ndi
        fr_ = 1.0 / FPS
        age = t_now - self.dist_t
        left = self.open & (age > 0.5 * fr_) & (age < 0.6)
        if not (left & (self.h > 1e-7)).any():
            return
        active = ndi.binary_dilation(self.open & (age <= 0.5 * fr_), iterations=int(round(0.03 / DX)))
        jj, ii = np.nonzero(left)
        rr = int(math.ceil(self.SETTLE_R / DX)) + 2
        j0, j1 = max(jj.min() - rr, 1), min(jj.max() + rr, NY - 2)
        i0, i1 = max(ii.min() - rr, 1), min(ii.max() + rr, NX - 2)
        sl = (slice(j0 - 1, j1 + 2), slice(i0 - 1, i1 + 2))
        lf = left[sl]
        dist, ind = ndi.distance_transform_edt(~lf, return_indices=True)
        zone = (dist * DX <= self.SETTLE_R) & self.open[sl] & ~active[sl]
        if not (zone & (self.h[sl] > 1e-7)).any():
            return
        a_near = age[sl][ind[0], ind[1]]                       # how long ago the bristles left the nearest parked cell
        k_fr = a_near / fr_                                     # frames since they left (0.5 .. )
        deg = np.where(k_fr < 1.5, self.SETTLE_DEG[0], np.where(k_fr < 2.5, self.SETTLE_DEG[1], self.SETTLE_DEG[2]))
        T = np.tan(np.radians(deg))
        h = self.h[sl].copy()
        h = self._relax_tan(h, zone, T)
        rnd = zone & (k_fr >= 2.5) & (k_fr < 3.5)              # the third frame: at the low angle, the crest rounded
        if rnd.any():
            h = self._diffuse(h, rnd, self.SETTLE_ROUND)
        sub_ = self.h[sl]
        sub_[zone] = h[zone]

    @staticmethod
    def _relax_tan(h, op, T, max_iter=600, tol=2e-6):
        """8-neighbour angle-of-repose relaxation inside op with a per-cell slope limit T (the giving cell's)"""
        nbrs = [((0, 1), 1.0), ((0, -1), 1.0), ((1, 0), 1.0), ((-1, 0), 1.0),
                ((1, 1), math.sqrt(2)), ((1, -1), math.sqrt(2)), ((-1, 1), math.sqrt(2)), ((-1, -1), math.sqrt(2))]
        for _ in range(max_iter):
            worst = 0.0
            dh = np.zeros_like(h)
            for (dj, di), ds in nbrs:
                hn = np.roll(np.roll(h, dj, 0), di, 1)
                on = np.roll(np.roll(op, dj, 0), di, 1)
                d = h - hn - T * DX * ds
                ok = op & on & (d > 0)
                if ok.any():
                    worst = max(worst, float(d[ok].max()))
                q = np.where(ok, d, 0.0) * (0.5 / 8.0)
                dh -= q
                dh += np.roll(np.roll(q, -dj, 0), -di, 1)
            h = np.maximum(h + dh, 0.0)
            if worst < tol:
                break
        return h

    @staticmethod
    def _diffuse(h, m, iters, kappa=0.2):
        """mass-conserving 4-neighbour diffusion between cells of m (rounds a crest)"""
        dirs = ((0, 1), (0, -1), (1, 0), (-1, 0))
        for _ in range(iters):
            dh = np.zeros_like(h)
            for dj, di in dirs:
                hn = np.roll(np.roll(h, dj, 0), di, 1)
                mn = np.roll(np.roll(m, dj, 0), di, 1)
                q = np.where(m & mn & (h > hn), kappa * 0.25 * (h - hn), 0.0)
                dh -= q
                dh += np.roll(np.roll(q, -dj, 0), -di, 1)
            h = h + dh
        return h

    def release_capped(self, t, released, v_total):
        """what is past the edge may go over only up to the pour curve; the rest goes back onto the lip rows above it
        (visible sand: the tongue in the throat).  Returns the volume that goes over now."""
        if LOOSE_LIP:
            self.lip_repose()
        past_v = float((self.h * self.past).sum() * DX * DX)
        if past_v <= 0:
            return 0.0
        allowed = max(0.0, pour_allowed(t) * v_total - released)
        if past_v <= allowed + 1e-15:
            return past_v
        keep = 1.0 - allowed / past_v
        back = np.where(self.past, self.h * keep, 0.0)
        self.h = self.h - back
        # f13: it backs up as a low, wide mound over the throat ahead of the bristles (more near the lip and the
        # middle), not as a cone on the lip rows
        yb = self.Y - self.edge_y
        HB_ = HOLD_BACK_LEN + MOUND_MAX / TAN_REPOSE if LOOSE_LIP else HOLD_BACK_LEN   # loop st2-4: room behind
        blk = self.blocked if getattr(self, "blocked", None) is not None else np.zeros_like(self.open)
        if TURNED and blk.any() and getattr(self, "face_line", None) is not None:
            fx_, fy_, nx_, ny_ = self.face_line                    # ahead of the face line itself (it may be slanted)
            ahead = (self.X - fx_) * nx_ + (self.Y - fy_) * ny_ > DX
            w = self.open & ~blk & ahead & (yb < HB_) & (self.dg > 0.005)
        else:
            if blk.any():                                          # only between the lip and the bristles' face
                face_b = float(self.Y[blk].min()) - EDGE_Y - DX
            else:
                face_b = HB_
            w = self.open & ~blk & (yb < min(HB_, face_b)) & (self.dg > 0.005)
        # it fills the room under a low ceiling (MOUND_MAX); what does not fit goes over now, a little ahead of the
        # curve, so the tongue never stands up into a cone
        if LOOSE_LIP:
            # under a repose surface: a rough top <= MOUND_MAX, the wedge from the brink, the guide's flanks
            # (and falling at repose to nothing at the hold region's back edge HB_: no cliff where it ends)
            ceil_ = np.minimum(np.minimum(MOUND_MAX * self.rough, self.lip_wedge),
                               TAN_REPOSE * np.clip(np.minimum(self.dk - 0.005, HB_ - self.d_lip), 0.0, None))
            head = np.where(w, np.clip(ceil_ - self.h, 0.0, None), 0.0)
        else:
            head = np.where(w, np.clip(MOUND_MAX - self.h, 0.0, None), 0.0)
        tot_b = float(back.sum())
        room = float(head.sum())
        hold = min(tot_b, room)
        if room > 0:
            self.h += head * (hold / room)
        if tot_b > hold:
            self.h += back * ((tot_b - hold) / tot_b)               # back onto the cells past the edge: over it goes
        return float((self.h * self.past).sum() * DX * DX)

    def lip_repose(self):
        """loop st2-4: dry sand cannot stand over the brink: above the repose wedge from the open lip (and above
        LIP_CAP within HOLD_BACK_LEN of it) it runs over: onto the cell just past the edge in its column"""
        # continuous: the cap rises at repose beyond HOLD_BACK_LEN (a hard edge to the cap would cut a step)
        lim = np.minimum(self.lip_wedge, LIP_CAP + TAN_REPOSE * np.clip(self.d_lip - HOLD_BACK_LEN, 0.0, None))
        # loop L3: only sand that runs continuously down to the brink is bound by it; a heap still standing back with
        # bare floor between it and the lip is not (L2 trimmed the heap at the bristles at f158: a ghost sheet)
        from scipy.ndimage import label, binary_dilation
        sand_ = (self.h > 1e-5) & self.open
        lab_, nl_ = label(sand_, structure=np.ones((3, 3), bool))
        if nl_ == 0:
            return
        near_ = binary_dilation(self.past, iterations=2) & sand_
        ids_ = np.unique(lab_[near_])
        conn_ = np.isin(lab_, ids_[ids_ > 0])
        ex = np.where(conn_ & (self.d_lip < 0.25), np.clip(self.h - lim, 0.0, None), 0.0)
        if ex.max() <= 1e-9:
            return
        jj, ii = np.nonzero(ex > 1e-9)
        q = ex[jj, ii]
        self.h[jj, ii] -= q
        tx = np.clip(self.X[jj, ii], MOUTH_X - LANE + DX, MOUTH_X + LANE - DX)
        tj, ti = self.ij(tx, edge_at(tx) - 0.5 * DX)
        okp = self.past[tj, ti]
        if not okp.all():                                   # (never expected) the nearest past cell along the lip
            pj, pi = np.nonzero(self.past)
            for m_ in np.nonzero(~okp)[0]:
                k_ = int(np.argmin((pj - tj[m_]) ** 2 + (pi - ti[m_]) ** 2))
                tj[m_], ti[m_] = pj[k_], pi[k_]
        np.add.at(self.h, (tj, ti), q)

    def volume(self):
        return float(self.h.sum() * DX * DX)


# ------------------------------------------------------------------------------------------------ sources (trickles)
A_SLIDE = 3.2                # down-the-wall acceleration (level units / s^2): sliding sand, not free fall


def make_sources(rng, field, v_total):
    """f11: ONE source, the crumbling corner: x, y, z of the source point when it starts, its normal azimuth, the
    crumble window, the whole stock, the spread"""
    x, y, z = (float(v) for v in crumble_src(CR_T0))
    half = 0.5 * R_LINE * abs(LINE_AZ[1] - LINE_AZ[0]) if LINE else 0.012
    return np.array([[x, y, z, math.atan2(y - CY, x - CX), CR_T0, CR_T1, v_total, half]])


def stream_travel(zb, r_run=0.02):
    """seconds from leaving the eroding front at local height zb to the foot: the drop to the gap floor, the run
    across it and over the outer rim, the slide down the outer wall"""
    return math.sqrt(2 * max(zb - Z_GAP, 1e-5) / A_DROP) + r_run / V_RIM + math.sqrt(2 * Z_GAP / A_SLIDE)


def wall_point(hm, az, z, off):
    r = hm.foot_radius(az, max(z, 0.002))
    zz = z
    while r < 0.2 and zz > 0.004:            # above the wall's top at this azimuth: step down onto it
        zz -= 0.01
        r = hm.foot_radius(az, max(zz, 0.002))
    if LAND_R is not None:                   # loop, stations 1-4: out to the spec's pile radius, never in a valley
        r = max(r, float(FOOT_HULL(az)) - 0.01, LAND_R - 0.04)
    r += off
    return CX + r * math.cos(az), CY + r * math.sin(az)


# ------------------------------------------------------------------------------------------------ the brush
def ang_lerp(a, b, u):
    d = math.atan2(math.sin(b - a), math.cos(b - a))
    return a + d * u


def brush_path():
    """poses (x, y, z_tip, yaw, tilt) per frame; plus per frame the stroke name and the blade's push direction.
    yaw = direction of the head's long axis (handle on its +x end)."""
    E = C.EV
    press = ZF - 0.004
    tilt = S.TILT * 1.2
    rin = 0.50                                  # inner end of the blade at the sculpture's foot (foot <= 0.50)
    hx = HEAD_L / 2

    hm_ = sculpt_hmap(STATION)

    # f13: a pile on the RIGHT is the mirror of f12's on the left: the arc comes from the right, the blade turns
    # anticlockwise to lie across with its handle on the right (yaw 0), the bristles lean the mirrored way (tilt
    # negated), and the strike and the exit are mirrored too
    right = LAND_AZ > -math.pi / 2
    if right:
        tilt = -tilt
    yaw_x = 0.0 if right else math.pi
    mx_ = -1.0 if right else 1.0

    def radial(az):
        c = foot_r(hm_, az, 0.002) + 0.023 + hx
        # head along the radial direction, handle (+x end) outward
        return np.array([CX + c * math.cos(az), CY + c * math.sin(az), press, az, tilt])

    sA0, sA1, azA0, azA1 = ARC_R   # the one arc (f11)
    pA, pB = E["push"][0] + 0.06, POUR_END
    la, lb = STRIKE
    y_piv = CY - foot_r(hm_, -math.pi / 2, 0.002) + 0.004          # the blade's inner end at the front foot
    y_push0 = y_piv
    # v2: the blade turns on the floor the short way (anticlockwise) from the front radial to across the front,
    # so the corner at the foot is swept toward the middle, not off to the left; handle then on +x
    fr_ = foot_r(hm_, -math.pi / 2, 0.002)
    y_ends = CY - math.sqrt(max(fr_ ** 2 - (HEAD_L / 2) ** 2, 0.0))          # the round foot at the blade's ends
    push0 = np.array([0.0, y_ends - HEAD_W / 2 + 0.006, press, yaw_x, tilt])  # bristles into the foot's corner
    if FOOT_HULL is not None:
        # loop (stations 1-4): a star's arms, a pyramid's flat front face or a dome's flare reach further out than a
        # round foot across the blade's span: the bristles' back edge stops 0.004 short of the sculpture's REAL front
        # (the lowest y of its footprint over the blade's span, pour frame), so they touch it and never overlap it
        # loop (stations 1-4): the castle's rule on the REAL footprint (filled to its hull): the bristles' back edge
        # touches the foot at the blade's further-back end (+0.006 into the corner, as the castle), so the sand at
        # both ends is collected; where the footprint bulges between the ends the bristles press on it, as on the
        # castle (a pyramid's flat face no longer takes the round formula's 0.04 overlap)
        ys_ = np.linspace(CY - 0.80, CY, 801)
        y_end = []
        for xe_ in (-HEAD_L / 2, HEAD_L / 2):
            # (the hull-filled footprint even where the sand may enter a shallow hollow: a flute at the blade's end
            # would set the whole blade 0.03 deeper into the dome)
            sol_ = (hm_.sample(np.full_like(ys_, xe_ - CX), ys_ - CY) > 0.002) | hull_solid(np.full_like(ys_, xe_ - CX), ys_ - CY)
            y_end.append(float(ys_[sol_].min()) if sol_.any() else CY - fr_)
        push0[1] = max(y_end) + 0.006 - HEAD_W / 2
    pushm = np.array([0.0, PUSH_M_Y + HEAD_W / 2, press, yaw_x, tilt])
    # f10: the face just over the lip (turned layouts: ending parallel to the slanted lip)
    push1 = np.array([0.0, EDGE_Y + HEAD_W / 2 - 0.002, press, yaw_x + math.atan(TAN_SKEW) if TURNED else yaw_x, tilt])
    lev0 = np.array([-0.02 * mx_, MOUTH_Y - 0.10, ZF - 0.002, yaw_x, tilt * 0.9])
    lev1 = np.array([-0.02 * mx_, MOUTH_Y + 0.14, ZF - 0.002, yaw_x, tilt * 0.9])
    park_in = np.array([PARK_IN[0], PARK_IN[1], ZF + 0.9, PARK_IN[2], 0.6 * (-1.0 if right else 1.0)])
    park_out = np.array([-0.25 * mx_, 0.62, ZF + 0.42, yaw_x, 0.5 * (-1.0 if right else 1.0)])     # up and back

    def lin(a, b, u):
        u = float(smooth(u))
        p = a + (b - a) * u
        p[3] = ang_lerp(a[3], b[3], u)
        return p

    def outer(a, b, u, r_out=1.08, lift=0.015):
        """move between strokes around the outside of the drifts, edge-on, just off the floor"""
        u = float(smooth(u))
        aa = math.atan2(a[1] - CY, a[0] - CX)
        ab = math.atan2(b[1] - CY, b[0] - CX)
        az = ang_lerp(aa, ab, u)
        ra = math.hypot(a[0] - CX, a[1] - CY)
        rb = math.hypot(b[0] - CX, b[1] - CY)
        bump = math.sin(math.pi * u)
        rr = ra + (rb - ra) * u + (r_out - 0.5 * (ra + rb)) * bump
        p = np.array([CX + rr * math.cos(az), CY + rr * math.sin(az), press + lift * bump,
                      ang_lerp(a[3], b[3], u), tilt])
        return p

    hold_ = 0.08 if FOOT_HULL is None else 0.0
    poses = np.zeros((NFR, 5))
    seg = []
    for n, f in enumerate(FRAMES):
        s = f / FPS
        if s < sA0 - 0.7:
            p, sg = park_in.copy(), "park"
        elif s < sA0:
            p, sg = lin(park_in, radial(azA0), (s - (sA0 - 0.7)) / 0.7), "approach"
        elif s < sA1:
            u = float(smooth((s - sA0) / (sA1 - sA0)) * 0.85 + 0.15 * (s - sA0) / (sA1 - sA0))
            p, sg = radial(azA0 + (azA1 - azA0) * u), "sweep1"
        elif s < pA:
            p, sg = lin(radial(azA1), push0, (s - sA1) / max(pA - sA1, 1e-3)), "turn"
        elif s < pA + hold_:
            p, sg = push0.copy(), "push"
        elif s < 5.38:
            p, sg = lin(push0, pushm, (s - pA - hold_) / (5.38 - pA - hold_)), "push"
        elif s < pB:
            u_ = (s - 5.38) / (pB - 5.38)
            p, sg = pushm + (push1 - pushm) * min(max(u_, 0.0), 1.0), "push"      # steady
            if TURNED:                                  # square to the slanted lip only near the end
                p[3] = pushm[3] + (push1[3] - pushm[3]) * float(smooth((u_ - 0.7) / 0.3))
        elif s < la:
            u_ = (s - pB) / (la - pB)
            p, sg = lin(push1, lev0, u_), "reach"
            p[2] += 0.05 * math.sin(math.pi * min(max(u_, 0.0), 1.0))     # a low smooth arc over the mold to its -Y side
        elif s < lb:
            u = (s - la) / (lb - la)
            p = lev0 + (lev1 - lev0) * u
            sg = "level"
        elif s < E["brush_gone"]:
            p, sg = lin(lev1, park_out, (s - lb) / (E["brush_gone"] - lb)), "exit"
        else:
            p, sg = park_out.copy(), "gone"
        if sg == "push" and pA + hold_ <= s < pB:
            # f10: the blade WORKS the sand on the way: a slow yaw of +-8 deg, twice (left flank in, right flank in),
            # starting and ending square
            u_w = (s - pA - hold_) / (pB - pA - hold_)
            p = p.copy()
            p[3] = p[3] + YAW_WORK * math.sin(4 * math.pi * float(smooth(u_w)))
        poses[n] = p
        seg.append(sg)
    return poses, seg


def blade_bulldoze(field, p_prev, p_now, push_dir_sign, spray_front, rng, s, end_reach=0.14):
    """the blade (head footprint) moves from p_prev to p_now on the floor: sand in the swept footprint is carried to
    its leading face; returns the volume it moved"""
    if p_now[2] > ZF + 0.02:                       # bristles riding over the low rails still sweep between them
        return 0.0
    yaw = p_now[3]
    ax = np.array([math.cos(yaw), math.sin(yaw)])
    nrm = np.array([-ax[1], ax[0]]) * push_dir_sign             # the side it pushes toward
    mv = p_now[:2] - p_prev[:2]
    if float(np.dot(mv, nrm)) < 0:
        nrm = -nrm
    if FOOT_HULL is not None:
        # loop (stations 1-4): backing toward the sculpture (the end of the turn into push0) the bristles ride over
        # the sand; carried that way it was squeezed into the gap at the foot as a thin column (0.12-0.28 high on
        # the star and the pyramid at f152).  The push that follows carries it away from the sculpture as usual.
        tc_ = np.array([CX - p_now[0], CY - p_now[1]])
        if float(np.dot(nrm, tc_)) > 0.5 * float(np.hypot(*tc_)):
            return 0.0
    hw = HEAD_W / 2
    field.face_line = (p_now[0] + nrm[0] * hw, p_now[1] + nrm[1] * hw, nrm[0], nrm[1])
    dx_ = field.X - p_now[0]
    dy_ = field.Y - p_now[1]
    al = dx_ * ax[0] + dy_ * ax[1]
    ac = dx_ * nrm[0] + dy_ * nrm[1]
    inside = (np.abs(al) <= HEAD_L / 2) & (ac >= -hw) & (ac <= hw) & field.open
    field.blocked = (np.abs(al) <= HEAD_L / 2) & (ac >= -hw) & (ac <= hw)
    ends = (np.abs(al) > HEAD_L / 2 - 0.02) & (np.abs(al) < HEAD_L / 2 + end_reach) & (ac > -hw - 0.06) & (ac < hw + 0.10) & \
        field.open & (field.h > 0)
    if ends.any():
        je, ie = np.nonzero(ends)
        q = 0.8 * field.h[je, ie]
        step = -np.sign(al[je, ie]) * 3.0 * DX        # the bristle tips at the ends draw it in (also out of the foot's corner)
        fwd = np.maximum(hw + 2.5 * DX - ac[je, ie], DX)   # f11: and drag it along to just ahead of the face (no trail)
        tx = field.X[je, ie] + ax[0] * step + nrm[0] * fwd
        ty = field.Y[je, ie] + ax[1] * step + nrm[1] * fwd
        tj, ti = field.ij(tx, ty)
        okc = field.open[tj, ti]
        # where that is not floor (the guide's limit ahead narrows), steer it along the limit toward the middle line
        gx = MOUTH_X
        for k2 in range(1, 15):
            if okc.all():
                break
            tx2 = tx - np.sign(tx - gx) * np.minimum(np.abs(tx - gx), k2 * 2 * DX)
            tj2, ti2 = field.ij(tx2, ty)
            ok2 = ~okc & field.open[tj2, ti2]
            tj, ti = np.where(ok2, tj2, tj), np.where(ok2, ti2, ti)
            okc = okc | ok2
        field.h[je[okc], ie[okc]] -= q[okc]
        np.add.at(field.h, (tj[okc], ti[okc]), q[okc])
    if not inside.any():
        return 0.0
    band = (np.abs(al) <= HEAD_L / 2 + 0.02) & (ac >= -hw) & (ac <= hw + 0.06)
    field.dist_t = np.where(band, s, field.dist_t)
    vol_cells = field.h * inside
    v = float(vol_cells.sum() * DX * DX)
    if v <= 0:
        return 0.0
    field.h = np.where(inside, 0.0, field.h)
    # carry to the band just ahead of the leading face, at the same position along the blade
    jj, ii = np.nonzero(inside)
    for k_, off in enumerate((2.5, 3.5, 4.5)):
        tx = field.X[jj, ii] + nrm[0] * (hw - ac[jj, ii] + DX * off)
        ty = field.Y[jj, ii] + nrm[1] * (hw - ac[jj, ii] + DX * off)
        tj, ti = field.ij(tx, ty)
        ok = field.open[tj, ti] | field.past[tj, ti]  # in the throat the bristles shove the last of it off the lip
        if not ok.all():
            # pressed against the kerb it is squeezed sideways along it, toward the gate
            bad = ~ok
            gx = MOUTH_X
            tx2 = tx.copy()
            ty2 = ty.copy()
            tj2, ti2 = tj.copy(), ti.copy()
            ok2 = np.zeros_like(bad)
            for step_ in range(1, 9):
                txs = tx - np.sign(tx - gx) * np.minimum(np.abs(tx - gx), step_ * 2 * DX)
                tjs, tis = field.ij(txs, ty2)
                oks = field.open[tjs, tis] & bad & ~ok2
                tj2 = np.where(oks, tjs, tj2)
                ti2 = np.where(oks, tis, ti2)
                ok2 = ok2 | oks
            use = bad & ok2
            tj = np.where(use, tj2, tj)
            ti = np.where(use, ti2, ti)
            ok = ok | use
        share = vol_cells[jj, ii] / 3.0
        np.add.at(field.h, (tj[ok], ti[ok]), share[ok])
        # what cannot go ahead (into the sculpture) stays where it was
        np.add.at(field.h, (jj[~ok], ii[~ok]), share[~ok])
    # rolling front: fine points tumbling over the face, a few per unit volume
    speed = float(np.hypot(*mv)) * FPS * SUB
    nfront = int(min(60, v / 2.0e-7)) if speed > 0.25 else 0
    if nfront > 0:
        pick = rng.integers(0, len(jj), nfront)
        for q in pick:
            x = field.X[jj[q], ii[q]] + nrm[0] * (hw - ac[jj[q], ii[q]] + DX * 1.5)
            y = field.Y[jj[q], ii[q]] + nrm[1] * (hw - ac[jj[q], ii[q]] + DX * 1.5)
            spray_front.append((s, x, y, nrm[0], nrm[1], float(rng.uniform(0.5, 1.1))))
    return v


# ------------------------------------------------------------------------------------------------ simulate
def simulate(seed=0, n_spray=60000, stock_scale=1.0):
    rng = np.random.default_rng(1234 + seed)
    field = Field()
    g = next_cup(STATION)                                  # the next mold's cavity (volume -> level)
    v_cast = g.cav_volume
    v_loose = BULK * v_cast * stock_scale
    sources = make_sources(rng, field, v_loose)
    o_vloose = v_loose
    poses, seg = brush_path()

    H = np.zeros((NFR, NY, NX), np.float32)
    rec = dict(vol_field=np.zeros(NFR), vol_shed_cum=np.zeros(NFR), vol_air_trickle=np.zeros(NFR),
               vol_air_curtain=np.zeros(NFR), vol_poured_cum=np.zeros(NFR), vol_cup_packed=np.zeros(NFR),
               vol_mound_loose=np.zeros(NFR), fill_d=np.zeros(NFR), land_xy=np.full((NFR, 2), np.nan))
    trickle_events = []          # (t_birth, src index, landing x, y, t_land, z_start)
    parcels = []                 # (frame deposited, x, y, support radius, loose volume)
    curtain_events = []          # (t, x, vol)
    front_events = []
    a_slide = A_SLIDE
    shed_cum = 0.0
    in_air = []                  # trickle parcels in the air: (t_land, x, y, vol)
    curtain_air = []             # (t_land, x, y, vol)
    poured = 0.0
    released = 0.0              # over the edge so far (in the air or in the cup)
    cup_loose = 0.0
    level_z = g.level
    hold_frac = 0.92
    prev_pose = poses[0].copy()
    for n, f in enumerate(FRAMES):
        s = f / FPS
        for sub in range(SUB):
            ss = s + sub / (FPS * SUB)
            dt = 1.0 / (FPS * SUB)
            # -- trickles: each source sheds at a smooth rate between t0 and t1
            dv = v_loose * float(crumble_vf(ss + dt) - crumble_vf(ss))
            if dv > 0:
                shed_cum += dv
                _, _, sz = crumble_src(ss)
                u_s = float(crumble_vf(ss))
                if SRC_KIND in ("line", "patch"):
                    # off the whole line as a little sheet (or off the patch), gathering toward the pile as it runs down
                    for _k in range(3):
                        az_b = rng.uniform(*sorted(LINE_AZ)) if LINE else patch_az(ss, rng)
                        az_l = LAND_AZ + SHEET_GATHER * (az_b - LAND_AZ) + rng.normal(0, math.radians(2.5))
                        fx, fy = wall_point(field.hm, az_l, 0.004, 0.02 + 0.04 * rng.random())
                        t_tr = math.sqrt(2 * max(float(sz) - ZF - 0.003, 0.01) / A_SLIDE)
                        in_air.append((ss + t_tr, fx, fy, dv / 3.0, 0.0))
                else:
                    az_l = LAND_AZ + math.radians(5.0) * math.sin(2.3 * math.pi * u_s + 0.7) + rng.normal(0, math.radians(2.5))
                    fx, fy = wall_point(field.hm, az_l, 0.004, 0.02 + 0.04 * rng.random())
                    in_air.append((ss + stream_travel(float(sz) - ZF - 0.005), fx, fy, dv, 0.0))
                trickle_events.append((ss, 0))
            # -- landings at the foot: the drift under each trickle
            keep = []
            for (tl, fx, fy, dv, patch) in in_air:
                if tl <= ss:
                    field.deposit(fx, fy, dv, 0.026)
                    parcels.append((int(f), fx, fy, 2.5 * 0.026, dv))
                else:
                    keep.append((tl, fx, fy, dv, patch))
            in_air = keep
            # -- the brush
            p = poses[n] if sub == SUB - 1 else prev_pose + (poses[n] - prev_pose) * ((sub + 1) / SUB)
            p = p.copy()
            p[3] = ang_lerp(prev_pose[3], poses[n][3], (sub + 1) / SUB)
            sg = seg[n]
            if sg != "push":
                field.blocked = None
            if sg in ("sweep1", "sweep2", "turn", "push"):
                blade_bulldoze(field, prev_sub if sub else prev_pose, p, 1.0, front_events, rng, ss,
                               end_reach=0.30 if sg == "push" else 0.14)
            prev_sub = p
            # -- over the edge: everything past it falls as a curtain into the next mold
            past_v = field.release_capped(ss + dt, released, v_loose)
            if past_v > 0:
                jj, ii = np.nonzero((field.h > 0) & field.past)
                w = field.h[jj, ii]
                xs = field.X[jj, ii]
                mx = float((xs * w).sum() / max(w.sum(), 1e-12))
                field.h = np.where(field.past, 0.0, field.h)        # it is over the lip: falling
                released += past_v
                t_land = ss + math.sqrt(2 * 0.06 / 6.0)
                curtain_air.append((t_land, mx, EDGE_Y, past_v))
                curtain_events.append((ss, mx, past_v))
            keep = []
            for (tl, x, y, dv) in curtain_air:
                if tl <= ss:
                    poured += dv
                else:
                    keep.append((tl, x, y, dv))
            curtain_air = keep
            field.relax(2)
            if ss >= C.EV["push"][0]:
                field.apply_cap(3)
        field.relax_box()
        if SETTLE_ON and f < 154:
            field.settle_parked(s + (SUB - 1) / (FPS * SUB))
        field.apply_cap(80, forward=False)        # f12b: at the frame's end only inward (no racing ahead of the heap)
        field.relax_box(allow_past=True)
        past_v = field.release_capped((f + 1) / FPS, released, v_loose)
        if past_v > 0:
            jj, ii = np.nonzero((field.h > 0) & field.past)
            w = field.h[jj, ii]
            mx = float((field.X[jj, ii] * w).sum() / max(w.sum(), 1e-12))
            field.h = np.where(field.past, 0.0, field.h)
            released += past_v
            se = (f + 1) / FPS
            curtain_air.append((se + math.sqrt(2 * 0.06 / 6.0), mx, EDGE_Y, past_v))
            curtain_events.append((se, mx, past_v))
        if LOOSE_LIP and released > 0:
            # loop st2-4: one more settle at repose (the bristle ends' small ridges) and the brink rule again
            field.relax_box(allow_past=False)
            field.lip_repose()
        prev_pose = poses[n].copy()
        # -- the cup: packed = poured / BULK; held at 92 % until the strike, the rest a loose mound on it
        packed = poured / BULK
        la, lb = STRIKE
        if s < la:
            packed_shown = min(packed, hold_frac * v_cast)
        else:
            u = float(smooth((s - la) / (lb - la)))
            packed_shown = min(packed, hold_frac * v_cast + (v_cast - hold_frac * v_cast) * u)
            if u >= 1.0 and packed >= 0.999 * v_cast:
                packed_shown = v_cast
        level_z = max(level_z, g.level_for(packed_shown))
        rec["vol_cup_packed"][n] = packed_shown
        rec["vol_mound_loose"][n] = max(0.0, poured - packed_shown * BULK)
        rec["fill_d"][n] = (ZF - level_z) * C.SCALE
        lipv = float((field.h * field.past).sum() * DX * DX)
        rec["vol_field"][n] = field.volume() - lipv
        rec["vol_lip"] = rec.get("vol_lip", np.zeros(NFR))
        rec["vol_lip"][n] = lipv
        rec["vol_shed_cum"][n] = shed_cum
        rec["vol_air_trickle"][n] = sum(a[3] for a in in_air)
        rec["vol_air_curtain"][n] = sum(a[3] for a in curtain_air)
        rec["vol_poured_cum"][n] = poured
        if curtain_events and curtain_events[-1][0] > s - 3.0 / FPS:
            mx_l = np.array([curtain_events[-1][1]])
            lx, ly = next_local_xy(mx_l, edge_at(mx_l) - 0.03) if TURNED else \
                S.station_to_next_local_xy(mx_l, np.array([EDGE_Y - 0.03]))
            rec["land_xy"][n] = (float(lx[0]), float(ly[0]))
        H[n] = np.where(field.past, 0.0, field.h).astype(np.float32)     # nothing drawn past the edge
    return dict(field=field, H=H, rec=rec, poses=poses, seg=seg, sources=sources, v_cast=v_cast, v_loose=v_loose,
                parcels=np.array(parcels, float).reshape(-1, 5),
                trickles=trickle_events, curtain=curtain_events, front=front_events, n_spray=n_spray, rng=rng,
                a_slide=a_slide)


# ------------------------------------------------------------------------------------------------ spray points
FRONT_N_L = {2: 5932, 3: 5990, 4: 4704}      # rolling-front events in the L runs (scratch/opus/frontcount.py)
FRONT_T_DIV = 5.2                              # the L2 lip changes nothing before f156


def make_spray(o):
    """fine points where the sand moves.  kind 0: down the wall (trickles); 1: rolling ahead of the bristles;
    2: the curtain over the edge.  Each lives once; before birth it sits 0.006 inside the wall at its source; after
    landing it sinks 0.01 under the surface where it landed."""
    rng = o["rng"]
    field = o["field"]
    H = o["H"]
    hm = field.hm
    src = o["sources"]
    times = FRAMES / FPS
    pts = []          # list of (kind, positions [NFR,3])
    budget = o["n_spray"]
    tot_ = STREAM_N + 4800 + 30000
    n0 = int(round(budget * STREAM_N / tot_))
    n1 = int(round(budget * 4800 / tot_))
    n2 = budget - n0 - n1
    from scipy.interpolate import RegularGridInterpolator
    # kind 0 (f11): ONE stream off the crumbling corner.  Each point is born at the source point of its moment (the
    # lower end of the eroding front on the tooth's side face, spread 0.012), drops down that face to the gap floor,
    # runs across it and over the outer rim, slides down the outer wall (following the surface) to the foot, rolls a
    # little and settles into the pile, then sinks 0.01 under its surface.  Before birth it sits inside the tooth.
    rng_ = rng
    ug = np.linspace(0, 1, 801)
    P0 = None
    tg = CR_T0 + (CR_T1 - CR_T0) * ug
    cdf = crumble_vf(tg)
    n = n0
    tb = np.interp(rng_.random(n), cdf, tg)
    sx, sy, sz = crumble_src(tb)
    if n == 0:
        P0 = []                                      # (revision 3 hybrid: the stream is real grains, sand_grains.py)
    elif SRC_KIND in ("line", "patch"):
        P0 = line_stream_points(o, tb, sz, rng_, n)
        o["stream_first_landing"] = float(o.pop("_first_land"))
    else:
        P0 = None

    if P0 is None:
        az_s = np.arctan2(sy - CY, sx - CX)
        r_s = np.hypot(sx - CX, sy - CY)
        zb = np.maximum(sz - ZF - rng_.uniform(0.0, 0.010, n), Z_GAP + 0.001)
        r_rim = np.array([hm.foot_radius(float(a_), Z_GAP - 0.002) for a_ in az_s]) + 0.004
        rb = np.clip(r_s + rng_.uniform(-0.010, 0.004, n), TOOTH_R0 + 0.01, r_rim - 0.006)
        azb = az_s - rng_.uniform(0.0, 0.005, n) / r_s                    # just off the side face, over the gap floor
        aA = A_DROP * rng_.uniform(0.9, 1.1, n)
        tA = np.sqrt(2 * (zb - Z_GAP) / aA)
        vB = V_RIM * rng_.uniform(0.8, 1.2, n)
        tB = (r_rim - rb) / vB
        aC = A_SLIDE * rng_.uniform(0.9, 1.1, n)
        tC = np.sqrt(2 * Z_GAP / aC)
        az_l = LAND_AZ + math.radians(5.0) * np.sin(2.3 * math.pi * crumble_vf(tb) + 0.7) + rng_.normal(0, math.radians(2.5), n)
        off = rng_.uniform(0.004, 0.012, n)
        droll = rng_.uniform(0.02, 0.06, n)
        azg = np.linspace(LAND_AZ - 0.35, float(az_s.max()) + 0.10, 71)
        zg = np.linspace(0.0, Z_GAP + 0.03, 70)
        Rt = np.array([[hm.foot_radius(aa, max(zz, 0.002)) for zz in zg] for aa in azg])
        Rt = np.where(Rt < 0.2, np.nan, Rt)
        for ia in range(len(azg)):
            col = Rt[ia]
            last = np.nan
            for iz in range(len(zg)):
                if np.isnan(col[iz]):
                    col[iz] = last
                else:
                    last = col[iz]
        Rt = np.nan_to_num(Rt, nan=0.36)
        R_ = RegularGridInterpolator((azg, zg), Rt, bounds_error=False, fill_value=None)
        T = times[:, None] - tb[None, :]
        tt = np.clip(T, 0, None)
        e1 = tA[None, :]
        e2 = (tA + tB)[None, :]
        e3 = (tA + tB + tC)[None, :]
        # phase A: down the side face
        zA = zb[None, :] - 0.5 * aA[None, :] * np.minimum(tt, e1) ** 2
        # phase B: across the gap floor
        rB = rb[None, :] + vB[None, :] * np.clip(tt - e1, 0, None)
        # phase C: down the outer wall
        tc = np.clip(tt - e2, 0, None)
        zC = np.maximum(Z_GAP - 0.5 * aC[None, :] * np.minimum(tc, tC[None, :]) ** 2, 0.002)
        fracC = 1.0 - zC / Z_GAP
        azC = azb[None, :] + (az_l - azb)[None, :] * fracC
        RC = R_(np.stack([np.broadcast_to(azC, T.shape).ravel(), zC.ravel()], -1)).reshape(T.shape) + off[None, :]
        tau = np.clip(tt - e3, 0, None)
        ur = np.minimum(tau / 0.15, 1.0)
        rolled = droll[None, :] * ur * (2 - ur)
        pre = T < 0
        inA = (T >= 0) & (tt < e1)
        inB = (T >= 0) & (tt >= e1) & (tt < e2)
        inC = (T >= 0) & (tt >= e2) & (tt < e3)
        landed = (T >= 0) & (tt >= e3)
        rr = np.where(pre, np.broadcast_to(rb, T.shape), np.where(inA, rb[None, :], np.where(inB, rB, RC + np.where(landed, rolled, 0.0))))
        aq = np.where(pre, np.broadcast_to(azb + 0.009 / r_s, T.shape), np.where(inA | inB, azb[None, :], azC))
        zq = np.where(pre, np.broadcast_to(zb - 0.006, T.shape), np.where(inA, zA, np.where(inB, Z_GAP + 0.002, zC)))
        X_ = CX + rr * np.cos(aq)
        Y_ = CY + rr * np.sin(aq)
        jj, ii = field.ij(X_, Y_)
        fidx = np.broadcast_to(np.arange(NFR)[:, None], T.shape)
        hh = H[fidx, jj, ii]
        sink = 0.013 * np.clip((tau - 0.15) * FPS / 3.0, 0, 1)
        Z_ = np.where(landed, ZF + hh + 0.003 - sink, ZF + zq)
        pos = np.stack([X_, Y_, Z_], -1).astype(np.float32)
        P0 = list(np.transpose(pos, (1, 0, 2)))
        o["stream_first_landing"] = float((tb + tA + tB + tC).min())
    # kind 1: rolling front
    P1 = []
    fr = o["front"]
    if fr:
        if LOOSE_LIP:
            # loop st2-4 (L2): the SAME draw as the L run (its event count), so every grain that rolls before the lip
            # changes is the same grain; picks the shorter list lacks go to an event after the change
            NL_ = FRONT_N_L[STATION]
            pick = rng.choice(NL_, min(n1, NL_), replace=NL_ < n1)
            Lf_ = len(fr)
            nd_ = next((i_ for i_, e_ in enumerate(fr) if e_[0] >= FRONT_T_DIV), Lf_)
            pick = np.where(pick < Lf_, pick, nd_ + (pick - Lf_) % max(Lf_ - nd_, 1))
        else:
            pick = rng.choice(len(fr), min(n1, len(fr)), replace=len(fr) < n1)
        for q in pick:
            (tb, x, y, nx_, ny_, sp) = fr[q]
            pos = np.zeros((NFR, 3), np.float32)
            life = 0.10 + 0.12 * rng.random()
            j, i = field.ij(x, y)
            for n, t in enumerate(times):
                fn = min(max(int(round((t) * FPS)) + 3, 0), NFR - 1)
                if t < tb:
                    pos[n] = (x, y, ZF - 0.012)
                    continue
                tt = min(t - tb, life)
                d = 0.25 * sp * tt
                xx, yy = x + nx_ * d, y + ny_ * d
                jj, ii = field.ij(xx, yy)
                hh = float(H[fn, jj, ii])
                bump = 0.004 * math.sin(math.pi * min(tt / life, 1.0))
                z = ZF + hh + 0.003 + bump
                if t - tb > life:
                    z -= min(0.013, (t - tb - life) * FPS * 0.004)
                pos[n] = (xx, yy, z)
            P1.append(pos)
    # kind 2 (revision 2, f7): a thick sheet off the throat's free edge, every frame of the pour.  Each point leaves
    # the lip with a little lift and forward speed and ARCS, converging in x, so it stays above the rim plane until it
    # is over the star's opening and lands within 0.028 of the mouth's centre; then it sinks into the fill.
    P2 = []
    cu = o["curtain"]
    gC = next_cup(STATION)
    if cu and n2 > 0:
        ct = np.array([c[0] for c in cu])
        cx = np.array([c[1] for c in cu])
        cv = np.array([c[2] for c in cu])
        pick = rng.choice(len(cu), n2, p=cv / cv.sum())
        tb = ct[pick] + rng.uniform(0, 1.0 / (FPS * SUB), n2)
        x0 = np.clip(cx[pick] + rng.normal(0, 0.016, n2), -LANE + 0.006, LANE - 0.006)
        y0 = edge_at(x0) - rng.uniform(0.0, 0.002, n2)
        z0 = ZF + rng.uniform(0.0, 0.004, n2)
        rad = 0.028 * np.sqrt(rng.random(n2))
        ang = rng.uniform(0, 2 * math.pi, n2)
        tx = MOUTH_X + rad * np.cos(ang)
        ty = MOUTH_Y + rad * np.sin(ang)
        g_ = 6.0
        fill_z = ZF - np.asarray(o["rec"]["fill_d"]) / C.SCALE
        fb = np.clip(np.round(tb * FPS).astype(int) + 3, 0, NFR - 1)
        lvl0 = fill_z[np.clip(fb + 4, 0, NFR - 1)] + 0.004 * rng.random(n2)
        def turned_ok(x0, y0, z0, vx, vy, vz0, Tt, t_cross, xc, yc, tb):
            """f16 (turned layouts): the path as it will be stored, along the arc until its exact contact and then
            resting there, checked where the shutter draws it (+-0.2 of a frame along each line between frames):
            under the rim only over the opening, and never under the cup's floor"""
            ok = gC.in_cavity(xc, yc) & (np.hypot(xc - MOUTH_X, yc - MOUTH_Y) < 0.045)
            us_ = np.linspace(0.0, 1.0, 96)[:, None]
            ts_ = t_cross[None, :] + (Tt - t_cross)[None, :] * us_
            xs_ = x0[None, :] + vx[None, :] * ts_
            ys_ = y0[None, :] + vy[None, :] * ts_
            zs_ = z0[None, :] + vz0[None, :] * ts_ - 0.5 * g_ * ts_ ** 2
            fz_ = fill_z[np.clip(np.round((tb[None, :] + ts_) * FPS).astype(int) + 3, 0, NFR - 1)]
            hs_ = gC.in_cavity(xs_, ys_) & (zs_ <= np.maximum(fz_, ZF - gC._cav_h(xs_, ys_) + 0.0035) + 0.004)
            tcon = np.minimum(ts_[np.where(hs_.any(0), hs_.argmax(0), 95), np.arange(len(tb))], Tt)
            f0 = np.ceil(tb * FPS)
            prev = None
            for jf in range(26):
                tj = np.clip((f0 + jf) / FPS - tb, 0.0, tcon)
                pj = np.stack([x0 + vx * tj, y0 + vy * tj, z0 + vz0 * tj - 0.5 * g_ * tj ** 2], 0)
                if prev is not None:
                    for uu in (0.0, 0.1, 0.2, 0.8, 0.9, 1.0):
                        q_ = prev + (pj - prev) * uu
                        inq = gC.in_cavity(q_[0], q_[1])
                        ok = ok & ((q_[2] >= ZF) | (inq & (q_[2] >= ZF - gC._cav_h(q_[0], q_[1]) - 1e-4)))
                prev = pj
            return ok

        vz0 = np.full(n2, 0.22)
        for _ in range(60):
            Tt = (vz0 + np.sqrt(vz0 ** 2 + 2 * g_ * np.maximum(z0 - lvl0, 1e-4))) / g_
            vx = (tx - x0) / Tt
            vy = (ty - y0) / Tt
            t_cross = (vz0 + np.sqrt(vz0 ** 2 + 2 * g_ * (z0 - ZF))) / g_     # back down through the rim plane
            xc, yc = x0 + vx * t_cross, y0 + vy * t_cross
            # cross the rim plane well inside the opening (the frames sample the arc: keep a margin)
            tpre = np.maximum(t_cross - 1.25 / FPS, 0.0)               # the frame before it goes under the rim
            if TURNED:
                # a turned cup may face the lip with plastic between two arms: what must hold is what is DRAWN
                okc = turned_ok(x0, y0, z0, vx, vy, vz0, Tt, t_cross, xc, yc, tb)
            else:
                okc = gC.in_cavity(xc, yc) & gC.in_cavity(x0 + vx * tpre, y0 + vy * tpre) & \
                    (np.hypot(xc - MOUTH_X, yc - MOUTH_Y) < 0.045)
            if not TURNED:
                for fr_u in np.linspace(0.04, 1.0, 25):                 # f12b: and every moment of its fall below the rim
                    tq = t_cross + (Tt - t_cross) * fr_u
                    okc = okc & gC.in_cavity(x0 + vx * tq, y0 + vy * tq)
            if okc.all():
                break
            vz0 = np.where(okc, vz0, np.minimum(vz0 + 0.05, 0.75 if TURNED else 0.55))
            if TURNED and _ > 30 and not okc.all():               # stragglers: aim nearer the middle, gently
                tx = np.where(okc, tx, MOUTH_X + 0.85 * (tx - MOUTH_X))
                ty = np.where(okc, ty, MOUTH_Y + 0.85 * (ty - MOUTH_Y))
            if _ > 6 and not okc.all():
                # those that still would graze a notch leave the lip nearer the arm's middle and aim at the centre
                x0 = np.where(okc, x0, x0 * 0.25)
                tx = np.where(okc, tx, MOUTH_X + 0.3 * (tx - MOUTH_X))
                ty = np.where(okc, ty, MOUTH_Y + 0.3 * (ty - MOUTH_Y))
        if TURNED:
            rk2 = np.random.default_rng(777 + STATION)          # own dice (nothing else moves)
            for _r in range(8):
                bad = np.nonzero(~okc)[0]
                good = np.nonzero(okc)[0]
                if len(bad) == 0 or len(good) == 0:
                    break
                don = good[rk2.integers(0, len(good), len(bad))]
                x0[bad], y0[bad], z0[bad], tx[bad], ty[bad], vz0[bad] = x0[don], y0[don], z0[don], tx[don], ty[don], vz0[don]
                Tt = (vz0 + np.sqrt(vz0 ** 2 + 2 * g_ * np.maximum(z0 - lvl0, 1e-4))) / g_
                vx = (tx - x0) / Tt
                vy = (ty - y0) / Tt
                t_cross = (vz0 + np.sqrt(vz0 ** 2 + 2 * g_ * (z0 - ZF))) / g_
                xc, yc = x0 + vx * t_cross, y0 + vy * t_cross
                okc = turned_ok(x0, y0, z0, vx, vy, vz0, Tt, t_cross, xc, yc, tb)
            o["curtain_stragglers"] = int((~okc).sum())
        # loop (stations 1-4): the grains wait under the floor further behind the lip, so the blur line from there to
        # the first airborne frame never passes under a larger mold's rim (it reaches up to the pour edge)
        wait_b = 0.003 if STATION == 0 else 0.012
        T = times[:, None] - tb[None, :]
        tt = np.clip(T, 0, None)
        tl = Tt[None, :]
        tc = np.minimum(tt, tl)
        X_ = np.where(T < 0, x0[None, :], x0[None, :] + vx[None, :] * tc)
        Y_ = np.where(T < 0, edge_at(x0)[None, :] + wait_b if TURNED else EDGE_Y + wait_b, y0[None, :] + vy[None, :] * tc)
        zf = z0[None, :] + vz0[None, :] * tc - 0.5 * g_ * tc ** 2
        after = np.clip(tt - tl, 0, None)
        fidx = np.broadcast_to(np.arange(NFR)[:, None], T.shape)
        # it stops where it first meets the cup's inner floor (a terrace) or the fill, whichever comes first
        cf0 = ZF - gC._cav_h(X_, Y_)
        # f16: the exact moment of contact (1/240 s along the arc from the rim crossing), not the first frame after it:
        # the point stops ON the step it meets, so the line between two stored frames (what blur draws) never cuts it
        n_s = 96
        us = np.linspace(0.0, 1.0, n_s)[:, None]
        ts = t_cross[None, :] + (Tt - t_cross)[None, :] * us
        xs_ = x0[None, :] + vx[None, :] * ts
        ys_ = y0[None, :] + vy[None, :] * ts
        zs_ = z0[None, :] + vz0[None, :] * ts - 0.5 * g_ * ts ** 2
        fz_ = fill_z[np.clip(np.round((tb[None, :] + ts) * FPS).astype(int) + 3, 0, NFR - 1)]
        cfs = ZF - gC._cav_h(xs_, ys_)
        hit_s = gC.in_cavity(xs_, ys_) & (zs_ <= np.maximum(fz_, cfs + 0.0035) + 0.004)
        k_hit = np.where(hit_s.any(0), hit_s.argmax(0), n_s - 1)
        t_hit = np.minimum(ts[k_hit, np.arange(len(tb))], Tt)
        tl = t_hit[None, :]
        tc = np.minimum(tt, tl)
        X_ = np.where(T < 0, x0[None, :], x0[None, :] + vx[None, :] * tc)
        Y_ = np.where(T < 0, edge_at(x0)[None, :] + wait_b if TURNED else EDGE_Y + wait_b, y0[None, :] + vy[None, :] * tc)
        zf = z0[None, :] + vz0[None, :] * tc - 0.5 * g_ * tc ** 2
        after = np.clip(tt - tl, 0, None)
        cav_floor = ZF - gC._cav_h(X_, Y_)                                   # the cup's inner floor under the point
        lvl_now = np.maximum(fill_z[fidx], cav_floor + 0.0035) + 0.004
        # f16: it rests exactly where it touched for a frame, then sinks 0.010 into the sand (so the line drawn into
        # its first resting frame is the one that was checked)
        z_land = np.minimum(zf, lvl_now) - 0.010 * np.clip((after * FPS - 1.0) / 3.0, 0, 1)
        Z_ = np.where(T < 0, ZF - 0.008, np.where(tt >= tl, np.maximum(z_land, np.maximum(lvl_now - 0.012, cav_floor + 0.0035)),
                                                np.maximum(zf, np.where(gC.in_cavity(X_, Y_), cav_floor + 0.0035, -1.0))))
        pos = np.stack([X_, Y_, Z_], -1).astype(np.float32)
        P2 = list(np.transpose(pos, (1, 0, 2)))
    allp = P0 + P1 + P2
    kind = np.array([0] * len(P0) + [1] * len(P1) + [2] * len(P2), np.uint8)
    arr = np.stack(allp, 1) if allp else np.zeros((NFR, 0, 3), np.float32)
    if TURNED:                                      # back to station coordinates
        sx_, sy_ = to_station(arr[:, :, 0].astype(float), arr[:, :, 1].astype(float))
        arr = np.stack([sx_, sy_, arr[:, :, 2]], -1)
    return arr.astype(np.float32), kind


def station_outputs(o):
    """brush poses and sources in station coordinates (identity when not turned)"""
    poses = o["poses"].copy()
    src = o["sources"].copy()
    if TURNED:
        poses[:, 0], poses[:, 1] = to_station(poses[:, 0], poses[:, 1])
        poses[:, 3] = poses[:, 3] + PHI
        src[:, 0], src[:, 1] = to_station(src[:, 0], src[:, 1])
        src[:, 3] = src[:, 3] + PHI
    return poses, src


def line_stream_points(o, tb, sz, rng_, n):
    """version B: points leave the eroding wedge's lower edge anywhere along the tooth's width (a little sheet), slide
    down the outer wall following its surface while gathering toward the pile, roll a little at the foot, settle on the
    pile and sink 0.01 under its surface.  Before birth each sits 0.006 inside the tooth's outer face, below the edge."""
    from scipy.interpolate import RegularGridInterpolator
    field = o["field"]
    H = o["H"]
    hm = field.hm
    times = FRAMES / FPS
    if LINE:
        a_lo, a_hi = sorted(LINE_AZ)
        azb = rng_.uniform(a_lo, a_hi, n)
        r0 = np.full(n, R_LINE)
        if RIVULETS:
            rk = np.random.default_rng(4242 + STATION)                 # its own dice: kinds 1 and 2 stay as they were
            nr = int(rk.integers(4, 7))
            span = a_hi - a_lo
            ctr = a_lo + span * (np.arange(nr) + 0.5 + rk.uniform(-0.3, 0.3, nr)) / nr
            wid = span / nr * rk.uniform(0.12, 0.30, nr)                  # thin places between them show the wall
            amp = rk.uniform(0.5, 1.6, nr)
            tmid = CR_T0 + (CR_T1 - CR_T0) * rk.uniform(0.2, 0.8, nr)     # each starts and fades at its own moment
            tsd = (CR_T1 - CR_T0) * rk.uniform(0.15, 0.35, nr)
            wgt = amp[None, :] * np.exp(-0.5 * ((tb[:, None] - tmid[None, :]) / tsd[None, :]) ** 2) + 0.03
            cum = np.cumsum(wgt / wgt.sum(1, keepdims=True), 1)
            riv = np.minimum((rk.random(n)[:, None] > cum).sum(1), nr - 1)
            d0 = rk.normal(0.0, 1.0, n) * wid[riv]
            azb = np.clip(ctr[riv] + d0, a_lo, a_hi)
            # as it falls: the rivulet wanders sideways, and widens or thins
            wand_a = rk.uniform(0.004, 0.012, nr)[riv]                      # (radians)
            wand_l = rk.uniform(0.12, 0.30, nr)[riv]
            wand_p = rk.uniform(0, 2 * math.pi, nr)[riv]
            spread_k = rk.uniform(-0.4, 1.2, nr)[riv]
    else:                                           # a patch: around the spec's source point of the moment
        azb = patch_az(tb, rng_)
        sx_, sy_, _ = crumble_src(tb)
        r0 = np.hypot(sx_ - CX, sy_ - CY) + 0.004
        a_lo, a_hi = float(azb.min()), float(azb.max())
    zb = np.maximum(sz - ZF - rng_.uniform(0.0, 0.006, n), 0.05)
    if SRC_ZR is not None:
        # loop (lead 17:40): born ALONG THE UPPER BREAK over a band of heights: a ragged break edge (a few random waves
        # across the source's width) plus scatter, never one horizontal line.  Own dice: nothing else moves.
        rk3 = np.random.default_rng(5151 + STATION)
        zl_, zh_ = SRC_ZR
        nh_ = 6
        u_ = (azb - a_lo) / max(a_hi - a_lo, 1e-9)
        prof = sum(rk3.uniform(0.4, 1.0) * np.sin(2 * math.pi * rk3.uniform(0.8, 3.5) * u_ + rk3.uniform(0, 2 * math.pi))
                   for _ in range(nh_))
        prof = prof / max(float(np.abs(prof).max()), 1e-9)
        w_ = np.clip(0.5 + 0.32 * prof + 0.16 * rk3.normal(0.0, 1.0, n), 0.0, 1.0)
        zb = zl_ + (zh_ - zl_) * w_
    az_l = LAND_AZ + SHEET_GATHER * (azb - LAND_AZ) + rng_.normal(0, math.radians(2.5), n)
    aC = A_SLIDE * rng_.uniform(0.9, 1.1, n)
    hullk = FOOT_HULL is not None
    off = rng_.uniform(0.008, 0.014, n) if hullk else rng_.uniform(0.004, 0.012, n)   # loop: more clearance
    droll = rng_.uniform(0.02, 0.06, n)
    riv_on = LINE and RIVULETS
    if riv_on:
        aC = A_SLIDE * rk.uniform(0.75, 1.25, n)                         # speeds scattered: a ragged, thinning front
        bounce = rk.uniform(0.0, 0.012, n)                               # at the foot: a small bounce and scatter
        scat = rk.normal(0.0, 1.0, n) * 0.04 / 0.5
        droll = rk.uniform(0.0, 0.07, n)
    tC = np.sqrt(2 * zb / aC)
    if hullk:
        # loop (stations 1-4): a star's narrow arm, a pyramid's step corner: a finer table, and below (dilation) the
        # largest radius of each cell's neighbours, so the linear interpolation never cuts a corner into the sculpture
        azg = np.linspace(min(a_lo, LAND_AZ) - 0.30, max(a_hi, LAND_AZ) + 0.30, 241)
        zg = np.linspace(0.0, float(zb.max()) + 0.03, 181)
    else:
        azg = np.linspace(min(a_lo, LAND_AZ) - 0.30, max(a_hi, LAND_AZ) + 0.30, 81)
        zg = np.linspace(0.0, float(zb.max()) + 0.03, 70)
    Rt = np.array([[hm.foot_radius(aa, max(zz, 0.002)) for zz in zg] for aa in azg])
    Rt = np.where(Rt < (0.12 if hullk else 0.2), np.nan, Rt)
    for ia in range(len(azg)):
        col = Rt[ia]
        last = np.nan
        for iz in range(len(zg)):
            if np.isnan(col[iz]):
                col[iz] = last
            else:
                last = col[iz]
    Rt = np.nan_to_num(Rt, nan=float(np.median(r0)))
    if hullk:
        from scipy.ndimage import maximum_filter
        Rt = maximum_filter(Rt, size=3, mode="nearest")
    R_ = RegularGridInterpolator((azg, zg), Rt, bounds_error=False, fill_value=None)
    T = times[:, None] - tb[None, :]
    tt = np.clip(T, 0, None)
    zC = np.maximum(zb[None, :] - 0.5 * aC[None, :] * np.minimum(tt, tC[None, :]) ** 2, 0.002)
    fracC = 1.0 - zC / zb[None, :]
    azC = azb[None, :] + (az_l - azb)[None, :] * fracC
    if riv_on:
        drop = zb[None, :] - zC
        azC = azC + wand_a[None, :] * np.sin(2 * math.pi * drop / wand_l[None, :] + wand_p[None, :]) \
            - wand_a[None, :] * np.sin(wand_p[None, :]) + (d0 * spread_k)[None, :] * fracC
    RC = R_(np.stack([np.broadcast_to(azC, T.shape).ravel(), zC.ravel()], -1)).reshape(T.shape) + off[None, :]
    tau = np.clip(tt - tC[None, :], 0, None)
    ur = np.minimum(tau / 0.15, 1.0)
    rolled = droll[None, :] * ur * (2 - ur)
    pre = T < 0
    landed = (T >= 0) & (tt >= tC[None, :])
    if LAND_R is not None:
        # loop, stations 1-4: from the foot the grains run out to the pile (the field's deposits: LAND_R +- 0.02, never
        # inside the hull) over the same 0.15 s
        hull_l = np.array([float(FOOT_HULL(a_)) for a_ in az_l])
        r_out = np.maximum(np.maximum(hull_l - 0.01, LAND_R - 0.04) + 0.02 + 0.04 * rng_.random(n) - RC[-1], 0.0)
        rolled = rolled + r_out[None, :] * ur * (2 - ur)
    r_pre = r0 - (0.015 if hullk else 0.010)                 # loop: hidden deeper (the exit point is a ledge's nose)
    rr = np.where(pre, np.broadcast_to(r_pre, T.shape), RC + np.where(landed, rolled, 0.0))
    if riv_on:
        azC = azC + np.where(landed, (scat * 0.5)[None, :] * ur * (2 - ur) / np.maximum(RC, 0.2), 0.0)
    aq = np.where(pre, np.broadcast_to(azb, T.shape), azC)
    zq = np.where(pre, np.broadcast_to(zb - (0.015 if hullk else 0.004), T.shape), zC)
    X_ = CX + rr * np.cos(aq)
    Y_ = CY + rr * np.sin(aq)
    jj, ii = field.ij(X_, Y_)
    fidx = np.broadcast_to(np.arange(NFR)[:, None], T.shape)
    hh = H[fidx, jj, ii]
    if riv_on:
        # f14b: once landed a point never rides back up: it follows the LOWEST surface under it since it landed (more
        # sand landing on top buries it; when the brush pushes the pile it does not ride up ahead of the bristles,
        # and when the pile is carried away it goes down with it)
        hh = np.minimum.accumulate(np.where(landed, hh, np.inf), axis=0)
        hh = np.where(landed, hh, 0.0)
    sink = 0.013 * np.clip((tau - 0.15) * FPS / 3.0, 0, 1)
    Z_ = np.where(landed, ZF + hh + 0.003 - sink, ZF + zq)
    if riv_on:
        ub = np.clip(tau / 0.12, 0.0, 1.0)
        Z_ = Z_ + np.where(landed & (ub < 1.0), bounce[None, :] * np.sin(math.pi * ub), 0.0)
    pos = np.stack([X_, Y_, Z_], -1).astype(np.float32)
    o["_first_land"] = float((tb + tC).min())
    return list(np.transpose(pos, (1, 0, 2)))


def write_pc2(path, arr):
    F, N, _ = arr.shape
    with open(path + ".tmp", "wb") as fh:
        fh.write(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, N, float(FRAMES[0]), 1.0, F))
        fh.write(arr.astype("<f4").tobytes())
    os.replace(path + ".tmp", path)


def events_json(o):
    rec = o["rec"]
    src = station_outputs(o)[1]
    ev = dict(station=STATION, fps=FPS, frame0=int(FRAMES[0]),
              trickles=[dict(x=float(a[0]), y=float(a[1]), z=float(a[2]), azimuth=float(a[3]), t0=float(a[4]),
                             t1=float(a[5]), volume=float(a[6])) for a in src],
              strokes=[], pour=dict(), level=dict(t0=STRIKE[0], t1=STRIKE[1]))
    seg = o["seg"]
    for name in ("sweep1", "sweep2", "push", "level"):
        fs = [FRAMES[n] for n, sg in enumerate(seg) if sg == name]
        if fs:
            ev["strokes"].append(dict(name=name, f0=int(fs[0]), f1=int(fs[-1])))
    pc = np.diff(np.concatenate([[0.0], rec["vol_poured_cum"]]))
    ev["pour"]["volume_per_frame"] = [float(v) for v in pc]
    ev["shed_per_frame"] = [float(v) for v in np.diff(np.concatenate([[0.0], rec["vol_shed_cum"]]))]
    return ev


def write_all(o, tag, latest=False, outdir=None):
    cdir = outdir or os.path.join(C.ROOT, "cache")
    base = os.path.join(cdir, f"sandf_{STATION}_{tag}")
    spray, kind = make_spray(o)
    write_pc2(base + "_spray.pc2", spray)
    rec = o["rec"]
    poses_st, src_st = station_outputs(o)
    extra = dict(grid_phi=np.float64(PHI), grid_ox=np.float64(OX), grid_oy=np.float64(OY),
                 theta=np.float64(THETA_USED), tan_skew=np.float64(TAN_SKEW)) if TURNED else {}
    np.savez_compressed(base + ".npz", frames=FRAMES.astype(np.int32), x0=np.float64(X0), y0=np.float64(Y0),
                        dx=np.float64(DX), h=o["H"], kind=kind, brush=poses_st.astype(np.float32),
                        fill_d=rec["fill_d"].astype(np.float32), land_xy=rec["land_xy"].astype(np.float32),
                        sources=src_st.astype(np.float32),
                        vol_field=rec["vol_field"], vol_shed_cum=rec["vol_shed_cum"],
                        vol_air_trickle=rec["vol_air_trickle"], vol_air_curtain=rec["vol_air_curtain"],
                        vol_poured_cum=rec["vol_poured_cum"], vol_cup_packed=rec["vol_cup_packed"],
                        vol_mound_loose=rec["vol_mound_loose"], v_cast=np.float64(o["v_cast"]),
                        vol_tipping_at_lip=rec["vol_lip"],
                        bulk=np.float64(BULK), z_floor=np.float64(ZF),
                        seg=np.array(o["seg"]), parcels=o["parcels"], **extra)
    with open(base + "_events.json", "w") as fh:
        json.dump(events_json(o), fh)
    if latest:
        with open(os.path.join(cdir, f"sandf_{STATION}_latest.txt"), "w") as fh:
            fh.write(tag)
    print(f"[field] wrote {base}.npz  spray {spray.shape[1]} pts  kinds {np.bincount(kind, minlength=3).tolist()}  "
          f"stream first landing {o.get('stream_first_landing', float('nan')):.3f} s"
          + (f"  curtain stragglers {o['curtain_stragglers']}" if "curtain_stragglers" in o else ""))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="f1")
    ap.add_argument("--station", type=int, default=0, help="k: reads cache/crumble_<k>.json, writes sandf_<k>_<tag>")
    ap.add_argument("--spec", default=None, help="a loss spec file to read instead of cache/crumble_<k>.json")
    ap.add_argument("--theta-deg", type=float, default=None, help="the nesting's turn per level (default common.THETA)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--spray", type=int, default=STREAM_N + 4800 + 30000)
    ap.add_argument("--latest", action="store_true")
    ap.add_argument("--stock-from", default=None)
    ap.add_argument("--outdir", default=None, help="write the files here instead of cache/ (tests)")
    a = ap.parse_args()
    SPEC_PATH = a.spec
    configure(a.station, None if a.theta_deg is None else math.radians(a.theta_deg))
    import time
    t_ = time.time()
    if a.stock_from:
        ref = np.load(os.path.join(C.ROOT, "cache", f"sandf_{STATION}_{a.stock_from}.npz"))
        sc_ = float(ref["vol_shed_cum"][-1]) / (BULK * float(ref["v_cast"]))
        print(f"[field] stock as {a.stock_from}: x{sc_:.6f}")
        o = simulate(a.seed, a.spray, stock_scale=sc_)
    else:
        o = simulate(a.seed, a.spray)          # f11: the stock is exactly the part the castle loses (x BULK)
    r = o["rec"]
    print(f"[field] sim {time.time() - t_:.0f}s  v_loose {o['v_loose']:.6f}  shed {r['vol_shed_cum'][-1]:.6f}  "
          f"poured {r['vol_poured_cum'][-1]:.6f}  field at end {r['vol_field'][-1]:.6f}  fill_d end {r['fill_d'][-1]:.4f}")
    write_all(o, a.tag, a.latest and not a.outdir, a.outdir)


# ------------------------------------------------------------------------------------------------ Blender side
def build(seg, parent, sculpture_obj=None, next_sculpture_obj=None, next_mold_obj=None, tag=None):
    """ONLY (a) the brush, animated from the cache's `brush`, and (b) the fill in the next mold as sand.build made it
    (OPUS_fill_cut group, Level empty keyed from `fill_d`, names SandFill_<seg> / SandFillLevel_<seg>).
    The height-field surface and the spray points are built in build.py from the npz/pc2."""
    import bpy
    import brush as BR
    import sand as SD
    cdir = os.path.join(C.ROOT, "cache")
    # (fable, 28 Nov 18:20: this read station 0's cache for EVERY station, so stations 1-4 were built with the
    # castle's brush path and fill level over their own sand; each station reads its own now)
    kst = int(seg) % C.N_STATIONS
    if tag is None:
        tag = open(os.path.join(cdir, f"sandf_{kst}_latest.txt")).read().strip()
    d = np.load(os.path.join(cdir, f"sandf_{kst}_{tag}.npz"), allow_pickle=True)
    frames = d["frames"]
    made = {}
    b = BR.make_brush(f"Brush_{seg}", parent, seed=seg)
    root = b["root"]
    root.rotation_mode = "XYZ"
    poses = np.array(d["brush"], dtype=float)
    poses[:, 3] = np.unwrap(poses[:, 3])
    for f, p in zip(frames, poses):
        root.location = (p[0], p[1], p[2])
        root.rotation_euler = (p[4], 0.0, p[3])
        root.keyframe_insert("location", frame=int(f))
        root.keyframe_insert("rotation_euler", frame=int(f))
    SD._interp(root, "LINEAR")
    segs = [str(x) for x in d["seg"]]
    vis = {int(f): sg not in ("park", "gone") for f, sg in zip(frames, segs)}
    SD._key_visibility([root] + list(root.children_recursive),
                       lambda s: vis.get(int(round(s * C.FPS)), False))
    made["brush"] = root
    made["brush_parts"] = b
    if next_sculpture_obj is not None and next_mold_obj is not None:
        sc = bpy.context.scene
        me = next_sculpture_obj.data.copy()
        me.name = f"SandFill_{seg}"
        fo = bpy.data.objects.new(f"SandFill_{seg}", me)
        sc.collection.objects.link(fo)
        fo.parent = next_mold_obj
        fo.matrix_parent_inverse.identity()
        fo.location = (0, 0, 0)
        fo.rotation_euler = (0, 0, 0)
        fo.scale = (1, 1, 1)
        lv = bpy.data.objects.new(f"SandFillLevel_{seg}", None)
        sc.collection.objects.link(lv)
        lv.hide_render = True
        for f, dv in zip(frames, d["fill_d"]):
            lv.location = (0.0, 0.0, float(dv))
            lv.keyframe_insert("location", index=2, frame=int(f))
        SD._interp(lv, "CONSTANT")
        mod = fo.modifiers.new("fill", "NODES")
        mod.node_group = SD._fill_cut_gn()
        SD._set_modifier_input(mod, "Level", lv)
        made["fill"], made["fill_level"] = fo, lv
    print(f"[sand_field] station 0 (seg {seg}): brush + fill from cache tag {tag}")
    return made
