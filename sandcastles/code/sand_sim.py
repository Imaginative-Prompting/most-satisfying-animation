"""The sweep's sand and brush, simulated offline.  OWNER: loop5-opus.  Pure numpy + scipy (system python3).

Everything is in a station's level units (common.py).  A "grain" is the smallest rendered piece (radius
0.0016..0.0046); a lump or crumb is a cluster of grains held rigid by shape matching, which splits into chunks and
then crumbles to free grains when the bristles (or a hard landing) hit it, so it breaks into real, uneven pieces.

Pipeline (rebuild one station = these four commands, ~3-6 min; all five can run in parallel):
  blender -b -P sand.py -- --prep                 # height maps of the five sculptures -> cache/sand_hmap_k.npz
  python3 sand_sim.py --k K --tag vN              # crumbs fall, two arcs, push, pour, flick, strike-off (2 passes:
                                                  #   the 2nd re-aims the flick at what the push left) -> caches below
  python3 sand_sim.py --skin K vN                 # density-driven skin radius per grain (aux.y), optional look
  python3 sand_sim.py --postfix K vN              # (only for caches written by older code) taps + bristle layout
Outputs, never overwritten (versioned tags):
  cache/sand_K_vN_grains.pc2     3N points/frame: positions | rotation vectors | (visible, skin radius, 0)
  cache/sand_K_vN_static.npz     per-grain radius, squash, tint
  cache/sand_K_vN_flecks.npz     the dust film (analytic: land point, fall arc, the time the bristles cover it)
  cache/sand_K_vN_bristles.pc2   every bristle polyline per frame, brush-local (bent against floor/rim)
  cache/sand_K_vN_bristle_layout.npz
  cache/sand_K_vN_fill.pc2/.npz  the sand surface rising in the next mold, in the next sculpture's own space
  cache/sand_K_vN_brush.npz      brush pose per frame [x, y, z, yaw, tilt, pitch] + visibility
  cache/sand_events_K.json       taps, strokes (contact/release/envelopes), pour, lump impacts, patter (for sound)
  cache/sand_K_latest.txt        the tag sand.build() plays back
sand.build() (in Blender) plays these back with MeshCache + Geometry Nodes; no Python runs at render time.

Physics: position-based dynamics (Macklin et al. 2014, granular): grain contacts with static/kinetic friction,
floor / pocket / next-mold cavity / gap-bridging ground, a sculpture SDF, the bristle field as a moving collider
that cups what it pushes.  Gravity is scaled by 1/root_scale(s): everything falls at the rate its on-screen size
calls for while the camera pushes in x8.  Grains that settle in the next mold sink into a heightfield fill that
rises to exactly flush with the rim by the end of the strike-off.
"""
import math
import os
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import common as C

# grain size range (radius, level units)
G_RMIN, G_RMAX = 0.0016, 0.0038


def _grain_radii(rng, n, rmin=G_RMIN, rmax=G_RMAX, alpha=2.2):
    """power-law radii p(r) ~ r^-alpha in [rmin, rmax]"""
    u = rng.random(n)
    a1 = 1.0 - alpha
    return (rmin ** a1 + u * (rmax ** a1 - rmin ** a1)) ** (1.0 / a1)


def _ring_positions(rng, n, power, hot, r0=C.BITS_R_MIN + 0.012, r1=C.BITS_R_MAX):
    """(x, y) round the sculpture centre, denser near the base; angles clumped round a few 'hot' break points."""
    u = rng.random(n)
    r = r0 + (r1 - r0) * u ** power
    pick = rng.random(n) < 0.62
    th = rng.uniform(0, 2 * math.pi, n)
    hi = rng.integers(0, len(hot), n)
    th_h = np.array(hot)[hi] + rng.vonmises(0.0, 6.0, n)
    th = np.where(pick, th_h, th)
    x = r * np.cos(th)
    y = C.SCULPT_Y + r * np.sin(th)
    return x, y, r, th


FINE = (0.0028, 0.0038)       # v30: all sand is these fine grains (sand at the cup's scale)


def _fill_cluster(rng, semi, yaw, nmax, porous=False):
    """dart-throw grains inside a lumpy ellipsoid (semi-axes semi=(a,b,c)); grains may overlap a little so the
    lump reads as solid damp sand.  Returns local positions (m,3) and radii (m,)."""
    a, b, c = semi
    vol = 4.0 / 3.0 * math.pi * a * b * c
    rs = _grain_radii(rng, nmax * 6, FINE[0], FINE[1], 1.5)
    pts, rad = [], []
    tries = 0
    target = (0.62 if porous else 0.95) * vol
    acc = 0.0
    # lumpy surface: radius modulated by a few random harmonics
    ph = rng.uniform(0, 2 * math.pi, 6)
    amp = rng.uniform(0.05, 0.16, 6)
    while acc < target and tries < nmax * 30 and len(pts) < nmax:
        tries += 1
        r = rs[tries % len(rs)]
        p = rng.uniform(-1, 1, 3)
        if p @ p > 1.0:
            continue
        th = math.atan2(p[1], p[0])
        ph2 = math.atan2(p[2], math.hypot(p[0], p[1]))
        lump = 1.0 + amp[0] * math.sin(2 * th + ph[0]) + amp[1] * math.sin(3 * th + ph[1]) \
            + amp[2] * math.sin(2 * ph2 + ph[2]) + amp[3] * math.sin(5 * th + 2 * ph2 + ph[3])
        q = p * np.array([a, b, c]) * min(lump, 1.25)
        # flat broken bottom (it lies on the floor) and a slightly sheared top
        if q[2] < -0.55 * c:
            continue
        ok = True
        for pp, rr in zip(pts[-400:], rad[-400:]):
            d = q - pp
            if d @ d < (0.72 * (r + rr)) ** 2:
                ok = False
                break
        if not ok:
            continue
        pts.append(q)
        rad.append(r)
        acc += (4.0 / 3.0) * math.pi * r ** 3 * 0.75
    P = np.array(pts) if pts else np.zeros((0, 3))
    cy, sy = math.cos(yaw), math.sin(yaw)
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return P @ Rz.T, np.array(rad)


def scatter_rest(k=0, seed=0, amount=1.0, hot=None):
    """The fallen crumbs at rest on the floor round the sculpture.  `amount` scales the total sand volume."""
    rng = np.random.default_rng(9001 + 17 * seed)
    if hot is None:
        hot = list(rng.uniform(0, 2 * math.pi, 5))
    P, R, CL = [], [], []
    cid = 0
    taken = []  # (x, y, rad) of placed clusters, to keep big lumps from overlapping

    def place_cluster(diam, power):
        nonlocal cid
        for _ in range(40):
            x, y, r, th = _ring_positions(rng, 1, power, hot)
            x, y = float(x[0]), float(y[0])
            if all((x - tx) ** 2 + (y - ty) ** 2 > (0.5 * diam + tr) ** 2 for tx, ty, tr in taken):
                break
        a = 0.5 * diam * rng.uniform(0.85, 1.2)
        b = 0.5 * diam * rng.uniform(0.6, 0.95)
        c = 0.5 * diam * rng.uniform(0.45, 0.7)
        nmax = int(3000 * (diam / 0.05) ** 3) + 3
        loc, rad = _fill_cluster(rng, (a, b, c), rng.uniform(0, 2 * math.pi), nmax)
        if len(rad) == 0:
            return
        zbot = np.min(loc[:, 2] - rad)
        loc = loc + np.array([x, y, C.Z_FLOOR - zbot - 0.25 * rad.min()])
        P.append(loc)
        R.append(rad)
        CL.append(np.full(len(rad), cid))
        taken.append((x, y, 0.5 * diam))
        cid += 1

    # a few big lumps (~0.03-0.05), close to the base
    for d in np.sort(rng.uniform(0.028, 0.050, int(round(11 * amount))))[::-1]:
        place_cluster(d, 2.6)
    # medium crumbs (~0.010-0.025)
    for d in np.sort(rng.uniform(0.010, 0.025, int(round(70 * amount))))[::-1]:
        place_cluster(d, 1.9)
    # small crumbs (2..6 grains, ~0.006-0.010)
    for d in rng.uniform(0.0055, 0.010, int(round(320 * amount))):
        place_cluster(d, 1.5)
    # dust: single grains, bounced further out
    nd = int(round(3600 * amount))
    x, y, r, th = _ring_positions(rng, nd, 1.15, hot)
    rad = _grain_radii(rng, nd, G_RMIN, 0.0030, 2.6)
    P.append(np.stack([x, y, C.Z_FLOOR + 0.8 * rad], 1))
    R.append(rad)
    CL.append(np.full(nd, -1))

    P = np.concatenate(P)
    R = np.concatenate(R)
    CL = np.concatenate(CL)
    n = len(R)
    out = dict(
        P=P.astype(np.float32),
        R=R.astype(np.float32),
        cluster=CL.astype(np.int32),
        rot=rng.uniform(-math.pi, math.pi, (n, 3)).astype(np.float32),
        sq=rng.uniform(0.78, 1.18, (n, 3)).astype(np.float32),
        tint=rng.random(n).astype(np.float32),
    )
    return out


def sand_volume(st):
    return float(np.sum(4.0 / 3.0 * np.pi * st["R"].astype(np.float64) ** 3))




# =====================================================================================================================
# THE SIMULATION
# =====================================================================================================================
#  python3 sand_sim.py --k 0 [--seed 0] [--tag v1]
#  -> cache/sand_{k}_{tag}_grains.pc2, _static.npz, _bristles.pc2, _fill.pc2, _fill.npz, _brush.npz,
#     cache/sand_events_{k}.json, cache/sand_{k}_latest.txt
#
#  Grains: position-based dynamics (Macklin et al. 2014 granular): contacts with friction, lumps as shape-matched
#  rigid bodies that split into chunks and then dissolve into free grains when the brush (or a hard landing) hits
#  them.  Gravity is scaled by 1/root_scale(s), so everything falls at the rate its on-screen size calls for.

FPS = C.FPS
NF = C.SEG_FRAMES + 1          # frames 0..210 (210 == next segment's 0)
SUB = 10                       # substeps per frame
G0 = 40.0                      # gravity at zoom 1, level units / s^2
PACK = 0.60                    # packing fraction of settled sand
MU_S, MU_K = 0.75, 0.55        # grain-grain friction (static, kinetic)
MU_FLOOR = 0.65
REST_FLOOR = 0.22              # restitution of a landing on the hard floor
ABSORB_FRAMES = 2
SINK_FRAMES = 6

CX, CY = 0.0, C.SCULPT_Y
MX, MY = C.NEXT_MOLD_POS[0], C.NEXT_MOLD_POS[1]
MOLD_R = C.R_MOLD / C.SCALE    # 0.07


def ease(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def ease_sw(x, lin=0.22):
    """stroke progress: eased, but leaving with a little speed at both ends"""
    x = np.clip(x, 0.0, 1.0)
    return (1 - lin) * (0.5 - 0.5 * np.cos(np.pi * x)) + lin * x


def rim_dz(s):
    """height of this station's mold rim above the floor while it lifts: the lead's exact mold motion"""
    if hasattr(C, "lift_dz"):
        return float(C.lift_dz(s))
    E = C.EV
    if s <= E["lift0"]:
        return 0.0
    dz = 0.02 * float(ease((s - E["lift0"]) / 0.25))
    xq = max(0.0, (s - 1.28) / 1.3)
    return dz + 3.0 * xq * xq


# ------------------------------------------------------------------ height maps

class HMap:
    def __init__(self, k, stem="sand_hmap"):
        d = np.load(os.path.join(C.ROOT, "cache", f"{stem}_{k}.npz"))
        self.H = d["H"].astype(np.float64)
        self.ext = float(d["ext"])
        self.n = self.H.shape[0]

    def sample(self, px, py):
        """bilinear H at sculpture-local (px, py); 0 outside the grid"""
        n, e = self.n, self.ext
        fx = (np.asarray(px) + e) / (2 * e) * (n - 1)
        fy = (np.asarray(py) + e) / (2 * e) * (n - 1)
        inside = (fx >= 0) & (fx <= n - 1) & (fy >= 0) & (fy <= n - 1)
        fx = np.clip(fx, 0, n - 1.001)
        fy = np.clip(fy, 0, n - 1.001)
        i0 = fx.astype(int)
        j0 = fy.astype(int)
        tx = fx - i0
        ty = fy - j0
        H = self.H
        v = (H[j0, i0] * (1 - tx) * (1 - ty) + H[j0, i0 + 1] * tx * (1 - ty) + H[j0 + 1, i0] * (1 - tx) * ty
             + H[j0 + 1, i0 + 1] * tx * ty)
        return np.where(inside, v, 0.0)

    def foot_radius(self, theta, z):
        """outermost radius along angle theta where the sculpture is at least z high"""
        r = np.linspace(0.0, self.ext, 400)
        h = self.sample(r * math.cos(theta), r * math.sin(theta))
        idx = np.nonzero(h >= max(z, 1e-4))[0]
        return float(r[idx[-1]]) if len(idx) else 0.0


def hull_radius_fn(hm, margin=0.0):
    """r(theta) of the convex hull of the sculpture's footprint (its own coords), as a callable"""
    from scipy.spatial import ConvexHull
    g = np.linspace(-hm.ext, hm.ext, hm.n)
    J, I = np.nonzero(hm.H > 0.002)
    pts = np.stack([g[I], g[J]], 1)
    hull = pts[ConvexHull(pts).vertices]
    th = np.linspace(-math.pi, math.pi, 721)
    rr = np.zeros_like(th)
    for i, t in enumerate(th):
        d = np.array([math.cos(t), math.sin(t)])
        best = 0.0
        for a, b in zip(hull, np.roll(hull, -1, axis=0)):
            e = b - a
            M = np.array([[d[0], -e[0]], [d[1], -e[1]]])
            if abs(np.linalg.det(M)) < 1e-12:
                continue
            u, w = np.linalg.solve(M, a)
            if u > 0 and -1e-9 <= w <= 1 + 1e-9:
                best = max(best, u)
        rr[i] = best + margin
    return lambda t: float(np.interp(math.atan2(math.sin(t), math.cos(t)), th, rr))


class SculptSDF:
    """signed distance to sculpture k (at SCULPT_POS) on a voxel grid, from its height map"""

    def __init__(self, hm):
        from scipy import ndimage
        n = 160
        e = hm.ext
        self.e = e
        self.n = n
        self.nz = 72
        self.zmax = 0.84
        g = np.linspace(-e, e, n)
        X, Y = np.meshgrid(g, g)
        Hs = hm.sample(X, Y)
        zs = np.linspace(0, self.zmax, self.nz)
        occ = zs[:, None, None] < Hs[None, :, :]
        self.dx = g[1] - g[0]
        self.dz = zs[1] - zs[0]
        samp = (self.dz, self.dx, self.dx)
        d_out = ndimage.distance_transform_edt(~occ, sampling=samp)
        d_in = ndimage.distance_transform_edt(occ, sampling=samp)
        self.sdf = (d_out - d_in).astype(np.float32)
        gz, gy, gx = np.gradient(self.sdf, self.dz, self.dx, self.dx)
        self.grad = np.stack([gx, gy, gz], -1).astype(np.float32)
        self.ndimage = ndimage

    def query(self, P):
        """P (m,3) world (level units) -> sdf (m,), normal (m,3)"""
        lx = P[:, 0] - CX
        ly = P[:, 1] - CY
        lz = P[:, 2] - C.Z_FLOOR
        fi = (lx + self.e) / self.dx
        fj = (ly + self.e) / self.dx
        fk = lz / self.dz
        coords = np.stack([fk, fj, fi])
        sd = self.ndimage.map_coordinates(self.sdf, coords, order=1, mode="nearest")
        nrm = np.stack([self.ndimage.map_coordinates(self.grad[..., a], coords, order=1, mode="nearest")
                        for a in range(3)], 1)
        nn = np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
        out = (fi < 0) | (fi > self.n - 1) | (fj < 0) | (fj > self.n - 1) | (fk > self.nz - 1)
        sd = np.where(out, 1.0, sd)
        return sd, nrm / nn


# ------------------------------------------------------------------ the ground: floor, pocket, next mold, its fill

_NO = np.array(C.next_mold_local_to_station((0.0, 0.0, 0.0)))
_NAX = np.array(C.next_mold_local_to_station((1.0, 0.0, 0.0))) - _NO
_NAY = np.array(C.next_mold_local_to_station((0.0, 1.0, 0.0))) - _NO
_NA = np.array([[_NAX[0], _NAY[0]], [_NAX[1], _NAY[1]]])
_NAINV = np.linalg.inv(_NA)


def station_to_next_local_xy(x, y):
    """station (x, y) -> the next mold's local (= next sculpture's own) (lx, ly)"""
    dx = np.asarray(x) - _NO[0]
    dy = np.asarray(y) - _NO[1]
    return _NAINV[0, 0] * dx + _NAINV[0, 1] * dy, _NAINV[1, 0] * dx + _NAINV[1, 1] * dy


class Ground:
    def __init__(self, k):
        self.hn = HMap((k + 1) % C.N_STATIONS)       # the next sculpture = the next mold's cavity
        # the plastic that is really there: the next mold's flange outline (opening up), radius by local angle
        _mh = HMap((k + 1) % C.N_STATIONS, "sand_mhmap")
        self._sth = np.linspace(-math.pi, math.pi, 1441)
        self._srad = np.array([_mh.foot_radius(t, 0.001) for t in self._sth])
        # fill grid (level units) over the next mold
        self.NG = 80
        self.ge = MOLD_R
        g = np.linspace(MX - self.ge, MX + self.ge, self.NG)
        gy = np.linspace(MY - self.ge, MY + self.ge, self.NG)
        self.gx, self.gy = g, gy
        X, Y = np.meshgrid(g, gy)
        self.GX, self.GY = X, Y
        Hc = self._cav_h(X, Y)
        self.inmold = self.support(X, Y)
        self.cav = (Hc > 0.0004) & self.inmold
        self.cav_floor = C.Z_FLOOR - Hc
        self.fill = np.where(self.cav, self.cav_floor - 0.0006, C.Z_FLOOR)
        self.cell = g[1] - g[0]
        self.cav_volume = float(np.sum(np.where(self.cav, Hc, 0)) * self.cell ** 2)
        # the pour's lane: the x where the cup's opening reaches nearest the pour edge (an arm toward the edge)
        _xs = np.linspace(MX - 0.04, MX + 0.04, 81)
        _ys = np.linspace(MY, C.POCKET_BACK, 200)
        XX, YY = np.meshgrid(_xs, _ys)
        _op = self.support(XX, YY) & (self._cav_h(XX, YY) > 0.0004)
        _ymax = np.where(_op.any(0), np.max(np.where(_op, YY, -1), 0), -1)
        _sc = _ymax - 0.15 * np.abs(_xs - MX)            # nearest the edge, and not far off the middle
        self.xc = float(_xs[int(np.argmax(_sc))])
        _dd = np.where(self.cav, self.cav_floor, 9.0)
        # the stream's landing: the deep middle (the lowest tenth of the cup's floor, its centroid)
        _low = self.cav & (self.cav_floor <= np.percentile(self.cav_floor[self.cav], 10))
        self.x_deep = float(self.GX[_low].mean())
        self.y_deep = float(self.GY[_low].mean())
        self.yc_open = float(_ymax[int(np.argmax(_sc))])
        _sp = self.support(XX, YY)
        self.yc_plastic = float(np.max(np.where(_sp[:, int(np.argmax(_sc))], _ys, -1)))
        # the lane: x where the path from the opening to the deep middle stays over the cup the whole way
        _xs2 = np.arange(MX - 0.04, MX + 0.0401, 0.001)
        _ys2 = np.linspace(self.y_deep + 0.01, self.yc_open - 0.004, 40)
        _ok2 = np.array([bool(self.in_cavity(np.full(40, xx), _ys2).all()) for xx in _xs2])
        if _ok2.any():
            self.xc = float(_xs2[_ok2].mean())
            self.lane_half = float(max(0.005, (_xs2[_ok2].max() - _xs2[_ok2].min()) / 2))
        else:
            self.lane_half = 0.005
        # for sand on the flange: the way to the nearest opening of the cup (the bristles carry it there)
        from scipy import ndimage as _ndi
        _d, _ind = _ndi.distance_transform_edt(~self.cav, return_indices=True)
        self.to_open = np.stack([self.GX[_ind[0], _ind[1]] - self.GX, self.GY[_ind[0], _ind[1]] - self.GY], -1)
        self.open_dist = _d * (g[1] - g[0])
        # the fill is a flat level (the next sculpture's mesh cut at that height): volume below a level h
        fl = self.cav_floor[self.cav]
        self.level = float(fl.min()) - 0.0004
        self._hs = np.linspace(float(fl.min()), C.Z_FLOOR, 600)
        self._vs = np.array([float(np.sum(np.clip(h - fl, 0, None))) * self.cell ** 2 for h in self._hs])

    def _polar(self, x, y):
        lx, ly = station_to_next_local_xy(x, y)
        rl = np.hypot(lx, ly)
        R = np.interp(np.arctan2(ly, lx), self._sth, self._srad)
        return rl, R

    def support(self, x, y, shrink=0.0):
        """(x, y) over the next mold's plastic (flange or opening); shrink in station units"""
        rl, R = self._polar(np.asarray(x, float), np.asarray(y, float))
        return rl <= R - np.asarray(shrink) * C.SCALE

    def to_support(self, x, y, shrink):
        """the nearest point (radially, about the mold's axis) on the plastic, kept shrink inside its edge"""
        rl, R = self._polar(x, y)
        f = np.clip((R - shrink * C.SCALE) / np.maximum(rl, 1e-9), 0, 1)
        return MX + (x - MX) * f, MY + (y - MY) * f, np.hypot(x - MX, y - MY) * (1 - f)

    def random_open(self, n, cx, cy, rad, rng):
        """n random landing points on the open level (cavity floor under the level), near (cx, cy)"""
        ex = self.cav & (self.cav_floor < self.level - 0.0005)
        near = ex & ((self.GX - cx) ** 2 + (self.GY - cy) ** 2 < rad ** 2)
        if near.sum() < 4:
            near = ex if ex.sum() >= 4 else self.cav
        js, is_ = np.nonzero(near)
        pick = rng.integers(0, len(js), n)
        return (self.GX[js[pick], is_[pick]] + rng.uniform(-0.5, 0.5, n) * self.cell,
                self.GY[js[pick], is_[pick]] + rng.uniform(-0.5, 0.5, n) * self.cell)

    def toward_exposed(self, x, y):
        """the way to the nearest part of the cup where the level lies open (cavity floor under the level)"""
        if getattr(self, "_exp_level", None) != self.level:
            from scipy import ndimage as _ndi
            ex = self.cav & (self.cav_floor < self.level + 0.006)      # the open level and floor within ~2 radii of it
            if not ex.any():
                ex = self.cav & (self.cav_floor <= self.cav_floor[self.cav].min() + 1e-6)
            _d, _ind = _ndi.distance_transform_edt(~ex, return_indices=True)
            self._exp_vec = np.stack([self.GX[_ind[0], _ind[1]] - self.GX, self.GY[_ind[0], _ind[1]] - self.GY], -1)
            self._exp_dist = _d * self.cell
            self._exp_level = self.level
        fx = np.clip(np.round((x - (MX - self.ge)) / self.cell).astype(int), 0, self.NG - 1)
        fy = np.clip(np.round((y - (MY - self.ge)) / self.cell).astype(int), 0, self.NG - 1)
        return self._exp_vec[fy, fx].copy(), self._exp_dist[fy, fx].copy()

    def toward_opening(self, x, y):
        fx = np.clip(np.round((x - (MX - self.ge)) / self.cell).astype(int), 0, self.NG - 1)
        fy = np.clip(np.round((y - (MY - self.ge)) / self.cell).astype(int), 0, self.NG - 1)
        return self.to_open[fy, fx], self.open_dist[fy, fx]

    def vol_below(self, h):
        return float(np.interp(h, self._hs, self._vs))

    def level_for(self, v):
        return float(np.interp(v, self._vs, self._hs))

    def _cav_h(self, x, y):
        lx, ly = station_to_next_local_xy(x, y)
        return self.hn.sample(lx, ly) / C.SCALE

    def fill_at(self, x, y):
        fx = np.clip((x - (MX - self.ge)) / self.cell, 0, self.NG - 1.001)
        fy = np.clip((y - (MY - self.ge)) / self.cell, 0, self.NG - 1.001)
        i0 = fx.astype(int)
        j0 = fy.astype(int)
        tx, ty = fx - i0, fy - j0
        F = self.fill
        return (F[j0, i0] * (1 - tx) * (1 - ty) + F[j0, i0 + 1] * tx * (1 - ty) + F[j0 + 1, i0] * (1 - tx) * ty
                + F[j0 + 1, i0 + 1] * tx * ty)

    def height(self, x, y):
        z = np.full(np.shape(x), C.Z_FLOOR)
        pocket = (x >= C.POCKET_X0) & (x <= C.POCKET_X1) & (y <= C.POCKET_BACK) & (y >= C.POCKET_Y0)
        z = np.where(pocket, C.Z_FLOOR / C.SCALE, z)
        inm = self.support(x, y)
        if np.any(inm):
            hc = self._cav_h(x, y)
            zc = np.where(hc > 0.0004, np.maximum(C.Z_FLOOR - hc, self.level), C.Z_FLOOR)
            z = np.where(inm, zc, z)
        return z

    def in_cavity(self, x, y):
        return self.support(x, y) & (self._cav_h(x, y) > 0.0004)

    def deposit(self, x, y, vol):
        """add settled sand volume at (x, y) to the fill, then let it slump to the angle of repose"""
        fx = np.clip(np.round((x - (MX - self.ge)) / self.cell).astype(int), 1, self.NG - 2)
        fy = np.clip(np.round((y - (MY - self.ge)) / self.cell).astype(int), 1, self.NG - 2)
        add = np.zeros_like(self.fill)
        kern = np.array([[1, 2, 1], [2, 4, 2], [1, 2, 1]], float) / 16.0
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                np.add.at(add, (fy + dj, fx + di), vol * kern[dj + 1, di + 1] / self.cell ** 2)
        lo = np.where(self.cav, np.maximum(self.fill, self.cav_floor), 0)
        self.fill = np.where(self.cav, lo + add, self.fill)
        self.relax()

    def relax(self, iters=12, slope=0.62):
        F = self.fill
        m = self.cav
        dmax = slope * self.cell
        for _ in range(iters):
            moved = False
            for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)):
                Fn = np.roll(F, sh, axis=ax)
                mn = np.roll(m, sh, axis=ax)
                d = F - Fn
                # material only moves into cells of the cavity; the floor/flange cells take none
                flow = np.where(m & mn & (d > dmax), 0.25 * (d - dmax), 0.0)
                if flow.max() > 1e-7:
                    moved = True
                F = F - flow + np.roll(flow, -sh, axis=ax)
            if not moved:
                break
        self.fill = np.where(m, F, self.fill)

    def strike(self, x_line, sign=1):
        """everything behind the strike-off line is left dead flush with the rim"""
        behind = (self.GX - x_line) * sign < 0
        self.fill = np.where(self.cav & behind, C.Z_FLOOR, self.fill)


