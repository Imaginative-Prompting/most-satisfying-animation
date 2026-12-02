"""Revision 3 (29 Nov): the castle's sand as GRAINS that keep their identity from the break to the mold.

    python3 sand_grains.py --tag T [--n 28000] [--frames 37 193] [--sub 20]

A position-based DEM (contacts solved as position constraints, Macklin et al. 2014 style): every grain is born once
at the castle's break (the delivered crumble: its times, rate and the tooth's outer face), then only physics moves it:
gravity, the castle (its height map; walls are steps a grain cannot climb), the marble floor (restitution, friction,
rolling damping), grain on grain (non-penetration + static/dynamic friction), the brush (a swept kinematic box: it
pushes, it never deletes), the lip and the turned mold (the cavity's height map).  Nothing sinks, fades, shrinks or
is removed: every grain has a position on every frame.  Writes cache/sandg_0_<tag>.pc2 (all grains, STATION
coordinates of the -25 deg layout, frames -3..243) and cache/sandg_0_<tag>.npz.  sand_field.py is only read (layout,
spec, cup, brush path); cache/sandf_* is never written.
"""
import argparse
import json
import math
import os
import time

import numpy as np

import sys
if os.environ.get("LOOP_LAYOUT") == "side" and "common" not in sys.modules:
    # the 9:16's side layout: the lead's copy of common.py (scratch/r10/side) until the team's carries LOOP_LAYOUT
    _here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(_here, "common.py")) as _fh:
        if "LAYOUT_F" not in _fh.read():
            sys.path.insert(0, os.path.join(_here, "scratch", "r10", "side"))
import common as C
import sand_field as SF

THETA_DEG = -25.0
STATION = 0               # the station (set from the CLI: --station k); 0 the castle, 1 starfish, 2 pyramid, 3 fluted
                          # dome, 4 turtle dome
# every floor's bounce in one place (restitution of a single grain on the bare floor; the director 04:10: marble bounces
# well).  A modest spread by hardness: oak parquet gives most, honed slate and terrazzo a little, glazed tile = marble
# 29 Nov 17:48 (the director): the floors move (WORLDS.md); every station's floor and bounce now lives in ONE table,
# floor_table.json beside this file, read by both layouts.  h9 / h10 used marble 0.50, slate 0.45, oak 0.35,
# ceramic 0.50, terrazzo 0.45 (FLOOR_E_H9, kept only as the record).
FLOOR_E_H9 = dict(marble=0.50, slate=0.45, oak=0.35, ceramic=0.50, terrazzo=0.45)
FLOOR_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "floor_table.json")


def floor_of(k, table=None):
    """(floor name, restitution) of station k from the floor table"""
    with open(table or FLOOR_TABLE) as fh:
        row = json.load(fh)["stations"][str(int(k))]
    return row["floor"], float(row["e"])


# stations 1-4, the release (all in one place):
#   BAND_DEG  the width of the birth line (deg): the star's arm is narrow at its tip, so only its middle 4 deg (else
#             the grains run down the arm's flanks into the valleys inside the star's hull, which no blade reaches)
#   V_OUT     the release's outward speed (the pyramid's crumbling box spills across tier 3's 0.03 tread; the star's
#             sand pours off the terrace nose clear of the arm's end cliff, to the spec's pile radius 0.555)
#   V_SLIDE   the domes: the part SLIDES (the scar sinks along the dome's normal), so its grains leave with the slide's
#             own speed down the fall line
BAND_DEG = {1: 3.0, 2: 8.0, 3: 7.0, 4: 7.0}
V_OUT = {1: 0.42, 2: 0.30, 3: 0.05, 4: 0.05}
V_SLIDE = {1: 0.0, 2: 0.0, 3: 0.25, 4: 0.25}
#   BIRTH_END_K  births end here (s): the domes' grains need longer to come down their faces (castle 2.93)
#   N_BORN    grains born, where more leave the break than the cup takes (the pyramid: the treads keep ~1/3 as talus;
#             the floor's grains alone carry the cast); else N follows the cup at the castle's grain size
BIRTH_END_K = {0: 2.93, 1: 2.93, 2: 2.93, 3: 2.75, 4: 2.75}
N_BORN = {2: 143000}
#   ARC_A0    the arc's first azimuth (pour frame, deg), planned from where the grains lie (the pyramid's floor scatter
#             runs along its right face past the delivered start -21.1; -12 keeps the arc's extent under 68.4 deg, so
#             its start time, its strokes and the cue frames stay as delivered)
ARC_A0 = {2: -12.0}
#   INNER     the arc's inner end off the foot (- = into it): the castle and the star -0.012 (the bristles sweep the
#             corner); the pyramid +0.005: where its square foot runs oblique to the radial blade the bulldozer cannot
#             push sand ahead into the sculpture and left it at the base, so the head stays just outside and its
#             splaying tips (FLEX_IN) reach the strip along the base
INNER = {0: -0.012, 1: -0.012, 2: 0.005, 3: -0.012, 4: -0.012}
#   BLADE_WALL  the per-substep settle to repose treats the bristles as a wall (the delivered one let sand flow through
#             the head's footprint and settle behind it; at the pyramid's base it stayed there)
BLADE_WALL = {0: False, 1: False, 2: True, 3: False, 4: False}
#   CLEAN     the bristles leave the floor clean wherever they pass: after every substep any body still under the head
#             (or in the reach of its splayed tips) goes to the face at the same place along the blade, or, where the
#             face there is the sculpture, along the face outward to the nearest open cell (the pyramid: at its base the
#             delivered bulldozer could not push sand ahead into the sculpture and left a film the lens saw, h9 f172)
CLEAN = {0: False, 1: False, 2: True, 3: False, 4: False}
SKIN_H_SIDE = {0: 5.0e-4, 1: 2.2e-3, 2: 2.2e-3, 3: 2.2e-3, 4: 2.2e-3}   # side: the faster carry leaves single-cell films
#   behind the face (castle up to 0.0004; the 2-2.3x heaps of 2-4 up to 0.0011): one grain's layer is dragged along
SKIN_H = 2.0e-4           # (CLEAN, in the push) body thinner than this behind the face is dragged along by the end tufts


def _sweep_clean(field, p, p0, s_in, tip_len):
    """(CLEAN) move every bit of body under the head (and within tip_len beyond its inner end s_in) to the face"""
    hl, hw = SF.HEAD_L / 2, SF.HEAD_W / 2
    ax = np.array([math.cos(p[3]), math.sin(p[3])]); nm = np.array([-ax[1], ax[0]])
    mv = np.array(p[:2]) - np.array(p0[:2])
    sd = 1.0 if float(mv @ nm) >= 0 else -1.0
    al = (field.X - p[0]) * ax[0] + (field.Y - p[1]) * ax[1]
    ac = (field.X - p[0]) * nm[0] + (field.Y - p[1]) * nm[1]
    lo = -hl - (tip_len if s_in < 0 else 0.0); hi = hl + (tip_len if s_in > 0 else 0.0)
    under = (al > lo) & (al < hi) & (np.abs(ac) < hw) & field.open & (field.h > 0)
    if not under.any():
        return 0.0
    jj, ii = np.nonzero(under)
    vol = field.h[jj, ii].copy()
    field.h[jj, ii] = 0.0
    a_ = np.clip(al[jj, ii], -hl + 0.004, hl - 0.004)
    moved = 0.0
    for k in range(len(jj)):
        # the face cell at this place along the blade; if that is the sculpture, outward along the face (away from the
        # sculpture's centre) to the first open cell
        step = 1.0 if ((SF.CX - p[0]) * ax[0] + (SF.CY - p[1]) * ax[1]) < 0 else -1.0
        for t in range(0, 61):
            aa = a_[k] + step * t * SF.DX
            x = p[0] + aa * ax[0] + sd * (hw + SF.DX) * nm[0]
            y = p[1] + aa * ax[1] + sd * (hw + SF.DX) * nm[1]
            j2, i2 = field.ij(x, y)
            if field.open[j2, i2] and not field.past[j2, i2]:
                field.h[j2, i2] += vol[k]
                moved += float(vol[k])
                break
        else:
            field.h[jj[k], ii[k]] += vol[k]          # nowhere to go: it stays (never lost)
    return moved * SF.DX * SF.DX


def _clear_foot(p, hm_, allow, hull=False):
    """(side) move a head pose off the sculpture's foot along the push (-Y, pour) until no part of it stands deeper
    than `allow` inside the footprint (radially, as kpen.py measures it)"""
    hl, hw = SF.HEAD_L / 2, SF.HEAD_W / 2
    ua, ub = np.meshgrid(np.linspace(-hl, hl, 61), np.linspace(-hw, hw, 9))
    ua, ub = ua.ravel(), ub.ravel()
    th = np.linspace(-math.pi, math.pi, 721)
    fr_tab = np.array([hm_.foot_radius(t, 0.002) for t in th])
    p = np.array(p, float).copy()
    for _ in range(150):
        px = p[0] + ua * math.cos(p[3]) - ub * math.sin(p[3]); py = p[1] + ua * math.sin(p[3]) + ub * math.cos(p[3])
        ins = hm_.sample(px - SF.CX, py - SF.CY) > 0.002
        if hull:
            ins = ins | SF.hull_solid(px - SF.CX, py - SF.CY)
        if not ins.any():
            break
        a = np.arctan2(py[ins] - SF.CY, px[ins] - SF.CX); rr = np.hypot(px[ins] - SF.CX, py[ins] - SF.CY)
        ftab_ = np.array([float(SF.FOOT_HULL(t)) for t in th]) if hull else fr_tab
        if float((np.interp(a, th, ftab_) - rr).max()) <= allow:
            break
        p[1] -= 0.002
    return p


def _band_clean(field, p, p0, keep=None):
    """(side layout, at a frame's end) the bristles leave the floor clean where they passed THIS frame: body under the
    head or in the band it swept behind its back edge goes to the face at the same place along the blade; then it
    settles with the head as a wall (it cannot run back under it)"""
    hl, hw = SF.HEAD_L / 2, SF.HEAD_W / 2
    ax = np.array([math.cos(p[3]), math.sin(p[3])]); nm = np.array([-ax[1], ax[0]])
    mv = np.array(p[:2]) - np.array(p0[:2])
    sd = 1.0 if float(mv @ nm) >= 0 else -1.0
    adv = abs(float(mv @ nm)) + 2 * SF.DX
    al = (field.X - p[0]) * ax[0] + (field.Y - p[1]) * ax[1]
    ac = (field.X - p[0]) * nm[0] + (field.Y - p[1]) * nm[1]
    band = (np.abs(al) < hl) & (ac * sd < hw) & (ac * sd > -(hw + adv)) & field.open & (field.h > 0)
    # ... and the end tufts: body just beyond either end (within BAND_END_X) behind the face goes to the face's end
    bx_ = BAND_END_X_OW if SIDE_TURN_MODE == "oneway" else BAND_END_X
    ends = (np.abs(al) >= hl) & (np.abs(al) < hl + bx_) & (ac * sd < hw) & (ac * sd > -(hw + adv + bx_)) \
        & field.open & (field.h > 0)
    band = band | ends
    if keep is not None:
        band &= ~keep                       # the cells (and neighbours) of grains taken in this frame keep their cover
    moved = 0.0
    if band.any():
        jj, ii = np.nonzero(band)
        vol = field.h[jj, ii].copy()
        field.h[jj, ii] = 0.0
        a_ = np.clip(al[jj, ii], -hl + 0.004, hl - 0.004)
        x = p[0] + a_ * ax[0] + sd * (hw + SF.DX) * nm[0]
        y = p[1] + a_ * ax[1] + sd * (hw + SF.DX) * nm[1]
        j2, i2 = field.ij(x, y)
        ok = field.open[j2, i2] & ~field.past[j2, i2]
        np.add.at(field.h, (j2[ok], i2[ok]), vol[ok])
        np.add.at(field.h, (jj[~ok], ii[~ok]), vol[~ok])          # nowhere to go: it stays (never lost)
        moved = float(vol[ok].sum()) * SF.DX * SF.DX
    head = (np.abs(al) < hl + SF.DX) & (np.abs(ac) < hw + SF.DX)
    if keep is not None:
        head = head | keep                  # ... and they do not change in the settle either
    op = field.open
    field.open = op & ~head
    field.relax_box(max_iter=2000, tol=5e-6, allow_past=False)
    field.open = op
    return moved


def station_overrides():
    """the per-station brush plan on top of sand_field.configure (call after it)"""
    if SF.SIDE and STATION in ARC_A0_SIDE:
        # side: the arc starts beyond the station's whole floor scatter (the pyramid's reaches station -1.1 deg: pour
        # 59.9 on the delivered side court, 82.3 on revision 4's).  Revision 4's court (LOOP_SIDE_F) takes the start
        # in the station's own angle (ARC_A0_SIDE_ST); the delivered side court keeps n3s's pour angle exactly
        t0, t1, a0, a1 = SF.ARC_R
        if os.environ.get("LOOP_SIDE_F") and STATION in ARC_A0_SIDE_ST:
            a0n = math.radians(ARC_A0_SIDE_ST[STATION]) - SF.PHI
        else:
            a0n = math.radians(ARC_A0_SIDE[STATION])
        SF.ARC_R = (t0, t1, a0n, a1)
    if STATION in ARC_A0 and not SF.SIDE:     # (the 16:9's pour-frame angles; the side keeps the pile's own start)
        t0, t1, a0, a1 = SF.ARC_R
        a0n = math.radians(ARC_A0[STATION])
        assert abs(math.degrees(a1 - a0n)) <= 68.4, "the arc's start time would change"
        SF.ARC_R = (t0, t1, a0n, a1)
#   ALONG     the release goes along the line's middle direction, not radially (the star: the arm's tip is so narrow that
#             a radial push at the band's edges runs the grains down the arm's flanks into the valleys)
ALONG = {1: False, 2: False, 3: False, 4: False}
#   BIRTH_DZ, BIRTH_DR  the birth layer's depth below the break's edge and its spread outward: the star's line is short
#             (3 deg at r 0.41: 0.02), so at 0.008 deep ~60 grains a substep are born into each other at the nose,
#             lose their speed and slide down the end wall into the valleys
BIRTH_DZ = {1: 0.020, 2: 0.008, 3: 0.0, 4: 0.0}
BIRTH_DR = {1: 0.010, 2: 0.0, 3: 0.0, 4: 0.0}
REST_DEG = {1: 19.0, 2: 19.0, 3: 24.0, 4: 24.0}  # stations 1-4: a grain rests on the sculpture only where the surface is
# flatter than this (its friction 0.35 holds it below 19 deg; on the domes' gentle tops a grain just over 19 deg crawls
# for 40+ frames, so there sand on sand rests below 24 deg: it lies where it fell).  The castle kept 0.8 (37 deg).
G_EFF = 6.0              # the delivered slow time scale (the curtain's g); grains fall as the delivered stream did
PACK = 0.60              # loose packing: N x grain volume = PACK x the next cast
E_FLOOR = 0.50           # restitution of a single grain on bare marble (director 04:10: it bounces well)
FLOOR_NAME = "marble"     # (set from floor_table.json in __main__)
BAND_END_X = 0.10         # side: the band clean reaches this far beyond the blade's ends (the end tufts)
SIDE_SQUARE = 0.10        # side: a fitted start squares up over this much of the carry (s)
PUSH0_FIT = {1, 2}         # side: the push's start pose is fitted to the foot's face (see brush_path)
LATE_SPEED_SIDE = {3: 3, 4: 3}   # side: the domes' grains still sliding at the handover replay their fall this much faster
ARC_A0_SIDE_ST = {2: 4.0}   # revision 4's side court: the pyramid's arc start in station degrees (its scatter reaches -1.1)
ARC_A0_SIDE = {2: 65.0}   # side layout: the arc's start (pour deg) where the default (pile + 30) leaves scatter outside
TURN_ALLOW = 0.055        # side: during the turn the head stands no deeper in the footprint than this (the 16:9's turns
                          # reach 0.042-0.055); deeper and it is moved off the foot along the push
