"""The sozu's motion and its water, as plain functions of loop time (seconds). No bpy: numpy only.

theta(t)  mouth elevation in degrees (+ up). Pinned to the times measured from the real recording (audio/timing.json).
flow(t)   volume rate leaving the lip, m^3/s.
lip(t)    world position and velocity of the lower lip tip, and the water's exit velocity.
"""
import math
import numpy as np
import hero_params as P

TM = P.load_times()
T = P.T_LOOP
TH_R, TH_T = P.TH_REST, P.TH_TIP
TH_SPILL = 6.0      # first water crosses the lip while the mouth is still just above level
K_CREEP = 3.0
P_RETURN = 4.0      # the swing home: slow start, accelerating into the stone
H1, H2 = 3.0, 0.0   # bounce heights, degrees (one rebound only: the recording has one second knock, at 10.269)


def _theta_scalar(t):
    t = t % T
    tc, ts, tf, tok, tb, tb2 = TM["creep_start"], TM["spill"], TM["full"], TM["tok"], TM["bounce"], TM["bounce2"]
    if t < tc:
        return TH_R
    if t < ts:
        u = (t - tc) / (ts - tc)
        return TH_R - (TH_R - TH_SPILL) * (math.exp(K_CREEP * u) - 1) / (math.exp(K_CREEP) - 1)
    if t < tf:
        u = (t - ts) / (tf - ts)
        v_s = -(TH_R - TH_SPILL) * K_CREEP * math.exp(K_CREEP) / ((math.exp(K_CREEP) - 1) * (ts - tc))  # deg/s
        m0 = max(v_s * (tf - ts), 2.9 * (TH_T - TH_SPILL))
        p0, p1 = TH_SPILL, TH_T
        return (2 * u**3 - 3 * u**2 + 1) * p0 + (u**3 - 2 * u**2 + u) * m0 + (-2 * u**3 + 3 * u**2) * p1
    if t < tok:
        u = (t - tf) / (tok - tf)
        return TH_T + (TH_R - TH_T) * u**P_RETURN
    if t < tb:
        u = (t - tok) / (tb - tok)
        return TH_R - H1 * 4 * u * (1 - u)
    if t < tb2:
        u = (t - tb) / (tb2 - tb)
        return TH_R - H2 * 4 * u * (1 - u)
    return TH_R


def theta(t):
    if np.ndim(t) == 0:
        return _theta_scalar(float(t))
    return np.array([_theta_scalar(float(x)) for x in np.ravel(t)]).reshape(np.shape(t))


def omega(t, h=1e-4):
    """d(theta)/dt in rad/s."""
    return np.radians(theta(t + h) - theta(t - h)) / (2 * h)


# ---- flow over the lip -------------------------------------------------------------------------------------
_FK = np.array(P.FLOW_KEYS)


def _flow_shape(t):
    t = t % T
    if t <= _FK[0, 0] or t >= _FK[-1, 0]:
        return 0.0
    i = int(np.searchsorted(_FK[:, 0], t)) - 1
    u = (t - _FK[i, 0]) / (_FK[i + 1, 0] - _FK[i, 0])
    u = u * u * (3 - 2 * u)
    return float(_FK[i, 1] * (1 - u) + _FK[i + 1, 1] * u)


_ts = np.linspace(0, T, 15001)
_shape = np.array([_flow_shape(x) for x in _ts])
Q_MAX = P.POUR_VOLUME / (_shape.sum() * (_ts[1] - _ts[0]))


def flow(t):
    if np.ndim(t) == 0:
        return Q_MAX * _flow_shape(float(t))
    return Q_MAX * np.array([_flow_shape(float(x)) for x in np.ravel(t)]).reshape(np.shape(t))


def exit_speed(th_deg):
    """Speed of the water relative to the lip, along the tube: head grows as the mouth sinks."""
    h = 0.004 + 0.24 * np.maximum(0.0, np.sin(np.radians(-th_deg + 4.0)))
    return np.sqrt(2 * P.G * h)


def tube_point(th_deg, x, z):
    """World position of a point given in the tube's frame (x along the tube from the pivot, z up from the axis)."""
    th = np.radians(th_deg)
    c, s = np.cos(th), np.sin(th)
    return np.stack([P.PIVOT[0] + x * c - z * s, np.zeros_like(th) + P.PIVOT[1], P.PIVOT[2] + x * s + z * c], axis=-1)


LIP_X, LIP_Z = P.X_MOUTH - 0.002, -(P.R_IN - 0.001)


def lip(t):
    """(position, emitter velocity, water exit velocity) at the lower lip tip, world frame. t may be an array."""
    t = np.asarray(t, dtype=float)
    th = theta(t)
    pos = tube_point(th, LIP_X, LIP_Z)
    h = 1e-4
    vel = (tube_point(theta(t + h), LIP_X, LIP_Z) - tube_point(theta(t - h), LIP_X, LIP_Z)) / (2 * h)
    thr = np.radians(th)
    d = np.stack([np.cos(thr), np.zeros_like(thr), np.sin(thr)], axis=-1)
    # a thin flow is a shallow flow: it leaves slowly, and the last of it simply falls off the lip
    thin = 0.22 + 0.78 * np.sqrt(np.clip(flow(t) / Q_MAX, 0.0, 1.0))
    v_exit = vel + d * (exit_speed(th) * thin)[..., None]
    return pos, vel, v_exit


def inner_floor_z(th_deg, x_world):
    """World height of the tube's inner floor under a given world x (for where the thread lands)."""
    th = np.radians(th_deg)
    return P.PIVOT[2] + x_world * np.tan(th) - P.R_IN / np.cos(th)


if __name__ == "__main__":
    for t in [0, 7.2, 7.6, 8.05, 8.4, 8.75, 9.2, 9.55, 9.8, 9.95, 10.0, 10.135, 10.27, 10.32, 10.5]:
        print(f"t={t:6.3f} theta={theta(t):7.2f} omega={math.degrees(float(omega(t))):8.1f} deg/s  Q={flow(t)*1e6:7.1f} mL/s")
    print("Q_MAX mL/s", Q_MAX * 1e6, "exit speed at tip", exit_speed(TH_T))
