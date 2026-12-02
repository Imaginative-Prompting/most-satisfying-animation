"""Water in the air, computed, not sculpted.

Every frame, the pour is the set of water parcels that left the moving lip over the last half second, each one
following its own ballistic path (position + exit velocity + gravity). The surface is skinned around them and written
to a PC2 point cache. The thread from the spout, the splash drops and the last drop are computed the same way, and the
ring impulses for the pond shader come from where and when the parcels land.

  compute()   -> dict of arrays + impulses (numpy only)
  attach(...) -> builds the mesh objects in Blender and hooks the caches up
"""
import json, math, os, struct
import numpy as np
import hero_params as P
import hero_motion as M

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
G = np.array([0.0, 0.0, -P.G])
NF = P.N_FRAMES + 1          # frames 0..900 inclusive (900 == 0)
SEG = 18                     # points around the stream
RNG = np.random.default_rng(7)


def periodic_noise(n, smooth, seed):
    """Smooth random signal of n samples that wraps."""
    r = np.random.default_rng(seed).standard_normal(n)
    f = np.fft.rfft(r)
    k = np.arange(len(f))
    f *= np.exp(-(k / (n / smooth)) ** 2)
    x = np.fft.irfft(f, n)
    return x / (np.abs(x).max() + 1e-9)


NS = 3600                    # noise samples over the loop (240 per second)
N_A = periodic_noise(NS, 60, 1)     # slow wobble
N_B = periodic_noise(NS, 14, 2)     # finer wobble
N_C = periodic_noise(NS, 240, 3)    # very slow drift


def nz(table, tau):
    x = (np.asarray(tau) % P.T_LOOP) / P.T_LOOP * NS
    i = np.floor(x).astype(int) % NS
    f = x - np.floor(x)
    return table[i] * (1 - f) + table[(i + 1) % NS] * f


def chain(age, tau0=0.11, period=0.11, amp=0.38):
    """A jet from a non-round lip swaps its wide axis back and forth as it falls (the 'chain' of a poured stream)."""
    return 1.0 + amp * np.exp(-age / tau0) * np.cos(2 * np.pi * age / period)


# ----------------------------------------------------------------------------- the pour
K_IN = 22           # rings of the sheet inside the mouth
J = 112             # rings in the air
DT = 1.0 / 200.0    # parcel spacing in time