DELIVERED_169 = {0: "h9", 1: "h9", 2: "h10", 3: "h9", 4: "h9"}   # the 16:9's delivered body caches (29 Nov)
SIDE_TURN_MODE = "back"   # side: "back" = n3s / n4s (the turn swings back into the push); "oneway" = n5s
SIDE_TURN_OW = 0.20       # side, oneway: the blade turns across at the foot over this (s): it ends across at push0 (f152)
ONEWAY_FIT_LO = -35.0     # side, oneway: the fitted start's yaw range from here (deg) to +35
ONEWAY_SQUARE_OVER_CARRY = True   # side, oneway: a fitted start squares up over the whole carry (<= 1 deg/frame)
BAND_END_X_OW = 0.20      # side, oneway: the band clean's reach past the ends (the turning blade's far end spills further)
OW_ALLOW = {0: 0.050, 1: 0.055, 2: 0.040, 3: 0.053, 4: 0.051}   # side, oneway: the head no deeper in the footprint over
#   the turn than the 16:9's own deepest (kpen.py on h9 / h10: 0.052 / 0.037 / 0.042 / 0.055 / 0.053, less a margin);
#   the starfish keeps TURN_ALLOW (n6s): held to 0.035 its blade left 13 grains in clusters (n5s), at 0.055 3 singles
#   with the bristles 0.001 deeper than the 16:9's (0.038 / 0.037)
ONEWAY_WIN = (132, 152)   # side, oneway: the frames over which the yaw eases from the arc into the push
SIDE_TURN = 0.12          # side layout: the blade turns from the arc's end to across the push line at the foot (s)
SIDE_PUSHM_T_K_R4 = {0: 5.34, 1: 5.34, 2: 5.42, 3: 5.42, 4: 5.42}   # revision 4's court: the lip is less slanted, so
#   the heap's front reaches it sooner: stations 2-4 arrive later to pour their first slug on the 16:9's frame (f165)
SIDE_PUSHM_T_K = {0: 5.34, 1: 5.34, 2: 5.38, 3: 5.38, 4: 5.38}   # per station (2-4: the slug goes over on arrival, so as the 16:9)
SIDE_PUSHM_T = 5.34       # side layout: the carry reaches the lip's approach (the 16:9 at 5.38): the side's heap comes
                          # through the steeper lip later; at 5.38 its pour ran at 36-48 % of the 16:9's on f167-168,
                          # at 5.34 it follows the 16:9's within 2 % (a quarter-strength trickle one frame early, f165)
CARRY = None
FLOOR_BOUNCE = None       # --bounce full|capped: the floor gives back e x the impact speed (None: every fall to 29 Nov lands dead)
HOP_CAP_PER_E = 20.0     # --bounce capped: the highest rebound in grain radii = this x e (marble 0.50: 10 r, wood 0.35: 7 r)
E_WALL = 0.0             # on the castle's wall the contact is lossy: grains run ON the wall, no hops off the relief
MU_FLOOR = 1.00          # Coulomb friction grain / floor (impact and sliding): skips stop near the foot
MU_WALL = 0.35           # grain / castle wall: lossy but the sheet runs down it
MU_S, MU_K = 0.65, 0.45  # grain / grain static and dynamic friction (PBD, as position corrections)
ROLL = 12.0               # rolling damping on a supported grain (1/s)
V_SLEEP = 0.030          # below this speed a supported grain rests (no creep)
SLEEP_N = 10             # ... after this many substeps it sleeps: no gravity, no creep, until something moves it
WAKE = 1.0               # a sleeping grain displaced by more than this x r in a substep wakes
BRUSH_H = 0.10           # the brush collides from the floor up to this height
ITERS = 3                # constraint iterations per substep
SHEET_W = 0.35           # the sheet leaves the middle 35 % of the tooth's width (it fans ~18 deg on the way down)
BIRTH_END = 2.93         # births end here (s; the crumble's 3.20 compressed) so every grain lies still >= 8 frames
                         # before the bristles first touch sand (director 04:10)


class World:
    """static colliders in STATION coordinates: the castle (a signed distance grid from its height map, so a grain
    slides down the wall along its real normal), the floor, the edge, the turned mold and the pocket (a height
    field whose walls are steps a grain cannot climb)"""
    def __init__(self, n=240, nz=110):
        import sand_sim as S
        from scipy import ndimage
        hm = S.HMap(STATION)
        self.hm = hm
        e = hm.ext
        self.cx, self.cy = C.SCULPT_POS[0], C.SCULPT_POS[1]
        g = np.linspace(-e, e, n)
        X, Y = np.meshgrid(g, g)
        Hs = hm.sample(X, Y)
        self.zmax = 0.86
        zs = np.linspace(0, self.zmax, nz)
        occ = zs[:, None, None] < Hs[None, :, :]
        self.e, self.n, self.nz = e, n, nz
        self.dx, self.dz = g[1] - g[0], zs[1] - zs[0]
        samp = (self.dz, self.dx, self.dx)
        self.sdf = (ndimage.distance_transform_edt(~occ, sampling=samp)
                    - ndimage.distance_transform_edt(occ, sampling=samp)).astype(np.float32)
        gz, gy, gx = np.gradient(self.sdf, self.dz, self.dx, self.dx)
        self.grad = [gx.astype(np.float32), gy.astype(np.float32), gz.astype(np.float32)]
        self.nd = ndimage
        # stations 1-4: where the sculpture's own surface is a flat step (slope < 19 deg: the pyramid's treads), a
        # crowd of grains on it may rest like a crowd on the floor (else a pile on a tread creeps for ever)
        gy_, gx_ = np.gradient(Hs, self.dx, self.dx)
        flat_ = np.hypot(gx_, gy_) < math.tan(math.radians(19.0))
        # (the 5 mm grid reads a tread's rim as steep: the flat mask reaches 2 cells over it, so the talus at a tread's
        # edge rests too and does not creep off it)
        self.flat = ndimage.binary_dilation(flat_ & (Hs > 0.002), iterations=2) & (Hs > 0.002)
        self.Hs = Hs
        self.cup = SF.next_cup(STATION)
        self.zf = SF.ZF
        self.pocket = SF.ZF - C.POCKET_DEPTH

    def castle(self, P):
        """signed distance to the castle and its outward normal at points P (m, 3), station coordinates"""
        fi = (P[:, 0] - self.cx + self.e) / self.dx
        fj = (P[:, 1] - self.cy + self.e) / self.dx
        fk = (P[:, 2] - self.zf) / self.dz
        out = (fi < 0) | (fi > self.n - 1) | (fj < 0) | (fj > self.n - 1) | (fk > self.nz - 1) | (fk < 0)
        co = np.stack([fk, fj, fi])
        sd = self.nd.map_coordinates(self.sdf, co, order=1, mode="nearest")
        nr = np.stack([self.nd.map_coordinates(gg, co, order=1, mode="nearest") for gg in self.grad], 1)
        nr /= np.linalg.norm(nr, axis=1, keepdims=True) + 1e-9
        return np.where(out, 1.0, sd), nr

    def on_step(self, P, reach=0.05):
        """grains standing over a flat step of the sculpture, within `reach` above it"""
        i = np.clip(np.round((P[:, 0] - self.cx + self.e) / self.dx).astype(int), 0, self.n - 1)
        j = np.clip(np.round((P[:, 1] - self.cy + self.e) / self.dx).astype(int), 0, self.n - 1)
        return self.flat[j, i] & (P[:, 2] - self.zf - self.Hs[j, i] < reach)

    def height(self, x, y):
        """the floor / edge / mold / pocket surface height under (x, y) (the castle is not in it)"""
        x = np.asarray(x, float); y = np.asarray(y, float)
        px, py = SF.to_pour(x, y)
        on_floor = py >= SF.edge_at(px)
        h = np.where(on_floor, self.zf, self.pocket)
        off = ~on_floor
        if off.any():
            xo, yo = x[off], y[off]
            sup = self.cup._support_st(xo, yo)
            cav = self.cup._cav_h_st(xo, yo)
            h[off] = np.where(sup, np.where(cav > 0.0004, self.zf - cav, self.zf), self.pocket)
        return h


def births(n, rng):
    """birth time, birth position and velocity, and parked position (inside the piece) of each grain, STATION"""
    t0, t1 = SF.CR_T0, SF.CR_T1
    tg = np.linspace(t0, t1, 4001)
    cdf = SF.crumble_vf(tg)
    tb = np.sort(np.interp(rng.random(n), cdf, tg))
    tb = t0 + (tb - t0) * (BIRTH_END - t0) / (t1 - t0)
    a_lo, a_hi = sorted(SF.LINE_AZ)
    if STATION == 0:
        a_c, a_h = 0.5 * (a_lo + a_hi), 0.5 * (a_hi - a_lo) * SHEET_W
    else:
        # stations 1-4: the spec's line, at most 7 deg wide (the castle's 35 % of its 19.6 deg line; the narrow lines
        # of the star and the pyramid, 8 deg, keep their whole width)
        a_c, a_h = 0.5 * (a_lo + a_hi), 0.5 * min(a_hi - a_lo, math.radians(BAND_DEG[STATION]))
    az = rng.uniform(a_c - a_h, a_c + a_h, n) + SF.PHI         # pour-frame azimuth -> the castle's own
    _, _, sz = SF.crumble_src(tb)
    cx, cy = C.SCULPT_POS[0], C.SCULPT_POS[1]
    if STATION == 0:
        r0 = SF.R_LINE + 0.003
        zb = np.asarray(sz, float) - rng.uniform(0.0, 0.008, n)
        rp = r0 - 0.02
    else:
        if SF.SRC_ZR is not None:
            # the domes: born along the UPPER BREAK over the spec's height band, a ragged edge (the delivered stream's
            # own profile, sand_field.line_stream_points) plus scatter
            rk3 = np.random.default_rng(5151 + STATION)
            zl_, zh_ = SF.SRC_ZR
            u_ = (az - az.min()) / max(float(az.max() - az.min()), 1e-9)
            prof = sum(rk3.uniform(0.4, 1.0) * np.sin(2 * math.pi * rk3.uniform(0.8, 3.5) * u_ + rk3.uniform(0, 2 * math.pi))
                       for _ in range(6))
            prof = prof / max(float(np.abs(prof).max()), 1e-9)
            zl = zl_ + (zh_ - zl_) * np.clip(0.5 + 0.32 * prof + 0.16 * rk3.normal(0.0, 1.0, n), 0.0, 1.0)
        else:
            zl = np.asarray(sz, float) - SF.ZF - rng.uniform(0.0, BIRTH_DZ[STATION], n)
        # on the sculpture's own surface at that height (just proud of it), wherever the spec's radius is
        import sand_sim as S_
        hm_ = S_.HMap(STATION)
        rs = np.array([hm_.foot_radius(float(a_), float(z_) - 0.002) for a_, z_ in zip(az, zl)])
        r0 = rs + 0.006 + rng.uniform(0.0, BIRTH_DR[STATION], n)
        zb = SF.ZF + zl
        rp = rs - 0.02
    pb = np.stack([cx + r0 * np.cos(az), cy + r0 * np.sin(az), zb], 1)
    pk = np.stack([cx + rp * np.cos(az), cy + rp * np.sin(az), zb - 0.012], 1)
    vo = 0.05 if STATION == 0 else V_OUT[STATION]
    a_out = np.full(n, a_c + SF.PHI) if (STATION and ALONG[STATION]) else az
    vb = np.stack([vo * np.cos(a_out), vo * np.sin(a_out), np.full(n, -0.05)], 1)
    if STATION and V_SLIDE[STATION] > 0:
        # down the fall line at the birth place (the surface's slope there, outward and down)
        dz = np.array([hm_.foot_radius(float(a_), float(z_) - 0.012) for a_, z_ in zip(az, zl)]) - rs
        sl = np.arctan2(0.010, np.maximum(dz, 1e-4))
        vb[:, 0] += V_SLIDE[STATION] * np.cos(sl) * np.cos(az)
        vb[:, 1] += V_SLIDE[STATION] * np.cos(sl) * np.sin(az)
        vb[:, 2] -= V_SLIDE[STATION] * np.sin(sl)
    return tb, pb, pk, vb


