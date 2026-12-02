#!/usr/bin/env python3
"""Mix the height-field performance from its event files and matching camera paths.

python3 audio/field_mix.py cache/sandf_0_f8_events.json --listener LISTENER.npz --output castle.wav
Pass multiple published event files in play order for the complete loop.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
import numpy as np
import soundfile as sf
from scipy.ndimage import map_coordinates

from build_mix import (Mix, SR, air, amp, camera_pan, edit, level, master, metering, pan, recording)
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from takes import BRUSH, FLOORS, HANDLING, PACKED, SAND_MOVES, STRIKE_SWEEPS
DELIVERED_FLOOR_KEYS = ["marble", "slate", "oak", "ceramic", "terrazzo"]     # timing.json's stations, as delivered
from common import SCULPT_POS
from tools.check_field import FieldGrid, read_pc2

ROOT = Path(__file__).resolve().parents[1]
# Windows from the two uninterrupted runs of the same actual hourglass.
DRY_STARTS = (1.70, 3.65, 5.75, 8.05, 10.30, 12.55, 24.45, 26.55, 28.65, 30.80, 33.10, 35.50)
FLOOR_PATTER = {
    'marble': ('199331', 2.46), 'slate': ('199325', .68), 'oak': ('199334', 1.72),
    'ceramic': ('199355', 14.47), 'terrazzo': ('364999', 7.795),
}
# Separate real sand-into-plastic performances, each with a rising low-mid resonance.
BUCKET_STARTS = (5.295, 20.24, 40.40, 8.18, 11.43)
BRUSH_INDEX = {'sweep1': 0, 'sweep2': 1, 'push': 2, 'level': 4}
# Individual shears in mariethompson's recording of real sand moved by hand.
CRACK_ONSETS = (67.063, 5.807, 8.142, 37.768, 69.985)
BOUNCE_WEIGHT = 0.1   # revision 3: a bounce's later contact, against a first contact, in the patter's mass
# Revision 3 notes (his "mainly the falling sand"), --fall v2: the hourglass goes.  The landing carries the fall: the
# per-floor pour recording as one stream from the first contact, its level following the first contacts per frame
# (bounces quieter); before and under it only a faint dry rush of sand running on sand, RUSH_UNDER dB under the landing,
# from the steady soft pour in mariethompson's recording (516923, 18.0-25.5 s), one window per station.
LANDING_DB = -18.0
LANDING_EXP = 0.4      # level ~ contacts**0.4 (0.5 is the incoherent sum; a touch fuller so the stream is heard)
FALL_LIMIT_DB = -12.8  # the whole fall (rush + landing together), in the master: no tick of it louder than this
TICK_LIMIT_DB = -12.8  # the landing's ticks, in the master (dBFS at MASTER_GAIN_DB): no single grain louder than this
# the landing made DENSER from its own recording: the four loudest 1.95 s stretches of each pour (at least 0.35 s
# apart) summed, as more grains landing at once would sound; their ticks do not coincide, so the stream is finer and its
# crest lower (the four martinimeniscus pours have 5-ms peaks 23-25 dB over their RMS in every stretch; 364999 is
# already a dense pour, crest about 10, and stays one take)
LANDING_LAYERS = {'marble': (2.22, 2.6, 3.0, 3.35), 'slate': (0.68, 0.05, 4.1, 3.7), 'oak': (1.72, 0.85, 1.2, 0.4),
                  'ceramic': (14.47, 22.6, 0.9, 22.95), 'terrazzo': (7.795,)}
MASTER_GAIN_DB = 7.54  # the delivered revision 3 master's gain (audio/mix-report.json), for TICK_LIMIT_DB
# each floor's take, trimmed so every station's landing peaks alike in the master (loudest half second about -21 dBFS,
# measured on the stems: each landing's loudest half second at -22 dBFS in the master, 4-5 dB under the delivered
# hourglass's; nothing heard (364999 is a far denser pour)
LANDING_TRIM = {'marble': 18.8, 'slate': 15.2, 'oak': 10.4, 'ceramic': 12.7, 'terrazzo': -5.4}
# the rush's own level per station (level() reads a take's loudest 50 ms; the rush's envelope is flat and the landing's
# peaky, so the trims are MEASURED on the stems: the rush's RMS over its span RUSH_UNDER dB under the landing's)
RUSH_DB = {'marble': -38.3, 'slate': -36.5, 'oak': -38.7, 'ceramic': -39.6, 'terrazzo': -38.3}
RUSH_UNDER = 11.0
RUSH_STARTS = (18.0, 19.3, 20.6, 21.9, 23.1)
FALL = 'delivered'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def recipe_path(path):
    path = path.resolve()
    return str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)


def write_wav(path, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.wav', delete=False) as temp:
        staged = Path(temp.name)
    try:
        sf.write(staged, samples, SR, subtype='PCM_24')
        staged.chmod(0o644)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def deposit_curve(field, frames):
    parcels = field['parcels']
    index = np.searchsorted(frames, parcels[:, 0])
    if (index >= len(frames)).any() or not np.array_equal(frames[index], parcels[:, 0]):
        raise ValueError('Parcel references a frame outside this station')
    return np.bincount(index, weights=parcels[:, 4], minlength=len(frames))


def bristle_load(field):
    """Sample the actual sand across the bristle line, ahead of and under the head."""
    grid = FieldGrid(field, require_scene_match=False)
    brush = field['brush'].astype(float)
    brush[:, :2] = grid.from_station(brush[:, :2])
    brush[:, 3] -= grid.angle
    h = field['h']
    zfloor = float(field['z_floor'])
    offsets, across = np.meshgrid(np.linspace(-.15, .15, 21), [-.041, -.024, 0., .024, .041])
    bed = []
    for i, (x, y, z, yaw, _) in enumerate(brush):
        xx = x + offsets*np.cos(yaw) - across*np.sin(yaw)
        yy = y + offsets*np.sin(yaw) + across*np.cos(yaw)
        ij = np.array([(yy-float(field['y0']))/field['dx'], (xx-float(field['x0']))/field['dx']])
        heights = map_coordinates(h[max(0, i-1)], ij, order=1, mode='constant', prefilter=False)
        bed.append(np.maximum(heights-np.maximum(z-zfloor, 0.), 0.).mean())
    return np.asarray(bed)


class Performance:
    def __init__(self, groups, field, event, listener, timing, station, start):
        self.groups, self.field, self.event = groups, field, event
        self.frames = field['frames']
        self.grid = FieldGrid(field, require_scene_match=False)
        self.fps = int(event['fps'])
        self.times = self.frames/self.fps
        self.start, self.station = start, station
        self.k = int(station['index'])
        self.floor = station['floor_key']
        self.ev = timing['events']
        self.duration = float(timing['seconds_per_station'])
        self.poses = listener['poses']
        self.cup = listener['cup']
        self.lifting_mold = listener['mold'] if 'mold' in listener else None
        if self.poses.ndim == 4:
            self.poses, self.cup = self.poses[self.k], self.cup[self.k]
            if self.lifting_mold is not None:
                self.lifting_mold = self.lifting_mold[self.k]
        if self.lifting_mold is None:
            self.lifting_mold = np.broadcast_to(SCULPT_POS,(len(self.poses),3))
        if self.poses.shape[0] != round(self.duration*self.fps)+1 or int(listener['fps']) != self.fps:
            raise ValueError('Camera path does not span this station at its event frame rate')
        self.skip = []
        self.grains = None          # revision 3: a grain cache (--grains) replaces the field's fall and patter cues

    def point_pan(self, point):
        point = np.broadcast_to(point, (len(self.poses), 3))
        return camera_pan(point, self.poses, self.fps)

    def add(self, group, label, source, source_start, times, envelope, db, position, width=.55, pitch=None, not_before=0.,
            limit_db=None, layers=None):
        """Place a source cut on the first moving frame. Pitch is in semitones."""
        audible = np.flatnonzero(envelope > .001)
        if not len(audible):
            self.skip.append(label)
            return
        # Interpolate up from zero on the first playable sample of the first
        # active frame, so a floor hit cannot start one frame before contact.
        begin = max(0., not_before, times[audible[0]])
        end = min(self.duration, times[audible[-1]] + 1/self.fps)
        if end <= begin:
            return
        at = begin + np.arange(round((end-begin)*SR))/SR
        if pitch is None and layers:
            take = sum(edit(source, s_, s_+len(at)/SR, .004, .015) for s_ in layers)
        elif pitch is None:
            take = edit(source, source_start, source_start+len(at)/SR, .004, .015)
        else:
            semitones = np.interp(at, times, pitch)
            speed = 2**(semitones/12)
            offsets = np.r_[0., np.cumsum(speed[:-1])]
            length = int(np.ceil(offsets[-1]))+1
            original = edit(source, source_start, source_start+length/SR, .004, .015)
            grid = np.arange(len(original))
            take = np.column_stack([np.interp(offsets, grid, channel) for channel in original.T])
        shape = np.interp(at, times, envelope, left=0., right=0.)
        az = np.interp(at, position[:,0], position[:,1])
        placed = pan(level(take, db)*shape[:,None], az, width)
        if limit_db is not None:
            # revision 3 notes: the landing's loudest grain ticks held under limit_db (in the master's terms, at the
            # pinned master gain) by the master's own kind of limiter (1 ms minimum, smoothed), on this layer alone
            c_ = amp(limit_db-MASTER_GAIN_DB)
            req = np.minimum(1, c_/np.maximum(1e-9, np.max(abs(placed), axis=1)))
            win = round(.001*SR)|1           # 1 ms: it shaves a tick's top, not the stream around it
            placed = placed*uniform_filter1d(minimum_filter1d(req, win, mode='nearest'), win, mode='nearest')[:,None]
        self.groups[group].place(placed, self.start+begin, label, source, source_start)
        if pitch is not None:
            self.groups[group].log[-1].update(pitch_semitones=[round(semitones[0],3),round(semitones[-1],3)],
                                              source_end=round(source_start+length/SR,5))

    def wall_slides(self):
        releases = self.event['trickles']
        if not releases:
            return
        # The integral of each smoothstep release rate is its published volume.
        source_rates = []
        for source in releases:
            dur = source['t1']-source['t0']
            u0 = np.clip((self.times-source['t0'])/dur, 0., 1.)
            u1 = np.clip((self.times+1/self.fps-source['t0'])/dur, 0., 1.)
            released = u1*u1*(3-2*u1) - u0*u0*(3-2*u0)
            source_rates.append(released*source['volume']*self.fps)
        rates = np.asarray(source_rates)
        aggregate = np.asarray(self.event['shed_per_frame'])
        norm = max(rates.sum(axis=0).max(), 1e-15)
        total = np.maximum(rates.sum(axis=0), 1e-15)
        recorded_total = aggregate*self.fps
        for j, (source, rate) in enumerate(zip(releases, rates)):
            offset = DRY_STARTS[(self.k*3+j)%len(DRY_STARTS)]
            shape = np.sqrt(np.maximum(0., recorded_total*rate/total)/norm)
            position = self.point_pan([source['x'], source['y'], source['z']])
            self.add('sand', f'wall slide {j+1}', '825859', offset, self.times, shape, -26., position, .36)
    def crumbling_wall(self, spec, cache):
        """Follow the crack, then the moving sand down to the foot of the wall."""
        source = self.event['trickles'][0]
        origin = np.array([source['x'], source['y'], source['z']])
        position = self.point_pan(origin)
        cracked = float(spec['times']['crack'][0])
        # One short granular shear from fingers moving sand on a hard surface.
        crack_sample = CRACK_ONSETS[self.k]
        self.groups['crack'].contact('dry sand gives at the crack', self.start+cracked,
                                     '516923', crack_sample-.004, crack_sample, crack_sample+.111, -22.,
                                     position=np.interp(cracked, position[:,0], position[:,1]))

        if self.grains is not None:
            # Revision 3: the sand leaving the wall is the grain cache's own population: the release follows the
            # births, the run follows the falling grains' downward travel and its place their mean position.
            g = self.grains
            release = g['release_frame']/self.fps
            shed, downward = g['births'], g['down']
            centres = np.where(np.isfinite(g['centre']), g['centre'], origin)
            shape = np.sqrt(.45*shed/max(shed.max(),1.e-15) + .55*downward/max(downward.max(),1.e-15))
            played = (self.frames >= 0) & (self.frames <= round(self.duration*self.fps))
            if FALL == 'v2':
                # the run down the face: only the falling grains' downward travel, a faint dry rush of sand on sand
                rush = np.sqrt(downward/max(downward.max(), 1.e-15))
                self.add('sand', 'faint rush of sand running down the face', '516923', RUSH_STARTS[self.k],
                         self.times, rush, RUSH_DB[self.floor], self.point_pan(centres[played]), .38,
                         not_before=release)
                return
            self.add('sand', 'fine sand running down the breaking face', '825859', DRY_STARTS[self.k],
                     self.times, shape, -23.0, self.point_pan(centres[played]), .38, not_before=release)
            return
        field_kinds = self.field['kind']
        points = read_pc2(cache.with_name(cache.stem+'_spray.pc2'), self.frames, field_kinds)
        slide_ids = np.flatnonzero(field_kinds == 0)
        centres = np.broadcast_to(origin, (len(self.frames), 3)).copy()
        downward = np.zeros(len(self.frames))
        release = min(s['t0'] for s in self.event['trickles'])
        brush_on = min(s['f0'] for s in self.event['strokes'])
        for i in np.flatnonzero((self.frames >= np.floor(release*self.fps)) & (self.frames < brush_on)):
            xyz = points[i,slide_ids]
            fall = np.maximum(0., points[i-1,slide_ids,2]-xyz[:,2])
            xy = self.grid.from_station(xyz[:,:2])
            grid_xy = ((xy-[self.field['x0'],self.field['y0']])/self.field['dx']).T
            bed = self.field['z_floor']+map_coordinates(self.field['h'][i],grid_xy[::-1],
                                                        order=1,mode='constant',prefilter=False)
            fall[xyz[:,2] <= bed+.005] = 0.
            downward[i] = fall.sum()
            if downward[i] > 0:
                centres[i] = np.average(xyz, axis=0, weights=fall)
        shed = np.asarray(self.event['shed_per_frame'])
        shape = np.sqrt(.45*shed/max(shed.max(),1.e-15) + .55*downward/max(downward.max(),1.e-15))
        played = (self.frames >= 0) & (self.frames <= round(self.duration*self.fps))
        self.add('sand', 'fine sand running down the breaking face', '825859', DRY_STARTS[self.k],
                 self.times, shape, -23.0, self.point_pan(centres[played]), .38, not_before=release)

    def floor_patter(self, contact):
        if self.grains is not None:
            # Revision 3: each grain's first contact (floor or sand) is one tick of the patter; the later contacts
            # of grains that bounced are much quieter (BOUNCE_WEIGHT).  Same recording, cut and level as delivered.
            g = self.grains
            mass = g['first'] + BOUNCE_WEIGHT*g['bounce']
            if mass.max() > 0:
                position = self.point_pan([*g['contact_xy'], self.field['z_floor']])
                source, offset = FLOOR_PATTER[self.floor]
                if self.floor == 'marble':
                    offset = 2.22          # the delivered cut for the castle's marble (it had its measured contacts)
                if FALL == 'v2':
                    # one stream that starts on the frame the first grain touches and dies with the last landings:
                    # its level follows the contacts per frame (energy ~ count), smoothed over three frames so the
                    # count's frame-to-frame noise does not zipper; nothing before the first contact
                    first = np.flatnonzero(mass > 0)[0]
                    sm = np.convolve(mass, [.25, .5, .25], mode='same')
                    sm[:first] = 0.
                    self.add('patter', 'fine sand lands on '+self.floor, source, offset, self.times,
                             (sm/sm.max())**LANDING_EXP, LANDING_DB+LANDING_TRIM[self.floor], position, .45,
                             limit_db=TICK_LIMIT_DB, layers=LANDING_LAYERS[self.floor])
                    return
                self.add('patter', 'fine sand reaches '+self.floor, source, offset, self.times,
                         np.sqrt(mass/mass.max()), -22.5, position, .45)
            return
        mass = deposit_curve(self.field, self.frames)
        if mass.max() > 0:
            if contact:
                # Align the first audible patter with the realized grains.
                first = np.flatnonzero(mass)[0]
                touch = contact.get('first_evaluated_trickle_on_floor', contact.get('first_evaluated_trickle_on_marble'))
                if touch is None:
                    raise ValueError('The baked contact check found no grain touching the floor')
                first_drawn = int(np.searchsorted(self.frames,touch))
                if first_drawn>first:
                    mass[first_drawn] += mass[:first_drawn].sum()
                    mass[:first_drawn] = 0.
                hits = {r['frame']: r['newly_touching'] for r in contact['sample']}
                if first_drawn<first:
                    scale = max(1,hits.get(int(self.frames[first]),0))
                    for i in range(first_drawn,first):
                        mass[i] = mass[first]*min(1.,hits.get(int(self.frames[i]),0)/scale)
            weights = self.field['parcels'][:,4]
            xy = self.grid.to_station(np.average(self.field['parcels'][:,1:3], weights=weights, axis=0))
            position = self.point_pan([*xy, self.field['z_floor']])
            source, offset = FLOOR_PATTER[self.floor]
            if contact and self.floor == 'marble':
                # The louder natural patter in this cut coincides with the
                # single front pile's strongest run of incoming parcels.
                offset = 2.22
            self.add('patter', 'fine sand reaches '+self.floor, source, offset, self.times,
                     np.sqrt(mass/mass.max()), -22.5, position, .45)

    def gestures(self):
        pose = self.field['brush']
        velocity = np.linalg.norm(np.gradient(pose[:,:2], axis=0), axis=1)*self.fps
        load = bristle_load(self.field)
        if self.grains is not None:
            # the grains the bristles push before the body has taken them are sand under the head too
            load = load + self.grains['bristle_load']
        on_screen = (self.frames >= 0) & (self.frames <= round(self.duration*self.fps))
        position = self.point_pan(pose[on_screen,:3])
        for stroke in self.event['strokes']:
            name, start, last = stroke['name'], int(stroke['f0']), int(stroke['f1'])
            slot = BRUSH_INDEX[name]
            indices = (self.frames>=start) & (self.frames<=last)
            speed = np.where(indices, velocity, 0.)
            speed /= max(speed.max(), 1.e-9)
            if name == 'level':
                source, (a, b) = '379278', STRIKE_SWEEPS[self.k]
                duration = (last-start+1)/self.fps
                self.add('strike', 'short strike across the rim', source, max(0., (a+b-duration)/2),
                         self.times, np.sqrt(speed), -22.3, self.point_pan(self.cup), .55)
                continue
            # the bristle takes belong to the FLOOR (broom on parquet, on tile, on concrete...): the row of the
            # station that had this floor as delivered (LOOP_TIMING=timing_worlds.json moves the floors; with the
            # delivered timing.json this is BRUSH[self.k] itself)
            row = DELIVERED_FLOOR_KEYS.index(self.floor) if self.floor in DELIVERED_FLOOR_KEYS else self.k
            source, a, b = BRUSH[row][slot]
            # A short, coarse concrete-brush pass for honed slate and a broad
            # concrete-broom pass for terrazzo contrast with the polished tile.
            if name=='sweep1' and self.floor=='slate':
                source,a,b='brushconcrete1107',2.48,3.28
            if name=='sweep1' and self.floor=='terrazzo':
                source,a,b='108276',10.95,11.85
            duration = (last-start+1)/self.fps
            # Anchor the real sweep's centre to the moving part of the gesture.
            source_start = np.clip((a+b-duration)/2, 0., len(recording(source))/SR-duration)
            bristle_level = -22.4 if name=='push' else -21.8
            if self.floor=='slate' and name=='sweep1':
                bristle_level += 2.
            self.add('brush', name+' bristles', source, source_start, self.times, np.sqrt(speed),
                     bristle_level, position, .62)
            under = np.where(indices, load, 0.)
            if under.max()>1e-9:
                shape = np.sqrt(speed*under/under.max())
                self.add('brush', name+' pushes sand', '516923', SAND_MOVES[self.k][slot],
                         self.times, shape, -20.9 if name=='push' else -24.0, position, .50)

    def pour(self):
        arrivals = np.maximum(0., np.asarray(self.event['pour']['volume_per_frame']))
        if arrivals.max() <= 0:
            return
        # The curtain can be heard leaving the lip before it hits the bucket.
        left_lip = np.maximum(0., np.diff(self.field['vol_air_curtain']+self.field['vol_poured_cum'], prepend=0.))
        position = self.point_pan(self.cup)
        # A few stray grains continue after the strike. The remaining mass is
        # too small for the continuous stream to be heard as a separate event.
        left_lip[left_lip < left_lip.max()*.0005] = 0.
        self.add('pour', 'thin stream over the lip', '825859', DRY_STARTS[6+self.k], self.times,
                 np.sqrt(left_lip/max(left_lip.max(),1.e-15)), -29.2, position, .32)
        shape = np.sqrt(arrivals/arrivals.max())
        shape[arrivals < arrivals.max()*.0005] = 0.
        fullness = np.cumsum(arrivals)/arrivals.sum()
        self.add('pour', 'sand filling plastic', '445169', BUCKET_STARTS[self.k], self.times,
                 shape, -19.5, position, .62, pitch=3.*fullness)

    def shell(self, landing=None):
        shell = self.groups['shell']
        land = self.ev['land']
        mold_pan = self.point_pan(self.lifting_mold)
        azimuth = np.interp(land, mold_pan[:,0], mold_pan[:,1])
        when = self.start + land
        if landing:
            when = landing['from_station']*self.duration + landing['touch_frame']/self.fps
            azimuth = landing.get('pan', azimuth)
        # These short attacks have much more headroom on the recording than
        # the steady brushing. Leave room for their original leading edges.
        contact_trim = -5.
        shell.contact('packed mold lands', when, *PACKED, -10.+contact_trim, position=azimuth)
        material, begin, onset, end, gain = FLOORS[self.floor]
        # The concrete recording is a very short tick. Preserve enough of it
        # above the common sandbag body to identify the terrazzo landing.
        if self.floor=='terrazzo':
            gain += 3.5
        shell.contact(self.floor+' contact', when, material, begin, onset, end, gain+contact_trim, position=azimuth)
        if landing and landing.get('settle_frame') is not None:
            settled = landing['from_station']*self.duration + landing['settle_frame']/self.fps
            # Only the quieter edge closes. Keep the recorded material and its
            # original attack, with no second packed-weight impact.
            shell.contact(self.floor+' settles', settled, material, begin, onset, min(end,onset+.045),
                          gain+contact_trim-20., position=azimuth)
        for j, (when, label) in enumerate([(self.ev['lift0'], 'mold lifts straight'), (self.ev['flip0'], 'filled mold turns')]):
            begin = HANDLING[2*self.k+j]
            routine = edit('362771', begin, begin+.15, .012, .03)
            az = self.point_pan(self.cup) if j else mold_pan
            shell.place(pan(level(routine, -27., peak=True), np.interp(when, az[:,0], az[:,1]), .5),
                        self.start+when, label, '362771', begin)

    def render(self, cache, crumble_spec=None, contact=None, landing=None):
        self.shell(landing)
        if crumble_spec:
            self.crumbling_wall(crumble_spec, cache)
        else:
            self.wall_slides()
        self.floor_patter(contact)
        self.gestures()
        self.pour()


def master_settings(dry):
    """build_mix.master's own loop, returning the gain and the ceiling its RESULT was made with (exact floats)."""
    loudness,_ = metering(dry)
    gain_db = -16-loudness
    ceiling=amp(-2.55)
    for _ in range(5):
        used = (gain_db, ceiling)
        scaled=dry*amp(gain_db)
        req=np.minimum(1,ceiling/np.maximum(1e-9,np.max(abs(scaled),axis=1)))
        win=round(.009*SR)|1
        reduction=uniform_filter1d(minimum_filter1d(req,win,mode='wrap'),win,mode='wrap')
        result=scaled*reduction[:,None]
        loudness,peak=metering(result)
        if abs(loudness+16)<.12 and peak< -2:
            break
        gain_db += -16-loudness
        if peak>=-2: ceiling*=amp(-2.4-peak)
    return used