def pour():
    NR = K_IN + J
    V = np.zeros((NF, NR * SEG + 2, 3), np.float32)
    impacts = []    # (frame time, x, y, flow at emission)
    ages = np.arange(J) * DT
    phi = np.linspace(0, 2 * np.pi, SEG, endpoint=False)
    for f in range(NF):
        t = f / P.FPS
        tau = t - ages
        pos, vel, vex = M.lip(tau)
        q = M.flow(tau)
        p = pos + vex * ages[:, None] + 0.5 * G[None, :] * (ages**2)[:, None]
        # the rope is never ruler-straight: each parcel leaves with a hair of sideways speed and keeps it
        p[:, 1] += (0.035 * nz(N_A, tau * 3.0 + 1.7) + 0.02 * nz(N_B, tau * 2.0)) * ages
        v = vex + G[None, :] * ages[:, None]
        sp = np.maximum(np.linalg.norm(v, axis=1), 0.3)
        area = q / sp
        r = np.sqrt(area / np.pi)
        # A thin flow does not hang together as a thread: below about a fifth of the full flow the rope ends, and
        # the water travels as separate drops instead (see drops(): they are released on the same paths).
        qn = q / M.Q_MAX
        s = np.clip((qn - 0.10) / 0.12, 0, 1)
        r = r * (s * s * (3 - 2 * s))
        # wobble carried along with each parcel
        r = r * (1.0 + 0.09 * nz(N_A, tau * 5.0) + 0.05 * nz(N_B, tau * 3.0))
        e = chain(ages)                                  # axis ratio wide/thick
        a = r * np.sqrt(e) * 1.02                         # lateral half-width (Y)
        b = r / np.sqrt(e)                                # thickness half
        # stop at the pond
        under = np.where(p[:, 2] <= 0.0)[0]
        if len(under):
            j0 = under[0]
            if j0 > 0:
                z0, z1 = p[j0 - 1, 2], p[j0, 2]
                w = z0 / max(z0 - z1, 1e-9)
                hit = p[j0 - 1] * (1 - w) + p[j0] * w
            else:
                hit = p[0].copy()
            hit[2] = 0.0
            if j0 > 0 and r[j0 - 1] > 1e-5:
                impacts.append((t, float(hit[0]), float(hit[1]), float(q[j0 - 1])))
            sink = np.minimum(0.004 * (np.arange(len(p) - j0) + 1), 0.02)
            p[j0:] = hit[None, :] + np.stack([np.zeros_like(sink), np.zeros_like(sink), -sink], axis=1)
            keep = max(j0 - 1, 0)
            a[j0:] = a[keep]
            b[j0:] = b[keep]
        tan = np.gradient(p, axis=0)
        tn = np.linalg.norm(tan, axis=1, keepdims=True)
        tan = np.where(tn > 1e-9, tan / np.maximum(tn, 1e-9), v / sp[:, None])
        yv = np.array([0.0, 1.0, 0.0])
        nrm = np.cross(tan, yv)
        nn = np.linalg.norm(nrm, axis=1, keepdims=True)
        nrm = nrm / np.maximum(nn, 1e-9)
        air = p[:, None, :] + a[:, None, None] * np.cos(phi)[None, :, None] * yv[None, None, :] \
            + b[:, None, None] * np.sin(phi)[None, :, None] * nrm[:, None, :]
        # the sheet inside the mouth, rigid with the tube
        th = M.theta(t)
        qt = float(M.flow(t))
        xs = np.linspace(P.X_CUT_TOP + 0.015, M.LIP_X, K_IN)
        u = (xs - xs[0]) / (xs[-1] - xs[0])
        r0 = math.sqrt(max(qt, 0.0) / max(float(M.exit_speed(th)), 0.3) / math.pi)
        halfw = (0.026 * (1 - u) ** 0.7 + 1.5 * r0 * u) * (1.0 if qt > 0 else 0.0) * min(1.0, r0 / 0.004)
        thick = np.where(halfw > 1e-6, np.minimum(math.pi * r0 * r0 / np.maximum(math.pi * halfw, 1e-6), 0.012), 0.0)
        thick = thick * (0.35 + 0.65 * u)                    # it thins to nothing up the tube
        ring_in = np.zeros((K_IN, SEG, 3))
        for i in range(K_IN):
            zc = -P.R_IN + thick[i] * 0.9
            lx = np.full(SEG, xs[i])
            ly = halfw[i] * np.cos(phi)
            lz = zc + thick[i] * np.sin(phi)
            # follow the round floor of the tube
            lz = lz + (P.R_IN - np.sqrt(np.maximum(P.R_IN**2 - ly**2, 0.0)))
            wp = M.tube_point(np.full(SEG, th), lx, lz)
            wp[:, 1] = ly
            ring_in[i] = wp
        # blend the sheet's last ring into the first ring of the air column
        air[0] = ring_in[-1]
        rings = np.concatenate([ring_in, air[0:]], axis=0)[:NR]
        V[f, :NR * SEG] = rings.reshape(-1, 3)
        V[f, NR * SEG] = rings[0].mean(axis=0)
        V[f, NR * SEG + 1] = rings[-1].mean(axis=0)
    faces = []
    for i in range(NR - 1):
        for j in range(SEG):
            k = (j + 1) % SEG
            faces.append((i * SEG + j, i * SEG + k, (i + 1) * SEG + k, (i + 1) * SEG + j))
    for j in range(SEG):
        k = (j + 1) % SEG
        faces.append((NR * SEG, k, j))
        faces.append((NR * SEG + 1, (NR - 1) * SEG + j, (NR - 1) * SEG + k))
    return V, faces, impacts


# ----------------------------------------------------------------------------- the thread from the spout
JT = 72