def brush_path(inner=-0.012, turn_lift=0.04):
    """(sand_field.brush_path with the blade's inner end `inner` off the foot: the bristles sweep the corner
    where real grains lie; sand_field kept 0.023 there)  poses (x, y, z_tip, yaw, tilt) per frame; plus per frame the stroke name and the blade's push direction.
    yaw = direction of the head's long axis (handle on its +x end)."""
    E = SF.C.EV
    press = SF.ZF - 0.004
    tilt = SF.S.TILT * 1.2
    rin = 0.50                                  # inner end of the blade at the sculpture's foot (foot <= 0.50)
    hx = SF.HEAD_L / 2

    hm_ = SF.sculpt_hmap(SF.STATION)

    # f13: a pile on the RIGHT is the mirror of f12's on the left: the arc comes from the right, the blade turns
    # anticlockwise to lie across with its handle on the right (yaw 0), the bristles lean the mirrored way (tilt
    # negated), and the strike and the exit are mirrored too
    right = SF.LAND_AZ > -math.pi / 2
    if right:
        tilt = -tilt
    yaw_x = 0.0 if right else math.pi
    mx_ = -1.0 if right else 1.0

    def radial(az):
        c = SF.foot_r(hm_, az, 0.002) + inner + hx
        # head along the radial direction, handle (+x end) outward
        return np.array([SF.CX + c * math.cos(az), SF.CY + c * math.sin(az), press, az, tilt])

    sA0, sA1, azA0, azA1 = SF.ARC_R   # the one arc (f11)
    pA, pB = E["push"][0] + 0.06, SF.POUR_END
    la, lb = SF.STRIKE
    y_piv = SF.CY - SF.foot_r(hm_, -math.pi / 2, 0.002) + 0.004          # the blade's inner end at the front foot
    y_push0 = y_piv
    # v2: the blade turns on the floor the short way (anticlockwise) from the front radial to across the front,
    # so the corner at the foot is swept toward the middle, not off to the left; handle then on +x
    fr_ = SF.foot_r(hm_, -math.pi / 2, 0.002)
    y_ends = SF.CY - math.sqrt(max(fr_ ** 2 - (SF.HEAD_L / 2) ** 2, 0.0))          # the round foot at the blade's ends
    push0 = np.array([0.0, y_ends - SF.HEAD_W / 2 + 0.006, press, yaw_x, tilt])  # bristles into the foot's corner
    if SF.FOOT_HULL is not None:
        # loop (stations 1-4): a star's arms, a pyramid's flat front face or a dome's flare reach further out than a
        # round foot across the blade's span: the bristles' back edge stops 0.004 short of the sculpture's REAL front
        # (the lowest y of its footprint over the blade's span, pour frame), so they touch it and never overlap it
        # loop (stations 1-4): the castle's rule on the REAL footprint (filled to its hull): the bristles' back edge
        # touches the foot at the blade's further-back end (+0.006 into the corner, as the castle), so the sand at
        # both ends is collected; where the footprint bulges between the ends the bristles press on it, as on the
        # castle (a pyramid's flat face no longer takes the round formula's 0.04 overlap)
        ys_ = np.linspace(SF.CY - 0.80, SF.CY, 801)
        y_end = []
        for xe_ in (-SF.HEAD_L / 2, SF.HEAD_L / 2):
            # (the hull-filled footprint even where the sand may enter a shallow hollow: a flute at the blade's end
            # would set the whole blade 0.03 deeper into the dome)
            sol_ = (hm_.sample(np.full_like(ys_, xe_ - SF.CX), ys_ - SF.CY) > 0.002) | SF.hull_solid(np.full_like(ys_, xe_ - SF.CX), ys_ - SF.CY)
            y_end.append(float(ys_[sol_].min()) if sol_.any() else SF.CY - fr_)
        push0[1] = max(y_end) + 0.006 - SF.HEAD_W / 2
    if SF.SIDE and SF.STATION in PUSH0_FIT:
        # side: the pyramid's corner and the star's arms face the push here, so a blade square to it touches the foot
        # at one point and presses its end 0.07-0.16 into it; the blade starts turned to lie along the foot instead
        # (the yaw within +-35 deg that lets it stand closest to the foot, touching it by <= 0.006; on the hull where
        # the sand keeps out of the valleys), and squares up over the carry
        best_ = None
        # (oneway: only the clockwise side, so squaring up in the carry keeps turning the same way)
        for dy_ in np.radians(np.arange(ONEWAY_FIT_LO if SIDE_TURN_MODE == "oneway" else -35.0, 35.1, 2.5)):
            q_ = push0.copy()
            q_[3] = yaw_x + dy_
            q_[1] = push0[1] + 0.20
            q_ = _clear_foot(q_, hm_, 0.006, hull=SF.HULL_FILL)
            if best_ is None or q_[1] > best_[1] + 1e-9:
                best_ = q_
        push0 = best_
    elif SF.SIDE:
        # side: the push's start pressed one end onto the foot: moved off along the push
        push0 = _clear_foot(push0, hm_, TURN_ALLOW)
    pushm = np.array([0.0, SF.PUSH_M_Y + SF.HEAD_W / 2, press, yaw_x, tilt])
    # f10: the face just over the lip (turned layouts: ending parallel to the slanted lip)
    push1 = np.array([0.0, SF.EDGE_Y + SF.HEAD_W / 2 - 0.002, press, yaw_x + math.atan(SF.TAN_SKEW) if SF.TURNED else yaw_x, tilt])
    lev0 = np.array([-0.02 * mx_, SF.MOUTH_Y - 0.10, SF.ZF - 0.002, yaw_x, tilt * 0.9])
    lev1 = np.array([-0.02 * mx_, SF.MOUTH_Y + 0.14, SF.ZF - 0.002, yaw_x, tilt * 0.9])
    park_in = np.array([SF.PARK_IN[0], SF.PARK_IN[1], SF.ZF + 0.9, SF.PARK_IN[2], 0.6 * (-1.0 if right else 1.0)])
    park_out = np.array([-0.25 * mx_, 0.62, SF.ZF + 0.42, yaw_x, 0.5 * (-1.0 if right else 1.0)])     # up and back

    def lin(a, b, u):
        u = float(SF.smooth(u))
        p = a + (b - a) * u
        p[3] = SF.ang_lerp(a[3], b[3], u)
        return p

    def outer(a, b, u, r_out=1.08, lift=0.015):
        """move between strokes around the outside of the drifts, edge-on, just off the floor"""
        u = float(SF.smooth(u))
        aa = math.atan2(a[1] - SF.CY, a[0] - SF.CX)
        ab = math.atan2(b[1] - SF.CY, b[0] - SF.CX)
        az = SF.ang_lerp(aa, ab, u)
        ra = math.hypot(a[0] - SF.CX, a[1] - SF.CY)
        rb = math.hypot(b[0] - SF.CX, b[1] - SF.CY)
        bump = math.sin(math.pi * u)
        rr = ra + (rb - ra) * u + (r_out - 0.5 * (ra + rb)) * bump
        p = np.array([SF.CX + rr * math.cos(az), SF.CY + rr * math.sin(az), press + lift * bump,
                      SF.ang_lerp(a[3], b[3], u), tilt])
        return p

    hold_ = 0.08 if SF.FOOT_HULL is None else 0.0
    # side layout (29 Nov): the foot is ~1.05 from the lip (0.45 in the 16:9) and the stroke cues stay as delivered, so
    # the blade is across the push line SIDE_TURN s after the arc and carries the heap from then (silently, as the
    # delivered turn moved on the floor) to the lip's approach by 5.38 s as delivered; CARRY marks those frames
    t_carry = sA1 + (SIDE_TURN_OW if SIDE_TURN_MODE == "oneway" else SIDE_TURN) if SF.SIDE else None
    if SF.SIDE:
        hold_ = 0.0
    global CARRY
    CARRY = np.zeros(SF.NFR, bool)
    poses = np.zeros((SF.NFR, 5))
    seg = []
    for n, f in enumerate(SF.FRAMES):
        s = f / SF.FPS
        if t_carry is not None and sA1 <= s < pB:
            if s < t_carry:
                # the blade turns across at the foot's front (push0), where a third of the gathered heap lies
                p = _clear_foot(lin(radial(azA1), push0, (s - sA1) / SIDE_TURN), hm_, TURN_ALLOW)
            elif s < SIDE_PUSHM_T:
                p = lin(push0, pushm, (s - t_carry) / (SIDE_PUSHM_T - t_carry))
                # a fitted start (PUSH0_FIT) squares up in the carry's first SIDE_SQUARE s (yawed further it spills the
                # heap off its trailing end); square starts are unchanged
                if not (SIDE_TURN_MODE == "oneway" and ONEWAY_SQUARE_OVER_CARRY):
                    p[3] = SF.ang_lerp(push0[3], pushm[3], float(SF.smooth((s - t_carry) / SIDE_SQUARE)))
                CARRY[n] = True
            else:
                # the steady creep to the lip as delivered (square to the slanted lip only near the end)
                u_ = (s - SIDE_PUSHM_T) / (pB - SIDE_PUSHM_T)
                p = pushm + (push1 - pushm) * min(max(u_, 0.0), 1.0)
                p[3] = pushm[3] + (push1[3] - pushm[3]) * float(SF.smooth((u_ - 0.7) / 0.3))
            sg = "turn" if s < pA else "push"
            if sg == "push":
                u_w = (s - pA) / (pB - pA)
                p = p.copy()
                p[3] = p[3] + SF.YAW_WORK * math.sin(4 * math.pi * float(SF.smooth(u_w)))
            poses[n] = p
            seg.append(sg)
            continue
        if s < sA0 - 0.7:
            p, sg = park_in.copy(), "park"
        elif s < sA0:
            p, sg = lin(park_in, radial(azA0), (s - (sA0 - 0.7)) / 0.7), "approach"
        elif s < sA1:
            u = float(SF.smooth((s - sA0) / (sA1 - sA0)) * 0.85 + 0.15 * (s - sA0) / (sA1 - sA0))
            p, sg = radial(azA0 + (azA1 - azA0) * u), "sweep1"
        elif s < pA:
            u_t = (s - sA1) / max(pA - sA1, 1e-3)
            p, sg = lin(radial(azA1), push0, u_t), "turn"
            p[2] += turn_lift * float(SF.smooth(u_t / 0.2))   # grains: the blade turns in the air, lands in the hold
        elif s < pA + hold_:
            p, sg = push0.copy(), "push"
            p[2] += turn_lift * (1.0 - float(SF.smooth((s - pA) / max(hold_, 1e-3))))   # straight down onto push0
        elif s < 5.38:
            p, sg = lin(push0, pushm, (s - pA - hold_) / (5.38 - pA - hold_)), "push"
        elif s < pB:
            u_ = (s - 5.38) / (pB - 5.38)
            p, sg = pushm + (push1 - pushm) * min(max(u_, 0.0), 1.0), "push"      # steady
            if SF.TURNED:                                  # square to the slanted lip only near the end
                p[3] = pushm[3] + (push1[3] - pushm[3]) * float(SF.smooth((u_ - 0.7) / 0.3))
        elif s < la:
            u_ = (s - pB) / (la - pB)
            p, sg = lin(push1, lev0, u_), "reach"
            p[2] += 0.05 * math.sin(math.pi * min(max(u_, 0.0), 1.0))     # a low SF.smooth arc over the mold to its -Y side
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
            p[3] = p[3] + SF.YAW_WORK * math.sin(4 * math.pi * float(SF.smooth(u_w)))
        poses[n] = p
        seg.append(sg)
    if SF.SIDE and SIDE_TURN_MODE == "oneway":
        poses = _oneway_turn(poses, sA1, hm_)
    return poses, seg


def _oneway_turn(poses, sA1, hm_):
    """(side, the director 30 Nov 04:02) the brush turns ONE way only: the arc turns it clockwise round the front, and
    the turn into the push went back 80 deg counter-clockwise in 3 frames (up to 36.5 deg in one).  From the arc's end
    on, every stroke keeps its path with the blade the other way round (yaw - pi; the head's footprint is the same)
    and its lean mirrored (tilt negated) so the bristles still trail; over ONEWAY_WIN the yaw follows one cubic
    (Hermite) from the arc's yaw and rate to the push's yaw and rate, always clockwise, the tilt eases across, and the
    head is kept off the foot (TURN_ALLOW)."""
    P0 = np.array(poses, float)
    P = P0.copy()
    sec = SF.FRAMES / SF.FPS
    after = sec >= sA1
    P[after, 3] -= math.pi
    P[after, 4] = -P[after, 4]
    fb, fe = ONEWAY_WIN
    ib, ie = list(SF.FRAMES).index(fb), list(SF.FRAMES).index(fe)
    hl = SF.HEAD_L / 2
    # the pivot: the blade's end on the foot (the radial blade's inner end along the arc) keeps scraping the foot
    # while the blade turns; over the turn it moves to the same end of the push's start pose
    piv_e = P[ie, :2] - hl * np.array([math.cos(P[ie, 3]), math.sin(P[ie, 3])])
    i_a1 = int(np.searchsorted(sec, sA1))                              # the first turn frame
    piv_a1 = P0[i_a1 - 1, :2] - hl * np.array([math.cos(P0[i_a1 - 1, 3]), math.sin(P0[i_a1 - 1, 3])])
    yb, ye = P[ib, 3], P[ie, 3]
    mb = math.remainder(P[ib, 3] - P[ib - 1, 3], 2 * math.pi)          # rad per frame, the arc's rate (clockwise < 0)
    me = math.remainder(P[ie + 1, 3] - P[ie, 3], 2 * math.pi)
    while ye > yb:                                                     # clockwise: the end below the start
        ye -= 2 * math.pi
    while ye < yb - 2 * math.pi:
        ye += 2 * math.pi
    T = float(ie - ib)
    tb_, te_ = P[ib, 4], P[ie, 4]
    for i in range(ib + 1, ie):
        u = (i - ib) / T
        h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
        P[i, 3] = h00 * yb + h10 * mb * T + h01 * ye + h11 * me * T
        P[i, 4] = tb_ + (te_ - tb_) * float(SF.smooth(u))
        if i < i_a1:
            piv = P0[i, :2] - hl * np.array([math.cos(P0[i, 3]), math.sin(P0[i, 3])])   # the arc's foot point
        else:
            ut = (i - (i_a1 - 1)) / max(ie - (i_a1 - 1), 1)
            piv = piv_a1 + (piv_e - piv_a1) * float(SF.smooth(ut))
        P[i, :2] = piv + hl * np.array([math.cos(P[i, 3]), math.sin(P[i, 3])])
        if P[i, 2] < SF.ZF + 0.02:
            P[i] = _clear_foot(P[i], hm_, OW_ALLOW.get(SF.STATION, TURN_ALLOW))
    return P


def face_sign(c, nm):
    """which side of the head (+-nm) faces the pour edge (station coordinates)"""
    ex = np.array([SF.MOUTH_X]); ey = np.array([float(SF.edge_at(SF.MOUTH_X))])
    sx, sy = SF.to_station(ex, ey)
    return 1.0 if float((np.array([sx[0], sy[0]]) - c) @ nm) >= 0 else -1.0


def station_poses(poses):
    P = np.array(poses, float).copy()
    P[:, 0], P[:, 1] = SF.to_station(P[:, 0], P[:, 1])
    P[:, 3] = P[:, 3] + SF.PHI
    return P


def brush_box(pose):
    ax = np.array([math.cos(pose[3]), math.sin(pose[3])])
    return np.array(pose[:2]), ax, np.array([-ax[1], ax[0]]), pose[2] < SF.ZF + 0.02


def _log(*a):
    print(*a, flush=True)


def solve(n=28000, f0=37, f1=193, sub=20, seed=7, poses=None, segs=None, log=_log, v_max=3.0, freeze_at_lip=True,
          r_override=None, brush_on=True):
    from scipy.spatial import cKDTree          # (Blender's Python has no scipy: build() must import this file)
    rng = np.random.default_rng(seed)
    W = World()
    vol_cast = W.cup.cav_volume
    r = (PACK * vol_cast / n * 3.0 / (4.0 * math.pi)) ** (1.0 / 3.0) if r_override is None else r_override
    tb, pb, pk, vb = births(n, rng)
    if poses is None:
        poses, segs = brush_path()
    SP = station_poses(poses)
    frames = SF.FRAMES
    fps = SF.FPS
    x = pk.copy()
    v = np.zeros((n, 3))
    born = np.zeros(n, bool)
    asleep = np.zeros(n, bool)
    calm = np.zeros(n, np.int16)
    out = np.zeros((len(frames), n, 3), np.float32)
    dt = 1.0 / (fps * sub)
    hl, hw = SF.HEAD_L / 2, SF.HEAD_W / 2
    tstart = time.time()
    ncon = 0
    cut = None
    for fi, f in enumerate(frames):
        if f < f0 or f > f1 or cut is not None:
            out[fi] = x                                 # after the cut everything holds still (brush too, below)
            if cut is not None:
                SP[fi] = SP[frames.tolist().index(cut)] if hasattr(frames, "tolist") else SP[list(frames).index(cut)]
            continue
        pp = SP[max(fi - 1, 0)]
        for s in range(sub):
            t = (f - 1 + (s + 1) / sub) / fps
            nb = (~born) & (tb <= t)
            if nb.any():
                x[nb] = pb[nb]
                v[nb] = vb[nb]
                born[nb] = True
            act = np.nonzero(born)[0]
            if len(act) == 0:
                continue
            xa = x[act]
            sl = asleep[act]
            va = v[act] + np.array([0.0, 0.0, -G_EFF * dt]) * (~sl)[:, None]
            p = xa + va * dt
            u0, u1 = s / sub, (s + 1) / sub
            pose0 = pp + (SP[fi] - pp) * u0
            pose1 = pp + (SP[fi] - pp) * u1
            pose0[3] = SF.ang_lerp(pp[3], SP[fi][3], u0)
            pose1[3] = SF.ang_lerp(pp[3], SP[fi][3], u1)
            c1, ax1, nm1, on1 = brush_box(pose1)
            c0, ax0, nm0, _ = brush_box(pose0)
            on1 = on1 and brush_on                 # (stations 1-4: the fall runs on past the handover without the brush,
                                                   # so a grain still moving there has its own path until it rests)
            pairs = cKDTree(p).query_pairs(2.0 * r * 1.05, output_type="ndarray")
            ncon = len(pairs)
            m_ = len(act)
            cnorm = np.zeros((m_, 3))                 # the last static contact normal of each grain this substep
            chit = np.zeros(m_, bool)
            cfl = np.zeros(m_, bool)                  # ... and whether that contact was the floor (else the wall)
            for it in range(ITERS):
                if len(pairs):
                    i, j = pairs[:, 0], pairs[:, 1]
                    d = p[i] - p[j]
                    dist = np.linalg.norm(d, axis=1)
                    pen = 2.0 * r - dist
                    m = pen > 0
                    if m.any():
                        i_, j_, pen_ = i[m], j[m], pen[m]
                        nrm = d[m] / np.maximum(dist[m], 1e-9)[:, None]
                        corr = 0.5 * pen_[:, None] * nrm
                        dp = (p[i_] - xa[i_]) - (p[j_] - xa[j_])
                        dpt = dp - (dp * nrm).sum(1)[:, None] * nrm
                        lt = np.linalg.norm(dpt, axis=1)
                        fr = np.where(lt < MU_S * pen_, 1.0, np.minimum(MU_K * pen_ / np.maximum(lt, 1e-12), 1.0))
                        ct = 0.5 * dpt * fr[:, None]
                        acc = np.zeros_like(p)
                        cnt = np.zeros(m_)
                        np.add.at(acc, i_, corr - ct)
                        np.add.at(acc, j_, -corr + ct)
                        np.add.at(cnt, i_, 1.0)
                        np.add.at(cnt, j_, 1.0)
                        p += acc / np.maximum(cnt, 1.0)[:, None]
                # the brush: a grain inside the swept head goes out to the side it came from
                if on1:
                    rel = p[:, :2] - c1
                    al = rel @ ax1
                    ac = rel @ nm1
                    ins = (np.abs(al) < hl + r) & (np.abs(ac) < hw + r) & (p[:, 2] - r < SF.ZF + BRUSH_H)
                    if ins.any():
                        ac0 = (xa[ins, :2] - c0) @ nm0
                        side_mv = 1.0 if float((c1 - c0) @ nm1) >= 0 else -1.0
                        if segs is not None and str(segs[fi]) == "push":
                            side_mv = face_sign(c1, nm1)          # in the push the face is the lip side
                        landing = pose0[2] >= SF.ZF + 0.02        # the head was in the air a moment ago
                        side = np.where((np.abs(ac0) >= hw) & (not landing), np.sign(ac0), side_mv)
                        acn = side * (hw + r)
                        p[ins, 0] = c1[0] + al[ins] * ax1[0] + acn * nm1[0]
                        p[ins, 1] = c1[1] + al[ins] * ax1[1] + acn * nm1[1]
                # the castle: out along its normal, with Coulomb friction on the slide
                sd, nr = W.castle(p)
                pen = r - sd
                cm = pen > 0
                if cm.any():
                    # a grain running down the wall follows its fall line: the relief's sideways component of the
                    # normal is dropped (director 04:10: it runs ON the wall, no hops off the relief)
                    ea = np.stack([-(p[cm, 1] - W.cy), p[cm, 0] - W.cx, np.zeros(int(cm.sum()))], 1)
                    ea /= np.linalg.norm(ea, axis=1, keepdims=True) + 1e-12
                    nr_ = nr[cm] - (nr[cm] * ea).sum(1)[:, None] * ea
                    nr_ /= np.linalg.norm(nr_, axis=1, keepdims=True) + 1e-12
                    nr[cm] = nr_
                    p[cm] += nr[cm] * pen[cm][:, None]
                    dpc = p[cm] - xa[cm]
                    dpt = dpc - (dpc * nr[cm]).sum(1)[:, None] * nr[cm]
                    lt = np.linalg.norm(dpt, axis=1)
                    kf = np.where(lt < MU_WALL * pen[cm], 1.0, np.minimum(MU_WALL * pen[cm] / np.maximum(lt, 1e-12), 1.0))
                    p[cm] -= dpt * kf[:, None]
                    cnorm[cm] = nr[cm]
                    chit |= cm
                    cfl[cm] = False
                # floor / edge / mold / pocket: a height field whose steps are walls
                hz = W.height(p[:, 0], p[:, 1]) + r
                wall = hz > xa[:, 2] + 1.5 * r
                if wall.any():
                    p[wall, :2] = xa[wall, :2]
                    hz[wall] = W.height(p[wall, 0], p[wall, 1]) + r
                low = p[:, 2] < hz
                if low.any():
                    pen_f = hz[low] - p[low, 2]
                    p[low, 2] = hz[low]
                    dh = p[low, :2] - xa[low, :2]
                    lh = np.linalg.norm(dh, axis=1)
                    keep = np.where(lh > 1e-12, np.clip(1.0 - MU_FLOOR * pen_f / np.maximum(lh, 1e-12), 0.0, 1.0), 1.0)
                    p[low, :2] = xa[low, :2] + dh * keep[:, None]
                    cnorm[low] = (0.0, 0.0, 1.0)
                    chit |= low
                    cfl[low] = True
            vn = (p - xa) / dt
            # a static contact gives back at most a restitution bounce along its normal, never the correction's speed
            if chit.any():
                nrm_ = cnorm[chit]
                vin = (va[chit] * nrm_).sum(1)
                vout = (vn[chit] * nrm_).sum(1)
                allow = np.where(vin < -0.08, -np.where(cfl[chit], E_FLOOR, E_WALL) * vin, 0.0)
                vn[chit] -= np.clip(vout - allow, 0.0, None)[:, None] * nrm_
                if FLOOR_BOUNCE:
                    # a real bounce (29 Nov 18:00): an impact on the FLOOR leaves with e x its normal speed (the PBD floor
                    # contact alone stops the grain dead, so without this the floor's e never mattered)
                    imp_ = cfl[chit] & (vin < -0.08)
                    if imp_.any():
                        vo_ = (vn[chit] * nrm_).sum(1)
                        up_ = -E_FLOOR * vin
                        if FLOOR_BOUNCE == "capped":
                            # (the director 18:04) a MODEST bounce: no rebound lifts a grain more than HOP_CAP_PER_E x e radii
                            # (marble 10 r, wood 7 r), and the floor's friction acts on the rebound as well (Coulomb, MU_FLOOR)
                            up_ = np.minimum(up_, math.sqrt(2.0 * G_EFF * HOP_CAP_PER_E * E_FLOOR * r))
                        add_ = np.where(imp_, np.maximum(up_ - vo_, 0.0), 0.0)
                        vc_ = vn[chit] + add_[:, None] * nrm_
                        if FLOOR_BOUNCE == "capped":
                            vt_ = vc_ - (vc_ * nrm_).sum(1)[:, None] * nrm_
                            st_ = np.linalg.norm(vt_, axis=1)
                            vc_ -= vt_ * (np.where(imp_, np.minimum(st_, MU_FLOOR * add_), 0.0) / np.maximum(st_, 1e-12))[:, None]
                        vn[chit] = vc_
            # contacts only take energy away: no grain leaves a substep faster than gravity alone made it (+ a bounce)
            s_in = np.linalg.norm(va, axis=1)
            s_out = np.linalg.norm(vn, axis=1)
            lim_ = s_in + 0.02
            hot = s_out > lim_
            if hot.any():
                vn[hot] *= (lim_[hot] / s_out[hot])[:, None]
            nc = np.bincount(pairs.ravel(), minlength=m_) if len(pairs) else np.zeros(m_, int)
            # rest (rolling damping, the rest speed, sleep) only on a near-flat support: the floor, a ledge, or a crowd
            # of grains near the floor; a grain on the steep castle wall keeps sliding
            nz_ = np.where(cfl, 0.8, 0.8 if STATION == 0 else math.cos(math.radians(REST_DEG[STATION])))
            low_ = p[:, 2] < SF.ZF + 0.10
            if STATION:
                low_ = low_ | W.on_step(p)
            sup = (chit & (cnorm[:, 2] > nz_)) | ((nc >= 3) & low_)
            vn[sup, :2] *= max(0.0, 1.0 - ROLL * dt)
            spd = np.linalg.norm(vn, axis=1)
            vn[sup & (spd < V_SLEEP)] = 0.0
            big = spd > v_max
            if big.any():
                vn[big] *= (v_max / spd[big])[:, None]
            disp = np.linalg.norm(p - xa, axis=1)
            wake = sl & ((disp > WAKE * r) | ~sup)          # moved, or its support went (it must not hang)
            still_ = sl & ~wake
            p[still_] = xa[still_]                      # a sleeping grain does not creep
            vn[still_] = 0.0
            cm_ = calm[act]
            cm_ = np.where(sup & (np.linalg.norm(vn, axis=1) < V_SLEEP), cm_ + 1, 0)
            calm[act] = np.minimum(cm_, 30000)
            asleep[act] = (still_ | (cm_ >= SLEEP_N)) & ~wake
            x[act] = p
            v[act] = vn
        out[fi] = x
        if freeze_at_lip and cut is None:
            bx = born
            px_, py_ = SF.to_pour(x[bx, 0], x[bx, 1])
            if (py_ < SF.edge_at(px_)).any():
                cut = int(f)                            # the heap's front is at the lip: the proof is cut here
                log(f"[grains] the heap's front reaches the lip at f{cut}: holding everything from here")
        if fi % 10 == 0:
            log(f"[grains] f{f}: born {int(born.sum())}/{n}, contacts {ncon}, {time.time() - tstart:.0f}s")
    return dict(out=out, r=r, tb=tb, born_frame=np.ceil(tb * fps).astype(int), n=n, poses=SP, segs=segs,
                frames=frames, cut=cut)