# ------------------------------------------------------------------ the brush path

R_SWEEP = 0.695
SNOW = math.radians(5.0)      # head angle: inner end leads, sand slides outward along the face
PRESS = 0.016
TILT = math.radians(9.0)


R_IN = 0.505                  # the head's inner end runs round the base: its end bristles touch the foot


_RIN_FN = None      # set per station: inner-end radius by angle (the footprint's hull + a gap)


def _arc_pose(s, s0, s1, th0, th1, snow0=SNOW, snow1=SNOW):
    u = float(ease_sw((s - s0) / (s1 - s0)))
    th = th0 + (th1 - th0) * u
    dl = snow0 + (snow1 - snow0) * float(ease((u - 0.45) / 0.5))
    hx = 0.205
    rin = _RIN_FN(th) if _RIN_FN is not None else R_IN
    ix, iy = CX + rin * math.cos(th), CY + rin * math.sin(th)
    x = ix + hx * math.cos(th + dl)
    y = iy + hx * math.sin(th + dl)
    return np.array([x, y, C.Z_FLOOR - PRESS, th + dl, TILT, 0.0])


def _line_pose(s, s0, s1, a, b, lin=0.22):
    u = float(ease_sw((s - s0) / (s1 - s0), lin))
    return np.asarray(a) + (np.asarray(b) - np.asarray(a)) * u


def _hermite(s, s0, s1, p0, v0, p1, v1):
    t = (s - s0) / (s1 - s0)
    h = s1 - s0
    t2, t3 = t * t, t * t * t
    return ((2 * t3 - 3 * t2 + 1) * p0 + (t3 - 2 * t2 + t) * h * v0 + (-2 * t3 + 3 * t2) * p1
            + (t3 - t2) * h * v1)


def _vel(fn, s, eps=1e-3):
    return (fn(s + eps) - fn(s - eps)) / (2 * eps)


PAT_X, PAT_DY = 0.02, -0.04      # where the brush's back pats the mold top (offset from the sculpture centre)


def pat_keys(k):
    """two pats on the full mold's top with the brush's flat wooden back (brush upside down), then it rolls over
    and waits, clear of the lifting mold, front-right.  Returns [(s, pose6, vel6)], contact poses exact at tap1/2."""
    import brush as BRM
    E = C.EV
    hm = HMap(k, "sand_mhmap")          # the real mold's top surface (sculpt.make_mold), not sculpture + wall
    yaw, tilt, pitch = math.radians(-8.0), math.pi, math.radians(-10.0)
    R = rot_mats(yaw, tilt, pitch)
    # the block's back face (inset from its bevel), brush-local
    zt = BRM.BR_L + BRM.HEAD_H
    bx = np.linspace(-BRM.HEAD_L / 2 + 0.012, BRM.HEAD_L / 2 - 0.012, 15)
    by = np.linspace(-BRM.HEAD_W / 2 + 0.012, BRM.HEAD_W / 2 - 0.012, 4)
    face = [(a, b, zt) for a in bx for b in by]
    # the handle too (its underside), so nothing of the brush dips into the mold top
    zb = BRM.BR_L + BRM.HEAD_H / 2
    ah = math.radians(11)
    hand = [(BRM.HEAD_L / 2 - 0.035 + t * math.cos(ah), 0.0, zb + 0.006 + t * math.sin(ah) + 0.019)
            for t in np.linspace(0, BRM.HANDLE_L, 12)]
    face = np.array(face + hand)
    W = face @ R.T
    cx, cy = CX + PAT_X, CY + PAT_DY
    # mold top under each point = sculpture height + shell, in station units
    Hs = hm.sample(cx + W[:, 0] - CX, cy + W[:, 1] - CY)
    top = C.Z_FLOOR + Hs + 0.003
    # origin z so the lowest point of the brush just touches the highest mold point beneath it
    oz = float(np.max(top - W[:, 2]))
    contact = np.array([cx, cy, oz, yaw, tilt, pitch])
    up = lambda h: contact + np.array([0, 0, h, 0, 0, 0])
    z0 = np.zeros(6)
    vz = lambda v: np.array([0, 0, v, 0, 0, 0])
    enter = np.array([0.35, 1.42, C.Z_FLOOR + 2.50, yaw + 0.30, tilt, pitch - 0.20])
    leave = np.array([0.95, 1.25, C.Z_FLOOR + 2.50, yaw - 0.35, tilt - 0.4, pitch + 0.15])
    high = np.array([0.62, 1.30, oz + 0.30, yaw + 0.05, tilt - 0.05, pitch])
    clear = np.array([0.98, 1.22, C.Z_FLOOR + 0.80, -0.25, 2.6, 0.0])
    wait = np.array([0.74, 0.58, C.Z_FLOOR + 0.07, 1.5 * math.pi + SNOW - 2 * math.pi - 0.25, TILT * 1.5, 0.0])
    v_in = (up(0.045) - enter) / (E["tap1"] - 0.08 - 0.03) * np.array([1, 1, 1.05, 0, 0, 0])
    keys = [
        (0.03, enter, v_in),
        (E["tap1"] - 0.08, up(0.045), vz(-0.30)),
        (E["tap1"], contact, vz(-0.95), vz(0.42)),
        (E["tap1"] + 0.11, up(0.028), z0),
        (E["tap2"] - 0.05, up(0.012), vz(-0.20)),
        (E["tap2"], contact, vz(-0.55), vz(0.30)),
        (E["tap2"] + 0.12, up(0.06), np.array([0.25, -0.03, 0.70, 0, 0, 0])),
        (1.40, leave, np.array([0.9, -0.1, 3.2, 0, 0, 0])),
    ]
    return keys, dict(tap1=(E["tap1"], 1.0), tap2=(E["tap2"], 0.62))


class BrushPath:
    """pose(s) -> [x, y, z_tips, yaw, tilt, pitch]: tip centre, the straight-bristle tip plane height, head yaw,
    lean, pitch.  Strokes are what the sound reads."""

    def __init__(self, flick_target=(0.05, 0.47), k=0):
        global _RIN_FN
        _hf = hull_radius_fn(HMap(k))
        # smoothed so the head never jerks: the hull, widened a hair, never under 0.36
        _RIN_FN = lambda t: max(0.36, _hf(t) + 0.012)
        self.taps = {}
        E = C.EV
        Z = C.Z_FLOOR
        s1a, s1b = E["sweep1"]
        s2a, s2b = E["sweep2"][0], E["sweep2"][1] - 0.10     # leave the wrist time to turn before the push
        pa, pb = E["push"][0] + 0.06, E["push"][1]
        fa, fb = E["flick"]
        la, lb = E["level"]
        th_front, th_back = -math.pi / 2, math.pi / 2
        self.sw1 = lambda s: _arc_pose(s, s1a, s1b, 1.5 * math.pi, th_back)          # front -> left -> back
        self.sw2 = lambda s: _arc_pose(s, s2a, s2b, th_back, th_front, SNOW, math.radians(-7))
        yP = 0.86
        pb = E["push"][1] - 0.04
        fa, fb = E["flick"][0], 6.42
        la, lb = 6.55, 6.90                # v43+: the strike is one steady pass over the whole 6.55-6.90 window
        y_cam = 0.19                     # the camera hovers in the pocket in front of the cup: never nearer than this
        hx_ = float(flick_target[0]) if flick_target is not None else -0.02      # the heap's x at the push
        # v50: no lift between sweep 2 and the push: at the end of sweep 2 the head (radial, its load on the side it
        # leads with) turns on the floor, a quarter turn about its middle, so the load ends up in front of it and the
        # push starts from there (the lens sees the heap riding ahead of the bristles the whole time)
        _e = self.sw2(s2b)
        self.push_a = np.array([hx_, CY - _RIN_FN(-math.pi / 2) - 0.026, Z - PRESS, math.pi - math.radians(2.0), TILT * 1.7, 0.0])
        # v38: the bristles stop at the ledge's edge and hold the ridge there; it feeds the cup through the lane
        self.push_b = np.array([0.0, C.POCKET_BACK + 0.049, Z - 0.008, math.pi + math.radians(1.0), TILT * 0.6, 0.0])
        # the push: travel the ridge to the edge, then creep across the mouth so the heap pours in steadily
        p_mid_t = 5.40
        # the heap (about the mouth's size, 3-5 grains high) reaches the lip with the bristles still behind it
        self.push_m = np.array([0.5 * hx_, C.POCKET_BACK + 0.15, Z - PRESS, math.pi - math.radians(0.5), TILT * 1.2, 0.0])
        pb = E["flick"][0] - 0.08
        self.push = lambda s: (_line_pose(s, pa, p_mid_t, self.push_a, self.push_m, 0.35) if s < p_mid_t
                               else _line_pose(s, p_mid_t, pb, self.push_m, self.push_b, 0.6))
        fx, fy = flick_target
        xs_ = -0.095                    # head centre: its +x end stays at x <= 0.12 (fill camera on the right)
        # v40: no throw any more -- a short last push of the stragglers to the lip, where they pour in like the rest
        self.flick_a = np.array([xs_, C.POCKET_BACK + 0.12, Z - PRESS * 0.7, math.pi + math.radians(1.0), TILT * 0.8, 0.0])
        self.flick_b = np.array([xs_, C.POCKET_BACK + 0.049, Z - 0.006, math.pi + math.radians(0.5), TILT * 0.6, 0.0])
        self.flick = lambda s: _line_pose(s, fa, fb, self.flick_a, self.flick_b, 0.5)
        self.lev_a = np.array([xs_ + 0.004, y_cam + 0.054, Z - 0.004, math.pi + math.radians(1.5), TILT * 0.9, 0.0])
        self.lev_b = np.array([xs_ - 0.004, MY + 0.150, Z - 0.004, math.pi + math.radians(0.5), TILT * 0.9, 0.0])
        self.level = lambda s: _line_pose(s, la, lb, self.lev_a, self.lev_b, 0.85)
        # comes in from the left, high, and leaves up and back over the floor behind the pocket
        self.park_in = np.array([-1.75, 0.55, Z + 0.95, 1.5 * math.pi + SNOW + 0.35, 0.45, 0.0])
        self.park_out = np.array([-0.25, 0.80, Z + 0.95, math.pi + 0.25, 0.9, 0.0])
        t_app = s1a - 0.80
        self.segs = [
            ("park", -1, t_app, None),
            ("approach", t_app, s1a, ("H", lambda s: self.park_in, self.sw1)),
            ("sweep1", s1a, s1b, self.sw1),
            ("regrip", s1b, s2a, ("H", self.sw1, self.sw2)),
            ("sweep2", s2a, s2b, self.sw2),
            ("turn", s2b, pa, ("H", self.sw2, self.push)),
            ("push", pa, pb, self.push),
            ("hop1", pb, fa, ("H", self.push, self.flick)),
            ("flick", fa, fb, self.flick),
            ("hop2", fb, la, ("H", self.flick, self.level)),
            ("level", la, lb, self.level),
            ("exit", lb, E["brush_gone"] - 0.02, ("H", self.level, lambda s: self.park_out)),
            ("parked", E["brush_gone"] - 0.02, E["brush_gone"], None),
            ("gone", E["brush_gone"], 99, None),
        ]
        self.strokes = [("sweep1", s1a, s1b), ("sweep2", s2a, s2b), ("push", pa, pb), ("flick", fa, fb),
                        ("level", la, lb)]

    def seg(self, s):
        for name, a, b, fn in self.segs:
            if a <= s < b:
                return name
        return "gone"

    def pose(self, s):
        for name, a, b, fn in self.segs:
            if a <= s < b:
                if name == "park":
                    return self.park_in.copy()
                if name == "parked":
                    return self.park_out.copy()
                if name == "away":
                    return self.pat[-1][1].copy()
                if name == "pats":
                    for ka, kb in zip(self.pat[:-1], self.pat[1:]):
                        if ka[0] <= s < kb[0]:
                            va = ka[3] if len(ka) > 3 else ka[2]
                            return _hermite(s, ka[0], kb[0], ka[1], va, kb[1], kb[2])
                    return self.pat[-1][1].copy()
                if name == "gone":
                    return self.park_out.copy()
                if isinstance(fn, tuple):
                    f0, f1 = fn[1], fn[2]
                    p0, v0 = f0(a), _vel(f0, a - 2e-3)
                    p1, v1 = f1(b), _vel(f1, b + 2e-3)
                    for ch in (3, 4):
                        p1[ch] = p0[ch] + (p1[ch] - p0[ch] + math.pi) % (2 * math.pi) - math.pi
                    if name in ("approach",):
                        v0 = np.zeros(6)
                    if name in ("exit",):
                        v1 = np.zeros(6)
                    p = _hermite(s, a, b, p0, v0, p1, v1)
                    # in the air between strokes the tips stay clear of the floor
                    lift = {"regrip": 0.034, "turn": 0.07, "hop1": 0.03, "hop2": 0.05}.get(name, 0.0)
                    bump = math.sin(math.pi * (s - a) / (b - a))
                    p[2] += lift * bump
                    # the wrist turn before the push swings the head out in front, clear of the base
                    if name == "turn":
                        p[1] -= 0.075 * bump
                    return p
                return fn(s)
        return self.park_out.copy()

    def visible(self, s):
        return self.segs[1][1] <= s < C.EV["brush_gone"]


