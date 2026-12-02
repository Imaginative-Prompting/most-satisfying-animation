#!/usr/bin/env python3
"""Revision 3 (the engulf line): the fall's sound cues read from the GRAIN cache instead of the height field.

The castle's sand now leaves the wall as one population of real grains (cache/sandg_<k>_<tag>.pc2 + .npz, Opus's
solve); the swept body (cache/sandf_<k>_<tag>.*) starts empty and only engulfs them, so it holds no landing parcels and
no falling spray.  field_mix.py --grains K=cache/sandg_K_<tag> takes these per-frame cues from the grains:

  births[i]    grains born on frame i                    -> the release ('shed' of the hourglass hiss)
  falling[i]   grains born and not yet at their first contact
  down[i]      their summed downward travel during frame i -> the run down the face (hiss shape)
  centre[i]    the falling grains' mean place, weighted by that travel (station coordinates)
  first[i]     grains whose FIRST contact (floor or sand) is on frame i  -> the patter
  bounce[i]    later contacts of grains that bounced (much quieter in the patter)
  contact_xy   the first contacts' mean place (station coordinates)

A contact is a frame on which a grain near the ground (below CONTACT_Z above the floor) loses most of its downward
speed at once: it was falling faster than V_MIN a frame and now falls less than KEEP of that.  The first such frame
after birth is the grain's first contact; any later one is a bounce coming down again.

python3 audio/grain_cues.py cache/sandg_0_h5      prints the cues frame by frame (no audio)
"""
import struct
import sys
from pathlib import Path

import numpy as np

CONTACT_Z = 0.08      # station units above the floor: the heap at the foot stands about 0.05
V_MIN = 0.002         # station units a frame: slower than this is not an impact
KEEP = 0.3            # an impact keeps less than this share of the downward speed


def read_grains(base):
    base = Path(base)
    base = base.with_suffix('') if base.suffix in ('.npz', '.pc2') else base
    with open(str(base)+'.pc2', 'rb') as fh:
        _, _, n, start, _, nf = struct.unpack('<12siiffi', fh.read(32))
    P = np.memmap(str(base)+'.pc2', dtype='<f4', mode='r', offset=32, shape=(nf, n, 3))
    meta = np.load(str(base)+'.npz', allow_pickle=True)
    frames = int(round(start)) + np.arange(nf)
    return P, meta, frames


def grain_cues(base, frames, z_floor, until=None):
    """Per-frame cues on the field's own frame list.  Contacts are counted only before `until` (the first brush
    stroke): from then on grains stop because the bristles push them, which is the brush's sound, not the patter."""
    P, meta, gframes = read_grains(base)
    n = P.shape[1]
    tb = np.asarray(meta['tbeg'], np.float64)
    zf = float(meta['z_floor']) if 'z_floor' in meta.files else float(z_floor)
    nfr = len(frames)
    births, falling, down = np.zeros(nfr), np.zeros(nfr), np.zeros(nfr)
    first, bounce = np.zeros(nfr), np.zeros(nfr)
    centre = np.full((nfr, 3), np.nan)
    first_xy = np.zeros(2)
    first_frame = np.full(n, np.inf)
    index = {int(f): i for i, f in enumerate(frames)}
    prev = np.array(P[0], np.float64)
    vprev = np.zeros(n)
    for j in range(1, len(gframes)):
        f = int(gframes[j])
        cur = np.array(P[j], np.float64)
        live = tb <= f - 1                     # born before this frame: it has a previous position of its own
        vz = cur[:, 2] - prev[:, 2]            # < 0 while falling
        hit = live & (cur[:, 2] - zf < CONTACT_Z) & (-vprev > V_MIN) & (-vz < KEEP * -vprev)
        if until is not None and f >= until:
            hit &= False
        new = hit & ~np.isfinite(first_frame)
        later = hit & np.isfinite(first_frame)
        first_frame[new] = f
        i = index.get(f)
        if i is not None:
            births[i] = np.count_nonzero(tb == f)
            fall = (live & ~np.isfinite(first_frame) | new) & (until is None or f < until)
            d = np.maximum(0., -vz) * fall
            falling[i] = np.count_nonzero(fall)
            down[i] = d.sum()
            if d.sum() > 0:
                centre[i] = np.average(cur, axis=0, weights=d)
            first[i] = np.count_nonzero(new)
            bounce[i] = np.count_nonzero(later)
            if new.any():
                first_xy += cur[new, :2].sum(axis=0)
        prev, vprev = cur, vz
    landed = np.isfinite(first_frame)
    contact_xy = first_xy/max(1, int(first.sum()))
    return dict(births=births, falling=falling, down=down, centre=centre, first=first, bounce=bounce,
                contact_xy=contact_xy, release_frame=float(tb[tb < 1e8].min()), grains=int(n),
                landed=int(landed.sum()), z_floor=zf)


def grain_bristle_load(base, frames, brush, z_floor, half_len=.15, half_wid=.041):
    """The grains not yet under the body that lie in the head's footprint, as an equivalent mean depth of sand under
    the bristles (the same measure as field_mix.bristle_load takes from the body): their loose volume over the
    footprint's area."""
    P, meta, gframes = read_grains(base)
    td = np.asarray(meta['tdie'], np.float64) if 'tdie' in meta.files else np.full(P.shape[1], 1e9)
    tb = np.asarray(meta['tbeg'], np.float64)
    r = np.broadcast_to(np.asarray(meta['r'], np.float64), (P.shape[1],))
    vol = np.asarray(meta['share'], np.float64) if 'share' in meta.files else 4.18879*r**3/0.52
    vol = np.broadcast_to(vol, (P.shape[1],))
    start = int(gframes[0])
    out = np.zeros(len(frames))
    for i, f in enumerate(frames):
        j = int(f) - start
        if j < 0 or j >= P.shape[0]:
            continue
        x, y, z, yaw = brush[i, 0], brush[i, 1], brush[i, 2], brush[i, 3]
        if z - z_floor > .03:
            continue
        a = np.array(P[j], np.float64)
        live = (tb <= f) & (td > f) & (a[:, 2] < z_floor + .1)
        d = a[live, :2] - [x, y]
        along = d[:, 0]*np.cos(yaw) + d[:, 1]*np.sin(yaw)
        across = -d[:, 0]*np.sin(yaw) + d[:, 1]*np.cos(yaw)
        under = (np.abs(along) <= half_len) & (np.abs(across) <= half_wid)
        out[i] = vol[live][under].sum()/(4*half_len*half_wid)
    return out


if __name__ == '__main__':
    base = sys.argv[1]
    P, meta, gframes = read_grains(base)
    cues = grain_cues(base, gframes, float(meta['z_floor']))
    print(f"{base}: {cues['grains']} grains, release f{cues['release_frame']:.0f}, first contacts {int(cues['first'].sum())}, "
          f"bounce contacts {int(cues['bounce'].sum())}, never landed {cues['grains']-cues['landed']}, "
          f"contact centre {np.round(cues['contact_xy'], 4)}")
    for i, f in enumerate(gframes):
        if cues['births'][i] or cues['falling'][i] or cues['first'][i] or cues['bounce'][i]:
            print(f"f{f}: born {cues['births'][i]:.0f} falling {cues['falling'][i]:.0f} down {cues['down'][i]:.4f} "
                  f"first {cues['first'][i]:.0f} bounce {cues['bounce'][i]:.0f}")