TAN_REPOSE_G = math.tan(math.radians(32.0))   # the pile's angle of repose for the rest rule
ZONE = 0.12               # sweep: within this distance of the bristles the grains are free (no rest rule, no sleep)
MU_S_ZONE, MU_K_ZONE = 0.45, 0.35   # friction in the moving heap (set from the CLI)
BOW = 0.035               # the bristles' face bows forward at the ends under load (a shallow scoop; set from the CLI)
PLAN = dict(kind='out', keep_in=0.12, stroke=0.20, back_in=0.0)   # the second stroke (set from the CLI)
ROLL_ZONE = 6.0           # ... and their rolling damping is lighter, so a pushed heap avalanches to repose
V_REST_ZONE = 0.004       # ... and they rest only below this (gravity adds 0.01 a substep: an over-steep grain always starts)


def run_frames(st, SP, segs, f_from, f_to, r, sub=20, log=_log, v_max=3.0, freeze_at_lip=True, out=None,
               iters=10, omega=1.0, step_r=1.2, sub_max=120, mu_s_zone=None, mu_k_zone=None, g=G_EFF, bow=None):
    bow = BOW if bow is None else bow
    mu_s_zone = MU_S_ZONE if mu_s_zone is None else mu_s_zone
    mu_k_zone = MU_K_ZONE if mu_k_zone is None else mu_k_zone
    """advance an all-born state st = dict(x, v, asleep, calm) through frames f_from..f_to under the brush poses SP
    (station, per frame of SF.FRAMES) with the SWEEP rule: near the moving bristles nothing is held at rest, so the
    pushed sand slumps under the solve's own friction; far from them the passed rest rule holds.  Writes out[fi]."""
    from scipy.spatial import cKDTree
    W = World()
    frames = list(SF.FRAMES)
    fps = SF.FPS
    x, v, asleep, calm = st["x"], st["v"], st["asleep"], st["calm"]
    n = len(x)
    hl, hw = SF.HEAD_L / 2, SF.HEAD_W / 2
    cut = None
    tstart = time.time()
    for f in range(f_from, f_to + 1):
        fi = frames.index(f)
        if cut is not None:
            out[fi] = x
            SP[fi] = SP[frames.index(cut)]
            continue
        pp = SP[fi - 1]
        # adaptive substeps: the bristles move at most step_r grain radii a substep (a pushed pile is never driven
        # deeper into itself than the contact solve can push back in one substep)
        bmove = float(np.hypot(*(SP[fi][:2] - pp[:2]))) + abs(SF.ang_lerp(pp[3], SP[fi][3], 1.0) - pp[3]) * hl
        on_floor = min(SP[fi][2], pp[2]) < SF.ZF + 0.02
        sub_f = int(min(sub_max, max(sub, math.ceil(bmove / (step_r * r))))) if on_floor else sub
        dt = 1.0 / (fps * sub_f)
        for s in range(sub_f):
            xa = x
            sl = asleep
            u0, u1 = s / sub_f, (s + 1) / sub_f
            pz1 = pp + (SP[fi] - pp) * u1
            pz1[3] = SF.ang_lerp(pp[3], SP[fi][3], u1)
            cz, axz, nmz, _ = brush_box(pz1)
            relz = xa[:, :2] - cz
            zone0 = (pz1[2] < SF.ZF + 0.02) & (np.abs(relz @ axz) < hl + ZONE) & (np.abs(relz @ nmz) < hw + ZONE)
            gz = np.full(n, g)                                # one gravity for every grain in the sweep (all at rest at f120)
            va = v + np.stack([np.zeros(n), np.zeros(n), -gz * dt], 1) * (~sl)[:, None]
            p = xa + va * dt
            pose0 = pp + (SP[fi] - pp) * u0
            pose1 = pp + (SP[fi] - pp) * u1
            pose0[3] = SF.ang_lerp(pp[3], SP[fi][3], u0)
            pose1[3] = SF.ang_lerp(pp[3], SP[fi][3], u1)
            c1, ax1, nm1, on1 = brush_box(pose1)
            c0, ax0, nm0, _ = brush_box(pose0)
            near = pose1[2] < SF.ZF + 0.02                  # free only once the head is on the sand
            rel1 = p[:, :2] - c1
            zone = near & (np.abs(rel1 @ ax1) < hl + ZONE) & (np.abs(rel1 @ nm1) < hw + ZONE) if near else np.zeros(n, bool)
            pairs = cKDTree(p).query_pairs(2.0 * r * 1.05, output_type="ndarray")
            cnorm = np.zeros((n, 3))
            chit = np.zeros(n, bool)
            cfl = np.zeros(n, bool)
            for it in range(iters):
                if len(pairs):
                    i, j = pairs[:, 0], pairs[:, 1]
                    d = p[i] - p[j]
                    dist = np.linalg.norm(d, axis=1)
                    pen = 2.0 * r - dist
                    m = pen > 0
                    if m.any():
                        i_, j_, pen_ = i[m], j[m], pen[m]
                        nrm = d[m] / np.maximum(dist[m], 1e-9)[:, None]
                        corr = 0.5 * pen_[:, None] * nrm
                        dp = (p[i_] - xa[i_]) - (p[j_] - xa[j_])
                        dpt = dp - (dp * nrm).sum(1)[:, None] * nrm
                        lt = np.linalg.norm(dpt, axis=1)
                        zp = zone[i_] | zone[j_]                     # the moving heap: a little less friction
                        mus = np.where(zp, mu_s_zone, MU_S); muk = np.where(zp, mu_k_zone, MU_K)
                        fr = np.where(lt < mus * pen_, 1.0, np.minimum(muk * pen_ / np.maximum(lt, 1e-12), 1.0))
                        ct = 0.5 * dpt * fr[:, None]
                        acc = np.zeros_like(p)
                        cnt = np.zeros(n)
                        np.add.at(acc, i_, corr - ct)
                        np.add.at(acc, j_, -corr + ct)
                        np.add.at(cnt, i_, 1.0)
                        np.add.at(cnt, j_, 1.0)
                        p += omega * acc / np.maximum(cnt, 1.0)[:, None]      # over-relaxed: stiffer piles
                if on1:
                    rel = p[:, :2] - c1
                    al = rel @ ax1
                    ac = rel @ nm1
                    fs = 1.0 if float((c1 - c0) @ nm1) >= 0 else -1.0     # the face: the side it moves toward
                    if str(segs[fi]) == "push":
                        fs = face_sign(c1, nm1)
                    face = hw + bow * np.clip(np.abs(al) / hl, 0.0, 1.0) ** 2  # bristles bowed forward at the ends
                    sac = ac * fs
                    ins = (np.abs(al) < hl + r) & (sac > -hw - r) & (sac < face + r) & (p[:, 2] - r < SF.ZF + BRUSH_H)
                    if ins.any():
                        ac0 = ((xa[ins, :2] - c0) @ nm0) * fs
                        landing = pose0[2] >= SF.ZF + 0.02
                        back = (ac0 <= -hw) & (not landing)            # it was behind the head: it stays behind
                        acn = np.where(back, -(hw + r), face[ins] + r) * fs
                        p[ins, 0] = c1[0] + al[ins] * ax1[0] + acn * nm1[0]
                        p[ins, 1] = c1[1] + al[ins] * ax1[1] + acn * nm1[1]
                sd, nr = W.castle(p)
                pen = r - sd
                cm = pen > 0
                if cm.any():
                    ea = np.stack([-(p[cm, 1] - W.cy), p[cm, 0] - W.cx, np.zeros(int(cm.sum()))], 1)
                    ea /= np.linalg.norm(ea, axis=1, keepdims=True) + 1e-12
                    nr_ = nr[cm] - (nr[cm] * ea).sum(1)[:, None] * ea
                    nr_ /= np.linalg.norm(nr_, axis=1, keepdims=True) + 1e-12
                    nr[cm] = nr_
                    p[cm] += nr[cm] * pen[cm][:, None]
                    dpc = p[cm] - xa[cm]
                    dpt = dpc - (dpc * nr[cm]).sum(1)[:, None] * nr[cm]
                    lt = np.linalg.norm(dpt, axis=1)
                    kf = np.where(lt < MU_WALL * pen[cm], 1.0, np.minimum(MU_WALL * pen[cm] / np.maximum(lt, 1e-12), 1.0))
                    p[cm] -= dpt * kf[:, None]
                    cnorm[cm] = nr[cm]
                    chit |= cm
                    cfl[cm] = False
                hz = W.height(p[:, 0], p[:, 1]) + r
                wall = hz > xa[:, 2] + 1.5 * r
                if wall.any():
                    p[wall, :2] = xa[wall, :2]
                    hz[wall] = W.height(p[wall, 0], p[wall, 1]) + r
                low = p[:, 2] < hz
                if low.any():
                    pen_f = hz[low] - p[low, 2]
                    p[low, 2] = hz[low]
                    dh = p[low, :2] - xa[low, :2]
                    lh = np.linalg.norm(dh, axis=1)
                    keep = np.where(lh > 1e-12, np.clip(1.0 - MU_FLOOR * pen_f / np.maximum(lh, 1e-12), 0.0, 1.0), 1.0)
                    p[low, :2] = xa[low, :2] + dh * keep[:, None]
                    cnorm[low] = (0.0, 0.0, 1.0)
                    chit |= low
                    cfl[low] = True
            vn = (p - xa) / dt
            if chit.any():
                nrm_ = cnorm[chit]
                vin = (va[chit] * nrm_).sum(1)
                vout = (vn[chit] * nrm_).sum(1)
                allow = np.where(vin < -0.08, -np.where(cfl[chit], E_FLOOR, E_WALL) * vin, 0.0)
                vn[chit] -= np.clip(vout - allow, 0.0, None)[:, None] * nrm_
                if FLOOR_BOUNCE:
                    # a real bounce (29 Nov 18:00): an impact on the FLOOR leaves with e x its normal speed (the PBD floor
                    # contact alone stops the grain dead, so without this the floor's e never mattered)
                    imp_ = cfl[chit] & (vin < -0.08)
                    if imp_.any():
                        vo_ = (vn[chit] * nrm_).sum(1)
                        up_ = -E_FLOOR * vin
                        if FLOOR_BOUNCE == "capped":
                            # (the director 18:04) a MODEST bounce: no rebound lifts a grain more than HOP_CAP_PER_E x e radii
                            # (marble 10 r, wood 7 r), and the floor's friction acts on the rebound as well (Coulomb, MU_FLOOR)
                            up_ = np.minimum(up_, math.sqrt(2.0 * G_EFF * HOP_CAP_PER_E * E_FLOOR * r))
                        add_ = np.where(imp_, np.maximum(up_ - vo_, 0.0), 0.0)
                        vc_ = vn[chit] + add_[:, None] * nrm_
                        if FLOOR_BOUNCE == "capped":
                            vt_ = vc_ - (vc_ * nrm_).sum(1)[:, None] * nrm_
                            st_ = np.linalg.norm(vt_, axis=1)
                            vc_ -= vt_ * (np.where(imp_, np.minimum(st_, MU_FLOOR * add_), 0.0) / np.maximum(st_, 1e-12))[:, None]
                        vn[chit] = vc_
            s_in = np.linalg.norm(va, axis=1)
            s_out = np.linalg.norm(vn, axis=1)
            lim_ = s_in + 0.02
            hot = s_out > lim_
            if hot.any():
                vn[hot] *= (lim_[hot] / s_out[hot])[:, None]
            nc = np.bincount(pairs.ravel(), minlength=n) if len(pairs) else np.zeros(n, int)
            sup = (chit & (cnorm[:, 2] > 0.8)) | ((nc >= 3) & (p[:, 2] < SF.ZF + 0.10))
            # the sweep rule: near the bristles light damping and no rest rule; far away the passed rest rule
            # the pile's own slope under each grain (a top-surface grid of 0.006 cells): a grain may rest only where
            # the pile is no steeper than repose; on a steeper slope it keeps sliding (heaps stand AT repose, they
            # neither freeze steep nor flatten beyond it)
            if zone.any():
                cg = 0.006
                gx0, gy0 = p[:, 0].min(), p[:, 1].min()
                ix = ((p[:, 0] - gx0) / cg).astype(int); iy = ((p[:, 1] - gy0) / cg).astype(int)
                Hg = np.full((ix.max() + 2, iy.max() + 2), SF.ZF)
                np.maximum.at(Hg, (ix, iy), p[:, 2] + r)
                gxs, gys = np.gradient(Hg, cg)
                slope_g = np.hypot(gxs, gys)[ix, iy]
                gentle = slope_g <= TAN_REPOSE_G
            else:
                gentle = np.ones(n, bool)
            vn[sup & ~zone, :2] *= max(0.0, 1.0 - ROLL * dt)
            vn[sup & zone, :2] *= max(0.0, 1.0 - ROLL_ZONE * dt)
            spd = np.linalg.norm(vn, axis=1)
            vn[sup & ~zone & (spd < V_SLEEP)] = 0.0
            vn[sup & zone & gentle & (spd < V_SLEEP)] = 0.0     # at rest on a slope no steeper than repose
            big = spd > v_max
            if big.any():
                vn[big] *= (v_max / spd[big])[:, None]
            disp = np.linalg.norm(p - xa, axis=1)
            wake = sl & ((disp > WAKE * r) | ~sup | (zone & ~gentle))
            still_ = sl & ~wake
            p[still_] = xa[still_]
            vn[still_] = 0.0
            cm_ = np.where(sup & (~zone | gentle) & (np.linalg.norm(vn, axis=1) < V_SLEEP), calm + 1, 0)
            calm[:] = np.minimum(cm_, 30000)
            asleep[:] = (still_ | (cm_ >= SLEEP_N)) & ~wake & ~(zone & ~gentle)
            x[:] = p
            v[:] = vn
        out[fi] = x
        if freeze_at_lip and cut is None:
            px_, py_ = SF.to_pour(x[:, 0], x[:, 1])
            if (py_ < SF.edge_at(px_)).any():
                cut = int(f)
                log(f"[grains] the heap's front reaches the lip at f{cut}: holding everything from here")
        nin = int(ins.sum()) if (on1 and 'ins' in dir()) else 0
        log(f"[grains] sweep f{f}: zone {int(zone.sum())}, asleep {int(asleep.sum())}, pairs {len(pairs)}, "
            f"in the head {nin}, z max {float(x[:, 2].max() - SF.ZF):.3f}, sub {sub_f}, {time.time() - tstart:.0f}s")
    return cut


