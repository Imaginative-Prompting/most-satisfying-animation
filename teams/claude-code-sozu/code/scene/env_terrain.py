"""The garden's ground as one height field: moss banks, the pond cut into them, the rise behind.

Pure numpy, no bpy, so it can be imported by env_build.py and checked on its own:
    python3 scene/env_terrain.py      # prints heights at the contract points

Contract (metres, Z up): water surface z=0. The pond bed sits about 0.12 below, the moss banks 0.08-0.2 above.
The sozu stands on a flat pad of moss at z=0.10 (x -0.60..0.05, y -0.25..0.25); its far bank is at x=0.10.
"""
import numpy as np

# The waterline, counter-clockwise. The far bank (by the sozu and behind the pour) follows the contract; toward
# the cameras (+X, -Y) the pond runs on past them so the foreground is water whatever the camera does.
POND_PTS = [
    (0.10, -0.25), (0.11, 0.12), (0.20, 0.33), (0.40, 0.385), (0.62, 0.40), (0.82, 0.40), (1.02, 0.44),
    (1.30, 0.44), (1.58, 0.30), (1.84, 0.02), (2.20, -0.34), (2.80, -0.80), (3.30, -1.80), (3.10, -3.20),
    (1.60, -3.90), (0.10, -3.60), (-0.32, -2.60), (-0.12, -1.70), (0.06, -1.10), (0.12, -0.62),
]

BED_Z = -0.13
PAD = (-0.60, 0.05, -0.25, 0.25)  # x0, x1, y0, y1: flat moss under the sozu and its striking stone
PAD_Z = 0.10
SPOUT_PAD = (0.25, 0.52, 0.45, 0.70)  # the back bank where the spout's post stands (post at 0.385, 0.50)


def _closed_catmull(pts, n=14):
    p = np.asarray(pts, dtype=float)
    m = len(p)
    out = []
    for i in range(m):
        p0, p1, p2, p3 = p[(i - 1) % m], p[i], p[(i + 1) % m], p[(i + 2) % m]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return np.asarray(out)


POND_POLY = _closed_catmull(POND_PTS)


def pond_sdf(x, y):
    """Signed distance to the waterline: negative in the water, positive on the banks."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    shape = x.shape
    px, py = x.ravel(), y.ravel()
    a = POND_POLY
    b = np.roll(POND_POLY, -1, axis=0)
    best = np.full(px.shape, np.inf)
    inside = np.zeros(px.shape, dtype=bool)
    for (ax, ay), (bx, by) in zip(a, b):
        ex, ey = bx - ax, by - ay
        wx, wy = px - ax, py - ay
        t = np.clip((wx * ex + wy * ey) / (ex * ex + ey * ey), 0.0, 1.0)
        dx, dy = wx - ex * t, wy - ey * t
        best = np.minimum(best, dx * dx + dy * dy)
        cond = (ay > py) != (by > py)
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = ax + (py - ay) * ex / np.where(ey == 0, 1e-12, ey)
        inside ^= cond & (px < xi)
    d = np.sqrt(best)
    return np.where(inside, -d, d).reshape(shape)


def _smooth(e0, e1, v):
    t = np.clip((v - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


_rng = np.random.default_rng(7)
_W = []  # (kx, ky, phase, amplitude): a sum of sines that reads as soft moss mounds
for wl, amp, cnt in ((1.90, 0.034, 5), (0.85, 0.015, 6), (0.40, 0.0055, 7), (0.19, 0.0018, 8)):
    for _ in range(cnt):
        th = _rng.uniform(0, 2 * np.pi)
        k = 2 * np.pi / (wl * _rng.uniform(0.8, 1.25))
        _W.append((k * np.cos(th), k * np.sin(th), _rng.uniform(0, 2 * np.pi), amp * _rng.uniform(0.7, 1.2)))


def mounds(x, y):
    h = np.zeros_like(np.asarray(x, dtype=float))
    for kx, ky, ph, a in _W:
        h = h + a * np.sin(kx * x + ky * y + ph)
    return h


def height(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    d = pond_sdf(x, y)
    m = mounds(x, y)
    # the garden rises gently away from the pond, behind (+Y) and to the left (-X)
    rise = 0.16 * _smooth(0.6, 5.0, y) + 0.08 * _smooth(0.4, 4.0, -x) + 0.25 * _smooth(3.0, 9.0, y)
    land = 0.105 + rise + m * _smooth(0.05, 0.45, d)
    # the pad under the sozu: flat, with only a breath of the mounds left
    x0, x1, y0, y1 = PAD
    pad = (_smooth(x0 - 0.25, x0, x) * (1 - _smooth(x1, x1 + 0.04, x))
           * _smooth(y0 - 0.25, y0, y) * (1 - _smooth(y1, y1 + 0.25, y)))
    land = land * (1 - pad) + (PAD_Z + 0.15 * m) * pad
    x0, x1, y0, y1 = SPOUT_PAD
    pad2 = (_smooth(x0 - 0.12, x0, x) * (1 - _smooth(x1, x1 + 0.12, x))
            * _smooth(y0 - 0.06, y0, y) * (1 - _smooth(y1, y1 + 0.15, y)))
    land = land * (1 - pad2) + (PAD_Z + 0.01 + 0.15 * m) * pad2
    # the bank is not a kerb: here it drops straight in, there it slides in over a hand's width
    bw = 0.055 * (0.75 + 0.85 * (0.5 + 0.5 * np.sin(3.1 * x + 1.7 * y + 0.4) * np.sin(2.3 * y - 1.9 * x + 2.0)))
    bank = np.tanh(np.maximum(d, 0.0) / bw)              # 0 at the waterline, 1 a hand's width inland
    bed = np.tanh(np.maximum(-d, 0.0) / 0.13)           # 0 at the waterline, 1 out in the pond
    bedz = BED_Z + 0.25 * m * bed - 0.05 * _smooth(0.3, 1.2, -d)
    return np.where(d >= 0, land * bank, bedz * bed)


def grid_axes():
    """Fine where the cameras look closely, coarse far away (one seamless tensor grid)."""
    fine, coarse = 0.025, 0.12
    xs = np.concatenate([np.arange(-14.0, -2.0, coarse), np.arange(-2.0, 3.5, fine), np.arange(3.5, 5.0 + 1e-6, coarse)])
    ys = np.concatenate([np.arange(-4.6, 2.0, fine), np.arange(2.0, 12.0 + 1e-6, coarse)])
    return xs, ys


if __name__ == "__main__":
    for name, (px, py) in {
        "sozu pivot ground": (0.0, 0.0), "striking stone": (-0.30, 0.0), "pour landing": (0.55, 0.0),
        "spout post": (0.385, 0.50), "tipped mouth": (0.45, 0.0), "cam 16x9": (1.25, -1.75), "cam 9x16": (1.75, -1.15),
        "bank x=0.10": (0.10, 0.0), "behind pour": (0.60, 0.50), "fence line": (-1.0, 2.25),
    }.items():
        print(f"{name:20s} ({px:5.2f},{py:5.2f})  sdf {float(pond_sdf(px, py)):6.3f}  z {float(height(px, py)):6.3f}")
    xs, ys = grid_axes()
    print("grid", len(xs), "x", len(ys), "=", len(xs) * len(ys), "verts")