def rot_mats(yaw, tilt, pitch=0.0):
    """brush local -> world rotation: Rz(yaw) @ Ry(pitch) @ Rx(tilt)  (Blender euler XYZ = (tilt, pitch, yaw))"""
    cy, sy = np.cos(yaw), np.sin(yaw)
    ct, st = np.cos(tilt), np.sin(tilt)
    cp, sp = np.cos(pitch), np.sin(pitch)
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    Rx = np.array([[1, 0, 0], [0, ct, -st], [0, st, ct]])
    return Rz @ Ry @ Rx


# ------------------------------------------------------------------ bristles

def bristle_frames(bp, ground, layout, nseg, sdf=None):
    """bristle polylines per frame in brush-local coordinates.  layout = (roots, tips) from brush.bristle_layout.
    A bristle whose straight tip would go below the ground is bent: its tip rides up onto the surface and drags
    behind the motion (sqrt(2 L p) for a press of p), the curve a quadratic from the root along its rest
    direction."""
    roots, tips = layout
    nb = len(roots)
    t = np.linspace(0, 1, nseg + 1)
    out = np.zeros((NF, nb * (nseg + 1), 3), np.float32)
    L = np.linalg.norm(tips - roots, axis=1)
    d0 = (tips - roots) / L[:, None]
    prev = None
    for f in range(NF):
        s = f / FPS
        p = bp.pose(s)
        R = rot_mats(p[3], p[4], p[5])
        pos = np.array([p[0], p[1], p[2]])
        # motion direction (world, horizontal) from the path
        pn = bp.pose(s + 1.0 / FPS)
        vel = (pn[:2] - p[:2]) * FPS
        sp = np.linalg.norm(vel)
        tipw = tips @ R.T + pos
        g = ground.height(tipw[:, 0], tipw[:, 1])
        pen = np.clip(g + 0.0006 - tipw[:, 2], 0, None)
        pen = np.minimum(pen, 0.8 * L)
        # drag direction: against the motion, plus a splay outward along each bristle's own lean
        lean_w = (d0 @ R.T)[:, :2]
        if sp > 0.05:
            back = -vel / sp
            dragdir = 0.75 * back[None, :] + 0.35 * lean_w / (np.linalg.norm(lean_w, axis=1, keepdims=True) + 1e-9)
        else:
            dragdir = lean_w / (np.linalg.norm(lean_w, axis=1, keepdims=True) + 1e-9)
        dragdir /= np.linalg.norm(dragdir, axis=1, keepdims=True) + 1e-9
        slide = np.sqrt(2 * L * pen) * 0.9
        newtip_w = tipw.copy()
        newtip_w[:, :2] += dragdir * slide[:, None]
        newtip_w[:, 2] += pen
        # back to local
        newtip = (newtip_w - pos) @ R
        # keep the bristle length: shorten the chord a little if needed by pulling the tip toward the root
        chord = newtip - roots
        cl = np.linalg.norm(chord, axis=1)
        over = cl > L
        newtip[over] = roots[over] + chord[over] * (L[over] / cl[over])[:, None]
        ctrl = roots + d0 * (0.55 * L)[:, None]
        P = ((1 - t)[None, :, None] ** 2 * roots[:, None, :] + 2 * ((1 - t) * t)[None, :, None] * ctrl[:, None, :]
             + (t ** 2)[None, :, None] * newtip[:, None, :])
        cur = P.reshape(-1, 3).astype(np.float32)
        if sdf is not None:
            Wp = cur @ R.T + pos
            near = np.hypot(Wp[:, 0] - CX, Wp[:, 1] - CY) < 0.62
            if np.any(near):
                sd, nr = sdf.query(Wp[near].astype(float))
                pen = 0.0015 - sd
                m = pen > 0
                if np.any(m):
                    ii = np.nonzero(near)[0][m]
                    Wp[ii] += (nr[m] * pen[m][:, None]).astype(np.float32)
                    cur = ((Wp - pos) @ R).astype(np.float32)
        # a touch of temporal smoothing: bristles have a little lag
        if prev is not None:
            cur = 0.75 * cur + 0.25 * prev
        out[f] = cur
        prev = cur
    return out


# ------------------------------------------------------------------ grain source: lumps, crumbs, dust

def make_pieces(k, seed, target_solid):
    """bodies (lumps / crumbs: lists of grains with local offsets, sub-chunk labels) and loose dust grains,
    scaled so their solid volume is target_solid."""
    rng = np.random.default_rng(4242 + 31 * seed + k)
    pieces = []      # each: dict(off=(m,3), r=(m,), chunk=(m,), diam)

    def lump(diam):
        a = 0.5 * diam * rng.uniform(0.85, 1.2)
        b = 0.5 * diam * rng.uniform(0.65, 0.95)
        c = 0.5 * diam * rng.uniform(0.30, 0.50)
        nmax = int(2600 * (diam / 0.05) ** 3) + 3
        loc, rad = _fill_cluster(rng, (a, b, c), rng.uniform(0, 2 * math.pi), nmax, porous=True)
        if len(rad) == 0:
            return None
        loc = loc - loc.mean(0)
        nch = 1 if diam < 0.009 else (2 if diam < 0.016 else int(rng.integers(3, 6)))
        nch = min(nch, len(loc))
        if nch > 1:
            seeds = loc[rng.choice(len(loc), nch, replace=False)]
            ch = np.argmin(((loc[:, None, :] - seeds[None]) ** 2).sum(-1), 1)
        else:
            ch = np.zeros(len(loc), int)
        return dict(off=loc, r=rad, chunk=ch, diam=diam)

    vol = 0.0
    sizes = [("big", d) for d in rng.uniform(0.034, 0.052, 8)] + \
        [("mid", d) for d in rng.uniform(0.018, 0.040, 52)] + [("small", d) for d in rng.uniform(0.006, 0.012, 110)]
    order = [i for i in range(8)] + list(8 + rng.permutation(52)) + list(60 + rng.permutation(110))
    for i in order:
        kind, d = sizes[i]
        cap = {"big": 0.55, "mid": 1.25, "small": 1.35}[kind]
        if vol > cap * target_solid:
            continue
        p = lump(d)
        if p is not None:
            pieces.append(p)
            vol += float(np.sum(4 / 3 * np.pi * p["r"] ** 3))
    dust_r = []
    while vol < target_solid:
        r = float(_grain_radii(rng, 1, G_RMIN, 0.0030, 2.6)[0])
        if rng.random() < 0.10:
            p = lump(rng.uniform(0.006, 0.020))
            if p is not None:
                pieces.append(p)
                vol += float(np.sum(4 / 3 * np.pi * p["r"] ** 3))
            continue
        dust_r.append(r)
        vol += 4 / 3 * np.pi * r ** 3
    return pieces, np.array(dust_r), rng


# ------------------------------------------------------------------ quaternions

def qmul(a, b):
    aw, ax, ay, az = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    bw, bx, by, bz = b[..., 0], b[..., 1], b[..., 2], b[..., 3]
    return np.stack([aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw], -1)


def q_from_rotvec(v):
    ang = np.linalg.norm(v, axis=-1, keepdims=True)
    ax = v / np.maximum(ang, 1e-12)
    h = 0.5 * ang
    return np.concatenate([np.cos(h), ax * np.sin(h)], -1)


def q_from_mat(R):
    """(B,3,3) -> (B,4)"""
    B = R.shape[0]
    q = np.zeros((B, 4))
    tr = R[:, 0, 0] + R[:, 1, 1] + R[:, 2, 2]
    w = np.sqrt(np.maximum(0, 1 + tr)) / 2
    x = np.sqrt(np.maximum(0, 1 + R[:, 0, 0] - R[:, 1, 1] - R[:, 2, 2])) / 2
    y = np.sqrt(np.maximum(0, 1 - R[:, 0, 0] + R[:, 1, 1] - R[:, 2, 2])) / 2
    z = np.sqrt(np.maximum(0, 1 - R[:, 0, 0] - R[:, 1, 1] + R[:, 2, 2])) / 2
    x = np.copysign(x, R[:, 2, 1] - R[:, 1, 2])
    y = np.copysign(y, R[:, 0, 2] - R[:, 2, 0])
    z = np.copysign(z, R[:, 1, 0] - R[:, 0, 1])
    q[:, 0], q[:, 1], q[:, 2], q[:, 3] = w, x, y, z
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def rotvec_from_q(q):
    q = q * np.where(q[:, :1] < 0, -1, 1)
    w = np.clip(q[:, 0], -1, 1)
    ang = 2 * np.arccos(w)
    s = np.sqrt(np.maximum(1 - w * w, 1e-12))
    return q[:, 1:] / s[:, None] * ang[:, None]


# ------------------------------------------------------------------ PC2

def write_pc2(path, frames):
    """frames (F, n, 3) float32 -> Point Cache 2 file (start frame 0, 1 sample per frame)"""
    import struct
    F, n, _ = frames.shape
    with open(path, "wb") as fh:
        fh.write(b"POINTCACHE2\0")
        fh.write(struct.pack("<iiffi", 1, n, 0.0, 1.0, F))
        fh.write(np.ascontiguousarray(frames, dtype="<f4").tobytes())


# ------------------------------------------------------------------ the dust film (flecks): analytic, not simulated

def make_flecks(k, seed, bp, n=32000, ragged=True, crumbs=36):
    """a thin wide film of tiny flat flecks round the base: each falls on a short arc as the mold lifts, lies on the
    floor, and goes the first time the brush's bristles cover it.  -> dict of per-fleck arrays (station units)."""
    import brush as BRM
    rng = np.random.default_rng(777 + 13 * seed + k)
    hm = HMap(k)
    th = rng.uniform(0, 2 * math.pi, n)
    # denser near the base: radius from the footprint edge outward, exponential-ish falloff to ~0.86
    foot = np.array([hm.foot_radius(t, 0.0) for t in np.linspace(0, 2 * math.pi, 181)])
    fr = np.interp(th, np.linspace(0, 2 * math.pi, 181), foot)
    r0 = (np.maximum(fr, R_IN - 0.030) + 0.003) if ragged else (np.maximum(fr, R_IN + 0.004) + 0.003)
    # outer edge: ragged, with a few fans/tongues where the rim shed more
    phs = rng.uniform(0, 2 * math.pi, 6)
    rout = 0.74 + 0.05 * np.sin(3 * th + phs[0]) + 0.035 * np.sin(7 * th + phs[1]) + 0.02 * np.sin(13 * th + phs[2])
    for c_ in rng.uniform(0, 2 * math.pi, 4):
        dth = np.angle(np.exp(1j * (th - c_)))
        rout = rout + rng.uniform(0.07, 0.13) * np.exp(-(dth / rng.uniform(0.10, 0.22)) ** 2)
    rout = np.minimum(rout, R_IN + 0.40)
    u = rng.random(n)
    r = r0 + (rout - r0) * (u ** 1.7)
    # a soft tail past the edge, thinning out
    tail = rng.random(n) < 0.12
    r = np.where(tail, rout + rng.exponential(0.025, n), r)
    r = np.minimum(r, R_IN + 0.40)
    if ragged:
        # right up to the base, densest there, patchy round the angle (where the rim shed more)
        ph = rng.uniform(0, 2 * math.pi, 4)
        wob = 0.5 + 0.22 * np.sin(2 * th + ph[0]) + 0.16 * np.sin(5 * th + ph[1]) + 0.10 * np.sin(9 * th + ph[2])
        # where the base is far inside (between a starfish's arms) the film's inner edge is a soft, wandering fade
        width = np.where(fr < 0.47, 0.07, 0.018) * (0.6 + 0.8 * np.clip(wob, 0, 1))
        q = np.clip((r - r0) / width, 0, 1)
        acc = rng.random(n) < (0.35 + 0.65 * np.clip(wob, 0, 1)) * (0.15 + 0.85 * q * q * (3 - 2 * q))
        r = np.where(acc, r, r0 + width + (rout - r0 - width) * rng.random(n) ** 1.3)
    if False:
        # no hard inner edge: the film fades in over r0 .. r0 + ~0.09, the start of the fade wanders with angle
        ph = rng.uniform(0, 2 * math.pi, 4)
        wob = 0.5 + 0.18 * np.sin(3 * th + ph[0]) + 0.14 * np.sin(5 * th + ph[1]) + 0.10 * np.sin(11 * th + ph[2]) \
            + 0.08 * np.sin(17 * th + ph[3])
        start = r0 + 0.035 * np.clip(wob, 0, 1)
        q = np.clip((r - start) / 0.075, 0, 1)
        keep_p = 0.04 + 0.96 * q * q * (3 - 2 * q)
        acc = rng.random(n) < keep_p
        # put the rejected ones back further out, so the film keeps its count
        r = np.where(acc, r, start + 0.075 + (0.86 - start - 0.075) * rng.random(n) ** 1.5)
    x = CX + r * np.cos(th)
    y = CY + r * np.sin(th)
    size = np.exp(rng.uniform(np.log(0.0030), np.log(0.0072), n))
    # first time the bristles cover each fleck (brush pressing the floor), sampled at 300 Hz
    HXf = BRM.HEAD_L / 2 + 0.004
    HYf = BRM.HEAD_W / 2 + 0.004
    tr = np.full(n, np.inf)
    for s in np.arange(2.0, 6.2, 1.0 / 300.0):
        p = bp.pose(s)
        if p[2] > C.Z_FLOOR + 0.004 or abs(p[4]) > 1.2:
            continue
        cyw, syw = math.cos(p[3]), math.sin(p[3])
        dx, dy = x - p[0], y - p[1]
        lx = dx * cyw + dy * syw
        ly = -dx * syw + dy * cyw
        # the head's inner end also takes the film right at the base (the splayed end tufts reach it)
        hit = (lx < HXf) & (lx > -HXf - (0.04 if ragged else 0.0)) & (np.abs(ly) < HYf) & np.isinf(tr)
        tr[hit] = s
    keep = np.isfinite(tr)
    print(f"[flecks] {int(keep.sum())} of {n} covered by the strokes")
    # a few crumb-sized flecks just off the base (they fell from the rim as it lifted)
    if crumbs:
        ci = np.nonzero(keep & (r < r0 + 0.05))[0]
        ci = rng.choice(ci, min(crumbs, len(ci)), replace=False) if len(ci) else ci
        size[ci] = rng.uniform(0.008, 0.015, len(ci))
    x, y, th, r, size, tr = x[keep], y[keep], th[keep], r[keep], size[keep], tr[keep]
    m = len(x)
    # the fall: from just above the rising rim, near the base, outward to where it lies
    t0 = 1.10 + rng.exponential(0.22, m)
    t0 = np.minimum(t0, 1.9)
    h = np.array([rim_dz(t) for t in t0]) * rng.uniform(0.2, 1.0, m) + 0.004
    h = np.minimum(h, 0.45)
    tf = np.sqrt(2 * h / G0)
    rad_start = np.maximum(np.minimum(r, np.maximum(fr[keep] if False else r0[keep], 0.0)), 0.0)
    d = np.stack([(r - r0[keep]) * np.cos(th), (r - r0[keep]) * np.sin(th), np.zeros(m)], 1)
    return dict(land=np.stack([x, y, np.full(m, C.Z_FLOOR + 0.0004)], 1).astype(np.float32),
                t0=t0.astype(np.float32), t1=(t0 + tf + 0.02).astype(np.float32), tr=tr.astype(np.float32),
                d=d.astype(np.float32), h=h.astype(np.float32), size=size.astype(np.float32),
                yaw=rng.uniform(0, 2 * math.pi, m).astype(np.float32), tint=rng.random(m).astype(np.float32),
                flat=np.where(size > 0.0075, rng.uniform(0.35, 0.55, m), rng.uniform(0.16, 0.32, m)).astype(np.float32))


# ------------------------------------------------------------------ the solver

def _t_uncover(z_top, s0=0.80, s1=2.6):
    """first time the rising mold rim (its opening) is above z_top (height above the floor)"""
    for s_ in np.arange(s0, s1, 1.0 / 600.0):
        if rim_dz(s_) >= z_top:
            return float(s_)
    return float(s1)


