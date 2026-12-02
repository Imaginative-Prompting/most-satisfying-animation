#!/usr/bin/env python3
"""Measure a revision cache's fill gain and deduplicated visible grain transport, by frame."""
import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common as C
from tools.grain_cache import current_drawn_reach, particle_frames


def volume_curve(depth, heights, cell):
    # Horizontal sections of the next sculpture: each column contributes its
    # height above the local cutter. The render node explicitly empties/flushes
    # the last sub-millimetre; include those switches in the measurement.
    slices = np.maximum(depth.copy(), 0)
    slices[slices < .0005] = 0
    slices[slices > C.HS - .002] = heights.max()
    columns = np.sort(heights.ravel().astype(float))
    sums = np.r_[0, columns.cumsum()]
    first = np.searchsorted(columns, slices, side='right')
    return (sums[-1] - sums[first] - (len(columns)-first)*slices)*cell**2/C.SCALE**3


def swept_mouth(a,b,threshold,reach,mouth_distance,cell,conservative):
    """Intersect cached centre paths with the aperture while below the height limit."""
    eligible = np.minimum(a[:,2],b[:,2])<=threshold
    first = np.zeros(len(a)); last = np.ones(len(a))
    dz = b[:,2]-a[:,2]
    cut = np.clip(np.divide(threshold-a[:,2],dz,out=np.zeros(len(a)),where=dz!=0),0,1)
    first[a[:,2]>threshold] = cut[a[:,2]>threshold]
    last[b[:,2]>threshold] = cut[b[:,2]>threshold]
    v = b[:,:2]-a[:,:2]
    path = np.linalg.norm(v,axis=1)*(last-first)
    # At most one aperture-grid cell between tests. Bin by path length to
    # avoid paying for a fast long trajectory on every stationary grain.
    resolution = np.ceil(np.log2(np.maximum(1,path/cell))).astype(int)
    hits = np.zeros(len(a),bool)
    for power in np.unique(resolution[eligible]):
        ids = np.flatnonzero(eligible & (resolution==power))
        steps = 2**int(power)
        t = first[ids,None]+(last-first)[ids,None]*np.linspace(0,1,steps+1)
        xy = a[ids,None,:2]+v[ids,None,:]*t[:,:,None]
        nearest = np.min(mouth_distance(xy.reshape(-1,2)).reshape(len(ids),-1),axis=1)
        # A real crossing between two queries is at most half a step away.
        margin = .5*path[ids]/steps if conservative else 0.
        hits[ids] = nearest<=reach[ids]+margin
    return hits