def thread():
    V = np.zeros((NF, JT * SEG + 2, 3), np.float32)
    phi = np.linspace(0, 2 * np.pi, SEG, endpoint=False)
    e0 = np.array([P.SPOUT_X, P.SPOUT_LIP_Y, P.SPOUT_Z])
    v0 = np.array([0.0, -P.SPOUT_V, -0.02])
    qth = math.pi * P.THREAD_R0**2 * P.SPOUT_V
    for f in range(NF):
        t = f / P.FPS
        th = M.theta(t)
        zhit = float(M.inner_floor_z(th, P.SPOUT_X)) + 0.002
        amax = (v0[2] + math.sqrt(v0[2] ** 2 + 2 * P.G * (e0[2] - zhit))) / P.G
        ages = np.linspace(0, 1, JT) ** 1.15 * amax
        tau = t - ages
        p = e0[None, :] + v0[None, :] * ages[:, None] + 0.5 * G[None, :] * (ages**2)[:, None]
        sp = np.sqrt(P.SPOUT_V**2 + (P.G * ages) ** 2)
        r = np.sqrt(qth / (np.pi * np.maximum(sp, P.SPOUT_V)))
        r = r * (1.0 + 0.06 * nz(N_A, tau * 6.0) + 0.04 * nz(N_B, tau * 3.0))
        # a breath of sideways drift, carried down the thread
        p[:, 0] += 0.0012 * nz(N_C, tau * 2.0) * np.minimum(ages / 0.08, 1.0)
        e = chain(ages, tau0=0.07, period=0.06, amp=0.5)
        a = r * np.sqrt(e)
        b = r / np.sqrt(e)
        v = v0[None, :] + G[None, :] * ages[:, None]
        tan = v / np.linalg.norm(v, axis=1, keepdims=True)
        xv = np.array([1.0, 0.0, 0.0])
        nrm = np.cross(tan, xv)
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
        rings = p[:, None, :] + a[:, None, None] * np.cos(phi)[None, :, None] * xv[None, None, :] \
            + b[:, None, None] * np.sin(phi)[None, :, None] * nrm[:, None, :]
        V[f, :JT * SEG] = rings.reshape(-1, 3)
        V[f, JT * SEG] = p[0]
        V[f, JT * SEG + 1] = p[-1]
    faces = []
    for i in range(JT - 1):
        for j in range(SEG):
            k = (j + 1) % SEG
            faces.append((i * SEG + j, i * SEG + k, (i + 1) * SEG + k, (i + 1) * SEG + j))
    for j in range(SEG):
        k = (j + 1) % SEG
        faces.append((JT * SEG, k, j))
        faces.append((JT * SEG + 1, (JT - 1) * SEG + j, (JT - 1) * SEG + k))
    return V, faces