def make_sources(k, seed, target_solid, hm, mh):
    """every piece of loose sand starts ON the sculpture (or under the mold's foot), hidden while the mold covers it:
       crust flakes and corner chips (bonded lumps that tumble), crumbs, grains shed along the rising rim, and a squeeze
       of sand pressed out under the mold's foot by the twist.  Returns per-grain lists and the body count."""
    rng = np.random.default_rng(5150 + 31 * seed + k)
    X, R, BODY, CHUNK, TUNC, TDET, V0, KIND = [], [], [], [], [], [], [], []
    bid = 0
    vol = 0.0
    hmax_th = lambda th: float(np.max(hm.sample(np.linspace(0, hm.ext, 200) * math.cos(th),
                                                 np.linspace(0, hm.ext, 200) * math.sin(th))))
    # angles where the sculpture sheds more (a few weak spots), plus everywhere a little
    _hf = hull_radius_fn(hm)
    _ths = np.linspace(0, 2 * math.pi, 360, endpoint=False)
    _ok = np.array([hm.foot_radius(t, 0.002) >= _hf(t) - 0.03 for t in _ths])
    hot = rng.choice(_ths[_ok], 6)

    FRONT = math.radians(-65.0)          # from the sculpture toward the lift/sweep cameras

    def front_ok(t, half_deg):
        return abs(math.atan2(math.sin(t - FRONT), math.cos(t - FRONT))) <= math.radians(half_deg)

    def pick_th(half_deg=100.0):
        for _ in range(200):
            t = float(hot[rng.integers(0, 6)] + rng.vonmises(0, 4.0)) if rng.random() < 0.55 else \
                float(rng.uniform(0, 2 * math.pi))
            if hm.foot_radius(t, 0.002) >= _hf(t) - 0.03 and front_ok(t, half_deg):
                return t
        cand_ = [t for t in _ths[_ok] if front_ok(t, half_deg)]
        return float(rng.choice(cand_ if cand_ else _ths[_ok]))

    def add_body(diam, th, zc, kind, delay, top=False, chunky=False):
        nonlocal bid, vol
        a = 0.5 * diam * rng.uniform(0.9, 1.2)          # along the wall (tangential)
        b = 0.5 * diam * rng.uniform(0.6, 0.9)          # up the wall
        c = 0.5 * diam * (rng.uniform(0.45, 0.65) if chunky else rng.uniform(0.28, 0.45))   # out of the wall
        nmax = int(900 * (diam / 0.05) ** 3) + 3
        loc, rad = _fill_cluster(rng, (a, b, c), 0.0, nmax, porous=True)
        if len(rad) < 2:
            return
        loc = loc - loc.mean(0)
        Rw = hm.foot_radius(th, max(zc, 0.002))
        if Rw <= 0.05:
            return
        t_ = np.array([-math.sin(th), math.cos(th), 0.0])
        u_ = np.array([0.0, 0.0, 1.0])
        n_ = np.array([math.cos(th), math.sin(th), 0.0])
        off = loc[:, :1] * t_ + loc[:, 1:2] * u_ + loc[:, 2:3] * n_
        ctr = np.array([CX, CY, C.Z_FLOOR]) + n_ * (Rw + 0.30 * c) + u_ * zc
        tunc = _t_uncover(max(zc - 1.3 * b - 0.004, 0.0))
        tdet = _t_uncover(zc + 1.3 * b + 0.004) + delay
        nch = 1 if diam < 0.009 else (2 if diam < 0.018 else int(rng.integers(2, 4)))
        nch = min(nch, len(rad))
        if nch > 1:
            seeds_ = off[rng.choice(len(off), nch, replace=False)]
            ch = np.argmin(((off[:, None, :] - seeds_[None]) ** 2).sum(-1), 1)
        else:
            ch = np.zeros(len(off), int)
        vout = (rng.uniform(0.08, 0.25) / math.sqrt(2 * max(zc, 0.02) / G0)) if top else rng.uniform(0.12, 0.35)
        spin = t_ * rng.uniform(3.0, 9.0)
        for i in range(len(rad)):
            X.append(ctr + off[i])
            R.append(rad[i])
            BODY.append(bid)
            CHUNK.append(ch[i])
            TUNC.append(tunc)
            TDET.append(tdet)
            V0.append(n_ * vout - u_ * 0.05 + np.cross(spin, off[i]))
            KIND.append(kind)
        vol += float(np.sum(4 / 3 * np.pi * rad ** 3))
        bid += 1

    def add_plate(width, height, th, z_top, kind, t_rel):
        """a crust plate lying on the wall: 'width' along it, 'height' up it, 1-2 grains thick; it is seen once the
           rim passes its foot and lets go when the rim passes its top edge (t_rel)"""
        nonlocal bid, vol
        a, b, c = 0.5 * width, 0.5 * height, 0.0
        # one layer on the wall (each grain touching it), a second layer only over the middle, sitting on the first
        pts2, rr2 = [], []
        cand_r = _grain_radii(rng, 4000, FINE[0], FINE[1], 1.5)
        for k_ in range(4000):
            lt, lu = rng.uniform(-a, a), rng.uniform(-b, b)
            if (lt / a) ** 2 + (lu / b) ** 2 > 1.0:
                continue
            rk = float(cand_r[k_])
            if pts2:
                P2 = np.array(pts2)
                if np.any(np.hypot(P2[:, 0] - lt, P2[:, 1] - lu) < 0.93 * (np.array(rr2) + rk)):
                    continue
            pts2.append((lt, lu))
            rr2.append(rk)
        if len(rr2) < 8:
            return False
        inner = [(lt, lu, 0.0) for (lt, lu) in pts2]
        rad_l = list(rr2)
        for (lt, lu), rk in zip(pts2, rr2):
            if (lt / a) ** 2 + (lu / b) ** 2 < 0.28 and rng.random() < 0.8:
                ro = float(_grain_radii(rng, 1, FINE[0], FINE[1], 1.5)[0])
                inner.append((lt + rng.normal(0, 0.0008), lu + rng.normal(0, 0.0008), 0.92 * (rk + ro)))
                rad_l.append(ro)
        loc = np.array(inner)
        rad = np.array(rad_l)
        zc = z_top - b
        Rw0 = hm.foot_radius(th, max(zc, 0.002))
        if Rw0 <= 0.05 or zc - b < 0.004:
            return False
        pts = []
        for (lt, lu, ln), rr in zip(loc, rad):
            z_i = zc + lu
            th_i = th + lt / Rw0
            Rw_i = hm.foot_radius(th_i, max(z_i, 0.002))
            n_i = np.array([math.cos(th_i), math.sin(th_i), 0.0])
            pts.append(np.array([CX, CY, C.Z_FLOOR + z_i]) + n_i * (Rw_i + rr * 0.5 + ln))   # pressed onto the wall
        pts = np.array(pts)
        t_ = np.array([-math.sin(th), math.cos(th), 0.0])
        u_ = np.array([0.0, 0.0, 1.0])
        n_ = np.array([math.cos(th), math.sin(th), 0.0])
        tunc = _t_uncover(max(zc - b - 0.004, 0.0))
        nch = int(rng.integers(3, 7))
        ctr_ = pts.mean(0)
        seeds_ = pts[rng.choice(len(pts), min(nch, len(pts)), replace=False)]
        ch = np.argmin(((pts[:, None, :] - seeds_[None]) ** 2).sum(-1), 1)
        t_fall = math.sqrt(2 * max(zc, 0.02) / G0)
        vout = 1.7 * rng.uniform(0.05, 0.20) / t_fall      # lands ~0.05-0.20 out from the foot, on open marble
        spin = t_ * rng.uniform(3.0, 6.0)          # the top edge leaves first: it tips away from the wall
        for i in range(len(rad)):
            X.append(pts[i])
            R.append(rad[i])
            BODY.append(bid)
            CHUNK.append(ch[i])
            TUNC.append(tunc)
            TDET.append(max(t_rel, tunc + 0.1))
            V0.append(n_ * vout - u_ * 0.03 + np.cross(spin, pts[i] - ctr_))
            KIND.append(kind)
        vol += float(np.sum(4 / 3 * np.pi * rad ** 3))
        bid += 1
        return True

    # v42: the lift's event is crust PLATES on the front of the walls (0.07-0.11 across, a grain or two thick), let go
    # one after another as the rim passes their top edges (1.25-1.85 s), plus 2-3 chunks off the crenellation corners
    plate_budget = 0.66 * target_solid
    rm3 = 4 / 3 * math.pi * (0.5 * (FINE[0] + FINE[1])) ** 3
    n_plates = max(3, int(round(plate_budget / (PACK * 4 / 3 * math.pi * 0.045 * 0.035 * 0.005))))
    t_rels = 1.25 + 0.60 * (np.arange(n_plates) + rng.uniform(0.15, 0.85, n_plates)) / n_plates
    tries = 0
    i_p = 0
    while vol < plate_budget and tries < 400:
        tries += 1
        t_rel = float(t_rels[i_p % n_plates]) + (0.0 if i_p < n_plates else rng.uniform(-0.05, 0.05))
        th = pick_th(88.0)
        top = hmax_th(th)
        z_top = min(rim_dz(t_rel), top - 0.01)
        w_, h_ = rng.uniform(0.07, 0.11), rng.uniform(0.055, 0.085)
        if z_top - h_ < 0.006:
            h_ = max(0.03, z_top - 0.008)
        if add_plate(w_, h_, th, z_top, "plate", t_rel):
            i_p += 1
    for _ in range(int(rng.integers(2, 4))):
        th = pick_th(75.0)
        top = hmax_th(th)
        d = rng.uniform(0.040, 0.052)
        add_body(d, th, max(top - 0.30 * d - 0.012, 0.05), "chunk_top", rng.uniform(0.0, 0.10), top=True, chunky=True)
    # (v30's wall clods are replaced by the plates)
    clod_budget = 0.0
    # v30: CLODS carry most of the sand (0.04-0.06 across, 150-400 fine grains), on the top edges and the walls,
    # staggered up the wall so the rim uncovers them one after another; ~10 crumbs; singles rain from the rim line
    clod_budget = 0.70 * target_solid
    zs_order = []
    while vol < clod_budget:
        th = pick_th()
        top = hmax_th(th)
        d = rng.uniform(0.040, 0.060)
        if rng.random() < 0.35:
            add_body(d, th, max(top - 0.30 * d - 0.012, 0.05), "clod_top", rng.uniform(0.0, 0.12), top=True, chunky=True)
        else:
            add_body(d, th, rng.uniform(0.02, max(0.04, top - 0.05)), "clod", rng.uniform(0.0, 0.18), chunky=True)
    for _ in range(6):
        th = pick_th()
        top = hmax_th(th)
        add_body(rng.uniform(0.015, 0.025), th, rng.uniform(0.01, max(0.02, top - 0.02)), "crumb",
                 rng.uniform(0.0, 0.35))
    # the squeeze: sand pressed out from under the mold's foot by the twist (hidden under the plastic until out)
    nsq = int(round(60 * max(1.0, target_solid / 0.00023) ** 0.5))
    for _ in range(nsq):
        th = pick_th()
        rb = hm.foot_radius(th, 0.002)
        rm = mh.foot_radius(th, 0.002) if mh is not None else rb + 0.06
        rg = float(_grain_radii(rng, 1, FINE[0], FINE[1], 1.5)[0])
        t0 = round(rng.uniform(C.EV["twist"][0] + 0.02, C.EV["twist"][1] - 0.05) * FPS) / FPS - 1e-4
        # born at the twisted foot's edge in the very frame it is first seen (half under it): seen coming out from
        # under the plastic, not beside it
        rm_t = mh.foot_radius(th - C.lift_twist(t0 + 1e-4), 0.002) if mh is not None else rm
        rr = max(rb + rg + 0.002, rm_t - 0.45 * rg)
        n_ = np.array([math.cos(th), math.sin(th), 0.0])
        X.append(np.array([CX, CY, C.Z_FLOOR + rg]) + n_ * rr)
        R.append(rg)
        BODY.append(-1)
        CHUNK.append(0)
        TUNC.append(t0)
        TDET.append(t0)
        V0.append(n_ * rng.uniform(0.15, 0.45) + np.array([0, 0, 0.02]))
        KIND.append("squeeze")
        vol += 4 / 3 * np.pi * rg ** 3
    # grains shed along the rim line as it rises (and off the top edge as it clears it): the rest of the volume
    while vol < target_solid:
        th = pick_th()
        top = hmax_th(th)
        rg = float(_grain_radii(rng, 1, FINE[0], FINE[1], 1.5)[0])
        z = max(top - 0.04, 0.02) * rng.random() ** 0.8
        Rw = hm.foot_radius(th, max(z, 0.002))
        if Rw <= 0.05 or Rw - hm.foot_radius(th, z + 0.04) > 0.035:
            continue
        zz_ = np.linspace(0.004, max(z - 0.01, 0.005), 10)
        rz_ = np.array([hm.foot_radius(th, q) for q in zz_])
        if np.any(np.diff(rz_[::-1]) > 0.035 * (zz_[1] - zz_[0]) / 0.04 + 0.004):
            continue
        if hm.foot_radius(th, 0.002) < _hf(th) - 0.008:
            continue                      # not over a hollow in the foot the bristles cannot reach into
        n_ = np.array([math.cos(th), math.sin(th), 0.0])
        X.append(np.array([CX, CY, C.Z_FLOOR + z]) + n_ * (Rw + rg * 0.3))
        R.append(rg)
        BODY.append(-1)
        CHUNK.append(0)
        tu = _t_uncover(max(z - rg - 0.002, 0.0))
        TUNC.append(tu)
        TDET.append(_t_uncover(z + rg + 0.002) + rng.uniform(0.0, 0.05))
        vo = max(rng.uniform(0.06, 0.22), rng.uniform(0.015, 0.04) / math.sqrt(2 * max(z, 0.01) / G0)) + \
            (0.35 * rng.random() + 0.2 if z > top - 0.06 else 0.0)        # lands clear of the foot
        V0.append(n_ * vo - np.array([0, 0, rng.uniform(0.0, 0.1)]))
        KIND.append("shed")
        vol += 4 / 3 * np.pi * rg ** 3
    return dict(X=np.array(X, float), R=np.array(R, float), BODY=np.array(BODY, int), CHUNK=np.array(CHUNK, int),
                TUNC=np.array(TUNC), TDET=np.array(TDET), V0=np.array(V0, float), KIND=np.array(KIND), nb=bid,
                rng=rng)