def sweep_path(SP_old, segs_old, x146, a1_station_deg=-58.0, push_frames=(156, 176), lift=0.04):
    """the lead's plan (05:50): the arc ends at a1 (the heap stays on the lens's side of the blade); then from where
    the grains lie at the arc's end, the blade comes down (lifted turn f147-153, straight down f154-156) on the castle's
    side of ALL remaining grains, square to the line from their middle to the mouth point on the lip, and pushes along
    that line.  Returns the station poses and segment labels for frames from f147 on (earlier frames unchanged)."""
    frames = list(SF.FRAMES)
    SP = SP_old.copy()
    segs = list(segs_old)
    hl, hw = SF.HEAD_L / 2, SF.HEAD_W / 2
    floor = x146[:, 2] < SF.ZF + 0.08
    G = x146[floor, :2]
    H = G.mean(0)
    mx, my = SF.to_station(np.array([SF.MOUTH_X]), np.array([float(SF.edge_at(SF.MOUTH_X))]))
    M = np.array([mx[0], my[0]])
    d = (M - H) / np.linalg.norm(M - H)
    a = np.array([d[1], -d[0]])                       # the blade's long axis, square to the push
    if a[0] < 0:
        a = -a                                        # handle on the +x end, as delivered
    q = (G - H) @ a
    sdist = (G - H) @ d
    qc = 0.5 * (q.min() + q.max())
    span = q.max() - q.min()
    c0 = H + qc * a + (sdist.min() - hw - 0.004) * d
    yaw = math.atan2(a[1], a[0])
    tilt = SP_old[frames.index(160)][4]
    press = SF.ZF - 0.004
    end = M + 0.06 * d
    L = float((end - c0) @ d)
    p146 = SP_old[frames.index(146)].copy()
    push0 = np.array([c0[0], c0[1], press, yaw, tilt])
    for f in frames:
        if f < 147:
            continue
        fi = frames.index(f)
        if f <= 153:
            u = (f - 146) / 7.0
            uu = float(SF.smooth(u))
            pz = p146 + (push0 - p146) * uu
            pz[3] = SF.ang_lerp(p146[3], yaw, uu)
            pz[2] = press + lift * float(SF.smooth(u / 0.2))
            SP[fi], segs[fi] = pz, "turn"
        elif f <= push_frames[0]:
            pz = push0.copy()
            pz[2] = press + lift * (1.0 - float(SF.smooth((f - 153) / 3.0)))
            SP[fi], segs[fi] = pz, "push"
        elif f <= push_frames[1] + 30:
            u = min((f - push_frames[0]) / (push_frames[1] - push_frames[0]), 1.0)
            pz = push0.copy()
            pz[:2] = c0 + d * L * float(SF.smooth(u))
            SP[fi], segs[fi] = pz, "push"
    info = dict(H=H, M=M, d=d, span=span, c0=c0, yaw=yaw, L=L, n_floor=int(floor.sum()))
    return SP, segs, info


def _air_move(SP, segs, frames, fa, fb, pose_a, pose_b, lift, label):
    """frames fa..fb: from pose_a to pose_b in the air (up first, then across, then straight down at fb)"""
    press = SF.ZF - 0.004
    for f in range(fa, fb + 1):
        u = (f - fa + 1) / (fb - fa + 1)
        uu = float(SF.smooth(min(u / 0.8, 1.0)))
        pz = pose_a + (pose_b - pose_a) * uu
        pz[3] = SF.ang_lerp(pose_a[3], pose_b[3], uu)
        pz[2] = press + lift * (float(SF.smooth(u / 0.25)) if u < 0.75 else float(SF.smooth((1.0 - u) / 0.25)))
        SP[frames.index(f)], segs[frames.index(f)] = pz, label


def plan_gather(SP, segs, X, f0=147, lift=0.04, keep_in=0.12):
    """the short gathering stroke after the arc: the windrow the arc leaves lies along the radius; the blade lands
    behind its OUTER end square to it and pushes it in toward the foot to keep_in, compacting it into a heap narrower
    than the blade.  Frames f0..f0+3 in the air, f0+4..f0+9 the push, then the blade lifts in place (f0+10, f0+11)."""
    frames = list(SF.FRAMES)
    hw = SF.HEAD_W / 2
    press = SF.ZF - 0.004
    cx, cy = C.SCULPT_POS[0], C.SCULPT_POS[1]
    G = X[X[:, 2] < SF.ZF + 0.08, :2]
    az = np.arctan2(G[:, 1] - cy, G[:, 0] - cx)
    am = math.atan2(float(np.sin(az).mean()), float(np.cos(az).mean()))
    e = np.array([math.cos(am), math.sin(am)]); t = np.array([-e[1], e[0]])
    rr = (G - [cx, cy]) @ e
    qt = (G - [cx, cy]) @ t
    r_out, r_in = float(np.percentile(rr, 99.9)), float(rr.min())
    qc = 0.5 * (qt.min() + qt.max())
    yaw = am + math.pi / 2
    if math.cos(yaw) < 0:
        yaw -= math.pi
    tilt = SP[frames.index(146)][4]
    start = np.array([*(np.array([cx, cy]) + e * (r_out + hw + 0.006) + t * qc), press, yaw, tilt])
    end = np.array([*(np.array([cx, cy]) + e * (r_in + keep_in + hw) + t * qc), press, yaw, tilt])
    _air_move(SP, segs, frames, f0, f0 + 3, SP[frames.index(f0 - 1)].copy(), start, lift, "turn")
    for f in range(f0 + 4, f0 + 10):
        u = (f - (f0 + 3)) / 6.0
        pz = start + (end - start) * float(SF.smooth(u))
        SP[frames.index(f)], segs[frames.index(f)] = pz, "sweep2"
    for k, f in enumerate((f0 + 10, f0 + 11)):
        pz = end.copy(); pz[2] = press + lift * (k + 1) / 2.0
        SP[frames.index(f)], segs[frames.index(f)] = pz, "turn"
    return dict(am_deg=math.degrees(am), r_in=r_in, r_out=r_out, span_t=float(qt.max() - qt.min()),
                stroke=float(np.hypot(*(end[:2] - start[:2]))))


def plan_out(SP, segs, X, f0=147, lift=0.04, stroke=0.20, back_in=0.0):
    """the second short stroke, outward: the arc leaves a radial windrow against the castle's foot; the blade lands
    across its inner end with its back at the foot and pushes it a short way OUT from the castle (sweeping the corner
    as it goes), leaving a compact heap with clear floor between it and the wall, behind which the push can land.
    Frames f0..f0+3 in the air, f0+4..f0+11 the stroke, f0+12..f0+13 the blade lifts in place."""
    frames = list(SF.FRAMES)
    hw = SF.HEAD_W / 2
    press = SF.ZF - 0.004
    cx, cy = C.SCULPT_POS[0], C.SCULPT_POS[1]
    G = X[X[:, 2] < SF.ZF + 0.08, :2]
    az = np.arctan2(G[:, 1] - cy, G[:, 0] - cx)
    am = math.atan2(float(np.sin(az).mean()), float(np.cos(az).mean()))
    e = np.array([math.cos(am), math.sin(am)]); t = np.array([-e[1], e[0]])
    qt = (G - [cx, cy]) @ t
    qc = 0.5 * (qt.min() + qt.max())
    foot = float(sculpt_foot(am))
    yaw = am + math.pi / 2
    if math.cos(yaw) < 0:
        yaw -= math.pi
    tilt = SP[frames.index(146)][4]
    start = np.array([*(np.array([cx, cy]) + e * (foot + hw - back_in) + t * qc), press, yaw, tilt])
    end = start.copy(); end[:2] = start[:2] + e * stroke
    _air_move(SP, segs, frames, f0, f0 + 3, SP[frames.index(f0 - 1)].copy(), start, lift, "turn")
    for f in range(f0 + 4, f0 + 12):
        u = (f - (f0 + 3)) / 8.0
        pz = start + (end - start) * float(SF.smooth(u))
        SP[frames.index(f)], segs[frames.index(f)] = pz, "sweep2"
    for k, f in enumerate((f0 + 12, f0 + 13)):
        pz = end.copy(); pz[2] = press + lift * (k + 1) / 2.0
        SP[frames.index(f)], segs[frames.index(f)] = pz, "turn"
    return dict(am_deg=math.degrees(am), foot=foot, span_t=float(qt.max() - qt.min()), stroke=stroke)


def sculpt_foot(az_station):
    """the castle's foot radius at a station azimuth"""
    hm = SF.S.HMap(0) if hasattr(SF, "S") else None
    import sand_sim as S_
    return S_.HMap(0).foot_radius(az_station, 0.002)


def plan_push(SP, segs, X, f0=159, lift=0.04, push_len=20, frac=1.0, air=6):
    """from where the grains lie: the blade comes down on the castle's side of ALL of them, square to the line from
    their middle to the mouth point on the lip, and pushes along it.  f0..f0+6 in the air (turn + straight down),
    then the push over push_len frames."""
    frames = list(SF.FRAMES)
    hw = SF.HEAD_W / 2
    press = SF.ZF - 0.004
    G = X[X[:, 2] < SF.ZF + 0.08, :2]
    H = G.mean(0)
    mx, my = SF.to_station(np.array([SF.MOUTH_X]), np.array([float(SF.edge_at(SF.MOUTH_X))]))
    M = np.array([mx[0], my[0]])
    d = (M - H) / np.linalg.norm(M - H)
    a = np.array([d[1], -d[0]])
    if a[0] < 0:
        a = -a
    q = (G - H) @ a; sd = (G - H) @ d
    qc = 0.5 * (q.min() + q.max())
    c0 = H + qc * a + (sd.min() - hw - 0.004) * d
    yaw = math.atan2(a[1], a[0])
    tilt = SP[frames.index(146)][4]
    push0 = np.array([c0[0], c0[1], press, yaw, tilt])
    _air_move(SP, segs, frames, f0, f0 + air, SP[frames.index(f0 - 1)].copy(), push0, lift, "turn")
    segs[frames.index(f0 + air)] = "push"
    end = M + 0.06 * d
    L = float((end - c0) @ d) * frac
    fs = f0 + air
    for f in range(fs + 1, len(frames) + frames[0]):
        if f not in frames:
            break
        u = min((f - fs) / float(push_len), 1.0)
        pz = push0.copy(); pz[:2] = c0 + d * L * float(SF.smooth(u))
        SP[frames.index(f)], segs[frames.index(f)] = pz, "push"
    return dict(H=H.round(3).tolist(), d=d.round(3).tolist(), span=float(q.max() - q.min()), L=L, land=fs,
                end=fs + push_len)


def resume_sweep3(base_p1, tag_out, outdir, sub=20, a1=-58.0, log=_log, g_sweep=35.0, fold=None, frac1=0.55,
                  fracs=None):
    """arc (f121-146) -> [a second stroke as PLAN, f147-160] -> push 1 to frac1 of the way, planned from where the
    grains lie -> lifted, re-landed behind ALL grains (the band push 1 left lies along the push: it is swept up
    lengthwise) -> push 2 to the lip, planned again from where the grains lie"""
    d1 = np.load(base_p1 + ".npz", allow_pickle=True)
    frames = list(SF.FRAMES)
    A = np.frombuffer(open(base_p1 + ".pc2", "rb").read()[32:], "<f4").reshape(len(frames), -1, 3)
    out = A.copy()
    r = float(d1["r"][0]); n = A.shape[1]
    i120 = frames.index(120)
    x = A[i120].astype(float).copy()
    v = (A[i120].astype(float) - A[i120 - 1].astype(float)) * SF.FPS
    st = dict(x=x, v=v, asleep=np.linalg.norm(v, axis=1) < V_SLEEP, calm=np.zeros(n, np.int32))
    ar = SF.ARC_R
    SF.ARC_R = (ar[0], ar[1], ar[2], math.radians(a1) - SF.PHI)
    poses, segs = brush_path()
    SF.ARC_R = ar
    SP = station_poses(poses)
    SP[:i120] = np.array(d1["brush"], float)[:i120]
    segs = list(segs)
    run_frames(st, SP, segs, 121, 146, r, sub=sub, log=log, out=out, g=g_sweep)
    f_next = 147
    if fold is not None:
        if fold == "in":
            gi = plan_gather(SP, segs, st["x"], keep_in=PLAN["keep_in"])
            for f in (157, 158, 159, 160):
                SP[frames.index(f)] = SP[frames.index(158)]
        else:
            gi = plan_out(SP, segs, st["x"], stroke=PLAN["stroke"], back_in=PLAN["back_in"])
        log(f"[grains] second stroke {fold}: {gi}")
        run_frames(st, SP, segs, 147, 160, r, sub=sub, log=log, out=out, g=g_sweep, freeze_at_lip=False)
        f_next = 161
    fracs = fracs or [frac1, 1.0]
    lens = [10] + [8] * (len(fracs) - 2) + [14 if len(fracs) == 2 else 10]
    plans = []
    f0 = f_next
    cut = None
    for k, fk in enumerate(fracs):
        last = k == len(fracs) - 1
        pk = plan_push(SP, segs, st["x"], f0=f0, push_len=lens[k], frac=fk, air=(6 if k == 0 else 5))
        plans.append(pk)
        log(f"[grains] push {k + 1} plan from f{f0 - 1}: {pk}")
        if last:
            cut = run_frames(st, SP, segs, f0, 215, r, sub=sub, log=log, out=out, g=g_sweep)
        else:
            run_frames(st, SP, segs, f0, pk["end"], r, sub=sub, log=log, out=out, g=g_sweep, freeze_at_lip=False)
            f0 = pk["end"] + 1
    p1i, p2i = plans[0], plans[-1]
    i_end = frames.index(215)
    for fi in range(i_end + 1, len(frames)):
        out[fi] = out[i_end]; SP[fi] = SP[i_end]
    o = dict(out=out, r=r, tb=d1["t_birth"].astype(float), born_frame=d1["birth"].astype(int), n=n, poses=SP,
             segs=segs, frames=SF.FRAMES, cut=cut)
    return o, dict(push1=p1i, push2=p2i)