# ----------------------------------------------------------------------------- drops
def ico():
    """Icosphere, one subdivision: 42 verts, 80 faces."""
    t = (1 + 5**0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    v = [np.array(x, float) / np.linalg.norm(x) for x in v]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    cache = {}
    def mid(a, b):
        key = (min(a, b), max(a, b))
        if key not in cache:
            m = (v[a] + v[b]) / 2
            v.append(m / np.linalg.norm(m))
            cache[key] = len(v) - 1
        return cache[key]
    f2 = []
    for a, b, c in f:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        f2 += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
    return np.array(v), f2


def drops(impacts, last_drop_t):
    """Splash drops thrown up where the pour lands, and the one last drop from the lip."""
    sv, sf = ico()
    nv = len(sv)
    T = P.T_LOOP
    spec = []   # (birth time, position, velocity, radius)
    if impacts:
        imp = np.array(impacts)
        w = np.sqrt(np.maximum(imp[:, 3], 0))
        cdf = np.cumsum(w) / w.sum()
        n_splash = 150
        for i in range(n_splash):
            k = int(np.searchsorted(cdf, (i + RNG.random()) / n_splash))
            k = min(k, len(imp) - 1)
            tb, x, y = imp[k, 0], imp[k, 1], imp[k, 2]
            strength = min(1.0, imp[k, 3] / M.Q_MAX + 0.25)
            ang = RNG.uniform(-math.pi, math.pi)
            lat = RNG.uniform(0.06, 0.55) * strength
            up = RNG.uniform(0.35, 1.5) * (0.5 + 0.5 * strength)
            vel = np.array([lat * math.cos(ang) + 0.16, lat * math.sin(ang), up])
            spec.append((tb + RNG.uniform(0, 1 / 60), np.array([x + RNG.normal(0, 0.012), y + RNG.normal(0, 0.012), 0.002]),
                         vel, 0.0013 + 0.0042 * RNG.random() ** 2.0))
    spec = [(tb, p0, v0, rad, 2 * v0[2] / P.G) for (tb, p0, v0, rad) in spec]
    # the last drop's own little rebound: where a drop lands in still water one small bead jumps back up
    lip_rest = M.tube_point(np.array(P.TH_REST), M.LIP_X + 0.001, M.LIP_Z - 0.0035)
    fall = math.sqrt(2 * lip_rest[2] / P.G)
    t_land = last_drop_t + fall
    spec.append((t_land + 0.035, np.array([lip_rest[0], 0.0, 0.002]), np.array([0.015, 0.008, 0.72]), 0.0021,
                 2 * 0.72 / P.G))
    # the thin beginning and the thin end of the pour, as drops: each leaves the lip exactly as the rope would have
    tq = np.linspace(P.FLOW_KEYS[0][0], P.FLOW_KEYS[-1][0], 6000)
    qn_all = M.flow(tq) / M.Q_MAX
    wgt = np.where(qn_all < 0.22, np.sqrt(np.maximum(qn_all, 0.0)), 0.0)
    if wgt.sum() > 0:
        cdf0 = np.cumsum(wgt) / wgt.sum()
        n_thin = 30
        for i in range(n_thin):
            tb = float(np.interp((i + 0.5 + 0.35 * (RNG.random() - 0.5)) / n_thin, cdf0, tq))
            pos, vel, vex = M.lip(np.array([tb]))
            v0 = vex[0] * RNG.uniform(0.97, 1.03) + np.array([0.0, RNG.normal(0, 0.012), 0.0])
            p0 = pos[0].copy()
            qh = float(M.flow(tb) / M.Q_MAX)
            a_, b_, c_ = -0.5 * P.G, v0[2], p0[2]
            life = (-b_ - math.sqrt(b_ * b_ - 4 * a_ * c_)) / (2 * a_)
            spec.append((tb, p0, v0, 0.0020 + 0.0016 * math.sqrt(qh / 0.22) + 0.0005 * RNG.random(), life))
    # spray: small beads that peel off the rope at the lip and travel down beside it
    ts = np.linspace(P.FLOW_KEYS[0][0], P.FLOW_KEYS[-1][0], 4000)
    qq = M.flow(ts)
    cdf = np.cumsum(qq) / qq.sum()
    for i in range(46):
        tb = float(np.interp((i + RNG.random()) / 46, cdf, ts))
        pos, vel, vex = M.lip(np.array([tb]))
        v0 = vex[0] * RNG.uniform(0.82, 1.08) + np.array([RNG.normal(0, 0.07), RNG.normal(0, 0.16), RNG.normal(0.06, 0.12)])
        p0 = pos[0] + np.array([0.0, RNG.uniform(-0.006, 0.006), 0.002])
        a_, b_, c_ = -0.5 * P.G, v0[2], p0[2]
        life = (-b_ - math.sqrt(b_ * b_ - 4 * a_ * c_)) / (2 * a_)
        spec.append((tb, p0, v0, 0.0009 + 0.0019 * RNG.random() ** 2, life))
    # The knock: the wet lip is travelling up at over a metre a second when the tail hits the stone and stops it
    # dead. The water clinging to the lip keeps going: a few beads leave it, rise a hand's width, and fall back,
    # most of them into the mouth they came from.
    tok = P.TIMES["tok"]
    thr = math.radians(P.TH_REST)
    w_hit = float(M.omega(tok - 0.004))                       # rad/s just before contact
    lip0 = M.tube_point(np.array(P.TH_REST), M.LIP_X - 0.004, M.LIP_Z + 0.004)
    vdir = np.array([-math.sin(thr), 0.0, math.cos(thr)])     # the lip's direction of travel
    vlip = abs(w_hit) * M.LIP_X
    for i in range(9):
        along = RNG.uniform(0.0, 0.05)                        # they leave from the last few centimetres of the lip
        p0 = M.tube_point(np.array(P.TH_REST), M.LIP_X - 0.004 - along, M.LIP_Z + 0.004 + 0.25 * along)
        p0[1] = RNG.uniform(-1, 1) * (0.004 + 0.3 * along)
        sp = vlip * RNG.uniform(0.45, 0.95)
        v0 = vdir * sp + np.array([RNG.uniform(0.0, 0.22), RNG.uniform(-0.12, 0.12), RNG.uniform(-0.05, 0.1)])
        rad = RNG.uniform(0.0011, 0.0023)
        # fly until it drops back into the mouth, or into the pond
        life, dt_ = 0.0, 1 / 480
        while life < 1.2:
            life += dt_
            c = p0 + v0 * life + 0.5 * G * life * life
            vz = v0[2] - P.G * life
            z_axis = P.PIVOT[2] + c[0] * math.tan(thr)
            if vz < 0 and 0.30 < c[0] < 0.47 and abs(c[1]) < 0.03 and c[2] < z_axis + 0.012:
                break
            if c[2] < 0.0:
                break
        spec.append((tok + RNG.uniform(0.0, 0.012), p0, v0, rad, life))
    n = len(spec) + 1
    V = np.zeros((NF, n * nv, 3), np.float32)
    landings = []
    for d, (tb, p0, v0, rad, life) in enumerate(spec):
        end = p0 + v0 * life + 0.5 * G * life * life
        if end[2] < 0.01:
            landings.append((tb + life, float(end[0]), float(end[1]), rad))
        for f in range(NF):
            t = f / P.FPS
            age = (t - tb) % T
            if age < life:
                c = p0 + v0 * age + 0.5 * G * age * age
                grow = min(1.0, age / 0.03)
                V[f, d * nv:(d + 1) * nv] = c[None, :] + sv * rad * grow
            else:
                V[f, d * nv:(d + 1) * nv] = np.array([p0[0], p0[1], -0.05])[None, :]
    # The last drop. It gathers at the lip after the flow stops, rides the swing home and the knock, hangs there
    # swelling while the rings run out, stretches, lets go, and falls into the calm centre.
    d = len(spec)
    t_form = P.TIMES["gush_end"] + 0.36
    R_DROP = 0.0070      # larger than life (a real drop is ~3 mm): it is the one thing meant to be found late
    for f in range(NF):
        t = (f / P.FPS) % T
        if t_form <= t < last_drop_t:
            th = M.theta(t)
            c = M.tube_point(np.array(th), M.LIP_X + 0.001, M.LIP_Z - 0.0035)
            u = (t - t_form) / (last_drop_t - t_form)
            rad = 0.0014 + (R_DROP - 0.0014) * u ** 0.55
            neck = max(0.0, (u - 0.86) / 0.14)                 # the last quarter second: it necks and stretches
            sh = sv * rad
            stretch = 1.0 + 0.30 * u + 0.45 * neck ** 2
            sh[:, 2] *= stretch
            sh[:, :2] /= math.sqrt(1.0 + 0.5 * neck ** 2)
            V[f, d * nv:(d + 1) * nv] = c[None, :] + sh + np.array([0, 0, -rad * stretch * 0.75])[None, :]
        elif last_drop_t <= t < last_drop_t + fall:
            age = t - last_drop_t
            c = lip_rest + np.array([0, 0, -R_DROP * 1.75 * 0.75]) + 0.5 * G * age * age
            # it leaves long and rings as it falls: slowly enough to be seen frame by frame (8 frames a swing)
            wob = 1.0 + 0.42 * math.exp(-age / 0.16) * math.cos(2 * math.pi * age / 0.14)
            sh = sv * R_DROP
            sh[:, 2] *= wob
            sh[:, :2] /= math.sqrt(wob)
            V[f, d * nv:(d + 1) * nv] = c[None, :] + sh
        else:
            V[f, d * nv:(d + 1) * nv] = np.array([lip_rest[0], 0.0, -0.05])[None, :]
    faces = []
    for k in range(n):
        for a, b, c in sf:
            faces.append((k * nv + a, k * nv + b, k * nv + c))
    last = (last_drop_t + fall, float(lip_rest[0]), 0.0)
    return V, faces, landings, last


# ----------------------------------------------------------------------------- the crater rim where the rope enters
RIM_N = 40


def rim(impacts):
    """Where a rope of water enters a pond it punches a small crater with a ragged, dancing lip. A low ring of water
    that follows the landing point and scales with the flow."""
    T = P.T_LOOP
    V = np.zeros((NF, RIM_N * 4, 3), np.float32)
    phi = np.linspace(0, 2 * np.pi, RIM_N, endpoint=False)
    if not impacts:
        return V, []
    imp = np.array(impacts)
    order = np.argsort(imp[:, 0])
    imp = imp[order]
    kern = np.ones(5) / 5
    qs = np.convolve(np.sqrt(np.clip(imp[:, 3] / M.Q_MAX, 0, 1)), kern, mode="same")
    for f in range(NF):
        t = (f / P.FPS) % T
        if t < imp[0, 0] or t > imp[-1, 0] + 0.12:
            V[f] = np.array([imp[0, 1], imp[0, 2], -0.03])
            continue
        k = int(np.clip(np.searchsorted(imp[:, 0], t), 0, len(imp) - 1))
        cx, cy = imp[k, 1], imp[k, 2]
        fade = 1.0 if t <= imp[-1, 0] else max(0.0, 1 - (t - imp[-1, 0]) / 0.12)
        sc = float(qs[k]) * fade
        n1 = nz(N_A, t * 9.0 + phi / (2 * np.pi) * 3.1) + 0.6 * nz(N_B, t * 4.0 + phi / (2 * np.pi) * 7.7)
        n2 = nz(N_B, t * 6.0 + 1.3 + phi / (2 * np.pi) * 5.3)
        rad = (0.020 + 0.016 * sc) * (1 + 0.22 * n1)
        hgt = (0.004 + 0.016 * sc) * np.clip(1 + 0.75 * n2, 0.15, 2.0) * sc ** 0.3
        lean = 0.45
        cs, sn = np.cos(phi), np.sin(phi)
        rings = [(rad * 0.55, -0.004 + 0 * hgt), (rad * (1 + lean * 0.25), hgt * 0.75), (rad * (1 + lean), hgt),
                 (rad * 1.9, -0.004 + 0 * hgt)]
        for i, (rr, zz) in enumerate(rings):
            V[f, i * RIM_N:(i + 1) * RIM_N, 0] = cx + rr * cs + 0.012 * sc      # leaning the way the rope travels
            V[f, i * RIM_N:(i + 1) * RIM_N, 1] = cy + rr * sn
            V[f, i * RIM_N:(i + 1) * RIM_N, 2] = zz
    faces = []
    for i in range(3):
        for j in range(RIM_N):
            k = (j + 1) % RIM_N
            faces.append((i * RIM_N + j, i * RIM_N + k, (i + 1) * RIM_N + k, (i + 1) * RIM_N + j))
    return V, faces


# ----------------------------------------------------------------------------- rings
def impulses(impacts, landings, last):
    out = []
    if impacts:
        imp = np.array(impacts)
        t0, t1 = imp[:, 0].min(), imp[:, 0].max()
        n = 11
        edges = np.linspace(t0, t1, n + 1)
        for i in range(n):
            sel = (imp[:, 0] >= edges[i]) & (imp[:, 0] <= edges[i + 1])
            if not sel.any():
                continue
            qm = float(imp[sel, 3].mean()) / M.Q_MAX
            out.append(dict(t0=float(imp[sel, 0].mean()), x=float(imp[sel, 1].mean()), y=float(imp[sel, 2].mean()),
                            amp=0.0018 * (0.25 + 0.75 * math.sqrt(qm)), foam=0.25 + 0.9 * qm,
                            k=2 * math.pi / (0.052 + 0.02 * ((i * 37) % 10) / 10.0), c=0.25 + 0.035 * ((i * 53) % 10) / 10.0))
    # the very first drops land on a still mirror, before the rope arrives: each draws its own small ring
    if impacts:
        t_first = min(i[0] for i in impacts)
        early = sorted([l for l in landings if (l[0] % P.T_LOOP) < t_first and l[0] > P.FLOW_KEYS[0][0]], key=lambda d: d[0])
        for (t, x, y, rad) in early[:4]:
            out.append(dict(t0=float(t % P.T_LOOP), x=x, y=y, amp=0.0010, foam=0.0, k=2 * math.pi / 0.030, c=0.19,
                            w0=0.03, w1=0.025, tau=1.0))
    # a few of the bigger splash drops ring too
    big = sorted(landings, key=lambda d: -d[3])[:3]
    for (t, x, y, rad) in big:
        out.append(dict(t0=float(t % P.T_LOOP), x=x, y=y, amp=0.0009, foam=0.0, k=2 * math.pi / 0.03, c=0.2, w0=0.03,
                        w1=0.02, tau=1.2))
    # the last drop: one clean small ring train
    out.append(dict(t0=float(last[0]), x=last[1], y=last[2], amp=0.0030, foam=0.10, fr=0.025, ft=0.18,
                    k=2 * math.pi / 0.036, c=0.20, w0=0.04, w1=0.035, tau=2.0))
    return out


def write_pc2(path, V):
    nf, nv, _ = V.shape
    with open(path, "wb") as f:
        f.write(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, nv, 0.0, 1.0, nf))
        f.write(np.ascontiguousarray(V, dtype="<f4").tobytes())