def simulate(k=0, seed=0, tag="v1", flick_target=None, verbose=True):
    import json
    import time as _time
    from scipy.spatial import cKDTree
    import brush as BRM
    t_start = _time.time()
    ground = Ground(k)
    hm = HMap(k)
    sdf = SculptSDF(hm)
    # the loose sand is exactly what fills the next mold (packed), and it all comes off this sculpture
    target_solid = ground.cav_volume * PACK
    mh = HMap(k, "sand_mhmap") if os.path.exists(os.path.join(C.ROOT, "cache", f"sand_mhmap_{k}.npz")) else None
    src = make_sources(k, seed, target_solid, hm, mh)
    rng = src["rng"]
    bp = BrushPath(flick_target or (0.0, 0.47), k)
    x = src["X"]
    r = src["R"]
    body = src["BODY"].copy()          # split and dissolved in place; src["BODY"] keeps the original pieces
    chunk = src["CHUNK"].copy()
    tunc = src["TUNC"]
    # nothing moves before it is in view: a grain still under the mold waits there (Astra: shed grains used to
    # travel hidden and appear 7-15 radii from where they lay)
    tsp = np.maximum(src["TDET"], tunc + 1.5 / FPS)   # seen at rest where it lies for a frame or two, then moves
    kind = src["KIND"]
    bid = src["nb"]
    v = np.zeros_like(x)
    v0 = src["V0"]
    N = len(r)
    mass = (r / G_RMAX) ** 3
    rmax_all = float(r.max())
    fill_gain = 1.0
    vabs = 0.0                        # packed volume already under the fill's level
    print(f"[sim] k{k} grains {N} (bodies {bid}); kinds " +
          ", ".join(f"{kk}:{int((kind == kk).sum())}" for kk in np.unique(kind)))
    winv = 1.0 / mass
    q = q_from_rotvec(rng.normal(0, 1, (N, 3)) * 3.0)
    omega = np.zeros((N, 3))
    active = np.zeros(N, bool)
    absorbed = np.zeros(N, bool)
    sinking = np.zeros(N, int)          # frames left while an absorbed grain settles into the fill
    dying = np.zeros(N, int)            # frames left while a stray grain shrinks away (never pops)
    dying_len = np.ones(N, int)
    rec_shrink = np.zeros((NF, N), np.float32)
    rest_fr = np.zeros(N, int)
    hit_time = np.full(N, -1.0)       # first time a body grain was hit by the brush
    # body rest frames
    nb_max = bid + 4 * bid + 8
    rest = np.zeros((N, 3))
    q0 = q.copy()
    next_bid = bid

    def set_rest(ids_mask):
        """use current positions as the rest shape of the bodies in ids_mask (grain mask)"""
        nonlocal rest, q0
        idx = np.nonzero(ids_mask & (body >= 0))[0]
        if len(idx) == 0:
            return
        b = body[idx]
        m = mass[idx]
        M = np.bincount(b, m, minlength=next_bid + 1)
        cc = np.stack([np.bincount(b, m * x[idx, a], minlength=next_bid + 1) for a in range(3)], 1) / \
            np.maximum(M, 1e-12)[:, None]
        rest[idx] = x[idx] - cc[b]
        q0[idx] = q[idx]

    # spawn rest shapes are their offsets from the body centre (bodies are rigid from birth)
    set_rest(np.ones(N, bool))

    def split_body(b_ids):
        """each body in b_ids breaks along its chunk labels into separate bodies (single grains go free)"""
        nonlocal next_bid
        changed = np.zeros(N, bool)
        for b in b_ids:
            idx = np.nonzero(body == b)[0]
            labs = np.unique(chunk[idx])
            if len(labs) <= 1:
                body[idx] = -1          # already a single chunk: it crumbles to grains
                changed[idx] = True
                continue
            for lab in labs:
                sub = idx[chunk[idx] == lab]
                if len(sub) <= 2:
                    body[sub] = -1
                else:
                    body[sub] = next_bid
                    next_bid += 1
                    # sub-chunks crumble further: a big piece into several, a small one (<= 12) stays one
                    m = len(sub)
                    nch = 1 if m <= 12 else int(np.clip(m // 30 + rng.integers(1, 3), 2, 8))
                    if nch > 1:
                        sd = x[sub][rng.choice(m, nch, replace=False)]
                        chunk[sub] = np.argmin(((x[sub][:, None] - sd[None]) ** 2).sum(-1), 1)
                    else:
                        chunk[sub] = 0
                changed[sub] = True
        set_rest(changed)

    # ---------------- recording
    rec_pos = np.zeros((NF, N, 3), np.float32)
    rec_rot = np.zeros((NF, N, 3), np.float32)
    rec_vis = np.zeros((NF, N), np.float32)
    rec_level = np.zeros(NF)
    lostflag = np.zeros(N, bool)
    cause = np.zeros(N, int)        # why a grain stopped being drawn: 1 packed under the fill, 2 under the strike-off
    herd_speed = rng.uniform(0.08, 0.25, N)
    toss_t = np.full(N, -1.0)
    plate_bodies = set(np.unique(body[(body >= 0) & (kind == "plate")]).tolist())
    sinking = np.zeros(N, bool)
    sink_f0 = np.zeros(N, int)
    sink_z0 = np.zeros(N)
    sink_zend = np.zeros(N)
    tossed = np.zeros(N, bool)
    inflight = np.zeros(N, bool)
    tpos0 = np.zeros((N, 3))
    tvel = np.zeros((N, 3))
    touched = np.zeros(N, bool)
    broke = set()
    landed_vol = np.zeros(NF)
    impacts = []
    patter = np.zeros(NF)
    pour = np.zeros(NF)
    contact_n = np.zeros(NF)
    misses = 0
    lost_log = []
    dt = 1.0 / (FPS * SUB)
    HX = BRM.HEAD_L / 2 + 0.008
    HY = BRM.HEAD_W / 2 + 0.006
    in_cav_prev = np.zeros(N, bool)
    stroke_names = {n for n, a, b in bp.strokes}

    for f in range(NF):
        s_frame = f / FPS
        # ---- per-frame: spawn
        newb = (~active) & (~absorbed) & (~sinking) & (tsp <= s_frame)
        if np.any(newb):
            active |= newb
            v[newb] = v0[newb]
        for sub in range(SUB):
            s = s_frame + sub * dt
            g = G0 / (8.0 ** (0.85 * float(ease((s - 4.7) / 1.0))))
            act = np.nonzero(active)[0]
            if len(act) == 0:
                continue
            xp = x[act].copy()
            vv = v[act]
            vv[:, 2] -= g * dt
            xa = xp + vv * dt
            ra = r[act]
            wa = winv[act]
            ba = body[act]
            # -- sculpture
            near = (np.hypot(xa[:, 0] - CX, xa[:, 1] - CY) < 0.62) & (xa[:, 2] < C.Z_FLOOR + 0.86)
            if np.any(near):
                sd, nrm = sdf.query(xa[near])
                pen = ra[near] - sd
                hitm = pen > 0
                if np.any(hitm):
                    ii = np.nonzero(near)[0][hitm]
                    xa[ii] += nrm[hitm] * pen[hitm][:, None]
            # -- brush
            seg = bp.seg(s)
            bpose = bp.pose(s)
            in_box = np.zeros(len(act), bool)
            bvel = np.zeros(3)
            # only strokes (and the touch-down of the approach) push sand; a brush in the air between strokes
            # must not catch the tops of piles and fling them
            if seg in stroke_names or (seg == "approach" and bpose[2] < C.Z_FLOOR + 0.006):
                yaw = bpose[3]
                cyw, syw = math.cos(yaw), math.sin(yaw)
                d = xa[:, :2] - bpose[:2]
                lx = d[:, 0] * cyw + d[:, 1] * syw
                ly = -d[:, 0] * syw + d[:, 1] * cyw
                tip_z = bpose[2]
                lz = xa[:, 2] - tip_z
                in_box = (np.abs(lx) < HX + ra) & (np.abs(ly) < HY + ra) & (lz < BRM.BR_L * 0.8) & \
                    (lz > PRESS - 0.006) & (xa[:, 2] > C.Z_FLOOR - 0.004)
                if seg in ("level", "flick") or (seg == "push" and s > 5.30):
                    # over the mold the bristles do not shove sand about (it would be thrown out of the cup); they
                    # carry flange sand to the openings (below) and press the heap's top in (strike-off)
                    in_box &= ((xa[:, 0] - MX) ** 2 + (xa[:, 1] - MY) ** 2) > (MOLD_R + (0.035 if seg == "level" else 0.006)) ** 2
                if np.any(in_box):
                    pn = bp.pose(s + dt)
                    mv = pn[:2] - bpose[:2]
                    bvel[:2] = mv / dt
                    mvl_y = -mv[0] * syw + mv[1] * cyw
                    sgn = 1.0 if mvl_y >= 0 else -1.0
                    ii = np.nonzero(in_box)[0]
                    dfront = (HY + ra[ii]) - sgn * ly[ii]
                    dback = (HY + ra[ii]) + sgn * ly[ii]
                    dxp = (HX + ra[ii]) - lx[ii]
                    dxm = (HX + ra[ii]) + lx[ii]
                    dtop = BRM.BR_L * 0.8 - lz[ii]
                    D = np.stack([dfront * 0.3, dback * 6.0, dxp * 50, dxm * 50,
                                  dtop * (50.0 if seg in ("push", "flick", "sweep1", "sweep2") else 3.0)], 1)
                    ch = np.argmin(D, 1)
                    lx2, ly2, lz2 = lx[ii].copy(), ly[ii].copy(), lz[ii].copy()
                    m0 = ch == 0
                    ly2[m0] = sgn * (HY + ra[ii][m0])
                    m1 = ch == 1
                    ly2[m1] = -sgn * (HY + ra[ii][m1])
                    m2 = ch == 2
                    lx2[m2] = HX + ra[ii][m2]
                    m3 = ch == 3
                    lx2[m3] = -(HX + ra[ii][m3])
                    m4 = ch == 4
                    lz2[m4] = BRM.BR_L * 0.8
                    # friction with the bristle face: carried a little along with the head
                    mvl_x = mv[0] * cyw + mv[1] * syw
                    lx2[m0] += 0.35 * mvl_x
                    xa[ii, 0] = bpose[0] + lx2 * cyw - ly2 * syw
                    xa[ii, 1] = bpose[1] + lx2 * syw + ly2 * cyw
                    xa[ii, 2] = tip_z + lz2
                    gi = act[ii]
                    hb = gi[body[gi] >= 0]
                    if len(hb):
                        first = hit_time[hb] < 0
                        hit_time[hb[first]] = s
                    if sub == 0:
                        contact_n[f] = max(contact_n[f], len(ii))
                    # strike-off: whatever the bristles meet over the mold is folded into the flush fill
                    if seg == "level" and False:
                        inm = ((xa[ii, 0] - MX) ** 2 + (xa[ii, 1] - MY) ** 2) < (MOLD_R + 0.004) ** 2
                        if np.any(inm):
                            gm = act[ii[inm]]
                            ground.deposit(x[gm, 0], x[gm, 1], 4 / 3 * np.pi * r[gm] ** 3 / PACK)
                            absorbed[gm] = True
                            active[gm] = False
            # -- strike-off: behind the leading face the fill is dead flush; loose grains there fold into it
            if seg == "level":
                pnx = bp.pose(s + dt)
                sgl = 1.0 if pnx[1] >= bpose[1] else -1.0
                y_lead = bpose[1] + sgl * HY
                y_trail = bpose[1] - sgl * HY
                rel = (xa[:, 1] - y_trail) * sgl
                inx = np.abs(xa[:, 0] - bpose[0]) < HX
                under = (rel > 0.02) & ((xa[:, 1] - y_lead) * sgl < 0.01) & inx & \
                    (xa[:, 2] > C.Z_FLOOR + 0.2 * ra) & (xa[:, 2] < C.Z_FLOOR + 0.05) & ground.in_cavity(xa[:, 0], xa[:, 1])
                if np.any(under):
                    ny2 = xa[under, 1] + (pnx[1] - bpose[1])
                    keep2 = ground.in_cavity(xa[under, 0], ny2)
                    iu = np.nonzero(under)[0]
                    xa[iu[keep2], 1] = ny2[keep2]
                # pressed in under the bristles' trailing strip (hidden by them), whatever lies loose on the level
                inm = (rel < 0.02) & (rel > 0.0) & (xa[:, 2] < C.Z_FLOOR + 0.05) & \
                    (xa[:, 2] > ground.level - 0.5 * ra) & inx & ground.in_cavity(xa[:, 0], xa[:, 1])
                # the last stragglers on the flange and at the lip are swept into the mouth under the same strip
                inm |= (rel < 0.02) & (rel > 0.0) & inx & (xa[:, 2] > C.Z_FLOOR - 0.004) & (xa[:, 2] < C.Z_FLOOR + 0.03) & \
                    ~ground.in_cavity(xa[:, 0], xa[:, 1]) & \
                    (ground.support(xa[:, 0], xa[:, 1]) |
                     ((xa[:, 1] >= C.POCKET_BACK - 0.002) & (xa[:, 1] < C.POCKET_BACK + 0.02) & (np.abs(xa[:, 0] - ground.xc) < 0.03)))
                if np.any(inm):
                    gm = act[inm]
                    absorbed[gm] = True
                    active[gm] = False
                    cause[gm] = 2
                    xa[inm, 2] = np.minimum(xa[inm, 2], C.Z_FLOOR - ra[inm])
                    vabs += float(np.sum(4 / 3 * np.pi * r[gm] ** 3 / PACK))
                    ground.level = max(ground.level, ground.level_for(vabs))
            # -- bristles over the cup's flange carry the sand there into the nearest opening (it then falls in)
            if seg in ("push", "flick", "level", "hop1", "hop2") or (seg == "pour"):
                fl = (((xa[:, 0] - MX) ** 2 + (xa[:, 1] - MY) ** 2 < (MOLD_R + 0.004) ** 2) |
                      ((np.abs(xa[:, 0] - MX) < 0.22) & (xa[:, 1] > C.POCKET_BACK - 0.01) & (xa[:, 1] < C.POCKET_BACK + 0.07))) & \
                    (xa[:, 2] > C.Z_FLOOR - 0.003) & (xa[:, 2] < C.Z_FLOOR + 0.10) & ~ground.in_cavity(xa[:, 0], xa[:, 1])
                if seg in stroke_names:
                    yaw_ = bpose[3]
                    dxb, dyb = xa[:, 0] - bpose[0], xa[:, 1] - bpose[1]
                    lxb = dxb * math.cos(yaw_) + dyb * math.sin(yaw_)
                    lyb = -dxb * math.sin(yaw_) + dyb * math.cos(yaw_)
                    fl &= (np.abs(lxb) < HX + 0.01) & (np.abs(lyb) < HY + 0.03) & (xa[:, 2] < bpose[2] + 0.05)
                else:
                    fl &= False
                if np.any(fl):
                    fi_ = np.nonzero(fl)[0]
                    vec, dist_ = ground.toward_opening(xa[fi_, 0], xa[fi_, 1])
                    offm = ~ground.support(xa[fi_, 0], xa[fi_, 1], 0.002)
                    vec[offm, 0] = MX - xa[fi_[offm], 0]
                    vec[offm, 1] = MY - xa[fi_[offm], 1]
                    dist_ = np.where(offm, np.hypot(vec[:, 0], vec[:, 1]), dist_)
                    nrm_ = np.maximum(np.linalg.norm(vec, axis=1), 1e-9)
                    spd_ = herd_speed[act[fi_]] * (6.0 if seg == "level" else 1.0)
                    step = np.minimum(dist_ + 0.0015, spd_ * dt)
                    xa[fi_, 0] += vec[:, 0] / nrm_ * step
                    xa[fi_, 1] += vec[:, 1] / nrm_ * step
            # -- in the cup, sand heaped above the level avalanches down: toward where the level lies open, or (on
            #    the open level) away from where the stream lands
            if ground.level > ground._hs[0] - 1.0:
                inc_ = ground.in_cavity(xa[:, 0], xa[:, 1])
                spd_v = np.linalg.norm(xa - xp, axis=1) / dt
                loc_ = np.maximum(C.Z_FLOOR - ground._cav_h(xa[:, 0], xa[:, 1]), ground.level)
                _v_all, _d_all = ground.toward_exposed(xa[:, 0], xa[:, 1])
                # on the cup's steep inner walls (dry, above the level) sand does not stay: it slides down
                onwall = inc_ & (_d_all >= 0.002) & (_d_all < 0.03) & \
                    (C.Z_FLOOR - ground._cav_h(xa[:, 0], xa[:, 1]) > ground.level + 0.006)
                high = inc_ & ((xa[:, 2] > loc_ + 2.2 * ra) | onwall) & (spd_v < 0.9)
                if np.any(high):
                    hi_ = np.nonzero(high)[0]
                    vec3, dist3 = _v_all[hi_], _d_all[hi_]
                    away = dist3 < 0.002
                    # on the open level: away from the heap's centre (the in-cup sand's mean), outward
                    cxm, cym = float(xa[hi_, 0].mean()), float(xa[hi_, 1].mean())
                    vec3[away, 0] = xa[hi_[away], 0] - cxm + rng.normal(0, 0.002, int(away.sum()))
                    vec3[away, 1] = xa[hi_[away], 1] - cym + rng.normal(0, 0.002, int(away.sum()))
                    n3_ = np.maximum(np.linalg.norm(vec3, axis=1), 1e-9)
                    exc = np.where(onwall[hi_], 1.0, np.clip((xa[hi_, 2] - loc_[hi_] - 2.2 * ra[hi_]) / 0.01, 0.2, 1.0))
                    st3 = 1.2 * exc * dt
                    nx_ = xa[hi_, 0] + vec3[:, 0] / n3_ * st3
                    ny_ = xa[hi_, 1] + vec3[:, 1] / n3_ * st3
                    okm = ground.in_cavity(nx_, ny_)
                    # spreading on the open level stays on it (does not climb onto the dry terraces)
                    okm &= ~away | (C.Z_FLOOR - ground._cav_h(nx_, ny_) < ground.level - 0.0005)
                    xa[hi_[okm], 0] = nx_[okm]
                    xa[hi_[okm], 1] = ny_[okm]
                    if os.environ.get("SAND_DBG") and sub == 0 and f % 5 == 0:
                        print("[aval]", f, "high", len(hi_), "away", int(away.sum()), "moved", int(okm.sum()),
                              "dist3 pct", np.round(np.percentile(dist3, [10, 50, 90]), 4).tolist(), flush=True)
            # -- the flange is about one grain wide: a grain resting on it overhangs the opening and topples in
            onfl = (xa[:, 2] > C.Z_FLOOR - 0.002) & (xa[:, 2] < C.Z_FLOOR + 0.03) & \
                ground.support(xa[:, 0], xa[:, 1]) & ~ground.in_cavity(xa[:, 0], xa[:, 1])
            if np.any(onfl):
                fi2 = np.nonzero(onfl)[0]
                vec2, dist2 = ground.toward_opening(xa[fi2, 0], xa[fi2, 1])
                z2 = np.linalg.norm(vec2, axis=1) < 1e-6
                vec2[z2, 0] = ground.x_deep - xa[fi2[z2], 0]
                vec2[z2, 1] = ground.y_deep - xa[fi2[z2], 1]
                dist2 = np.where(z2, ra[fi2], dist2)
                n2 = np.maximum(np.linalg.norm(vec2, axis=1), 1e-9)
                st2 = np.minimum(dist2 + 0.6 * ra[fi2], 0.8 * dt)
                xa[fi2, 0] += vec2[:, 0] / n2 * st2
                xa[fi2, 1] += vec2[:, 1] / n2 * st2
            # -- the bristle field cups what it pushes
            if seg in stroke_names:
                yaw = bpose[3]
                cyw, syw = math.cos(yaw), math.sin(yaw)
                d = xa[:, :2] - bpose[:2]
                lx = d[:, 0] * cyw + d[:, 1] * syw
                ly = -d[:, 0] * syw + d[:, 1] * cyw
                pn = bp.pose(s + dt)
                mvl_y = -(pn[0] - bpose[0]) * syw + (pn[1] - bpose[1]) * cyw
                sg = 1.0 if mvl_y >= 0 else -1.0
                ahead = sg * ly - HY
                lane = (ahead > -0.01) & (ahead < 0.09) & (np.abs(lx) < HX + (0.12 if seg == "push" else 0.03)) & \
                    (xa[:, 2] < bpose[2] + 0.12)
                if seg in ("push",) + (("sweep1", "sweep2") if os.environ.get("SAND_SWEEP_CURL") else ()):
                    # the ends of the head curl what spills round them back in, in front of the bristles (sand does
                    # not escape round a broom's ends and get left behind); in a sweep only the outer end does
                    endz = (np.abs(lx) > HX - 0.05) & (np.abs(lx) < HX + 0.14) & (ahead > -0.13) & (ahead < 0.10) & \
                        (xa[:, 2] < bpose[2] + 0.12) & (xa[:, 1] >= C.POCKET_BACK)
                    if seg != "push":
                        endz &= np.hypot(xa[:, 0] - CX, xa[:, 1] - CY) > np.hypot(bpose[0] - CX, bpose[1] - CY)
                    if np.any(endz):
                        ei = np.nonzero(endz)[0]
                        dlx = -np.sign(lx[ei]) * 0.35 * dt
                        dly = sg * np.clip(0.01 - ahead[ei], 0.0, None) * 4.0 * dt
                        xa[ei, 0] += dlx * cyw - dly * syw
                        xa[ei, 1] += dlx * syw + dly * cyw
                if np.any(lane):
                    if seg in ("push", "flick"):
                        lim = 0.075
                        rate = 0.10 if bpose[1] > 0.55 else 0.40
                    elif seg == "sweep2" and s > C.EV["sweep2"][0] + 0.5 * (C.EV["sweep2"][1] - C.EV["sweep2"][0]):
                        lim = 0.075
                        rate = 0.9
                    else:
                        lim = HX - 0.05
                        rate = 0.6
                    if seg in ("push", "flick"):
                        # herd toward the cup's centre line (not the brush's: the flick sits off to one side), and
                        # leave alone what is already on the mold
                        dxm_ = xa[:, 0] - ground.xc
                        offmold = ~ground.support(xa[:, 0], xa[:, 1])
                        over = np.abs(dxm_) - lim
                        mm = lane & (over > 0) & offmold
                        if np.any(mm):
                            xa[mm, 0] += -np.sign(dxm_[mm]) * np.minimum(over[mm], 0.004) * rate * 10 * dt * FPS
                    else:
                        over = np.abs(lx) - lim
                        mm = lane & (over > 0)
                        if np.any(mm):
                            shift = -np.sign(lx[mm]) * np.minimum(over[mm], 0.004) * rate * (SUB / 10.0) * 10 * dt * FPS
                            xa[mm, 0] += shift * cyw
                            xa[mm, 1] += shift * syw
            # -- grain-grain contacts (several passes once the brush works: a heap must keep its volume)
            for _pass in range(int(os.environ.get('SAND_PASSES', '3')) if s >= C.EV['sweep1'][0] else 1):
                tree = cKDTree(xa)
                pairs = tree.query_pairs(2 * rmax_all + 1e-5, output_type="ndarray")
                if len(pairs):
                    i, j = pairs[:, 0], pairs[:, 1]
                    dvec = xa[i] - xa[j]
                    dist = np.linalg.norm(dvec, axis=1)
                    pen = ra[i] + ra[j] - dist
                    keep = (pen > 0) & ~((ba[i] >= 0) & (ba[i] == ba[j]))
                    i, j, dvec, dist, pen = i[keep], j[keep], dvec[keep], dist[keep], pen[keep]
                    if len(i):
                        nrm = dvec / np.maximum(dist, 1e-9)[:, None]
                        wsum = wa[i] + wa[j]
                        corr = nrm * pen[:, None]
                        # friction
                        drel = (xa[i] - xp[i]) - (xa[j] - xp[j])
                        dtan = drel - (drel * nrm).sum(1)[:, None] * nrm
                        lt = np.linalg.norm(dtan, axis=1)
                        fr = np.where(lt < MU_S * pen, 1.0, np.minimum(MU_K * pen / np.maximum(lt, 1e-12), 1.0))
                        corr_t = dtan * fr[:, None] * (1.0 if _pass == 0 else 0.0)
                        di = (corr - corr_t) * (wa[i] / wsum)[:, None]
                        dj = (-corr + corr_t) * (wa[j] / wsum)[:, None]
                        # squeezed side by side on a floor, sand climbs: the upper (or a random) one rides up onto
                        # the other, so a pressed heap piles up instead of the grains passing into each other
                        sq_ = (pen > 0.12 * (ra[i] + ra[j])) & (s >= C.EV["sweep1"][0])
                        climb = None
                        if np.any(sq_):
                            up_i = np.where(np.abs(xa[i, 2] - xa[j, 2]) > 1e-4, xa[i, 2] > xa[j, 2],
                                            rng.random(len(i)) < 0.5)
                            lift = 0.6 * pen * sq_
                            n_act0 = len(act)
                            climb = np.bincount(i, np.where(up_i, lift, 0.0), minlength=n_act0) + \
                                np.bincount(j, np.where(~up_i, lift, 0.0), minlength=n_act0)
                        n_act = len(act)
                        cnt = np.bincount(i, minlength=n_act) + np.bincount(j, minlength=n_act)
                        acc = np.zeros((n_act, 3))
                        for a in range(3):
                            acc[:, a] = np.bincount(i, di[:, a], minlength=n_act) + np.bincount(j, dj[:, a],
                                                                                                minlength=n_act)
                        xa += acc / np.maximum(cnt, 1)[:, None] * 1.3
                        if climb is not None:
                            # a grain that rides up is placed, not thrown: no velocity from it
                            cl_ = climb / np.maximum(cnt, 1)
                            xa[:, 2] += cl_
                            xp[:, 2] += cl_
            # -- the heap in front of the bristles slumps: what rides above ~4 grains rolls down its front slope
            if False and seg in ("push", "flick"):
                yw_ = bpose[3]
                fwd = np.array([math.sin(yw_), -math.cos(yw_)]) if False else np.array([0.0, -1.0])
                slump = (xa[:, 1] >= C.POCKET_BACK) & (xa[:, 1] < bpose[1] - 0.04) & (xa[:, 1] > bpose[1] - 0.22) & \
                    (np.abs(xa[:, 0] - bpose[0]) < 0.2) & (xa[:, 2] > C.Z_FLOOR + 0.026)
                if np.any(slump):
                    si_ = np.nonzero(slump)[0]
                    xa[si_, 1] += fwd[1] * 0.35 * dt * np.clip((xa[si_, 2] - C.Z_FLOOR - 0.026) / 0.01, 0.3, 1.5)
            # -- along the lip the front of the heap slides toward the lane, where it tips over
            if s >= C.EV["pour"][0] - 0.2:
                at_lip = (xa[:, 1] < C.POCKET_BACK + 0.014) & (xa[:, 1] > C.POCKET_BACK - 0.004) & \
                    (xa[:, 2] < C.Z_FLOOR + 0.03) & (np.abs(xa[:, 0] - ground.xc) > ground.lane_half) & \
                    (np.abs(xa[:, 0] - ground.xc) < 0.12)
                if np.any(at_lip):
                    li_ = np.nonzero(at_lip)[0]
                    xa[li_, 0] -= np.sign(xa[li_, 0] - ground.xc) * 0.12 * dt
            # -- the bristles shove the front of the ridge off the ledge: it is tossed over the gap into the cup
            if seg in ("push", "pour", "flick") or s >= C.EV["pour"][0]:
                ga = act
                leav = (xa[:, 1] < C.POCKET_BACK + 0.6 * ra + 0.0015) & (xa[:, 1] > ground.yc_plastic - 0.004) & \
                    (xa[:, 2] > C.Z_FLOOR - 0.002) & (xa[:, 2] < C.Z_FLOOR + 0.10) & (toss_t[ga] < 0) & \
                    (np.abs(xa[:, 0] - ground.xc) < ground.lane_half + 0.008) & ~tossed[ga] & \
                    ~ground.support(xa[:, 0], xa[:, 1])
                if np.any(leav):
                    ti = np.nonzero(leav)[0]
                    nmax_ = max(1, int(round(N / (0.5 * FPS * SUB))))      # a steady stream, ~0.5 s for all of it
                    if len(ti) > nmax_:
                        ti = ti[np.argsort(xa[ti, 1])[:nmax_]]
                    # shoved off the lip at the bristles' pace with a little hop that clears the flange; it falls
                    # in a narrow stream and lands on the open level (further in while the cup is deep)
                    # shoved off the lip at the bristles' pace (~0.5): clears the flange, sails over the near
                    # terrace and drops onto the open level in the deep middle
                    # aimed through the arm's tip so the stream stays over the opening
                    tx = np.full(len(ti), ground.xc)
                    ty = np.full(len(ti), ground.yc_open - 0.008)
                    dvx, dvy = tx - xa[ti, 0], ty - xa[ti, 1]
                    dl = np.maximum(np.hypot(dvx, dvy), 1e-6)
                    # the arc lands on the open level near the deep middle (a little short or long of it)
                    # fast enough that it clears the plastic's back edge before it has dropped half a grain
                    gg = max(g, 1e-6)
                    # its throw carries it to the deep middle of the cup at the level's current depth (early on it
                    # skims the plastic's back edge; near the top it clears it outright)
                    Dd = np.maximum(xa[ti, 2] - (ground.level + ra[ti]), 0.004)
                    dl_deep = np.hypot(ground.xc - xa[ti, 0], ground.y_deep - xa[ti, 1])
                    sp = np.clip(dl_deep / np.sqrt(2 * Dd / gg), 0.4 * math.sqrt(gg / 6.8), 1.2) * \
                        rng.uniform(0.92, 1.08, len(ti))
                    vv[ti, 0] = dvx / dl * sp
                    vv[ti, 1] = dvy / dl * sp
                    vv[ti, 2] = 0.0
                    xp[ti] = xa[ti] - vv[ti] * dt
                    toss_t[ga[ti]] = s
                    tossed[ga[ti]] = True
                    inflight[ga[ti]] = True
                    tpos0[ga[ti]] = xa[ti]
                    tvel[ga[ti]] = vv[ti]
            # -- ground (floor, pocket, mold, fill), with walls and friction
            gz = ground.height(xa[:, 0], xa[:, 1])
            # a grain over a gap narrower than itself (pocket wall | mold flange) rests on its edges
            gap = (gz < C.Z_FLOOR - 0.01) & (np.abs(xa[:, 0] - MX) < MOLD_R + 0.01) & \
                (xa[:, 1] > MY) & (xa[:, 1] < C.POCKET_BACK + 0.001) & \
                ~ground.in_cavity(xa[:, 0], xa[:, 1])
            if np.any(gap):
                gi2 = np.nonzero(gap)[0]
                sup = gz[gi2].copy()
                for ox, oy in ((0.85, 0), (-0.85, 0), (0, 0.85), (0, -0.85), (0.6, 0.6), (-0.6, 0.6), (0.6, -0.6),
                               (-0.6, -0.6)):
                    h_ = ground.height(xa[gi2, 0] + ox * ra[gi2], xa[gi2, 1] + oy * ra[gi2])
                    inc = ground.in_cavity(xa[gi2, 0] + ox * ra[gi2], xa[gi2, 1] + oy * ra[gi2])
                    sup = np.maximum(sup, np.where(inc, sup, h_))
                gz[gi2] = sup
            pen = gz + ra - xa[:, 2]
            hit = pen > 0
            if np.any(hit):
                ii = np.nonzero(hit)[0]
                # walked sideways into ground that stands higher than the grain's underside: a wall, step back
                wi = ii[(xp[ii, 2] - ra[ii]) < gz[ii] - 0.003]
                xa[wi, :2] = xp[wi, :2]
                gz2 = ground.height(xa[ii, 0], xa[ii, 1])
                if np.any(gap):
                    gz2 = np.where(gap[ii], np.maximum(gz2, gz[ii]), gz2)
                pen2 = gz2 + ra[ii] - xa[ii, 2]
                ok = pen2 > 0
                ii, pen2 = ii[ok], pen2[ok]
                xa[ii, 2] += pen2
                # the rising fill lifts what lies on it; that lift is not a kick (no launch off the level)
                on_lvl = (np.abs(gz2[ok] - ground.level) < 1e-7) & ground.in_cavity(xa[ii, 0], xa[ii, 1])
                xp[ii[on_lvl], 2] += pen2[on_lvl]
                dh = xa[ii, :2] - xp[ii, :2]
                lh = np.linalg.norm(dh, axis=1)
                fr = np.where(lh < MU_FLOOR * pen2 * 1.5, 1.0, np.minimum(MU_FLOOR * pen2 / np.maximum(lh, 1e-12),
                                                                          1.0))
                xa[ii, :2] -= dh * fr[:, None]
                vpre = -vv[ii, 2]
                big = vpre > 0.4
                if np.any(big):
                    gb = act[ii[big]]
                    bb = body[gb]
                    isb = bb >= 0
                    if np.any(isb):
                        ub_, first_ = np.unique(bb[isb], return_index=True)
                        vb_ = vpre[big][isb][first_]
                        impacts.extend(zip([s] * len(ub_), vb_.tolist(), ub_.tolist()))
                    patter[f] += float(np.minimum(vpre[big][~isb], 6.0).sum())
            # -- a lip at the flange's edge and the pocket's edge: sand on the rim plane only leaves it into the cup
            onrim = (xa[:, 2] > C.Z_FLOOR - 0.006) & (xa[:, 1] < C.POCKET_BACK) & (np.abs(xa[:, 0]) < C.POCKET_HALF_W + 0.02) & \
                ~inflight[act]
            lipped = np.zeros(len(act), bool)
            if np.any(onrim):
                out = onrim & ~ground.support(xa[:, 0], xa[:, 1], 0.6 * ra)
                if np.any(out):
                    # nearest point on the plastic (shrunk by the grain) or on the floor behind the pocket edge
                    px_, py_, d_disk = ground.to_support(xa[out, 0], xa[out, 1], 0.6 * ra[out])
                    d_edge = C.POCKET_BACK + 0.6 * ra[out] - xa[out, 1]
                    use_edge = (d_edge < d_disk) | ((np.abs(xa[out, 0] - ground.xc) > 0.012) & (d_edge < 0.012))
                    oi = np.nonzero(out)[0]
                    xa[oi, 0] = np.where(use_edge, xa[oi, 0], px_)
                    # held at the brass edge: a grain up on the heap settles back at the angle of repose (a slope
                    # down to the edge), never a column standing on the edge
                    xa[oi, 1] = np.where(use_edge, C.POCKET_BACK + 0.6 * ra[oi], py_)
                    lipped[oi] = True
            # -- shape matching (rigid lumps)
            msk = ba >= 0
            if np.any(msk):
                idx = np.nonzero(msk)[0]
                b = ba[idx]
                ub, inv = np.unique(b, return_inverse=True)
                m = mass[act[idx]]
                M = np.bincount(inv, m)
                cc = np.stack([np.bincount(inv, m * xa[idx, a]) for a in range(3)], 1) / M[:, None]
                Qr = rest[act[idx]]
                Xr = xa[idx] - cc[inv]
                A = np.zeros((len(ub), 3, 3))
                for a in range(3):
                    for c_ in range(3):
                        A[:, a, c_] = np.bincount(inv, m * Xr[:, a] * Qr[:, c_])
                U, S_, Vt = np.linalg.svd(A)
                det = np.linalg.det(U @ Vt)
                U[:, :, 2] *= np.where(det < 0, -1, 1)[:, None]
                Rm = U @ Vt
                goal = cc[inv] + np.einsum("nij,nj->ni", Rm[inv], Qr)
                xa[idx] = goal
                qb = q_from_mat(Rm)
                q[act[idx]] = qmul(qb[inv], q0[act[idx]])
                gzb = ground.height(xa[idx, 0], xa[idx, 1])
                penb = np.maximum(gzb + ra[idx] - xa[idx, 2], 0.0)
                if penb.max() > 0:
                    lift_b = np.zeros(len(ub))
                    np.maximum.at(lift_b, inv, penb)
                    xa[idx, 2] += lift_b[inv]
            # -- velocities, bounce, sleep
            vn = (xa - xp) / dt
            # grains shoved off the lip ride their own arc: the jostle of the ridge they leave cannot fling them
            if s >= C.EV["push"][0] - 0.1:
                # sand being pushed, poured and levelled does not jump: no grain is kicked upward
                up_ = (vn[:, 2] > 0.25) & ~inflight[act]
                if np.any(up_):
                    vn[up_, 2] = 0.25
                    xa[up_, 2] = xp[up_, 2] + 0.25 * dt
                # nor flung sideways faster than the bristles move it (it would pass through the cup's thin wall)
                hs_ = np.hypot(vn[:, 0], vn[:, 1])
                fast_ = (hs_ > 0.9) & ~inflight[act] & ~in_box & (s >= C.EV["pour"][0])
                if np.any(fast_):
                    sc_ = 0.9 / hs_[fast_]
                    vn[fast_, 0] *= sc_
                    vn[fast_, 1] *= sc_
                    xa[fast_, :2] = xp[fast_, :2] + vn[fast_, :2] * dt
            fly_ = inflight[act]
            if np.any(fly_):
                fi3 = np.nonzero(fly_)[0]
                gi3 = act[fi3]
                tt = (s + dt) - toss_t[gi3]
                pos = tpos0[gi3] + tvel[gi3] * tt[:, None]
                pos[:, 2] -= 0.5 * g * tt ** 2
                gz3 = ground.height(pos[:, 0], pos[:, 1])
                inc3 = ground.in_cavity(pos[:, 0], pos[:, 1])
                wall3 = (~inc3) & (pos[:, 2] < C.Z_FLOOR - 0.5 * ra[fi3]) & ground.in_cavity(xp[fi3, 0], xp[fi3, 1])
                pos[wall3, :2] = xp[fi3[wall3], :2]
                down = ((pos[:, 2] - ra[fi3] <= gz3) & (inc3 | (gz3 < C.Z_FLOOR - 0.01) | (tt > 0.6))) | wall3
                pos[down, 2] = gz3[down] + ra[fi3[down]]
                xa[fi3] = pos
                vn[fi3] = tvel[gi3]
                vn[fi3, 2] = -g * tt
                vn[fi3[down]] *= 0.15
                inflight[gi3[down]] = False
            if np.any(hit):
                ii = np.nonzero(hit)[0]
                vpre = -vv[ii, 2]
                bnc = vpre > 0.6
                vn[ii[bnc], 2] = REST_FLOOR * vpre[bnc] * rng.uniform(0.6, 1.2, int(bnc.sum()))
            # bodies move as one after a bounce
            if np.any(msk):
                vb = np.stack([np.bincount(inv, mass[act[idx]] * vn[idx, a]) for a in range(3)], 1) / M[:, None]
                vn[idx, 2] = vb[inv, 2] + 0.0 * vn[idx, 2]
                grounded_b = np.zeros(len(ub), bool)
                np.logical_or.at(grounded_b, inv, hit[idx])
                gb = grounded_b[inv]
                vn[idx[gb], :2] *= 0.55
            if s < 2.7 and np.any(hit):
                rr_ = np.hypot(xa[:, 0] - CX, xa[:, 1] - CY)
                th_ = np.arctan2(xa[:, 1] - CY, xa[:, 0] - CX)
                reach = np.array([_RIN_FN(t) for t in th_]) + 0.30 if _RIN_FN is not None else np.full(len(rr_), 0.84)
                far = hit & (rr_ > reach - 0.06)
                vn[far, :2] *= 0.0           # what lands at the edge of the brush's reach stays there (the sweep gets it)
            if s >= 2.3 and np.any(hit):
                hh = hit & ~in_box
                vn[hh, :2] *= 0.80
            if np.any(hit):
                hn = hit & (-vv[:, 2] <= 0.6)
                vn[hn, 2] = np.minimum(vn[hn, 2], 0.25)
            if np.any(in_box):
                vn[in_box, :2] = bvel[:2] * rng.uniform(0.75, 0.95, (int(in_box.sum()), 1))
                vn[in_box, 2] = np.clip(vn[in_box, 2], -3.0, 0.0)
            # stopped at the lip: no rebound from the correction
            vn[lipped, :2] = 0.0
            vn = np.nan_to_num(vn, nan=0.0, posinf=0.0, neginf=0.0)
            spd = np.linalg.norm(vn, axis=1)
            fast = spd > 9.0
            vn[fast] *= (9.0 / spd[fast])[:, None]
            slp = (spd < 0.05) & hit & (body[act] < 0)
            vn[slp] = 0.0
            xa[slp] = np.where(np.abs(xa[slp] - xp[slp]) < 1e-4, xp[slp], xa[slp])
            # free grains roll
            fr_ = (body[act] < 0) & hit
            if np.any(fr_):
                om = np.cross(np.array([0, 0, 1.0]), vn[fr_]) / ra[fr_][:, None]
                omega[act[fr_]] = om
            free = body[act] < 0
            if np.any(free):
                q[act[free]] = qmul(q_from_rotvec(omega[act[free]] * dt), q[act[free]])
                omega[act[free & ~hit]] *= 0.995
            x[act] = xa
            v[act] = vn
        # ---- per-frame: crumble, absorb, pour bookkeeping
        hb = np.nonzero((hit_time >= 0) & (body >= 0))[0]
        if len(hb):
            bodies_hit = np.unique(body[hb])
            # first touch splits a lump into chunks; chunks crumble to grains after being pushed a moment
            split_body(bodies_hit)
            hit_time[hb] = -1.0
        # a clod that lands hard breaks in two or three (once)
        hard = {b_ for (s_, vp_, b_) in impacts if s_ > s_frame - 1.5 / FPS and b_ not in broke and
                (vp_ > 2.2 or (b_ in plate_bodies and vp_ > 0.5))}
        if hard:
            hard = [b_ for b_ in hard if (b_ in plate_bodies or rng.random() < 0.7) and np.any((body == b_) & active)]
            if hard:
                split_body(hard)
                broke.update(hard)
        if s_frame >= C.EV["sweep2"][1] - 0.30:
            big = [b_ for b_ in np.unique(body[(body >= 0) & active]) if np.sum(body == b_) > 12]
            if big:
                split_body(big)
        if s_frame >= C.EV["push"][0]:
            rem = np.unique(body[(body >= 0) & active])
            if len(rem):
                body[np.isin(body, rem)] = -1
        incav = ground.in_cavity(x[:, 0], x[:, 1]) & active & (x[:, 2] < C.Z_FLOOR + 0.03)
        arrive = incav & (x[:, 2] < C.Z_FLOOR - 0.002) & ~in_cav_prev
        # the strike-off's last sand, pressed down into the mouth under the bristles, arrives too
        arrive |= (cause == 2) & ~in_cav_prev
        pour[f] = float(np.sum(arrive))
        landed_vol[f] = float(np.sum(r[arrive] ** 3))
        in_cav_prev = in_cav_prev | arrive
        # the fill's level: the flat height h whose cavity volume below equals the packed volume of everything
        # already under it plus the grains in the cup whose centres are below h (no gain: only landed sand)
        # a grain counts toward the level once its sphere has reached the mouth (never ahead of arrivals)
        touched |= incav & (x[:, 2] - r < C.Z_FLOOR)
        cand = np.nonzero(incav & touched & (x[:, 2] < C.Z_FLOOR + 0.03) & (np.abs(v[:, 2]) < 0.5) &
                          (np.linalg.norm(v[:, :2], axis=1) < 1.6) & ~inflight)[0]
        if os.environ.get("SAND_DBG") and f % 5 == 0 and f >= 165:
            sp_ = np.linalg.norm(v, axis=1)
            print("[dbg]", f, "incav", int((incav & active).sum()), "touched", int((incav & touched & active).sum()),
                  "zok", int((incav & touched & active & (x[:, 2] < C.Z_FLOOR + 0.03)).sum()),
                  "slow", int((incav & touched & active & (sp_ < 0.8)).sum()), "cand", len(cand),
                  "speed pct", np.round(np.percentile(sp_[incav & active], [10, 50, 90]), 2).tolist() if np.any(incav & active) else None,
                  "level", round(ground.level - C.Z_FLOOR, 4), "vabs%", round(vabs / ground.cav_volume * 100, 1),
                  "cand vol%", round(float(np.sum(4 / 3 * np.pi * r[cand] ** 3 / PACK)) / ground.cav_volume * 100, 1),
                  "lvl_for", round(ground.level_for(vabs + float(np.sum(4 / 3 * np.pi * r[cand] ** 3 / PACK))) - C.Z_FLOOR, 4), flush=True)
        if len(cand):
            # the pile in the cup, flattened: its packed volume sets the level; what lies under it is packed in
            # v38: only the sand lying ON the level (its bottom layers) packs into it; a heap above it must first
            # slide down -- the level never counts grains that are still sitting higher up
            # v39: the cup fills from the bottom up. Grains at rest in the cup, lowest first, pack into the level
            # as long as the volume packed so far covers them; the level is only ever the packed volume (no
            # grain is counted while it still sits visibly on top)
            order_ = np.argsort(x[cand, 2] + 0.6 * r[cand])
            cs_ = cand[order_]
            pend_ = float(np.sum(4 / 3 * np.pi * r[sinking & ~absorbed] ** 3 / PACK))
            cum_ = vabs + pend_ + np.cumsum(4 / 3 * np.pi * r[cs_] ** 3 / PACK)
            lv_ = np.interp(cum_, ground._vs, ground._hs)
            ok_ = (x[cs_, 2] - 0.35 * r[cs_]) <= lv_      # resting on (half in) the surface it makes: it settles in
            if s_frame >= C.EV["level"][0] and ground.level > C.Z_FLOOR - 0.012:
                # the last scatter on the brim-full cup has nothing left to cover it: it settles into the top
                ok_ = (x[cs_, 2] - 2.4 * r[cs_]) <= np.maximum(lv_, ground.level)
            kk_ = int(np.nonzero(ok_)[0].max()) + 1 if ok_.any() else 0
            buried = cs_[:kk_]
            h_proj = float(lv_[kk_ - 1]) if kk_ else ground.level
            h = ground.level
            if len(buried):
                # it settles into the surface over a few frames (visible, sinking), then is under it
                active[buried] = False
                sinking[buried] = True
                sink_f0[buried] = f
                sink_z0[buried] = x[buried, 2]
                sink_zend[buried] = np.minimum(x[buried, 2], h_proj - 0.65 * r[buried])
                cause[buried] = 1
            # the rendered level is the arrived sand flattened: over everything it buries, never above what arrived
            ground.level = max(ground.level, h)
        if np.any(sinking & ~absorbed):
            sk = np.nonzero(sinking & ~absorbed)[0]
            u_s = np.clip((f - sink_f0[sk]) / (3.0 if s_frame >= C.EV["level"][0] else 5.0), 0, 1)
            z_end = sink_zend[sk]
            x[sk, 2] = sink_z0[sk] + (z_end - sink_z0[sk]) * u_s
            v[sk] = 0.0
            done_s = u_s >= 1.0
            absorbed[sk[done_s]] = True
            vabs += float(np.sum(4 / 3 * np.pi * r[sk[done_s]] ** 3 / PACK))
            ground.level = max(ground.level, ground.level_for(vabs))
        # sand that left the rim plane outside the cup (should not happen): counted, never hidden
        lost = active & (x[:, 2] < C.Z_FLOOR - 0.006) & ~ground.in_cavity(x[:, 0], x[:, 1]) & ~lostflag
        if np.any(lost):
            misses += int(lost.sum())
            lost_log.extend([(s_frame, float(a_), float(b_)) for a_, b_ in x[lost, :2]])
            lostflag |= lost
        # the strike-off leaves the level dead flush with the rim by its end, under the bristles
        la_, lb_ = C.EV["level"]
        if s_frame >= la_ and vabs / ground.cav_volume > 0.9995:
            # the last sliver (< 1 % of the cup) closes in the strike-off's first frames, while its bristles cover
            # the cup; what rides up on top is pressed in as the bristles pass over it
            u_ = min(1.0, (s_frame - la_) / 0.05)
            ground.level = max(ground.level, ground.level + (C.Z_FLOOR - ground.level) * u_)
        rec_level[f] = ground.level
        rec_pos[f] = x
        rec_rot[f] = rotvec_from_q(q)
        rec_vis[f] = ((~absorbed) & (tunc <= s_frame + 1e-6)).astype(np.float32)
        if verbose and f % 15 == 0:
            print(f"[sim] k{k} f{f:3d} s={s_frame:.2f} active={int(active.sum()):5d} absorbed={int(absorbed.sum()):5d}"
                  f" bodies={len(np.unique(body[(body >= 0) & active]))} misses={misses}  t={_time.time() - t_start:.0f}s",
                  flush=True)
    left = int(((~absorbed) & (tunc <= (NF - 1) / FPS)).sum())
    if lost_log:
        L_ = np.array(lost_log)
        print("[sim] lost: time pct", np.percentile(L_[:, 0], [5, 50, 95]).round(2), "x pct",
              np.percentile(L_[:, 1], [5, 50, 95]).round(3), "y pct", np.percentile(L_[:, 2], [5, 50, 95]).round(3))
    stats = dict(N=N, misses=misses, left_at_end=left, cav_volume=ground.cav_volume,
                 fill_by_volume=round(vabs / ground.cav_volume, 4),
                 solid=float(np.sum(4 / 3 * np.pi * r ** 3)), seconds=_time.time() - t_start)
    print("[sim] done", stats)
    return dict(pos=rec_pos, rot=rec_rot, vis=rec_vis, shrink=rec_shrink, r=r, level=rec_level, ground=ground, bp=bp,
                kind=kind, tunc=tunc, tdet=tsp, cause=cause, body0=src["BODY"].copy(), landed_vol=landed_vol,
                impacts=impacts, patter=patter, pour=pour, contact=contact_n, stats=stats, rng=rng, x_final=x,
                active_final=active)


def _qmat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


# ------------------------------------------------------------------ writing the caches

def fill_mesh_topology(ground):
    """grid nodes of the fill surface: cavity nodes and their one-cell rim, quads between them"""
    cav = ground.cav
    from scipy import ndimage
    dil = ndimage.binary_dilation(cav, iterations=1)
    NG = ground.NG
    ids = -np.ones((NG, NG), int)
    jj, ii = np.nonzero(dil)
    ids[jj, ii] = np.arange(len(jj))
    faces = []
    for j in range(NG - 1):
        for i in range(NG - 1):
            a, b, c, d = ids[j, i], ids[j, i + 1], ids[j + 1, i + 1], ids[j + 1, i]
            if min(a, b, c, d) >= 0 and (cav[j, i] or cav[j, i + 1] or cav[j + 1, i + 1] or cav[j + 1, i]):
                faces.append((a, b, c, d))
    return jj, ii, np.array(faces, np.int32)


def fill_vertices(ground, F, jj, ii):
    """world (level-0) fill surface -> next-sculpture-local coordinates (the fill object's space)"""
    cav = ground.cav
    from scipy import ndimage
    # rim nodes take the height of their highest cavity neighbour, so the surface meets the wall flat
    Fm = np.where(cav, F, -1.0)
    Fn = ndimage.maximum_filter(Fm, size=3)
    Z = np.where(cav, F, np.minimum(Fn, C.Z_FLOOR))
    xw = ground.GX[jj, ii]
    yw = ground.GY[jj, ii]
    zw = Z[jj, ii]
    return np.stack([C.SCALE * xw, C.MOLD_WAIT_Y - C.SCALE * yw, C.SCALE * (C.Z_FLOOR - zw)], 1)


def write_all(k, out, tag):
    import json
    import brush as BRM
    cdir = os.path.join(C.ROOT, "cache")
    os.makedirs(cdir, exist_ok=True)
    base = os.path.join(cdir, f"sand_{k}_{tag}")
    N = out["pos"].shape[1]
    aux = np.zeros((NF, N, 3), np.float32)
    aux[:, :, 0] = out["vis"]
    write_pc2(base + "_grains.pc2", np.concatenate([out["pos"], out["rot"], aux], 1))
    rng = np.random.default_rng(99 + k)
    sq = rng.uniform(0.80, 1.20, (N, 3))
    sq[:, 2] *= rng.uniform(0.55, 0.85, N)
    np.savez_compressed(base + "_static.npz", R=out["r"].astype(np.float32), sq=sq.astype(np.float32),
                        tint=rng.random(N).astype(np.float32), rest=out["pos"][0], kind=out["kind"],
                        tunc=out["tunc"], tdet=out["tdet"], cause=out["cause"])
    roots, tips, tuft = BRM.bristle_layout(k)
    bfr = bristle_frames(out["bp"], out["ground"], (roots, tips), BRM.NSEG, SculptSDF(HMap(k)))
    write_pc2(base + "_bristles.pc2", bfr)
    np.savez_compressed(base + "_bristle_layout.npz", roots=roots, tips=tips)
    # the fill: the next sculpture's own mesh cut flat at this depth (its local z, 0 = mouth/rim, HS = bottom)
    lvl = np.asarray(out["level"], float)
    d_local = np.clip(C.SCALE * (C.Z_FLOOR - lvl), 0.0, C.HS + 0.01)
    np.savez_compressed(base + "_fill_level.npz", z_station=lvl, d_local=d_local)
    bp = out["bp"]
    poses = np.array([bp.pose(f / FPS) for f in range(NF)])
    vis = np.array([bp.visible(f / FPS) for f in range(NF)])
    np.savez_compressed(base + "_brush.npz", pose=poses, vis=vis)
    ev = events_json(k, out)
    for p in (os.path.join(cdir, f"sand_events_{k}.json"), base + "_events.json"):
        with open(p, "w") as fh:
            json.dump(ev, fh, indent=1)
    with open(os.path.join(cdir, f"sand_{k}_latest.txt") if os.environ.get("SAND_SET_LATEST") else os.devnull, "w") as fh:
        fh.write(tag + "\n")
    print("[write]", base, "grains", N, "bristle verts", bfr.shape[1], "fill d_local", d_local[0], "->", d_local[-1])


def events_json(k, out):
    bp = out["bp"]
    ground = out["ground"]
    strokes = []
    for name, a, b in bp.strokes:
        env = []
        det = []
        contact = release = None
        for f in range(int(a * FPS) - 3, int(b * FPS) + 4):
            s = f / FPS
            p = bp.pose(s)
            pn = bp.pose(s + 1 / FPS)
            spd = float(np.linalg.norm(pn[:2] - p[:2]) * FPS)
            gz = float(ground.height(np.array([p[0]]), np.array([p[1]]))[0])
            press = max(0.0, gz - p[2])
            on = press > 0.001
            if on and contact is None:
                contact = s
            if on:
                release = s
            amount = out["contact"][f] if 0 <= f < NF else 0
            am = min(amount / 300.0, 1.0)
            loud = ((0.30 + 0.70 * min(spd / 1.6, 1.0)) * min(press / (0.6 * PRESS), 1.0) ** 0.5
                    * (0.45 + 0.55 * am)) if on else 0.0
            env.append([round(s, 4), round(float(loud), 3)])
            det.append([round(s, 4), round(spd, 3), round(min(press / PRESS, 1.5), 3), round(am, 3)])
        contact, release = stroke_contacts(bp, ground, name, a, b)
        strokes.append(dict(name=name, contact=round(contact or a, 4), release=round(release or b, 4), env=env,
                            detail=det, detail_cols=["s", "speed_units_per_s", "press01", "sand_amount01"]))
    pr = out["pour"]
    nz = np.nonzero(pr > 0)[0]
    pour = dict(start=round(nz[0] / FPS, 4) if len(nz) else None, peak=round(int(np.argmax(pr)) / FPS, 4),
                end=round(nz[-1] / FPS, 4) if len(nz) else None,
                env=[[round(f / FPS, 4), round(float(v / max(pr.max(), 1)), 3)] for f, v in enumerate(pr)])
    imp = []
    seen = set()
    for s, vp, b in sorted(out["impacts"]):
        key = (b, round(s * 10))
        if key in seen:
            continue
        seen.add(key)
        imp.append([round(s, 4), round(min(vp / 7.0, 1.0), 3), "lump"])
    pt = out["patter"]
    taps = [dict(name=n, s=round(t, 4), strength=st, what="brush's wooden back pats the full mold's top")
            for n, (t, st) in sorted(getattr(bp, "taps", {}).items())]
    # v20: where the loose sand comes from and how the cup fills
    kind = out.get("kind")
    chips = []
    if kind is not None:
        tdet, tunc = out["tdet"], out["tunc"]
        first_imp = {}
        for s_, vp, b_ in sorted(out["impacts"]):
            first_imp.setdefault(b_, (s_, vp))
        # bodies were numbered in creation order; their grains share tdet: one entry per distinct body release
        body0 = out.get("body0")
        for b_ in np.unique(body0[body0 >= 0]) if body0 is not None else []:
            idx = np.nonzero(body0 == b_)[0]
            kk = str(kind[idx[0]])
            n_ = len(idx)
            size = (n_ * (0.003 ** 3) / 0.6) ** (1 / 3) * 2
            fi = first_imp.get(int(b_))
            chips.append(dict(kind=kk, s_release=round(float(tdet[idx[0]]), 4),
                              s_first_impact=round(float(fi[0]), 4) if fi else None,
                              impact_speed=round(float(fi[1]), 3) if fi else None,
                              size_m=round(size * 0.25, 4), amp=round(min(1.0, size / 0.05), 3)))
        chips.sort(key=lambda d: d["s_release"])
        shed = np.nonzero(kind == "shed")[0]
        hist = np.histogram(tdet[shed], bins=NF, range=(0, NF / FPS))[0] if len(shed) else np.zeros(NF)
        rim_shed_env = [[round(f / FPS, 4), round(float(v / max(hist.max(), 1)), 3)] for f, v in enumerate(hist)]
        sq = np.nonzero(kind == "squeeze")[0]
        squeeze = [round(float(tdet[sq].min()), 4), round(float(tdet[sq].max()) + 0.15, 4)] if len(sq) else None
    else:
        rim_shed_env, squeeze = [], None
    lvl = np.asarray(out.get("level", np.zeros(NF)), float)
    g0, g1 = float(lvl.min()), C.Z_FLOOR
    fill_level = [[round(f / FPS, 4), round(float((v - g0) / max(g1 - g0, 1e-9)), 4)] for f, v in enumerate(lvl)]
    pour["arrivals_env"] = pour.pop("env")
    lv = np.asarray(out.get("landed_vol", np.zeros(NF)), float)
    pour["landed_volume_env"] = [[round(f / FPS, 4), round(float(v / max(lv.max(), 1e-12)), 4)] for f, v in enumerate(lv)]
    return dict(station=k, fps=FPS, chips=chips, rim_shed_env=rim_shed_env, squeeze=squeeze,
                fill_level=fill_level, taps=taps, strokes=strokes, pour=pour,
                impacts=imp, patter_env=[[round(f / FPS, 4), round(float(v / max(pt.max(), 1e-9)), 3)]
                                         for f, v in enumerate(pt)],
                note="seconds are station-local (s); loudness 0..1; impacts = lumps hitting the floor")


class PosePlayback:
    """a BrushPath stand-in from stored per-frame poses (for re-baking the bristles of an existing cache)"""

    def __init__(self, poses, vis):
        self.P = np.asarray(poses)
        self.V = np.asarray(vis)

    def pose(self, s):
        f = np.clip(s * FPS, 0, len(self.P) - 1.0001)
        i = int(f)
        t = f - i
        return self.P[i] * (1 - t) + self.P[i + 1] * t

    def visible(self, s):
        return bool(self.V[min(int(round(s * FPS)), len(self.V) - 1)])


def rebake_bristles(k, tag):
    import brush as BRM
    base = os.path.join(C.ROOT, "cache", f"sand_{k}_{tag}")
    bz = np.load(base + "_brush.npz")
    bp = PosePlayback(bz["pose"], bz["vis"])
    roots, tips, tuft = BRM.bristle_layout(k)
    g = Ground(k)
    g.fill = np.where(g.cav, C.Z_FLOOR, g.fill)      # as the sim's own bake: bristles meet the rim plane
    bfr = bristle_frames(bp, g, (roots, tips), BRM.NSEG)
    write_pc2(base + "_bristles.pc2", bfr)
    np.savez_compressed(base + "_bristle_layout.npz", roots=roots, tips=tips)
    print("[rebake] bristles", base, bfr.shape)


def stroke_contacts(bp, ground, name, a, b):
    """first and last frame of floor contact that belong to this stroke: its own segment, the transition just
    before it and the one just after (each stroke owns the touch-down of its approach and the lift of its exit)"""
    names = [sg[0] for sg in bp.segs]
    i = names.index(name)
    own = {name, names[i - 1] if i > 0 else name, names[i + 1] if i + 1 < len(names) else name}
    on_frames = []
    for f in range(int(a * FPS) - 6, int(b * FPS) + 7):
        s = f / FPS
        if bp.seg(s) not in own:
            continue
        p = bp.pose(s)
        gz = float(ground.height(np.array([p[0]]), np.array([p[1]]))[0])
        if gz - p[2] > 0.001:
            on_frames.append(s)
    # keep the run of contact frames that overlaps the stroke itself
    if not on_frames:
        return a, b
    runs, cur = [], [on_frames[0]]
    for s in on_frames[1:]:
        if s - cur[-1] < 1.5 / FPS:
            cur.append(s)
        else:
            runs.append(cur)
            cur = [s]
    runs.append(cur)
    best = max(runs, key=lambda r: len([s for s in r if a <= s <= b]))
    return best[0], best[-1]


def postfix(k, tag):
    """bring a cache written by an older process up to date: bristle layout file, taps in the events"""
    import json
    import brush as BRM
    base = os.path.join(C.ROOT, "cache", f"sand_{k}_{tag}")
    if not os.path.exists(base + "_bristle_layout.npz"):
        roots, tips, _ = BRM.bristle_layout(k)
        np.savez_compressed(base + "_bristle_layout.npz", roots=roots, tips=tips)
    bz = np.load(base + "_brush.npz")
    bp = BrushPath((0.0, 0.47), k)
    pb = PosePlayback(bz["pose"], bz["vis"])
    g = Ground(k)
    for p in (base + "_events.json", os.path.join(C.ROOT, "cache", f"sand_events_{k}.json")):
        ev = json.load(open(p))
        for st in ev["strokes"]:
            a_, b_ = [(x[1], x[2]) for x in bp.strokes if x[0] == st["name"]][0]
            c0, c1 = stroke_contacts(bp, g, st["name"], a_, b_)
            # the stored path is the truth (flick may have been re-aimed): re-measure with it
            st["contact"], st["release"] = round(c0, 4), round(c1, 4)
        ev["taps"] = [dict(name=n, s=round(t, 4), strength=st, what="brush's wooden back pats the full mold's top")
                      for n, (t, st) in sorted(bp.taps.items())]
        ev.pop("version", None)
        ev["cache_tag"] = tag
        json.dump(ev, open(p, "w"), indent=1)
    print("[postfix]", base)


if __name__ == "__main__" and "--postfix" in sys.argv:
    i = sys.argv.index("--postfix")
    postfix(int(sys.argv[i + 1]), sys.argv[i + 2])


if __name__ == "__main__" and "--rebake-bristles" in sys.argv:
    i = sys.argv.index("--rebake-bristles")
    rebake_bristles(int(sys.argv[i + 1]), sys.argv[i + 2])

if __name__ == "__main__" and "--k" in sys.argv:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=0)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--tag", default="v1")
    a = ap.parse_args()
    seed = a.k if a.seed is None else a.seed
    o = simulate(a.k, seed, a.tag)
    # v46: the push starts on the heap where sweep 2 left it: aim it there and run again
    f = int(round(C.EV["push"][0] * FPS))
    P = o["pos"][f]
    on = (o["vis"][f] > 0) & (P[:, 1] >= C.POCKET_BACK) & (P[:, 2] < C.Z_FLOOR + 0.1)
    if on.sum() > 12:
        lo_, hi_ = np.percentile(P[on, 0], [3, 97])
        cx = float(np.clip(0.5 * (lo_ + hi_), -0.25, 0.25))
        print(f"[main] heap centre at the push: x={cx:.3f}; push aimed there, second pass")
        if abs(cx) > 0.02:
            o = simulate(a.k, seed, a.tag, flick_target=(cx, 0.47))
    write_all(a.k, o, a.tag)


def add_skin(k, tag, d=0.010, lo=5, hi=16, smax=2.6):
    """write aux.y = skin radius per grain per frame into the grains cache (in place, atomically): large where
    grains are crowded (a heap reads as one damp surface), zero for loose crumbs (they stay crisp grains)."""
    from scipy.spatial import cKDTree
    path = os.path.join(C.ROOT, "cache", f"sand_{k}_{tag}_grains.pc2")
    st = np.load(os.path.join(C.ROOT, "cache", f"sand_{k}_{tag}_static.npz"))
    R = st["R"].astype(np.float64)
    raw = open(path, "rb").read()
    head = raw[:32]
    import struct
    n3 = struct.unpack("<i", head[16:20])[0]
    F = struct.unpack("<i", head[28:32])[0]
    A = np.frombuffer(raw[32:], "<f4").reshape(F, n3, 3).copy()
    N = n3 // 3
    prev = np.zeros(N)
    for f in range(F):
        P = A[f, :N]
        vis = A[f, 2 * N:, 0] > 0.5
        sk = np.zeros(N)
        idx = np.nonzero(vis)[0]
        if len(idx) > 1:
            t = cKDTree(P[idx])
            cnt = np.array([len(x) for x in t.query_ball_point(P[idx], d)]) - 1
            w = np.clip((cnt - lo) / float(hi - lo), 0, 1)
            sk[idx] = R[idx] * smax * w * w * (3 - 2 * w)
        # a little temporal smoothing so the skin does not crawl
        sk = np.where(vis, 0.6 * sk + 0.4 * np.where(prev > 0, prev, sk), 0)
        A[f, 2 * N:, 1] = sk
        prev = sk
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(head)
        fh.write(np.ascontiguousarray(A, "<f4").tobytes())
    os.replace(tmp, path)
    print("[skin]", path)


if __name__ == "__main__" and "--skin" in sys.argv:
    i = sys.argv.index("--skin")
    add_skin(int(sys.argv[i + 1]), sys.argv[i + 2])


def retag_flecks(k, src, dst):
    """a new tag that is the src cache byte for byte except a regenerated dust film (no re-simulation)"""
    import shutil
    cdir = os.path.join(C.ROOT, "cache")
    for part in ("grains.pc2", "static.npz", "bristles.pc2", "bristle_layout.npz", "fill.pc2", "fill.npz", "brush.npz",
                 "events.json"):
        a_ = os.path.join(cdir, f"sand_{k}_{src}_{part}")
        b_ = os.path.join(cdir, f"sand_{k}_{dst}_{part}")
        if os.path.exists(a_) and not os.path.exists(b_):
            shutil.copyfile(a_, b_)
    bz = np.load(os.path.join(cdir, f"sand_{k}_{src}_brush.npz"))
    bp = PosePlayback(bz["pose"], bz["vis"])
    fl = make_flecks(k, k, bp)
    np.savez_compressed(os.path.join(cdir, f"sand_{k}_{dst}_flecks.npz"), **fl)
    lo = int(np.floor(fl["t0"].min() * FPS))
    hi = int(np.ceil(fl["tr"].max() * FPS))
    print(f"[retag] station {k}: {src} -> {dst}; dust film visible frames {lo}..{hi}")
    return lo, hi


if __name__ == "__main__" and "--retag-flecks" in sys.argv:
    i = sys.argv.index("--retag-flecks")
    retag_flecks(int(sys.argv[i + 1]), sys.argv[i + 2], sys.argv[i + 3])


def _read_pc2(path):
    import struct
    raw = open(path, "rb").read()
    head = raw[:32]
    n = struct.unpack("<i", head[16:20])[0]
    F = struct.unpack("<i", head[28:32])[0]
    return head, np.frombuffer(raw[32:], "<f4").reshape(F, n, 3).copy()


def _write_pc2_raw(path, head, A):
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(head)
        fh.write(np.ascontiguousarray(A, "<f4").tobytes())
    os.replace(tmp, path)


def make_final_tag(k, src="v13", dust="v13d", dst="v15", stray_from=162, pop_frames=5):
    """the last tag, no re-simulation:  src's grains/brush/fill/bristles + dust's flecks, and in the grains:
       - grains that came to rest out of every stroke's reach never exist (hidden in all frames)
       - every grain that would vanish where it can be seen (falling off the mold, left on the floor) shrinks away
         over the frames before instead (aux.z), the ones still loose at flip0 from `stray_from` on
       - skin radius (aux.y) as add_skin, scaled by the shrink
    returns the list of frames whose grains differ visibly from src"""
    import shutil
    cdir = os.path.join(C.ROOT, "cache")
    for part in ("static.npz", "bristles.pc2", "bristle_layout.npz", "fill.pc2", "fill.npz", "brush.npz",
                 "events.json"):
        shutil.copyfile(os.path.join(cdir, f"sand_{k}_{src}_{part}"), os.path.join(cdir, f"sand_{k}_{dst}_{part}"))
    shutil.copyfile(os.path.join(cdir, f"sand_{k}_{dust}_flecks.npz"), os.path.join(cdir, f"sand_{k}_{dst}_flecks.npz"))
    gsrc = os.path.join(cdir, f"sand_{k}_{src}_grains.pc2")
    gdst = os.path.join(cdir, f"sand_{k}_{dst}_grains.pc2")
    head, A = _read_pc2(gsrc)
    A0 = A.copy()
    F, n3, _ = A.shape
    N = n3 // 3
    P = A[:, :N]
    vis = A[:, 2 * N:, 0] > 0.5
    ground = Ground(k)
    # 1. out of reach at rest (after the crumbs fall): never exists
    f_rest = int(round(2.45 * FPS))
    rr = np.hypot(P[f_rest, :, 0] - CX, P[f_rest, :, 1] - CY)
    far = vis[f_rest] & ((rr > R_IN + 0.405) | (rr < R_IN - 0.012))
    A[:, 2 * N:, 0][:, far] = 0.0
    vis = A[:, 2 * N:, 0] > 0.5
    # 2. shrink instead of pop
    shrink = np.zeros((F, N), np.float32)
    flip = int(round(C.EV["flip0"] * FPS))
    for i in np.nonzero(vis.any(0))[0]:
        v = vis[:, i]
        ends = np.nonzero(v[:-1] & ~v[1:])[0]          # last visible frame before a disappearance
        for fe in ends:
            x, y, z = P[fe, i]
            in_mold = bool(ground.in_cavity(np.array([x]), np.array([y]))[0])
            if in_mold and z < C.Z_FLOOR + 0.002:
                continue                              # sank into the fill: not seen going
            if fe + 1 >= flip:
                f0 = max(stray_from, fe - 30)
            else:
                f0 = fe - pop_frames + 1
            first = fe
            while first > 0 and v[first - 1] and first > f0:
                first -= 1
            span = fe - first + 1
            for j, f in enumerate(range(first, fe + 1)):
                shrink[f, i] = max(shrink[f, i], (j + 1) / (span + 0.5))
    A[:, 2 * N:, 2] = shrink
    _write_pc2_raw(gdst, head, A)
    # 3. skin, scaled by the shrink
    add_skin(k, dst)
    head, A = _read_pc2(gdst)
    A[:, 2 * N:, 1] *= (1.0 - A[:, 2 * N:, 2])
    _write_pc2_raw(gdst, head, A)
    # which frames show different grains than src (visible state: shown, position, rotation, size, skin)
    vis0 = A0[:, 2 * N:, 0] > 0.5
    vis1 = A[:, 2 * N:, 0] > 0.5
    changed = []
    for f in range(F):
        d = (vis0[f] != vis1[f]) | (vis1[f] & (np.abs(A[f, 2 * N:, 1:] - A0[f, 2 * N:, 1:]).max(1) > 1e-6))
        if d.any():
            changed.append(f)
    with open(os.path.join(cdir, f"sand_{k}_latest.txt") if os.environ.get("SAND_SET_LATEST") else os.devnull, "w") as fh:
        fh.write(dst + "\n")
    print(f"[final] station {k}: {dst} = {src} grains post-processed + {dust} dust; hidden out-of-reach grains "
          f"{int(far.sum())}; shrinking grains {int((shrink.max(0) > 0).sum())}")
    return changed


def check_final(k, tag):
    """numbers the lead asked for: nothing visible from flip0 on, nothing vanishing at full size"""
    head, A = _read_pc2(os.path.join(C.ROOT, "cache", f"sand_{k}_{tag}_grains.pc2"))
    N = A.shape[1] // 3
    vis = A[:, 2 * N:, 0] > 0.5
    shr = A[:, 2 * N:, 2]
    flip = int(round(C.EV["flip0"] * FPS))
    after = int(vis[flip:].sum())
    ground = Ground(k)
    pops = 0
    for i in np.nonzero(vis.any(0))[0]:
        v = vis[:, i]
        for fe in np.nonzero(v[:-1] & ~v[1:])[0]:
            x, y, z = A[fe, i]
            if bool(ground.in_cavity(np.array([x]), np.array([y]))[0]) and z < C.Z_FLOOR + 0.002:
                continue
            if shr[fe, i] < 0.75:
                pops += 1
    return after, pops


if __name__ == "__main__" and "--final" in sys.argv:
    import json
    out = {}
    for k in range(C.N_STATIONS):
        ch = make_final_tag(k)
        after, pops = check_final(k, "v15")
        ranges = []
        for f in ch:
            if ranges and f == ranges[-1][1] + 1:
                ranges[-1][1] = f
            else:
                ranges.append([f, f])
        out[k] = dict(changed_grain_frames=ranges, visible_at_or_after_flip0=after, full_size_vanishings=pops)
        print(k, out[k])
    json.dump(out, open(os.path.join(C.ROOT, "cache", "sand_v15_report.json"), "w"), indent=1)


def finalize_inplace(k, tag, stray_from=150, pop_frames=5, clean_from=181):
    """on a fresh tag (before anyone renders it): out-of-reach grains never exist; every grain that would vanish
    where it can be seen shrinks away over the frames before (aux.z); nothing visible from flip0 on"""
    path = os.path.join(C.ROOT, "cache", f"sand_{k}_{tag}_grains.pc2")
    head, A = _read_pc2(path)
    F, n3, _ = A.shape
    N = n3 // 3
    P = A[:, :N]
    ground = Ground(k)
    f_rest = int(round(2.45 * FPS))
    vis = A[:, 2 * N:, 0] > 0.5
    rr = np.hypot(P[f_rest, :, 0] - CX, P[f_rest, :, 1] - CY)
    far = vis[f_rest] & ((rr > R_IN + 0.405) | (rr < R_IN - 0.012))
    A[:, 2 * N:, 0][:, far] = 0.0
    flip = min(int(round(C.EV["flip0"] * FPS)), clean_from)   # the flush top is clean from clean_from on
    A[flip:, 2 * N:, 0] = 0.0
    vis = A[:, 2 * N:, 0] > 0.5
    shrink = A[:, 2 * N:, 2].copy()
    for i in np.nonzero(vis.any(0))[0]:
        v = vis[:, i]
        for fe in np.nonzero(v[:-1] & ~v[1:])[0]:
            x, y, z = P[fe, i]
            if bool(ground.in_cavity(np.array([x]), np.array([y]))[0]) and z < C.Z_FLOOR + 0.002:
                continue
            f0 = max(stray_from, fe - 30) if fe + 1 >= flip else fe - pop_frames + 1
            first = fe
            while first > 0 and v[first - 1] and first > f0:
                first -= 1
            span = fe - first + 1
            for j, f in enumerate(range(first, fe + 1)):
                shrink[f, i] = max(shrink[f, i], (j + 1) / (span + 0.5))
    A[:, 2 * N:, 2] = shrink
    _write_pc2_raw(path, head, A)
    after, pops = check_final(k, tag)
    print(f"[finalize] {k} {tag}: hidden out-of-reach {int(far.sum())}; visible at/after flip0 {after}; "
          f"full-size vanishings {pops}")
    return int(far.sum()), after, pops


if __name__ == "__main__" and "--finalize" in sys.argv:
    i = sys.argv.index("--finalize")
    finalize_inplace(int(sys.argv[i + 1]), sys.argv[i + 2])


def make_v18(k, src="v17", dst="v18", ceil_hi=0.035, mouth_mound=0.02, fill_mound=0.015):
    """deterministic post-process of src's cached positions (no re-simulation):
    CEILING  for s > 2.3 no grain stands higher than Z_FLOOR + ceil_hi (over the mold: rim + mouth_mound), unless it
             is past the pocket edge, off the mold, and falling; grains the sim put higher sit at a per-grain height
             Z_FLOOR + 0.008 + 0.027*hash at their own x, y (a compact low heap/ridge), smoothed over ~3 frames;
    CAPTURE  the first frame a grain's centre is inside the cup's mouth cylinder it falls to the fill surface in
             4 frames, shrinking to nothing as it reaches it;
    FILL     the sand rising in the cup never mounds more than fill_mound over the rim."""
    import shutil
    cdir = os.path.join(C.ROOT, "cache")
    for part in ("static.npz", "bristles.pc2", "bristle_layout.npz", "fill.npz", "brush.npz", "events.json",
                 "flecks.npz"):
        shutil.copyfile(os.path.join(cdir, f"sand_{k}_{src}_{part}"), os.path.join(cdir, f"sand_{k}_{dst}_{part}"))
    ground = Ground(k)
    # fill: world heights per grid node per frame, clamped
    fhead, FA = _read_pc2(os.path.join(cdir, f"sand_{k}_{src}_fill.pc2"))
    jj, ii, faces = fill_mesh_topology(ground)
    zw = C.Z_FLOOR - FA[:, :, 2] / C.SCALE
    NG = ground.NG
    fgrid = np.full((FA.shape[0], NG, NG), C.Z_FLOOR, np.float32)
    fgrid[:, jj, ii] = zw
    from scipy import ndimage
    cavm = ground.cav
    bzz = np.load(os.path.join(cdir, f"sand_{k}_{src}_brush.npz"))["pose"]
    la, lb = 5.80, 6.02
    HYs = 0.092 / 2 + 0.006
    for f in range(fgrid.shape[0]):
        Fz = fgrid[f]
        # a rounded low mound above the rim, never a flat-topped block
        ex = np.where(cavm, np.maximum(Fz - C.Z_FLOOR, 0.0), 0.0)
        if ex.max() > 0:
            w = ndimage.gaussian_filter(cavm.astype(float), 2.0)
            exb = ndimage.gaussian_filter(ex, 2.0) / np.maximum(w, 1e-6)
            exb = fill_mound * np.tanh(exb / fill_mound)
            Fz = np.where(cavm & (Fz > C.Z_FLOOR), C.Z_FLOOR + exb, Fz)
        # the strike-off: everything its leading face has passed stays dead flush; all of it from the end on
        s_ = f / FPS
        if s_ >= lb:
            Fz = np.where(cavm, C.Z_FLOOR, Fz)
        elif s_ >= la:
            yl = bzz[f][1] + HYs
            Fz = np.where(cavm & (ground.GY < yl), C.Z_FLOOR, Fz)
        fgrid[f] = Fz
    zw = fgrid[:, jj, ii]
    FA[:, :, 2] = C.SCALE * (C.Z_FLOOR - zw)
    _write_pc2_raw(os.path.join(cdir, f"sand_{k}_{dst}_fill.pc2"), fhead, FA)

    def fill_at(f, x, y):
        fx = np.clip(np.round((x - (MX - ground.ge)) / ground.cell).astype(int), 0, NG - 1)
        fy = np.clip(np.round((y - (MY - ground.ge)) / ground.cell).astype(int), 0, NG - 1)
        return fgrid[min(f, fgrid.shape[0] - 1), fy, fx]

    # the cup's mouth: largest circle round the mold centre inside the cavity at rim level
    nc = ~ground.cav & ground.inmold
    dn = np.hypot(ground.GX[nc] - MX, ground.GY[nc] - MY)
    r_mouth = float(dn.min()) - 0.002 if len(dn) else MOLD_R * 0.5
    head, A = _read_pc2(os.path.join(cdir, f"sand_{k}_{src}_grains.pc2"))
    F, n3, _ = A.shape
    N = n3 // 3
    P = A[:, :N]                       # views into A
    aux = A[:, 2 * N:]
    ids = np.arange(N)
    hsh = (np.sin(ids * 12.9898 + k * 78.233) * 43758.5453) % 1.0
    cap_h = C.Z_FLOOR + 0.008 + 0.027 * hsh
    cap_f = np.full(N, -1)
    cap_xyz = np.zeros((N, 3))
    modified = np.zeros((F, N), bool)
    f23 = int(np.ceil(2.3 * FPS))
    for f in range(F):
        vis = aux[f, :, 0] > 0.5
        if f < f23:
            continue
        rm = np.hypot(P[f, :, 0] - MX, P[f, :, 1] - MY)
        new = vis & (cap_f < 0) & (rm < r_mouth)
        cap_f[new] = f
        cap_xyz[new] = P[f, new]
        # nothing starts its fall from higher than the low mound over the rim
        cap_xyz[new, 2] = np.minimum(cap_xyz[new, 2], np.minimum(cap_h[new], C.Z_FLOOR + mouth_mound))
        j = f - cap_f
        inc = (cap_f >= 0) & (j >= 0)
        falling = inc & (j < 4)
        if np.any(falling):
            fi = np.nonzero(falling)[0]
            tz = fill_at(f, cap_xyz[fi, 0], cap_xyz[fi, 1])
            u = (j[fi] + 1) / 4.0
            P[f, fi, 0] = cap_xyz[fi, 0]
            P[f, fi, 1] = cap_xyz[fi, 1]
            P[f, fi, 2] = cap_xyz[fi, 2] + (tz - cap_xyz[fi, 2]) * u
            aux[f, fi, 2] = np.maximum(aux[f, fi, 2], u / 1.1)
        gone = inc & (j >= 4)
        aux[f, gone, 0] = 0.0
        # ceiling for everything else
        free = vis & ~inc
        over_mold = rm < MOLD_R + 0.01
        lim = np.where(over_mold, C.Z_FLOOR + mouth_mound, C.Z_FLOOR + ceil_hi)
        zprev = P[f - 1, :, 2] if f > 0 else P[f, :, 2]
        exempt = (P[f, :, 1] < C.POCKET_BACK) & ~over_mold & (P[f, :, 2] < zprev)
        hi = free & (P[f, :, 2] > lim) & ~exempt
        if np.any(hi):
            P[f, hi, 2] = np.minimum(cap_h[hi], lim[hi])
            modified[f, hi] = True
    # smooth the clamped heights over ~3 frames (nothing snaps)
    Z = P[:, :, 2].copy()
    near = modified.copy()
    for d in (1, 2):
        near[d:] |= modified[:-d]
        near[:-d] |= modified[d:]
    Zs = Z.copy()
    Zs[1:-1] = 0.25 * Z[:-2] + 0.5 * Z[1:-1] + 0.25 * Z[2:]
    vis_all = aux[:, :, 0] > 0.5
    capt = np.zeros((F, N), bool)
    for i in np.nonzero(cap_f >= 0)[0]:
        capt[cap_f[i]:, i] = True
    sel = near & vis_all & ~capt
    sel[:f23] = False
    P[:, :, 2] = np.where(sel, Zs, Z)
    # the ceiling holds after the smoothing too (except grains past the edge, off the mold, falling)
    rm_all = np.hypot(P[:, :, 0] - MX, P[:, :, 1] - MY)
    lim_all = np.where(rm_all < MOLD_R + 0.01, C.Z_FLOOR + mouth_mound, C.Z_FLOOR + ceil_hi)
    zprev_all = np.vstack([P[:1, :, 2], P[:-1, :, 2]])
    ex_all = (P[:, :, 1] < C.POCKET_BACK) & (rm_all >= MOLD_R + 0.01) & (P[:, :, 2] < zprev_all)
    hold = vis_all & ~ex_all
    hold[:f23] = False
    P[:, :, 2] = np.where(hold, np.minimum(P[:, :, 2], lim_all), P[:, :, 2])
    _write_pc2_raw(os.path.join(cdir, f"sand_{k}_{dst}_grains.pc2"), head, A)
    with open(os.path.join(cdir, f"sand_{k}_latest.txt") if os.environ.get("SAND_SET_LATEST") else os.devnull, "w") as fh:
        fh.write(dst + "\n")
    # numbers
    vis = (aux[:, :, 0] > 0.5) & (aux[:, :, 2] < 0.9)
    zmax_free = float(np.where(vis[f23:] & ~capt[f23:], P[f23:, :, 2], -1).max()) - C.Z_FLOOR
    rmall = np.hypot(P[:, :, 0] - MX, P[:, :, 1] - MY)
    over = vis & (rmall < MOLD_R + 0.01)
    over[:f23] = False
    zmax_mold = float(np.where(over, P[:, :, 2], -1).max()) - C.Z_FLOOR
    print(f"[v18] station {k}: mouth radius {r_mouth:.4f}; captured {int((cap_f >= 0).sum())}; clamped frames "
          f"{int(modified.sum())}; max height (visible, s>2.3) {zmax_free:+.4f} over floor; over the mold "
          f"{zmax_mold:+.4f}; fill max {float(zw.max() - C.Z_FLOOR):+.4f}")
    after, pops = check_final(k, dst)
    print(f"[v18] station {k}: visible at/after flip0 {after}; full-size vanishings {pops}; "
          f"visible >5% size from f181: {int(((aux[181:, :, 0] > 0.5) & (aux[181:, :, 2] < 0.95)).sum())}")


if __name__ == "__main__" and "--v18" in sys.argv:
    for k in range(C.N_STATIONS):
        make_v18(k)