def resume_sweep2(base_p1, tag_out, outdir, sub=20, a1=-58.0, log=_log, g_sweep=35.0):
    """p2 with the gathering stroke: arc (f121-146) -> gather planned from the f146 grains (f147-158) -> the push
    planned from the f158 grains (turn f159-165, push from f166)."""
    d1 = np.load(base_p1 + ".npz", allow_pickle=True)
    frames = list(SF.FRAMES)
    A = np.frombuffer(open(base_p1 + ".pc2", "rb").read()[32:], "<f4").reshape(len(frames), -1, 3)
    out = A.copy()
    r = float(d1["r"][0]); n = A.shape[1]
    i120 = frames.index(120)
    x = A[i120].astype(float).copy()
    v = (A[i120].astype(float) - A[i120 - 1].astype(float)) * SF.FPS
    st = dict(x=x, v=v, asleep=np.linalg.norm(v, axis=1) < V_SLEEP, calm=np.zeros(n, np.int32))
    ar = SF.ARC_R
    SF.ARC_R = (ar[0], ar[1], ar[2], math.radians(a1) - SF.PHI)
    poses, segs = brush_path()
    SF.ARC_R = ar
    SP = station_poses(poses)
    SP[:i120] = np.array(d1["brush"], float)[:i120]
    segs = list(segs)
    run_frames(st, SP, segs, 121, 146, r, sub=sub, log=log, out=out, g=g_sweep)
    if PLAN["kind"] == "in":
        gi = plan_gather(SP, segs, st["x"], keep_in=PLAN["keep_in"])
        for f in (157, 158, 159, 160):                   # hold lifted until the push's turn begins
            SP[list(SF.FRAMES).index(f)] = SP[list(SF.FRAMES).index(158)]
    else:
        gi = plan_out(SP, segs, st["x"], stroke=PLAN["stroke"], back_in=PLAN["back_in"])
    log(f"[grains] second stroke ({PLAN}) plan from f146: {gi}")
    run_frames(st, SP, segs, 147, 160, r, sub=sub, log=log, out=out, g=g_sweep, freeze_at_lip=False)
    pi = plan_push(SP, segs, st["x"], f0=161)
    log(f"[grains] push plan from f160: {pi}")
    cut = run_frames(st, SP, segs, 161, 215, r, sub=sub, log=log, out=out, g=g_sweep)
    i_end = frames.index(215)
    for fi in range(i_end + 1, len(frames)):
        out[fi] = out[i_end]; SP[fi] = SP[i_end]
    o = dict(out=out, r=r, tb=d1["t_birth"].astype(float), born_frame=d1["birth"].astype(int), n=n, poses=SP,
             segs=segs, frames=SF.FRAMES, cut=cut)
    return o, dict(gather=gi, push=pi)


def resume_sweep(base_p1, tag_out, outdir, sub=20, a1=-58.0, log=_log, g_sweep=G_EFF):
    """p2: from p1's own rest state at f120 (frames before f120 byte-identical to p1), the arc to a1, then the push
    planned from where the grains lie at the arc's end (sweep_path)."""
    d1 = np.load(base_p1 + ".npz", allow_pickle=True)
    frames = list(SF.FRAMES)
    A = np.frombuffer(open(base_p1 + ".pc2", "rb").read()[32:], "<f4").reshape(len(frames), -1, 3)
    out = A.copy()
    r = float(d1["r"][0])
    n = A.shape[1]
    i120 = frames.index(120)
    x = A[i120].astype(float).copy()
    v = (A[i120].astype(float) - A[i120 - 1].astype(float)) * SF.FPS
    st = dict(x=x, v=v, asleep=np.linalg.norm(v, axis=1) < V_SLEEP, calm=np.zeros(n, np.int32))
    # the arc ends at a1 (station deg): sand_field's ARC_R is in the pour frame
    ar = SF.ARC_R
    SF.ARC_R = (ar[0], ar[1], ar[2], math.radians(a1) - SF.PHI)
    poses, segs = brush_path()
    SF.ARC_R = ar
    SP = station_poses(poses)
    SP[:i120] = np.array(d1["brush"], float)[:i120]          # frames before f120 exactly as in p1
    segs = list(segs)
    cut = run_frames(st, SP, segs, 121, 146, r, sub=sub, log=log, out=out, g=g_sweep)
    SP, segs, info = sweep_path(SP, segs, st["x"])
    log(f"[grains] push plan from f146: {info}")
    cut = run_frames(st, SP, segs, 147, 200, r, sub=sub, log=log, out=out, g=g_sweep)
    i200 = frames.index(200)
    for fi in range(i200 + 1, len(frames)):              # after the solve everything holds as at its end
        out[fi] = out[i200]
        SP[fi] = SP[i200]
    o = dict(out=out, r=r, tb=d1["t_birth"].astype(float), born_frame=d1["birth"].astype(int), n=n, poses=SP,
             segs=segs, frames=SF.FRAMES, cut=cut)
    return o, info


ENGULF_FRAMES = 2          # hybrid: a grain carried at the bristles' face this many frames goes under the body
FRONT_ALONG = 0.05         # hybrid: the heap's moving front: within the blade's span + this along it (the castle)
FRONT_ALONG_K = {0: 0.05, 1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0}   # stations 1-4: within the span only (beyond the inner end
# lies the strip between the blade and an oblique foot that the bulldozer never passes: sand put there stays)
FRONT_AHEAD = 0.10         # ... and within this of the blade's middle line, beyond its half width
FLEX_IN = {0: 0.0, 1: 0.06, 2: 0.04, 3: 0.04, 4: 0.04}
SPLAY_NEAR = 0.10         # the tips splay only while the foot lies within this beyond the head's inner end
SPLAY_RATE = 0.012        # ... easing in and out by at most this a frame
PULL_IN = {0: 0.004, 1: 0.020, 2: 0.004, 3: 0.004, 4: 0.004}   # how far inside the span the splayed tips put what they
# take (the star: 0.02, clear of the 0.012 its blade end lies inside the hull, which is closed to the body)   # hybrid: at the blade's INNER end the bristle tips splay
# this far on into an open hollow of the foot (the fluted dome's flutes, the pyramid's and turtle's re-entrant foot),
# taking the grains there; never into the sculpture (and not on the star, whose hull is closed to the body)
STRICT = False             # hybrid: a grain goes under only where the body covers its LAST DRAWN place (the lead's
                           # rule: never into the bristles); the bristles carry a grain just ahead of where the
                           # face will be next frame