def compute():
    os.makedirs(CACHE, exist_ok=True)
    vers = [int(d[1:]) for d in os.listdir(CACHE) if d.startswith("v") and d[1:].isdigit()]
    ver = (max(vers) + 1) if vers else 1
    vdir = os.path.join(CACHE, f"v{ver:03d}")
    os.makedirs(vdir)
    Vp, Fp, impacts = pour()
    Vt, Ft = thread()
    Vd, Fd, landings, last = drops(impacts, P.TIMES["last_drop"])
    imps = impulses(impacts, landings, last)
    Vr, Fr = rim(impacts)
    paths = {k: os.path.join(vdir, k + ".pc2") for k in ("pour", "thread", "drops", "rim")}
    write_pc2(paths["rim"], Vr)
    write_pc2(paths["pour"], Vp)
    write_pc2(paths["thread"], Vt)
    write_pc2(paths["drops"], Vd)
    json.dump(imps, open(os.path.join(CACHE, "impulses.json"), "w"), indent=1)
    rebound = last[0] + 0.035 + 2 * 0.72 / P.G       # the small bead that jumps back up, landing again
    json.dump(dict(impulses=imps, last_drop_lands=last[0], last_drop_lands_frame=last[0] * P.FPS,
                   last_drop_release=P.TIMES["last_drop"], rebound_lands=rebound, rebound_lands_frame=rebound * P.FPS,
                   first_impact=min(i[0] for i in impacts) if impacts else None,
                   last_impact=max(i[0] for i in impacts) if impacts else None),
              open(os.path.join(vdir, "info.json"), "w"), indent=1)
    print(f"WATER v{ver:03d}: pour {Vp.shape} thread {Vt.shape} drops {Vd.shape} impulses {len(imps)} "
          f"impact {min(i[0] for i in impacts):.3f}..{max(i[0] for i in impacts):.3f} s, last drop lands {last[0]:.3f} s")
    return dict(paths=paths, meshes=dict(pour=(Vp[0], Fp), thread=(Vt[0], Ft), drops=(Vd[0], Fd), rim=(Vr[0], Fr)), impulses=imps,
                last=last, ver=ver)


def attach(fx, coll, mat, bead_mat=None):
    import bpy
    obs = {}
    # the crater-rim mesh ("rim") was tried and thrown away: it read as a paper crown. Drops, chop and bubbles carry the splash.
    for name, key in (("WaterPour", "pour"), ("WaterThread", "thread"), ("WaterDrops", "drops")):
        v0, faces = fx["meshes"][key]
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(map(float, v)) for v in v0], [], faces)
        me.update()
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(bead_mat if (key == "drops" and bead_mat is not None) else mat)
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        md = ob.modifiers.new("Cache", "MESH_CACHE")
        md.cache_format = "PC2"
        md.filepath = fx["paths"][key]
        md.frame_start = 0.0
        md.frame_scale = 1.0
        md.time_mode = "FRAME"
        md.play_mode = "SCENE"
        md.interpolation = "LINEAR"
        md.deform_mode = "OVERWRITE"
        md.forward_axis = "POS_Y"
        md.up_axis = "POS_Z"
        ob.visible_shadow = True
        obs[key] = ob
    return obs


if __name__ == "__main__":
    compute()