def analyze(station, tag, drawn_reach=None):
    if drawn_reach is None:
        drawn_reach = current_drawn_reach()
    prefix = ROOT/'cache'/f'sand_{station}_{tag}'
    part = lambda suffix: Path(f'{prefix}_{suffix}')
    with np.load(part('static.npz')) as static:
        radius = static['R'].astype(float)
        # Reach is supplied for the drawn proof geometry in station units/R.
        draw_radius = radius*drawn_reach
    pos, visible = particle_frames(part('grains.pc2'), len(radius))
    depth = np.load(part('fill_level.npz'))['d_local']
    if len(pos) != len(depth):
        raise ValueError('Fill and grains have different frame counts')
    mouth = np.load(ROOT/'cache'/f'sand_hmap_{(station+1)%len(C.FLOORS)}.npz')
    h, extent = mouth['H'], float(mouth['ext'])
    cell = 2*extent/(len(h)-1)
    fill = volume_curve(depth, h, cell)
    full = volume_curve(np.array([0.]), h, cell)[0]
    # Repeat the integral on four half-resolution grids to quantify quadrature sensitivity.
    coarse = [volume_curve(depth, h[j::2,i::2], cell*2) for i in range(2) for j in range(2)]
    grid_error = max(float(abs(v-fill).max()) for v in coarse)/full
    origin = np.array(C.next_mold_local_to_station((0,0,0)))[:2]
    axes = np.vstack([np.array(C.next_mold_local_to_station(v))[:2]-origin
                      for v in [(1,0,0),(0,1,0)]])
    inverse = np.linalg.inv(axes)
    # Signed distance to the ray-cast shape's mouth, in station coordinates.
    inside = h > C.SCALE*.0004
    signed = (distance_transform_edt(~inside)-distance_transform_edt(inside))*cell/C.SCALE
    def mouth_distance(points):
        xy = ((points-origin)@inverse + extent)/cell
        return map_coordinates(signed, xy.T[::-1], order=1, mode='constant', cval=1.)
    # The matching solver treats R as an equivalent-volume radius and packs at 60%.
    particle_vol = 4*np.pi*radius**3/(3*.60)
    exact = np.zeros(len(radius),bool)
    generous = exact.copy()
    draw_contact = exact.copy()
    visible_crossing = exact.copy()
    crossed_ledge = exact.copy()
    rows = []
    env = np.asarray(json.loads(part('events.json').read_text())['pour']['arrivals_env'])
    events = dict(zip(np.rint(env[:,0]*C.FPS).astype(int),env[:,1]))
    stop = min(int(round(C.EV['flip0']*C.FPS)),len(fill)-1)
    for f in range(stop+1):
        p = pos[f]
        prev = pos[max(f-1,0)]
        was = visible[max(f-1,0)]
        now = visible[f]
        dy = p[:,1]-prev[:,1]
        at_edge = np.divide(C.POCKET_BACK-prev[:,1], dy, out=np.zeros(len(p)), where=dy!=0)
        edge_x = prev[:,0]+at_edge*(p[:,0]-prev[:,0])
        crossed_ledge |= (was & now & (prev[:,1]>=C.POCKET_BACK) & (p[:,1]<C.POCKET_BACK) &
                          (edge_x>=C.POCKET_X0) & (edge_x<=C.POCKET_X1))
        # Any segment that could intersect the mouth must enter its XY bounding
        # box. Testing the maximal span also catches paths with both ends outside.
        box = extent/C.SCALE+draw_radius+2*cell/C.SCALE
        bounds = ((np.minimum(p[:,:2],prev[:,:2])<=origin+box[:,None]) &
                  (np.maximum(p[:,:2],prev[:,:2])>=origin-box[:,None])).all(axis=1)
        ids = np.flatnonzero((was|now) & ~exact & bounds &
                             (np.minimum(p[:,2],prev[:,2])-draw_radius<=C.Z_FLOOR+1e-7))
        new = np.zeros(len(radius),bool)
        near = new.copy()
        drawn = new.copy()
        if len(ids):
            b = p[ids]
            # A hidden first endpoint cannot lend a fictitious path.
            a = np.where(was[ids,None],prev[ids],b)
            plane = np.full(len(ids),C.Z_FLOOR+1e-7)
            new[ids] = swept_mouth(a,b,plane,np.zeros(len(ids)),mouth_distance,cell/C.SCALE,False)
            near[ids] = swept_mouth(a,b,plane+radius[ids],radius[ids]+cell/C.SCALE,
                                    mouth_distance,cell/C.SCALE,True)
            drawn[ids] = swept_mouth(a,b,plane+draw_radius[ids],draw_radius[ids]+cell/C.SCALE,
                                     mouth_distance,cell/C.SCALE,True)
        new &= ~exact
        near = (near|new) & ~generous
        exact |= new
        generous |= near
        settling = was & ~now & draw_contact
        draw_contact |= drawn|new
        visible_crossing |= new & was & now
        # A tracked equivalent-volume grain wholly above the cut plane or
        # clear of the cup cannot simultaneously be part of the packed fill.
        # Excluding every intersecting bounding sphere undercounts loose mass.
        level_z = C.Z_FLOOR - depth[f]/C.SCALE
        outside_fill = now & ((p[:,2]-draw_radius>level_z+1.e-6) |
                               (mouth_distance(p[:,:2])>draw_radius+cell/C.SCALE))
        represented = fill[f] + particle_vol[outside_fill].sum()
        rows.append(dict(frame=f,fill_pct=100*fill[f]/full,
                         gain_pct=100*(fill[f]-fill[max(0,f-1)])/full,
                         new_centres=int(new.sum()),new_overlap=int(near.sum()),
                         new_centre_volume_pct=100*particle_vol[new].sum()/full,
                         both_frames_visible_centre_pct=100*particle_vol[visible_crossing].sum()/full,
                         centre_volume_pct=100*particle_vol[exact].sum()/full,
                         overlap_volume_pct=100*particle_vol[generous].sum()/full,
                         max_drawn_contact_volume_pct=100*particle_vol[draw_contact].sum()/full,
                         previously_entered_grains_settling=int(settling.sum()),
                         previously_entered_settling_volume_pct=100*particle_vol[settling].sum()/full,
                         visible_ledge_crossing_volume_pct=100*particle_vol[crossed_ledge].sum()/full,
                         outside_packed_fill_volume_pct=100*particle_vol[outside_fill].sum()/full,
                         excess_loose_plus_packed_pct=100*max(0.,represented-particle_vol.sum())/full,
                         arrivals_rate=float(events.get(f,0))))
    excess = np.array([r['fill_pct']-r['overlap_volume_pct'] for r in rows])
    drawn_excess = np.array([r['fill_pct']-r['max_drawn_contact_volume_pct'] for r in rows])
    no_arrival = [r for r in rows if r['gain_pct']>.05 and not r['new_overlap'] and not r['new_centres']]
    no_arrival_or_settling = [r for r in no_arrival if not r['previously_entered_grains_settling']]
    fworst = int(np.argmax(excess))
    return rows, dict(station=station,tag=tag,drawn_reach_R=drawn_reach,frames=len(rows),full_cavity_station_units_cubed=full,
                      grain_count=len(radius),total_packed_grain_pct=100*particle_vol.sum()/full,
                      grid_sensitivity_pct=100*grid_error,
                      handoff=dict(frames=len(fill)-stop,minimum_fill_pct=float(100*min(fill[stop:])/full),
                                   maximum_fill_pct=float(100*max(fill[stop:])/full),
                                   peak_loose_visible=int(visible[stop:].sum(axis=1).max())),
                      peak_gain=max(rows,key=lambda r:r['gain_pct']),
                      worst_packed_plus_loose=max(rows,key=lambda r:r['excess_loose_plus_packed_pct']),
                      peak_excess_percentage_points=max(0,float(excess[fworst])),peak_excess_frame=fworst,
                      peak_excess_over_max_drawn_pct=max(0,float(drawn_excess.max())),
                      peak_excess_over_max_drawn_frame=int(drawn_excess.argmax()),
                      flip=rows[-1],nontrivial_rise_without_new_entry=no_arrival,
                      rise_without_entry_or_previous_grains_settling=no_arrival_or_settling)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('station',type=int); p.add_argument('tag')
    p.add_argument('--csv',type=Path); p.add_argument('--json',type=Path)
    p.add_argument('--drawn-reach',type=float,default=current_drawn_reach(),help='maximum drawn reach in collision radii')
    args=p.parse_args()
    rows,result=analyze(args.station,args.tag,args.drawn_reach)
    print(json.dumps(result,indent=2))
    if args.json:
        args.json.write_text(json.dumps(result,indent=2)+'\n')
    if args.csv:
        with args.csv.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys())
            w.writeheader(); w.writerows(rows)


if __name__=='__main__':
    main()