def hybrid(base_p1, tag, outdir=None, inner=-0.012, f_start=121, log=_log, share_n=None):
    """Revision 3, the director's line of 09:15: THE GRAINS ARE REAL UNTIL THE HEAP TAKES THEM.  Up to f_start - 1 the
    grains are p1's exactly (fall, bounce, spread, rest).  From f_start the swept sand is ONE BODY, the delivered height
    field (sand_field: bulldozed heap at repose, push, lip, curtain, fill, strike), which starts EMPTY and grows only by
    engulfing grains: a grain stays a grain where it lies until the bristles reach it (it is carried at their face for
    ENGULF_FRAMES frames) or the body's surface covers it; then it goes under and the body gains exactly its share of
    the loose stock (the cast x BULK / N).  The brush: the delivered path with the arc's inner end `inner` off (into)
    the foot so the bristles sweep the corner where grains lie.  Writes sandg_0_<tag> (grains, with each grain's
    engulf frame as tdie) and sandf_0_<tag> (the body, delivered format, with the curtain and the front points)."""
    d1 = np.load(base_p1 + ".npz", allow_pickle=True)
    frames = list(SF.FRAMES)
    A = np.frombuffer(open(base_p1 + ".pc2", "rb").read()[32:], "<f4").reshape(len(frames), -1, 3)
    n = A.shape[1]
    r = float(d1["r"][0])
    tbeg = d1["tbeg"].astype(int)
    rng = np.random.default_rng(1234)
    field = SF.Field()
    g = SF.next_cup(STATION)
    v_cast = g.cav_volume
    v_loose = SF.BULK * v_cast
    # stations 1-4: a grain that comes to rest ON the sculpture (the pyramid's steps) stays there and is never taken in,
    # so the stock is shared among the grains that reach the floor (the castle: all of them, as before)
    import sand_sim as S_
    hm_ = S_.HMap(STATION)
    Pend = A[-1].astype(float)
    h_under = hm_.sample(Pend[:, 0] - C.SCULPT_POS[0], Pend[:, 1] - C.SCULPT_POS[1])
    # kept by the sculpture: resting raised on it (talus), or (a few the fall's collider let in) hidden inside it
    on_sc = (h_under > 0.002) & ((Pend[:, 2] - SF.ZF > 0.012) | (h_under > Pend[:, 2] - SF.ZF + 0.002))
    n_floor = int(n - on_sc.sum()) if STATION else n
    if share_n:
        n_floor = int(share_n)            # (second pass: exactly the grains the first pass's body took)
    share = v_loose / n_floor
    log(f"[hybrid] station {STATION}: {n} grains, {int(on_sc.sum())} rest on the sculpture at the fall's end; "
        f"the stock is shared among {n_floor}")
    sources = SF.make_sources(rng, field, v_loose)
    poses, seg = brush_path(inner=INNER.get(STATION, inner), turn_lift=0.0)   # pour frame: the delivered path
    NFR, NY, NX = len(frames), SF.NY, SF.NX
    H = np.zeros((NFR, NY, NX), np.float32)
    rec = dict(vol_field=np.zeros(NFR), vol_shed_cum=np.zeros(NFR), vol_air_trickle=np.zeros(NFR),
               vol_air_curtain=np.zeros(NFR), vol_poured_cum=np.zeros(NFR), vol_cup_packed=np.zeros(NFR),
               vol_mound_loose=np.zeros(NFR), fill_d=np.zeros(NFR), land_xy=np.full((NFR, 2), np.nan),
               vol_lip=np.zeros(NFR))
    curtain_events, front_events, curtain_air = [], [], []
    shed_cum = poured = released = 0.0
    level_z = g.level
    hold_frac = 0.92
    out = A.copy()
    gx = A[frames.index(f_start - 1)].astype(float).copy()       # the grains at rest (station)
    alive = tbeg <= f_start - 1
    # the few grains still falling or sliding at the handover (p1: 18 at f120, most still on the castle's wall) go on
    # exactly as p1 has them (the arc is the same in both) until they come to rest or the bristles take them
    late = np.linalg.norm(A[frames.index(f_start - 1)].astype(float) - A[frames.index(f_start - 2)].astype(float),
                          axis=1) > 1e-4
    log(f"[hybrid] still moving at the handover: {int(late.sum())} grains, they follow p1 until they rest")
    mv_ = [float(np.abs(A[i_].astype(float) - A[i_ - 1].astype(float)).max()) for i_ in range(1, len(frames))]
    i_fall_end = max(i_ for i_, m_ in zip(range(1, len(frames)), mv_) if m_ > 0)
    vz_late = (A[i_fall_end, :, 2].astype(float) - A[i_fall_end - 1, :, 2].astype(float)) * SF.FPS
    # stations 1-4: a late grain still in the air at the handover (coming down a dome's lower wall) drops from there;
    # it lands before the bristles come, never on swept floor afterwards
    late_air = np.zeros(n, bool)
    if STATION:
        Ph = A[frames.index(f_start - 1)].astype(float)
        under_h = np.maximum(SF.ZF, SF.ZF + hm_.sample(Ph[:, 0] - C.SCULPT_POS[0], Ph[:, 1] - C.SCULPT_POS[1])) + r
        air_ = late & (Ph[:, 2] - under_h > 0.003)
        vz_late = np.where(air_, (A[frames.index(f_start - 1), :, 2].astype(float)
                                  - A[frames.index(f_start - 2), :, 2].astype(float)) * SF.FPS, vz_late)
        late_follow = late & ~air_
        log(f"[hybrid] late grains in the air at the handover: {int(air_.sum())} drop from there; "
            f"{int(late_follow.sum())} on the floor follow their fall until they rest")
        late_air = air_
    engulf = np.full(n, 10 ** 9, np.int64)
    why = np.zeros(n, np.int8)                                    # 1 carried by the bristles, 2 covered by the body
    carried = np.zeros(n, np.int16)
    hl, hw = SF.HEAD_L / 2, SF.HEAD_W / 2
    SUB = SF.SUB
    # the sculpture's foot radius by azimuth (station), for grains the bristles would carry INTO it (where the blade's
    # inner end overlaps the sculpture the bristles bend; a grain there is pushed out to the foot, onto the floor)
    az_tab = np.linspace(-math.pi, math.pi, 1441)
    foot_tab = np.array([hm_.foot_radius(float(a_), 0.002) for a_ in az_tab])
    prev_pose = poses[frames.index(f_start - 1)].copy()
    fill0 = (SF.ZF - g.level) * C.SCALE
    splay = np.zeros(len(frames)); splay_end = np.zeros(len(frames)); splay_prev = 0.0
    for ni, f in enumerate(frames):
        if f < f_start:
            rec["fill_d"][ni] = fill0
            continue
        s = f / SF.FPS
        touched_frame = np.zeros(n, bool)
        # the bristle tips' splay at the inner end this frame: how far open floor runs on beyond the end along the
        # blade's axis (centre line), up to FLEX_IN; 0 off the floor
        # (the director 11:02: ONLY where the tips sweep the sculpture's foot: full while the foot lies within the cap
        # beyond that end, easing out to none at 0.1; never more than 0.012 of change a frame; straight over open floor)
        target = 0.0
        pzf = poses[ni]
        s_inf = 1.0
        if FLEX_IN[STATION] > 0 and pzf[2] < SF.ZF + 0.02:
            axf = np.array([math.cos(pzf[3]), math.sin(pzf[3])])
            s_inf = -1.0 if ((SF.CX - pzf[0]) * axf[0] + (SF.CY - pzf[1]) * axf[1]) < 0 else 1.0
            d_foot = None
            for d_ in np.arange(0.002, SPLAY_NEAR + 1e-9, 0.002):
                hit_ = False
                for lat_ in (-hw, -0.5 * hw, 0.0, 0.5 * hw, hw):      # across the head's width
                    ex = pzf[0] + axf[0] * s_inf * (hl + d_) - axf[1] * lat_
                    ey = pzf[1] + axf[1] * s_inf * (hl + d_) + axf[0] * lat_
                    sx1, sy1 = SF.to_station(np.array([ex]), np.array([ey]))
                    if float(hm_.sample(sx1 - C.SCULPT_POS[0], sy1 - C.SCULPT_POS[1])[0]) > 0.002:
                        hit_ = True
                        break
                if hit_:
                    d_foot = float(d_)
                    break
            if d_foot is not None:
                w_ = float(SF.smooth((SPLAY_NEAR - d_foot) / max(SPLAY_NEAR - FLEX_IN[STATION], 1e-6)))
                target = FLEX_IN[STATION] * w_
        splay_now = float(np.clip(target, splay_prev - SPLAY_RATE, splay_prev + SPLAY_RATE)) if f > f_start else target
        splay_prev = splay_now
        splay[ni], splay_end[ni] = splay_now, s_inf
        if late.any():
            lt = late & alive
            kf = LATE_SPEED_SIDE.get(STATION, 1) if SF.SIDE else 1
            if kf > 1:
                # side (29 Nov): the faster arc reaches a dome's pile ~6 frames sooner than the 16:9's; the grains still
                # sliding down the dome at the handover replay the rest of their own fall kf x faster, so they lie
                # still before the bristles come (else they land on swept floor and stay there)
                i0_ = frames.index(f_start - 1)
                ne_ = min(i0_ + (ni - i0_) * kf, i_fall_end)
                fol = lt & ~late_air
                if fol.any():
                    gx[fol] = A[ne_][fol].astype(float)
                    rested = np.linalg.norm(A[i_fall_end].astype(float) - A[ne_].astype(float), axis=1) < 1e-5
                    late &= ~(rested & fol)
            else:
                fol = lt & ~late_air if ni <= i_fall_end else np.zeros(n, bool)
            if kf == 1 and fol.any():
                gx[fol] = A[ni][fol].astype(float)
                rested = np.linalg.norm(A[ni].astype(float) - A[ni - 1].astype(float), axis=1) < 1e-5
                late &= ~(rested & fol)
            drop_ = lt & ~fol
            if drop_.any():
                # in the air at the handover (stations 1-4), or past the fall's last solved frame: straight down (G_EFF)
                # onto the floor or the sculpture under it, then it lies there
                il = np.nonzero(drop_)[0]
                vz_late[il] -= G_EFF / SF.FPS
                gx[il, 2] += vz_late[il] / SF.FPS
                under = np.maximum(SF.ZF, SF.ZF + hm_.sample(gx[il, 0] - C.SCULPT_POS[0], gx[il, 1] - C.SCULPT_POS[1])) + r
                down = gx[il, 2] <= under
                gx[il[down], 2] = under[down]
                late[il[down]] = False
        for sub in range(SUB):
            ss = s + sub / (SF.FPS * SUB)
            dt = 1.0 / (SF.FPS * SUB)
            p = poses[ni] if sub == SUB - 1 else prev_pose + (poses[ni] - prev_pose) * ((sub + 1) / SUB)
            p = p.copy()
            p[3] = SF.ang_lerp(prev_pose[3], poses[ni][3], (sub + 1) / SUB)
            p0 = prev_sub if sub else prev_pose
            sg = seg[ni]
            if sg != "push":
                field.blocked = None
            if sg in ("sweep1", "sweep2", "turn", "push"):
                SF.blade_bulldoze(field, p0, p, 1.0, front_events, rng, ss,
                                  end_reach=0.30 if (sg == "push" or (CARRY is not None and CARRY[ni])) else 0.14)
                # the grains the bristles reach: carried at the face (out to the side they were on)
                if p[2] < SF.ZF + 0.02 and alive.any():
                    ia = np.nonzero(alive)[0]
                    qx, qy = SF.to_pour(gx[ia, 0], gx[ia, 1])
                    ax1 = np.array([math.cos(p[3]), math.sin(p[3])]); nm1 = np.array([-ax1[1], ax1[0]])
                    ax0 = np.array([math.cos(p0[3]), math.sin(p0[3])]); nm0 = np.array([-ax0[1], ax0[0]])
                    al = (qx - p[0]) * ax1[0] + (qy - p[1]) * ax1[1]
                    ac = (qx - p[0]) * nm1[0] + (qy - p[1]) * nm1[1]
                    ins = (np.abs(al) < hl + r) & (np.abs(ac) < hw + r) & (gx[ia, 2] - r < SF.ZF + BRUSH_H)
                    fl_ = FLEX_IN[STATION]
                    if fl_ > 0:
                        # the inner end: the one nearer the sculpture's centre (pour frame)
                        s_in = -1.0 if ((SF.CX - p[0]) * ax1[0] + (SF.CY - p[1]) * ax1[1]) < 0 else 1.0
                        tip = (al * s_in > hl) & (al * s_in < hl + min(fl_, splay_now)) & (np.abs(ac) < hw + r) & \
                              (gx[ia, 2] - r < SF.ZF + BRUSH_H) & \
                              (hm_.sample(gx[ia, 0] - C.SCULPT_POS[0], gx[ia, 1] - C.SCULPT_POS[1]) <= 0.002)
                        if tip.any():
                            # ... and the floor between the head's end and the grain is open (no rib in the way)
                            it_ = np.nonzero(tip)[0]
                            mid_al = s_in * 0.5 * (hl + np.abs(al[it_]))
                            mx_ = p[0] + mid_al * ax1[0] + ac[it_] * nm1[0]
                            my_ = p[1] + mid_al * ax1[1] + ac[it_] * nm1[1]
                            msx, msy = SF.to_station(mx_, my_)
                            blocked_ = hm_.sample(msx - C.SCULPT_POS[0], msy - C.SCULPT_POS[1]) > 0.002
                            tip[it_[blocked_]] = False
                        ins = ins | tip
                        # the splayed tips sweep what they take INTO the blade's span (into the bulldozer's path)
                        al = np.where(tip, s_in * (hl - PULL_IN[STATION]), al)
                    if ins.any():
                        ac0 = (qx[ins] - p0[0]) * nm0[0] + (qy[ins] - p0[1]) * nm0[1]
                        mv = np.array(p[:2]) - np.array(p0[:2])
                        side_mv = 1.0 if float(mv @ nm1) >= 0 else -1.0
                        side = np.where(np.abs(ac0) >= hw, np.sign(ac0), side_mv)
                        if STRICT:
                            # ahead of the face by this point's own advance over a frame (the arc turns about the
                            # castle: the outer end moves faster), so next frame the face just reaches it
                            b1x = p[0] + al[ins] * ax1[0]; b1y = p[1] + al[ins] * ax1[1]
                            b0x = p0[0] + al[ins] * ax0[0]; b0y = p0[1] + al[ins] * ax0[1]
                            adv = np.abs((b1x - b0x) * nm1[0] + (b1y - b0y) * nm1[1]) * SUB
                            acn = side * (hw + r + 1.3 * adv + 0.002 + rng.uniform(0.0, 0.004, int(ins.sum())))
                        else:
                            acn = side * (hw + r + rng.uniform(0.0, 0.004, int(ins.sum())))
                        nqx = p[0] + al[ins] * ax1[0] + acn * nm1[0]
                        nqy = p[1] + al[ins] * ax1[1] + acn * nm1[1]
                        if SF.SIDE and sg == "sweep1":
                            # side (29 Nov 18:12): the arc is ~1.8x the 16:9's speed and its own advance put a grain
                            # ahead of the radial face further OUT each substep, past the blade's end, where the push
                            # misses it: ahead of the face it keeps its distance from the sculpture's centre
                            r_o = np.hypot(qx[ins] - SF.CX, qy[ins] - SF.CY)
                            r_n = np.hypot(nqx - SF.CX, nqy - SF.CY)
                            k_r = np.minimum(1.0, r_o / np.maximum(r_n, 1e-12))
                            nqx = SF.CX + (nqx - SF.CX) * k_r
                            nqy = SF.CY + (nqy - SF.CY) * k_r
                        sx_, sy_ = SF.to_station(nqx, nqy)
                        hin = hm_.sample(sx_ - C.SCULPT_POS[0], sy_ - C.SCULPT_POS[1]) > 0.002
                        if hin.any():
                            a_in = np.arctan2(sy_[hin] - C.SCULPT_POS[1], sx_[hin] - C.SCULPT_POS[0])
                            rf = np.interp(a_in, az_tab, foot_tab) + r + 0.001
                            sx_[hin] = C.SCULPT_POS[0] + rf * np.cos(a_in)
                            sy_[hin] = C.SCULPT_POS[1] + rf * np.sin(a_in)
                        sel = ia[ins]
                        gx[sel, 0], gx[sel, 1] = sx_, sy_
                        gx[sel, 2] = SF.ZF + r
                        touched_frame[sel] = True
            prev_sub = p
            past_v = field.release_capped(ss + dt, released, v_loose)
            if past_v > 0:
                jj, ii = np.nonzero((field.h > 0) & field.past)
                w = field.h[jj, ii]
                mx = float((field.X[jj, ii] * w).sum() / max(w.sum(), 1e-12))
                field.h = np.where(field.past, 0.0, field.h)
                released += past_v
                curtain_air.append((ss + math.sqrt(2 * 0.06 / 6.0), mx, SF.EDGE_Y, past_v))
                curtain_events.append((ss, mx, past_v))
            keep = []
            for (tl, x_, y_, dv) in curtain_air:
                if tl <= ss:
                    poured += dv
                else:
                    keep.append((tl, x_, y_, dv))
            curtain_air = keep
            if CLEAN[STATION] and sg in ("sweep1", "sweep2", "turn", "push") and p[2] < SF.ZF + 0.02:
                ax_c = np.array([math.cos(p[3]), math.sin(p[3])])
                s_c = -1.0 if ((SF.CX - p[0]) * ax_c[0] + (SF.CY - p[1]) * ax_c[1]) < 0 else 1.0
                _sweep_clean(field, p, p0, s_c, splay_now)
            if BLADE_WALL[STATION] and getattr(field, "blocked", None) is not None:
                op_keep = field.open
                field.open = op_keep & ~field.blocked
                field.relax(2)
                field.open = op_keep
            else:
                field.relax(2)
            if ss >= C.EV["push"][0]:
                field.apply_cap(3)
        carried = np.where(touched_frame & alive, carried + 1, carried)
        late &= ~touched_frame
        if CLEAN[STATION] and seg[ni] == "push" and poses[ni][2] < SF.ZF + 0.02:
            # the end tufts drag along the skin the heap's flanks leave behind the face (thinner than a tenth of a
            # grain): it joins the heap at the face's middle (the delivered push leaves a skin <= 0.00002; at the
            # pyramid it reached 0.00009 beside the lane near the sculpture)
            pq = poses[ni]
            axq = np.array([math.cos(pq[3]), math.sin(pq[3])]); nmq = np.array([-axq[1], axq[0]])
            mvq = np.array(pq[:2]) - np.array(poses[ni - 1][:2])
            sdq = 1.0 if float(mvq @ nmq) >= 0 else -1.0
            acq = (field.X - pq[0]) * nmq[0] + (field.Y - pq[1]) * nmq[1]
            skin = (acq * sdq < -hw) & (field.h > 0) & (field.h < (SKIN_H_SIDE[STATION] if SF.SIDE else SKIN_H)) & field.open
            if skin.any():
                vsk = float(field.h[skin].sum())
                field.h[skin] = 0.0
                jf, if_ = field.ij(pq[0] + sdq * (hw + SF.DX) * nmq[0], pq[1] + sdq * (hw + SF.DX) * nmq[1])
                field.h[jf, if_] += vsk
        field.relax_box()
        field.apply_cap(80, forward=False)
        field.relax_box(allow_past=True)
        past_v = field.release_capped((f + 1) / SF.FPS, released, v_loose)
        if past_v > 0:
            jj, ii = np.nonzero((field.h > 0) & field.past)
            w = field.h[jj, ii]
            mx = float((field.X[jj, ii] * w).sum() / max(w.sum(), 1e-12))
            field.h = np.where(field.past, 0.0, field.h)
            released += past_v
            se = (f + 1) / SF.FPS
            curtain_air.append((se + math.sqrt(2 * 0.06 / 6.0), mx, SF.EDGE_Y, past_v))
            curtain_events.append((se, mx, past_v))
        if SF.LOOSE_LIP and released > 0:
            # (as delivered, stations 2-4) one more settle at repose and the brink rule again
            field.relax_box(allow_past=False)
            field.lip_repose()
        # -- the engulf, at the frame's end against the surface that is drawn on it: a grain goes under only where
        # the body (with the shares of the grains going under there with it) stands >= its top + one radius, and
        # only near the bristles (the heap's moving front); carried grains after ENGULF_FRAMES frames at the face
        pz = poses[ni]
        keep_f = None
        if alive.any() and pz[2] < SF.ZF + 0.02 and seg[ni] in ("sweep1", "sweep2", "turn", "push"):
            front_along = FRONT_ALONG_K[STATION]
            ia = np.nonzero(alive)[0]
            gl = out[ni - 1][ia].astype(float) if STRICT else gx[ia]       # the place it was last drawn
            qx, qy = SF.to_pour(gl[:, 0], gl[:, 1])
            ax1 = np.array([math.cos(pz[3]), math.sin(pz[3])]); nm1 = np.array([-ax1[1], ax1[0]])
            al = (qx - pz[0]) * ax1[0] + (qy - pz[1]) * ax1[1]
            ac = (qx - pz[0]) * nm1[0] + (qy - pz[1]) * nm1[1]
            near = (np.abs(al) < hl + front_along) & (np.abs(ac) < hw + FRONT_AHEAD)
            jj, ii = field.ij(qx, qy)
            okcell = field.open[jj, ii] & ~field.past[jj, ii]
            if STRICT:
                okcell &= ~((np.abs(al) < hl + r) & (np.abs(ac) < hw + r))      # never where the bristles stand now
            need = gl[:, 2] - SF.ZF + 2 * r
            cand = near & okcell & ((carried[ia] >= ENGULF_FRAMES) | (field.h[jj, ii] >= need))
            if SF.SIDE:
                # side (29 Nov 18:25): never behind the blade's back edge within its span (the bristles carried every
                # grain they passed over; one taken in there pinned a crumb of body behind the fast arc)
                mvf = np.array(pz[:2]) - np.array(prev_pose[:2])
                sdf = 1.0 if float(mvf @ nm1) >= 0 else -1.0
                cand &= ~((np.abs(al) < hl) & (ac * sdf < -hw))
            if cand.any():
                cell = jj[cand].astype(np.int64) * SF.NX + ii[cand]
                cnt = np.bincount(cell, minlength=SF.NX * SF.NY)
                gain = cnt[cell] * share / (SF.DX * SF.DX)
                ok = (field.h[jj[cand], ii[cand]] + gain) >= need[cand]
                cj, ci, cn = jj[cand], ii[cand], need[cand]
                h_snap = field.h.copy()
                for _it in range(8):
                    # deposit the accepted shares, settle to repose (no columns), and keep only the grains the settled
                    # surface still covers; repeat with those until none drops out
                    field.h = h_snap.copy()
                    if ok.any():
                        np.add.at(field.h, (cj[ok], ci[ok]), share / (SF.DX * SF.DX))
                        field.relax_box(max_iter=2000, tol=5e-6, allow_past=False)
                    still = ok & (field.h[cj, ci] >= cn)
                    if (still == ok).all():
                        break
                    ok = still
                else:
                    field.h = h_snap.copy()
                    if ok.any():
                        np.add.at(field.h, (cj[ok], ci[ok]), share / (SF.DX * SF.DX))
                        field.relax_box(max_iter=2000, tol=5e-6, allow_past=False)
                    log(f"[hybrid] f{f}: settle loop did not close; {int((ok & (field.h[cj, ci] < cn)).sum())} short")
                sel = ia[cand][ok]
                if SF.SIDE and len(sel):
                    keep_f = np.zeros(field.h.shape, bool)
                    keep_f[cj[ok], ci[ok]] = True
                    from scipy import ndimage as _nd
                    keep_f = _nd.binary_dilation(keep_f, np.ones((3, 3), bool))
                if len(sel):
                    engulf[sel] = f
                    why[sel] = np.where(carried[sel] >= ENGULF_FRAMES, 1, 2)
                    alive[sel] = False
                    shed_cum += share * len(sel)
        if SF.SIDE and poses[ni][2] < SF.ZF + 0.02 and seg[ni] in ("sweep1", "sweep2", "turn", "push"):
            _band_clean(field, poses[ni], prev_pose, keep=keep_f)
        prev_pose = poses[ni].copy()
        packed = poured / SF.BULK
        la, lb = SF.STRIKE
        if s < la:
            packed_shown = min(packed, hold_frac * v_cast)
        else:
            u = float(SF.smooth((s - la) / (lb - la)))
            packed_shown = min(packed, hold_frac * v_cast + (v_cast - hold_frac * v_cast) * u)
            if u >= 1.0 and packed >= 0.999 * v_cast:
                packed_shown = v_cast
        level_z = max(level_z, g.level_for(packed_shown))
        rec["vol_cup_packed"][ni] = packed_shown
        rec["vol_mound_loose"][ni] = max(0.0, poured - packed_shown * SF.BULK)
        rec["fill_d"][ni] = (SF.ZF - level_z) * C.SCALE
        lipv = float((field.h * field.past).sum() * SF.DX * SF.DX)
        rec["vol_field"][ni] = field.volume() - lipv
        rec["vol_lip"][ni] = lipv
        rec["vol_shed_cum"][ni] = shed_cum
        rec["vol_air_curtain"][ni] = sum(a_[3] for a_ in curtain_air)
        rec["vol_poured_cum"][ni] = poured
        H[ni] = np.where(field.past, 0.0, field.h).astype(np.float32)
        out[ni] = gx.astype(np.float32)
        if f % 10 == 0:
            log(f"[hybrid] f{f}: grains alive {int(alive.sum())}, engulfed {int((engulf < 10 ** 9).sum())} "
                f"(carried {int((why == 1).sum())}, covered {int((why == 2).sum())}), body {field.volume():.6f}, "
                f"poured {poured:.6f}")
    f_push = next(f_ for f_, sg_ in zip(frames, seg) if sg_ == "push" and f_ >= f_start)
    front_events = [e for e in front_events if e[0] >= f_push / SF.FPS]
    o = dict(field=field, H=H, rec=rec, poses=poses, seg=seg, sources=sources, v_cast=v_cast, v_loose=v_loose,
             parcels=np.zeros((0, 5)), trickles=[], curtain=curtain_events, front=front_events,
             n_spray=4800 + 30000, rng=rng, a_slide=SF.A_SLIDE)
    o["splay"], o["splay_end"] = splay, splay_end
    return o, dict(out=out, r=r, tbeg=tbeg, engulf=engulf, why=why, alive=alive, n=n, d1=d1, share=share)


