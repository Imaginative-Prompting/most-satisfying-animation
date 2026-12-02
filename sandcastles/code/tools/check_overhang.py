"""Locate loose grains lingering beyond the receiving mold and count grains under the actual bent bristles."""
import argparse
import json
from pathlib import Path
import struct
import sys

import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common as C
from tools.grain_cache import current_drawn_reach, particle_frames


def read_bristles(base, frame_count):
    path = Path(str(base) + '_bristles.pc2')
    with path.open('rb') as stream:
        magic, version, points, start, step, frames = struct.unpack('<12siiffi', stream.read(32))
    with np.load(str(base) + '_bristle_layout.npz') as layout:
        hairs = len(layout['tips'])
    if (magic, version, start, step, frames) != (b'POINTCACHE2\0', 1, 0., 1., frame_count) or points % hairs:
        raise ValueError(f'Invalid bristle cache {path}')
    return np.memmap(path, mode='r', offset=32, dtype='<f4', shape=(frames, hairs, points//hairs, 3))


def analyze(station, tag, drawn_reach):
    base = ROOT / 'cache' / f'sand_{station}_{tag}'
    with np.load(str(base) + '_static.npz') as static:
        radii = static['R']
    drawn = radii * drawn_reach
    xyz, visible = particle_frames(Path(str(base) + '_grains.pc2'), len(radii))
    with np.load(str(base) + '_brush.npz') as brush:
        poses, brush_visible = brush['pose'], brush['vis']
    hairs = read_bristles(base, len(xyz))

    with np.load(ROOT / 'cache' / f'sand_mhmap_{(station+1)%C.N_STATIONS}.npz') as mold:
        outer = mold['H'] > .0001
        extent = float(mold['ext'])
    cell = 2 * extent / (len(outer)-1)
    distance_map = distance_transform_edt(~outer) * cell / C.SCALE
    origin = np.array(C.next_mold_local_to_station((0,0,0)))[:2]
    axes = np.vstack([np.array(C.next_mold_local_to_station(v))[:2] - origin for v in ((1,0,0),(0,1,0))])
    station_to_local = np.linalg.inv(axes)
    first_frame = int(C.EV['push'][0] * C.FPS)
    last_frame = int(C.EV['flip0'] * C.FPS)
    rows = []
    escaped = np.zeros(len(radii), bool)
    run = np.zeros(len(radii), int)
    longest = np.zeros(len(radii), int)

    for frame in range(first_frame, last_frame+1):
        points = xyz[frame]
        local = (points[:,:2]-origin) @ station_to_local
        pixel = (local+extent) / cell
        dist = map_coordinates(distance_map, pixel.T[::-1], order=1, mode='constant', cval=1.)
        clear_of_plastic = dist > drawn + cell / C.SCALE
        at_rim = ((np.linalg.norm(points[:,:2]-origin, axis=1) < .087) &
                  (points[:,1] < C.POCKET_BACK-drawn) & (abs(points[:,2]-C.Z_FLOOR) < .034))
        rim = at_rim & visible[frame]
        outside = clear_of_plastic & rim

        # A bounding sphere wholly below the receiving rim and outside the
        # plastic can no longer be travelling along the deck into the cup.
        in_pocket = ((points[:,0] > C.POCKET_X0+drawn) & (points[:,0] < C.POCKET_X1-drawn) &
                     (points[:,1] > C.POCKET_FRONT+drawn) & (points[:,1] < C.POCKET_BACK-drawn))
        below = visible[frame] & in_pocket & (points[:,2]+drawn < C.Z_FLOOR) & clear_of_plastic
        escaped |= below
        moved = np.linalg.norm(points-xyz[frame-1], axis=1)
        run = np.where(outside & (moved < .12*radii), run+1, 0)
        longest = np.maximum(longest, run)

        # Project the actual bent bristle tips into the floor plane. The count
        # under their footprint is distinct from all loose grains near the rim.
        pose = poses[frame]
        tips = Rotation.from_euler('xyz', pose[[4,5,3]]).apply(hairs[frame,:,-1]) + pose[:3]
        under = 0
        if rim.any() and brush_visible[frame]:
            hull = ConvexHull(tips[:,:2]).equations
            xy = points[rim,:2]
            under = int(np.all(xy @ hull[:,:2].T + hull[:,2] <= 0, axis=1).sum())
        clearance = float(np.max(dist[outside]-drawn[outside])) if outside.any() else 0
        rows.append(dict(frame=frame, all_near_rim=int(rim.sum()), outside_plastic=int(outside.sum()),
                         under_bristle_footprint=under, lowest_tip_above_rim=round(float(tips[:,2].min()-C.Z_FLOOR),5),
                         entirely_below_and_outside_plastic=int(below.sum()), stationary_4f=int((run>=4).sum()),
                         stationary_8f=int((run>=8).sum()), worst_clearance_station_units=round(clearance,5)))

    events = json.loads(Path(str(base) + '_events.json').read_text())
    strike = next(stroke for stroke in events['strokes'] if stroke['name']=='level')
    contact = round(strike['contact']*C.FPS)
    first = min(contact, round(C.EV['level'][0]*C.FPS))-2
    last = max(round(strike['release']*C.FPS), round(C.EV['level'][1]*C.FPS))+2
    window = [row for row in rows if first <= row['frame'] <= last]
    change = np.diff([row['all_near_rim'] for row in window])
    return dict(station=station, tag=tag, frames=rows, unique_stationary_8f=int((longest>=8).sum()),
                escaped_below_plastic_ids=np.flatnonzero(escaped).tolist(), longest_seconds=float(longest.max())/C.FPS,
                worst_lingering_frame=max(rows, key=lambda row:row['stationary_8f']), strike_contact_frame=contact,
                near_rim_through_strike=[(row['frame'],row['all_near_rim']) for row in window],
                under_bristles_through_strike=[(row['frame'],row['under_bristle_footprint']) for row in window],
                sharpest_strike_loss=dict(frame=window[int(change.argmin())+1]['frame'], count=int(-change.min())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('station', type=int)
    parser.add_argument('tag')
    parser.add_argument('--json', type=Path)
    parser.add_argument('--drawn-reach', type=float, default=current_drawn_reach())
    args = parser.parse_args()
    result = analyze(args.station, args.tag, args.drawn_reach)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2)+'\n')
    for row in result['frames']:
        if row['frame'] in (162,168,174,180,186,192,196,198,200,204):
            print(row)
    print('Unique grains stationary outside for 8+ frames', result['unique_stationary_8f'],
          'longest seconds', result['longest_seconds'])


if __name__=='__main__':
    main()