def master_pinned(dry, gain_db, ceiling):
    """One pass of build_mix.master's arithmetic at a pinned gain and ceiling: a change in one layer moves the master
    only where that layer sounds (and within the limiter's 9 ms), so everything else stays sample-identical."""
    scaled=dry*amp(gain_db)
    req=np.minimum(1,ceiling/np.maximum(1e-9,np.max(abs(scaled),axis=1)))
    win=round(.009*SR)|1
    reduction=uniform_filter1d(minimum_filter1d(req,win,mode='wrap'),win,mode='wrap')
    result=scaled*reduction[:,None]
    loudness,peak=metering(result)
    return result,dict(integrated_lufs=loudness,true_peak_dbtp=peak,gain_db=round(gain_db,3),pinned=True,
                       largest_peak_reduction_db=round(float(-20*np.log10(reduction.min())),2),
                       samples_reduced_over_1db_pct=round(float(np.mean(reduction<amp(-1))*100),3))


def main():
    global FALL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('events', type=Path, nargs='+')
    parser.add_argument('--listener', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--stems', type=Path, help='write pre-master stems for checking')
    parser.add_argument('--crumble-spec', type=Path, action='append', default=[],
                        help='published break geometry and crack timing for a station')
    parser.add_argument('--drawn-contact', type=Path, action='append', default=[],
                        help='optional measured first grain contacts from this bake')
    parser.add_argument('--mold-contacts', type=Path, help='measured contact and settle frames from the preceding flip')
    parser.add_argument('--grains', action='append', default=[], metavar='K=CACHE',
                        help='revision 3: station K\'s fall and patter from its grain cache (cache/sandg_K_<tag>)')
    parser.add_argument('--fall', choices=('delivered','v2'), default='delivered',
                        help='revision 3 notes: v2 = the landing carries the fall, the hourglass goes (grain stations)')
    parser.add_argument('--pin-master', type=Path, help='json of the master gain and ceiling: written if absent '
                        '(from this mix), used if present (one pass at those values)')
    args = parser.parse_args()
    FALL = args.fall
    grain_caches = {int(g.split('=',1)[0]): Path(g.split('=',1)[1]) for g in args.grains}
    landings = {}
    if args.mold_contacts:
        pin = json.loads(args.mold_contacts.read_text())
        landings = {r['receiving_station']:r for r in pin['landings']}
        n = len(args.events)
        if len(pin['landings'])!=n or set(landings) != set(range(n)) or any(r['from_station'] != (k-1)%n for k,r in landings.items()):
            parser.error('A wrapped performance needs exactly one preceding flip per receiving station.')
    crumbles = {json.loads(p.read_text())['station']:p for p in args.crumble_spec}
    contacts = {json.loads(p.read_text())['cache']:p for p in args.drawn_contact}

    timing = json.loads((ROOT/os.environ.get('LOOP_TIMING','timing.json')).read_text())   # LOOP_TIMING switch, default as delivered
    station_seconds = float(timing['seconds_per_station'])
    duration = station_seconds*len(args.events)
    groups = {name: Mix(duration) for name in ('shell','crack','sand','patter','brush','pour','strike','air')}
    air(groups['air'], duration)
    inputs = []
    seen = set()
    with np.load(args.listener, allow_pickle=False) as listener:
        if len(args.events)>1 and listener['poses'].ndim!=4:
            parser.error('A multi-station mix needs camera paths exported for all its stations.')
        for i, file in enumerate(args.events):
            event = json.loads(file.read_text())
            k = int(event['station'])
            if k in seen or not 0<=k<len(timing['stations']):
                parser.error(f'Invalid or repeated station {k} in {file}')
            seen.add(k)
            cache = file.with_name(file.name.removesuffix('_events.json')+'.npz')
            with np.load(cache, allow_pickle=False) as packed:
                keys = ('frames','h','dx','x0','y0','brush','z_floor','parcels','vol_air_curtain','vol_poured_cum','kind')
                field = {key: packed[key] for key in keys}
                field.update({key:packed[key] for key in ('theta','grid_phi','grid_ox','grid_oy') if key in packed})
            frames = field['frames']
            if int(event['frame0'])!=int(frames[0]) or len(event['shed_per_frame'])!=len(frames):
                raise ValueError(f'{file} and its field use different time bases')
            performance = Performance(groups, field, event, listener, timing, timing['stations'][k], i*station_seconds)
            if k in grain_caches:
                from grain_cues import grain_cues, grain_bristle_load
                brush_on = min(s['f0'] for s in event['strokes'])
                performance.grains = grain_cues(grain_caches[k], frames, float(field['z_floor']), until=brush_on)
                performance.grains['bristle_load'] = grain_bristle_load(grain_caches[k], frames,
                                                                        field['brush'].astype(float), float(field['z_floor']))
            spec = crumbles.pop(k,None)
            contact = contacts.pop(cache.stem+'_surf.pc2',None)
            performance.render(cache,json.loads(spec.read_text()) if spec else None,
                               json.loads(contact.read_text()) if contact else None, landings.get(k))
            pin = dict(station=k, file=recipe_path(file), sha256=digest(file), cache_sha256=digest(cache),
                       inaudible=performance.skip)
            if spec:
                spray = cache.with_name(cache.stem+'_spray.pc2')
                pin.update(crumble_spec=recipe_path(spec), crumble_spec_sha256=digest(spec),
                           spray=recipe_path(spray), spray_sha256=digest(spray))
            if contact:
                pin.update(drawn_contact=recipe_path(contact), drawn_contact_sha256=digest(contact))
            if k in grain_caches:
                gb = grain_caches[k]
                gb = gb.with_suffix('') if gb.suffix in ('.npz','.pc2') else gb
                pin.update(grains=recipe_path(gb), grains_npz_sha256=digest(Path(str(gb)+'.npz')),
                           grains_pc2_sha256=digest(Path(str(gb)+'.pc2')))
                grain_caches.pop(k)
            inputs.append(pin)
    if grain_caches:
        parser.error('A --grains cache names a station that is not in the mix.')
    if crumbles or contacts:
        parser.error('A supplied crumble or first-contact report did not match the requested station caches.')

    if FALL == 'v2':
        # the fall's two layers held together under FALL_LIMIT_DB (a rush tick on a landing tick must not add up);
        # the reduction is exactly 1 wherever the fall is silent, so nothing else moves
        fall = groups['sand'].data + groups['patter'].data
        c_ = amp(FALL_LIMIT_DB-MASTER_GAIN_DB)
        req = np.minimum(1, c_/np.maximum(1e-9, np.max(abs(fall), axis=1)))
        win = round(.009*SR)|1
        red = uniform_filter1d(minimum_filter1d(req, win, mode='wrap'), win, mode='wrap')
        red[req >= 1] = np.minimum(red[req >= 1], 1.)
        for g_ in ('sand', 'patter'):
            groups[g_].data *= red[:,None]
    mixed = sum((track.data for track in groups.values()), start=np.zeros_like(groups['air'].data))
    if args.pin_master and args.pin_master.exists():
        pin_ = json.loads(args.pin_master.read_text())
        mastered, stats = master_pinned(mixed, float(pin_['gain_db']), float(pin_['ceiling']))
        stats.update(pinned_from=recipe_path(args.pin_master))
    else:
        mastered, stats = master(mixed)
        if args.pin_master:
            g_, c_ = master_settings(mixed)
            args.pin_master.write_text(json.dumps(dict(gain_db=g_, ceiling=c_, made_from=str(args.output))) + '\n')
            check_, _ = master_pinned(mixed, g_, c_)
            print('pinned master reproduces the master:', bool(np.array_equal(check_, mastered)))
    write_wav(args.output, mastered)
    if args.stems:
        for name, track in groups.items():
            write_wav(args.stems/(name+'.wav'), track.data)
    report = dict(seconds=duration, sample_rate=SR, samples=len(mastered), sha256=digest(args.output), fall=FALL,
                  input_events=inputs, listener_sha256=digest(args.listener), master=stats,
                  groups={name: track.log for name,track in groups.items()})
    if args.mold_contacts:
        report.update(mold_contacts=recipe_path(args.mold_contacts),mold_contacts_sha256=digest(args.mold_contacts))
    destination = args.report or args.output.with_suffix('.json')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2)+'\n')
    print(args.output, report['sha256'], stats)


if __name__=='__main__':
    main()