def _engulf_into(field, x, y, vol):
    """the grain's share joins the body at its place (an open floor cell; the nearest open one if it lies on none)"""
    j, i = field.ij(x, y)
    j, i = int(j), int(i)
    if not field.open[j, i]:
        jj, ii = np.nonzero(field.open[max(j - 6, 0):j + 7, max(i - 6, 0):i + 7])
        if len(jj) == 0:
            jj, ii = np.nonzero(field.open); j0 = i0 = 0
        else:
            j0, i0 = max(j - 6, 0), max(i - 6, 0)
        k = int(np.argmin((jj + j0 - j) ** 2 + (ii + i0 - i) ** 2))
        j, i = int(jj[k] + j0), int(ii[k] + i0)
    field.h[j, i] += vol / (SF.DX * SF.DX)


def write_hybrid(o, gg, tag, outdir=None):
    """the body as sandf_0_<tag> (delivered format) and the grains as sandg_0_<tag> (tdie = the engulf frame)"""
    stream_n = SF.STREAM_N
    SF.STREAM_N = 0                                   # no stream points: the stream is the real grains
    try:
        SF.write_all(o, tag, outdir=outdir)
    finally:
        SF.STREAM_N = stream_n
    cdir = outdir or os.path.join(C.ROOT, "cache")
    # kind 1 (fine points rolling at the heap's face): drawn only while on the body (>= 2 mm of it under the point)
    # and ahead of the bristles; anywhere else under the floor, never on bare floor or behind the brush
    sbase = os.path.join(cdir, f"sandf_{STATION}_{tag}")
    raw = open(sbase + "_spray.pc2", "rb").read()
    SP_ = np.frombuffer(raw[32:], "<f4").reshape(len(SF.FRAMES), -1, 3).copy()
    kind = np.load(sbase + ".npz", allow_pickle=True)["kind"]
    k1 = np.nonzero(kind == 1)[0]
    Hh = o["H"]; hl, hw = SF.HEAD_L / 2, SF.HEAD_W / 2
    hidden = 0
    for n_, f_ in enumerate(SF.FRAMES):
        P = SP_[n_, k1].astype(float)
        vis = P[:, 2] > SF.ZF - 0.001
        if not vis.any():
            continue
        px, py = SF.to_pour(P[:, 0], P[:, 1])
        jj, ii = o["field"].ij(px, py)
        hh = Hh[n_, jj, ii]
        pz = o["poses"][n_]
        ax = np.array([math.cos(pz[3]), math.sin(pz[3])]); nm = np.array([-ax[1], ax[0]])
        al = (px - pz[0]) * ax[0] + (py - pz[1]) * ax[1]
        ac = (px - pz[0]) * nm[0] + (py - pz[1]) * nm[1]
        jb, ib = np.nonzero(Hh[n_] > 1e-4)
        if len(jb):
            w_ = Hh[n_][jb, ib]
            sd = 1.0 if float((((SF.X0 + ib * SF.DX) - pz[0]) * nm[0] + ((SF.Y0 + jb * SF.DX) - pz[1]) * nm[1]) @ w_) >= 0 else -1.0
        else:
            sd = 1.0
        ahead = (ac * sd > hw + 0.002) | (np.abs(al) > hl + 0.01) | (pz[2] > SF.ZF + 0.02)
        bad = vis & ((hh < 0.002) | ~ahead)
        SP_[n_, k1[bad], 2] = SF.ZF - 0.012
        hidden += int(bad.sum())
    SF.write_pc2(sbase + "_spray.pc2", SP_)
    # the bristle tips' splay at the blade's inner end, per frame, for the drawing: `splay` = how far (station units)
    # the inner end's tips reach on beyond the head's end along its long axis (0 = none), `splay_end` = which end, as
    # the sign of the head's local x (+1 the handle's end); only over open floor, never into the sculpture
    lay_ = layout_keys()
    if "splay" in o or lay_:
        zf_ = dict(np.load(sbase + ".npz", allow_pickle=True))
        if "splay" in o:
            zf_["splay"] = np.asarray(o["splay"], np.float32)
            zf_["splay_end"] = np.asarray(o["splay_end"], np.float32)
        zf_.update(lay_)
        np.savez_compressed(sbase + ".npz", **zf_)
    _log(f"[hybrid] kind 1: {len(k1)} points, from the push on; point-frames put under the floor (bare or behind): {hidden}")
    base = os.path.join(cdir, f"sandg_{STATION}_{tag}")
    SF.write_pc2(base + ".pc2", gg["out"].astype(np.float32))
    poses_st, _ = SF.station_outputs(o)
    d1 = gg["d1"]
    np.savez_compressed(base + ".npz", frames=SF.FRAMES, r=np.full(gg["n"], gg["r"], np.float32),
                        birth=d1["birth"], t_birth=d1["t_birth"], tbeg=gg["tbeg"].astype(np.int32),
                        tdie=gg["engulf"].astype(np.int64), engulf_frame=gg["engulf"].astype(np.int64),
                        engulf_why=gg["why"], share=np.float64(gg["share"]),
                        fill_d=o["rec"]["fill_d"].astype(np.float32), brush=poses_st.astype(np.float32),
                        seg=np.array(o["seg"]), z_floor=np.float64(SF.ZF), theta=np.float64(math.radians(THETA_DEG)),
                        grid_phi=np.float64(SF.PHI), grid_ox=np.float64(SF.OX), grid_oy=np.float64(SF.OY),
                        body=np.array(f"sandf_{STATION}_{tag}"), cut=np.int32(-1), handover=np.int32(121),
                        station=np.int32(STATION), e_floor=np.float64(E_FLOOR), floor=np.str_(FLOOR_NAME), bounce=np.str_(FLOOR_BOUNCE or "off"),
                        **layout_keys())
    return base


def layout_keys():
    """side layout: say so in every cache (station coordinates are the side layout's; the pour grid is
    station = R(grid_phi)(pour - (grid_ox, grid_oy)) as always)"""
    if not SF.SIDE:
        return {}
    return dict(layout=np.str_("side"), layout_f=np.array(C.LAYOUT_F, np.float64),
                sculpt_pos=np.array(C.SCULPT_POS, np.float64), next_mold_pos=np.array(C.NEXT_MOLD_POS, np.float64))


def write(o, tag, outdir=None):
    cdir = outdir or os.path.join(C.ROOT, "cache")
    base = os.path.join(cdir, f"sandg_{STATION}_{tag}")
    SF.write_pc2(base + ".pc2", o["out"].astype(np.float32))
    poses = np.array(o["poses"], float)
    cup = SF.next_cup(STATION)
    fill_empty = (SF.ZF - cup.level) * C.SCALE
    np.savez_compressed(base + ".npz", frames=o["frames"], r=np.full(o["n"], o["r"], np.float32),
                        birth=o["born_frame"].astype(np.int32), t_birth=o["tb"].astype(np.float32),
                        tbeg=o["born_frame"].astype(np.int32), tdie=np.full(o["n"], 10 ** 9, np.int64),
                        fill_d=np.full(len(o["frames"]), fill_empty, np.float32),
                        cut=np.int32(o["cut"] if o.get("cut") is not None else -1),
                        brush=poses.astype(np.float32), seg=np.array(o["segs"]), z_floor=np.float64(SF.ZF),
                        theta=np.float64(math.radians(THETA_DEG)), grid_phi=np.float64(SF.PHI),
                        grid_ox=np.float64(SF.OX), grid_oy=np.float64(SF.OY), station=np.int32(STATION),
                        e_floor=np.float64(E_FLOOR), floor=np.str_(FLOOR_NAME), bounce=np.str_(FLOOR_BOUNCE or "off"))
    return base


def build(seg, parent, sculpture_obj=None, next_sculpture_obj=None, next_mold_obj=None, tag=None):
    """Blender side, as sand_field.build: (a) the brush, keyed from this cache's `brush` (station coordinates),
    visible on its strokes; (b) the fill in the next mold (OPUS_fill_cut group, Level empty keyed from `fill_d`).
    The grains themselves are drawn by build.py from cache/sandg_<k>_<tag>.pc2.  No scipy here."""
    import bpy
    import brush as BR
    import sand as SD
    cdir = os.path.join(C.ROOT, "cache")
    kst = int(seg) % C.N_STATIONS
    if tag is None:
        tag = open(os.path.join(cdir, f"sandg_{kst}_latest.txt")).read().strip()
    d = np.load(os.path.join(cdir, f"sandg_{kst}_{tag}.npz"), allow_pickle=True)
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
                       lambda s_: vis.get(int(round(s_ * C.FPS)), False))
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
    print(f"[sand_grains] station {kst} (seg {seg}): brush + fill from cache sandg tag {tag}")
    return made


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--station", type=int, default=0, help="k: the sculpture, its loss spec, floor, cup and turn")
    ap.add_argument("--inner", type=float, default=None, help="--hybrid: the arc's inner end off the foot (overrides INNER[k])")
    ap.add_argument("--flex", type=float, default=None, help="--hybrid: the tips' splay (overrides FLEX_IN[k])")
    ap.add_argument("--blade-wall", type=int, default=None, help="--hybrid: 1/0 overrides BLADE_WALL[k]")
    ap.add_argument("--no-brush", action="store_true", help="the fall without the brush (to run on past the handover)")
    ap.add_argument("--birth-end", type=float, default=None, help="births end at this time, s (default BIRTH_END 2.93)")
    ap.add_argument("--v-slide", type=float, default=None, help="the domes' slide speed (overrides V_SLIDE[k])")
    ap.add_argument("--v-out", type=float, default=None, help="the release's outward speed (overrides V_OUT[k])")
    ap.add_argument("--band", type=float, default=None, help="the birth line's width, deg (overrides BAND_DEG[k])")
    ap.add_argument("--e-wall", type=float, default=None, help="the grains' restitution on the sculpture (0: as the castle)")
    ap.add_argument("--grain-r", type=float, default=None, help="the grain radius; the count follows from the cup "
                    "(N = PACK x the cast / the grain's volume); the castle's is 0.0011114798")
    ap.add_argument("--n", type=int, default=28000)
    ap.add_argument("--side-turn", choices=["back", "oneway"], default="back", help="side: the turn into the push (oneway = n5s)")
    ap.add_argument("--band-end-ow", type=float, default=None, help="(tests) side oneway: the band clean's reach past the ends")
    ap.add_argument("--side-pushm-t", type=float, default=None, help="side: when the carry reaches the lip's approach (s)")
    ap.add_argument("--pour-like", default=None, help="the release per frame follows this delivered body cache (side layout: default the 16:9's h9 / h10)")
    ap.add_argument("--bounce", nargs="?", const="full", choices=["full", "capped"], default=None,
                    help="a real floor bounce: full = e x the impact's normal speed (b1); capped = the modest one (b2)")
    ap.add_argument("--floor-table", default=None, help="read the floors from this table (default floor_table.json)")
    ap.add_argument("--frames", type=int, nargs=2, default=(37, 193))
    ap.add_argument("--sub", type=int, default=20)
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--r", type=float, default=None, help="(tests only) grain radius instead of the volume's")
    ap.add_argument("--resume", default=None, help="the sweep only, from this cache's rest state at f120 (p2)")
    ap.add_argument("--a1", type=float, default=-58.0, help="the arc's end azimuth (station deg) for --resume")
    ap.add_argument("--g-sweep", type=float, default=G_EFF, help="gravity in the sweep (the fall keeps G_EFF)")
    ap.add_argument("--gather", action="store_true", help="--resume with the second (outward) stroke (resume_sweep2)")
    ap.add_argument("--mu-zone", type=float, nargs=2, default=None, help="static, dynamic friction in the moving heap")
    ap.add_argument("--bow", type=float, default=None, help="the bristles' forward bow at the ends")
    ap.add_argument("--fold", choices=["in", "out"], default="out", help="--gather: the second stroke folds in or out")
    ap.add_argument("--keep-in", type=float, default=0.12, help="--fold in: stop this far out from the windrow's inner end")
    ap.add_argument("--fold-stroke", type=float, default=0.20, help="--fold out: the stroke's length")
    ap.add_argument("--back-in", type=float, default=0.0, help="--fold out: land this far into the foot")
    ap.add_argument("--two-pass", action="store_true", help="--resume: push in two passes, re-landed behind all grains")
    ap.add_argument("--hybrid", default=None, help="revision 3 line of 09:15: grains from this cache (p1) until the body takes them")
    ap.add_argument("--share-n", type=int, default=None, help="--hybrid: share the stock among this many grains "
                    "(a first pass's engulfed count: the cup ends flush)")
    ap.add_argument("--strict", action="store_true", help="--hybrid: go under only where the body covers the last drawn place")
    ap.add_argument("--frac1", type=float, default=0.55, help="--two-pass: how far the first push goes")
    ap.add_argument("--fracs", type=float, nargs="+", default=None, help="--two-pass: each push's share of its way")
    a = ap.parse_args()
    STATION = a.station
    SF.configure(STATION, math.radians(THETA_DEG))
    station_overrides()
    SIDE_TURN_MODE = a.side_turn
    if a.band_end_ow is not None:
        BAND_END_X_OW = a.band_end_ow
    SIDE_PUSHM_T = (SIDE_PUSHM_T_K_R4 if os.environ.get("LOOP_SIDE_F") else SIDE_PUSHM_T_K).get(STATION, SIDE_PUSHM_T)
    if a.side_pushm_t is not None:
        SIDE_PUSHM_T = a.side_pushm_t
    if SF.SIDE:
        # side layout (29 Nov): the bristles leave the floor clean where they pass (h10's rule) on every station
        CLEAN[STATION] = True
        if a.pour_like is None:
            a.pour_like = f"cache/sandf_{STATION}_{DELIVERED_169[STATION]}.npz"
    if a.pour_like:
        SF.set_pour_target(a.pour_like)
        print(f"[grains] the pour per frame follows {a.pour_like}")
    FLOOR_NAME, E_FLOOR = floor_of(STATION, a.floor_table)
    FLOOR_BOUNCE = a.bounce
    if a.e_wall is not None:
        E_WALL = a.e_wall
    BIRTH_END = BIRTH_END_K[STATION]
    if a.birth_end is not None:
        BIRTH_END = a.birth_end
    if a.v_slide is not None:
        V_SLIDE[STATION] = a.v_slide
    if a.inner is not None:
        INNER[STATION] = a.inner
    if a.flex is not None:
        FLEX_IN[STATION] = a.flex
    if a.blade_wall is not None:
        BLADE_WALL[STATION] = bool(a.blade_wall)
    if a.v_out is not None:
        V_OUT[STATION] = a.v_out
    if a.band is not None:
        BAND_DEG[STATION] = a.band
    print(f"[grains] station {STATION}: {C.SCULPTURES[STATION]} on {FLOOR_NAME} (floor_table), floor restitution {E_FLOOR}")
    if a.grain_r:
        vc_ = SF.next_cup(STATION).cav_volume
        a.n = N_BORN.get(STATION, int(round(PACK * vc_ / (4.0 / 3.0 * math.pi * a.grain_r ** 3))))
        a.r = a.grain_r if STATION in N_BORN else None
    if a.mu_zone:
        MU_S_ZONE, MU_K_ZONE = a.mu_zone
    if a.bow is not None:
        BOW = a.bow
    PLAN = dict(kind=a.fold, keep_in=a.keep_in, stroke=a.fold_stroke, back_in=a.back_in)
    if a.hybrid:
        STRICT = a.strict
        o, gg = hybrid(a.hybrid, a.tag, a.outdir, share_n=a.share_n)
        base = write_hybrid(o, gg, a.tag, a.outdir)
        left = int(gg["alive"].sum())
        print(f"[hybrid] wrote {base} and sandf_{STATION}_{a.tag}: engulfed {int((gg['engulf'] < 10 ** 9).sum())}, "
              f"still grains at the end {left}")
        raise SystemExit(0)
    if a.resume and a.two_pass:
        o, info = resume_sweep3(a.resume, a.tag, a.outdir, a.sub, a.a1, g_sweep=a.g_sweep,
                                fold=(a.fold if a.gather else None), frac1=a.frac1, fracs=a.fracs)
    elif a.resume:
        if a.gather:
            o, info = resume_sweep2(a.resume, a.tag, a.outdir, a.sub, a.a1, g_sweep=a.g_sweep)
        else:
            o, info = resume_sweep(a.resume, a.tag, a.outdir, a.sub, a.a1, g_sweep=a.g_sweep)
    else:
        o = solve(a.n, a.frames[0], a.frames[1], a.sub, r_override=a.r, brush_on=not a.no_brush)
    base = write(o, a.tag, a.outdir)
    print(f"[grains] wrote {base}.pc2/.npz: {o['n']} grains, r {o['r']:.5f}")
