#!/usr/bin/env python3
"""Build loop.wav from licensed field recordings and the Blender contact timings."""
import argparse
from functools import lru_cache
import hashlib
import json
import os
from math import gcd
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from scipy.signal import resample_poly
import soundfile as sf

from takes import (BRUSH, CHIP_GRAINS, DEBRIS, FLOORS, GRAINS, HANDLING, PACKED, PATS, POURS,
                   RIM_SWEEPS, SAND_MOVES, SAND_ON_SAND, STRIKE_SWEEPS, STROKE_NAMES, TWIST_SAND, TWIST_SHELL,
                   WET_RELEASES, WOOD_PATS)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LISTENER = ROOT/'audio'/'listener.npz'
SR = 48000
sys.path.insert(0,str(ROOT))
from tools.grain_cache import particle_frames


def amp(db):
    return 10**(db/20)


@lru_cache(maxsize=32)
def recording(source):
    matches = list((ROOT/'audio'/'sources').glob(source+'.*'))
    if len(matches) != 1:
        raise ValueError(f'expected one local recording for {source}, found {matches}')
    samples, rate = sf.read(matches[0], dtype='float32', always_2d=True)
    if rate != SR:
        divisor = gcd(rate, SR)
        samples = resample_poly(samples, SR//divisor, rate//divisor, axis=0)
    if samples.shape[1] == 1:
        samples = np.repeat(samples, 2, axis=1)
    return samples


def edit(source, start, end, attack=.004, release=.022):
    take = recording(source)[round(start*SR):round(end*SR)].astype(float)
    if not len(take) or len(take) < round((end-start)*SR)-1:
        raise ValueError(f'{source}: invalid source interval {start} to {end}')
    fade_in = min(round(attack*SR),len(take)//2)
    fade_out = min(round(release*SR),len(take)//2)
    if fade_in:
        take[:fade_in] *= np.sin(np.linspace(0,np.pi/2,fade_in))[:,None]**2
    if fade_out:
        take[-fade_out:] *= np.cos(np.linspace(0,np.pi/2,fade_out))[:,None]**2
    return take


def level(take, db, peak=False):
    if peak:
        energy = np.abs(take).max()
    else:
        # The loudest 50-ms portion, excluding the silent ends of different performances.
        block = min(len(take), SR//20)
        frames = take[:len(take)//block*block].reshape(-1,block,2)
        energy = np.percentile(np.sqrt(np.mean(frames*frames,axis=(1,2))),90)
        # Leave short exceptional ticks at their recorded crest factor and lower
        # the complete take. A distant mic hit should never drive the master limiter.
        energy = max(energy, np.max(np.abs(take))/amp(14))
    return take * (amp(db)/max(energy,1e-9))


def pan(take, position, width=.80):
    mid, side = take.mean(axis=1), (take[:,0]-take[:,1])*(width/2)
    pos = np.asarray(position)
    return np.column_stack([(mid+side)*np.sqrt(1-pos), (mid-side)*np.sqrt(1+pos)])


def modulation(times, values, samples):
    return np.interp(np.arange(samples)/SR,times,values)[:,None]


def camera_pan(point, listener, fps):
    # Both compositions use one stereo mix. Average the lateral direction
    # from the real cameras and keep the close sound within the stereo field.
    direction = point[:,None,:]-listener[:,:,:3]
    direction /= np.maximum(1.e-9,np.linalg.norm(direction,axis=2,keepdims=True))
    lateral = np.einsum('ijk,ijk->ij',direction,listener[:,:,3:]).mean(axis=1)
    positions = np.clip(.65*lateral,-.42,.42)
    return np.column_stack([np.arange(len(positions))/fps,positions])


def sample_curve(curve, start, samples, fallback):
    if curve is None:
        return fallback
    return np.interp(start+np.arange(samples)/SR,curve[:,0],curve[:,1])


def relative_gain(point, listener, reference):
    """Match the change of microphone distance from the common reveal to this station's reveal."""
    actual = np.linalg.norm(point[:,None,:]-listener[:,:,:3],axis=2).mean(axis=1)
    original = np.linalg.norm(point[:,None,:]-reference[:,:,:3],axis=2).mean(axis=1)
    return np.clip(original/np.maximum(actual,1.e-6),.65,1.5)


def locate_chips(chips, cache_base, listener, fps, settling=False, reference=None):
    """Locate each chip and optionally measure grains settling into the packed bed."""
    with np.load(str(cache_base)+'_static.npz') as src:
        kinds, releases, radius = src['kind'], src['tdet'], src['R']
    path,visible = particle_frames(Path(str(cache_base)+'_grains.pc2'),len(radius))
    for chip in chips:
        # The published event times have four decimals; constituent grains
        # share the body's unrounded release time and its physical kind.
        ids = (kinds==chip['kind']) & (abs(releases-chip['s_release'])<.000051)
        if not ids.any():
            continue
        for when,key in (('s_release','release_pan'),('s_first_impact','impact_pan')):
            if chip.get(when) is None:
                continue
            f = round(chip[when]*fps)
            centre = np.average(path[f,ids],axis=0,weights=radius[ids]**3)
            chip[key] = float(camera_pan(centre[None,:],listener[f:f+1],fps)[0,1])
            if reference is not None:
                chip[key.replace('_pan','_gain')] = float(relative_gain(
                    centre[None,:],listener[f:f+1],reference[f:f+1])[0])
    if settling:
        with np.load(str(cache_base)+'_fill_level.npz') as saved:
            bed_rises = np.diff(saved['d_local']) < -1.e-8
        buried = (visible[:-1] & ~visible[1:]) @ (radius.astype(float)**3)
        volume = np.r_[0., np.where(bed_rises,buried,0.)]
        if volume.max()>0:
            return np.column_stack([np.arange(len(volume))/fps,volume/volume.max()])


class Mix:
    def __init__(self,duration):
        self.data = np.zeros((round(duration*SR),2),dtype=float)
        self.log = []

    def place(self, take, when, label, source, excerpt):
        start = round(when*SR) % len(self.data)
        first = min(len(take),len(self.data)-start)
        self.data[start:start+first] += take[:first]
        if first < len(take):
            self.data[:len(take)-first] += take[first:]
        self.log.append(dict(event=label, at=round(when,6), duration=round(len(take)/SR,5),
                             source=source, source_start=round(excerpt,5)))

    def contact(self, label, at, source, begin, hit, end, db, position=-.075):
        # Source leading up to contact is kept before the frame, including across the wrap.
        take = level(edit(source,begin,end,attack=.0005,release=.017),db,peak=True)
        self.place(pan(take,position,width=.64),at+begin-hit,label,source,begin)
        self.log[-1].update(contact_sample=round(at*SR), source_contact=round(hit,5))


def air(mix,duration):
    source = '481964'
    # The first sample continues where the last leaves off. The crossfade happens
    # afterwards, in genuinely quiet outdoor air from the same continuous recording.
    bed = recording(source)
    start = round(.9*SR)
    length = round(duration*SR)
    cross = round(1.5*SR)
    missing = start+length+cross-len(bed)
    if missing > 0:
        # Extend the quiet middle of this real take with one overlapping passage.
        # Both sides of the film junction still come from one uninterrupted recording.
        middle = len(bed)//2
        if middle-missing < 0:
            raise ValueError('courtyard recording too short for this duration')
        angle = np.linspace(0,np.pi/2,cross)[:,None]
        overlap = bed[middle:middle+cross]*np.cos(angle) + bed[middle-missing:middle-missing+cross]*np.sin(angle)
        bed = np.concatenate((bed[:middle],overlap,bed[middle-missing+cross:]))
    clip = bed[start:start+length].copy()
    mix_curve = np.linspace(0,1,cross)[:,None]
    clip[:cross] = bed[start+length:start+length+cross]*np.cos(mix_curve*np.pi/2)+clip[:cross]*np.sin(mix_curve*np.pi/2)
    mix.place(level(clip,-49),0,'courtyard air',source,start/SR)


def load_events(k,ev,tag=None,listener_path=DEFAULT_LISTENER,spatial_chips=True,settling=False):
    folder = ROOT/'cache'
    cache = folder/(f'sand_{k}_{tag}_events.json' if tag else f'sand_events_{k}.json')
    default_taps = [dict(name=name,s=ev[name],strength=strength)
                    for name,strength in [('tap1',1.0),('tap2',.62)] if name in ev]
    contents = cache.read_bytes() if tag != 'timing' and cache.exists() else None
    data = json.loads(contents) if contents else None
    if data is None or ('tap1' not in ev and 'fill_level' not in data):
        if tag and tag != 'timing':
            raise FileNotFoundError(f'No published cache for station {k}, version {tag}')
        return dict(strokes={name:dict(contact=ev[name][0],release=ev[name][1]) for name in STROKE_NAMES},
                    pour=dict(start=ev['pour'][0],end=ev['pour'][1]), impacts=None, patter_env=[],
                    taps=default_taps, cache=None)
    if data.get('station') != k:
        raise ValueError(f'mismatched station in {cache}')
    strokes = {s['name']:s for s in data['strokes']}
    if set(strokes) != set(STROKE_NAMES):
        raise ValueError(f'incomplete stroke names in {cache}')
    # Opus publishes the matching brush poses with the versioned event copy.
    # During a cache replacement, use the event data by itself until both agree.
    pointer = cache.parent/f'sand_{k}_latest.txt'
    if tag or pointer.exists():
        base = f'sand_{k}_{tag or pointer.read_text().strip()}'
        marker, poses = cache.parent/(base+'_events.json'), cache.parent/(base+'_brush.npz')
        if poses.exists() and marker.exists() and marker.read_bytes() == contents:
            with np.load(poses) as saved:
                brush = saved['pose'][:, :3]
            if 'twist' in ev:
                with np.load(listener_path) as saved:
                    listener = saved['poses']
                    station_paths = listener.ndim==4
                    if station_paths:
                        listener = listener[k]
                    if int(saved['fps']) != data['fps'] or len(listener) != len(brush):
                        raise ValueError('Camera poses and brush trajectory have different time bases')
                    if 'cup' in saved:
                        cup = saved['cup'][k] if station_paths else saved['cup']
                        data['pour']['camera_pan'] = camera_pan(cup,listener,data['fps'])
                    reference = None
                    if 'mold' in saved:
                        reference = saved['poses'][0]
                        mold = saved['mold'][k]
                        data['mold_pan'] = camera_pan(mold,listener,data['fps'])
                        floor = np.broadcast_to(mold[round(ev['settle_end']*data['fps'])],mold.shape)
                        data['floor_pan'] = camera_pan(floor,listener,data['fps'])
                        times = data['mold_pan'][:,0]
                        data['mold_gain'] = np.column_stack([times,relative_gain(mold,listener,reference)])
                        data['floor_gain'] = np.column_stack([times,relative_gain(floor,listener,reference)])
                    if spatial_chips and data.get('chips'):
                        settled=locate_chips(data['chips'],folder/base,listener,data['fps'],settling,reference)
                        if settled is not None:
                            data['pour']['settled_volume_env']=settled
                            if settling == 'packed-volume':
                                accumulated = np.cumsum(settled[:,1])
                                data['pour']['packed_volume_history'] = np.column_stack(
                                    [settled[:,0], accumulated/accumulated[-1]])
                curve = camera_pan(brush,listener,data['fps'])
            else:
                x,y = brush[:,:2].T
                positions = np.clip(.36*x + .10*(y-1.15), -.32, .32)
                curve = np.column_stack([np.arange(len(positions))/data['fps'], positions])
            for stroke in strokes.values():
                stroke['pan'] = curve
    revision = hashlib.sha256(contents).hexdigest()[:12]
    data.update(strokes=strokes, cache=f'{cache.name}@{revision}')
    data.setdefault('taps', default_taps)
    data.setdefault('patter_env', [])
    return data


def read_events(k,ev,tag=None):
    data = load_events(k,ev,tag)
    return tuple(data[field] for field in ('strokes','pour','impacts','patter_env','taps','cache'))


def event_shape(event,start,duration,n,kind):
    env = event.get('env',[])
    if env:
        curve = np.array(env,dtype=float)
        peak = curve[:,1].max()
        if peak <= 0:
            return np.zeros((n, 1))
        # Preserve the relative force of the gestures. A light leveling pass
        # still makes bristle sound, but has very little moving sand underneath.
        amount = peak ** .38 if kind == 'stroke' else 1
        return amount * modulation(curve[:,0]-start,curve[:,1]/peak,n)
    if kind=='pour':
        peak = event.get('peak',start+.52*duration)-start
        points = [0,.36*peak,peak,.78*duration,duration]
        return modulation(points,[.07,.52,1,.87,.02],n)
    return modulation(np.array([0,.12,.47,.77,1])*duration,[.04,.49,1,.80,.08],n)


def stroke_excerpt(source, begin, end, shape):
    """Place the loudest part of a performed stroke at the simulated pressure peak."""
    first, last = round(begin*SR), round(end*SR)
    dry = recording(source)[first:last]
    energy = np.mean(dry**2, axis=1)
    # Judge pressure over one video frame, so an isolated grain cannot choose the cut.
    window = min(round(SR/30), len(energy))
    smooth = uniform_filter1d(energy, window, mode='constant')
    peak = int(np.argmax(smooth))
    count = min(len(shape), len(dry))
    trim = int(np.clip(peak-round(.48*count), 0, len(dry)-count))
    offset = int(np.clip(int(np.argmax(shape))-(peak-trim), 0, len(shape)-count))
    start = (first+trim)/SR
    return edit(source, start, start+count/SR, .004, .019), offset, start


def brush_stroke(mix,k,j,t0,name,event,bristle_take=None):
    start, end = event['contact'],event['release']
    dur = end-start
    if dur <= 0:
        raise ValueError(f'empty brush contact {k} {name}')
    count = round(SR*dur)
    shape = event_shape(event,start,dur,count,'stroke')
    bristle_shape = shape
    grain_shape = shape
    if event.get('detail'):
        times, speed, pressure, sand = np.asarray(event['detail'], dtype=float).T
        brushing = np.sqrt(np.clip(speed/1.6,0,1)*np.clip(pressure,0,1))
        bristle_shape = modulation(times-start,brushing,count)
        grain_shape = bristle_shape * modulation(times-start,.12+.88*np.sqrt(np.clip(sand,0,1)),count)
    # In camera space the inward portions of the two arcs converge on the pocket.
    p0, p1 = [(-.25,-.075),(.215,-.035),(-.07,.02),(.085,.015),(-.08,.075)][j]
    if 'pan' in event:
        sweep_pan = np.interp(start+np.arange(count)/SR,event['pan'][:,0],event['pan'][:,1])
    else:
        sweep_pan = np.linspace(p0,p1,count)
    source,begin,finish = bristle_take or BRUSH[k][j]
    bristle,offset,begin = stroke_excerpt(source,begin,finish,bristle_shape)
    bristle = level(bristle,[-22.6,-22.3,-20.8,-25.7,-25.1][j])
    bristle *= .22+.78*bristle_shape[offset:offset+len(bristle)]
    mix.place(pan(bristle,sweep_pan[offset:offset+len(bristle)]),t0+start+offset/SR,name+' bristles',source,begin)

    begin = SAND_MOVES[k][j]
    grains = edit('516923',begin,begin+dur,.014,.025)
    grains = level(grains,[-24.0,-23.2,-21.7,-26.4,-27.6][j])*grain_shape
    mix.place(pan(grains,sweep_pan,.50),t0+start,name+' sand moving on hard surface','516923',begin)

    source,begin,finish = DEBRIS[k][j]
    grain_brush,offset,begin = stroke_excerpt(source,begin,finish,grain_shape)
    grain_brush = level(grain_brush,[-19.8,-19.3,-18.9,-21.3,-22.1][j])
    grain_brush *= .20+.80*grain_shape[offset:offset+len(grain_brush)]
    mix.place(pan(grain_brush,sweep_pan[offset:offset+len(grain_brush)]),
              t0+start+offset/SR,name+' dirt being swept',source,begin)


def falling_grains(mix,k,t0,floor,ev,impacts,patter,featured=False,impact_positions=None,fps=30,
                   floor_pan=None,floor_gain=None):
    material = CHIP_GRAINS if featured else GRAINS
    source, hits = material.get(floor,material['hard'])
    if impacts is None:
        # The rough cut uses a sparse early clatter, followed by two late crumbs.
        fractions = [.11,.17,.225,.246,.30,.36,.43,.47,.51,.58,.65,.73,.755,.87,.965]
        weights = [.61,.41,.94,.36,.66,.58,.80,.37,.53,.74,.42,.54,.30,.44,.31]
        span = ev['crumbs1']-ev['crumbs0']
        impacts = [[ev['crumbs0']+(p+.004*np.sin(k+i))*span,w,0] for i,(p,w) in enumerate(zip(fractions,weights))]
    # Several hundred simulated subgrains can land in a single video frame.
    # Sum their power in 15-ms intervals before assigning each audible packet a recording.
    packets = {}
    for t,weight,*_ in impacts:
        if weight <= 0:
            continue
        number = round(t/.015)
        record = packets.setdefault(number,[t,0.0])
        record[0] = min(record[0],t)
        record[1] += float(weight)**2
    rng = np.random.default_rng(531+k)
    for i,(t,power) in enumerate(sorted(packets.values())):
        weight = min(1,np.sqrt(power))
        if weight < .04:
            continue
        hit = hits[(3*k+i*7)%len(hits)]
        begin = max(0,hit-.005)
        length = .040+.047*weight
        take = edit(source,begin,begin+length,.001,.016)
        db = (-23.3 if featured else -22.1)+17*np.log10(max(.05,weight))
        at = t0+t-(hit-begin) if featured else t0+t-.003
        position = rng.uniform(-.24,.17)
        if floor_pan is not None:
            position = float(np.interp(t,floor_pan[:,0],floor_pan[:,1]))
        gain = float(np.interp(t,floor_gain[:,0],floor_gain[:,1])) if floor_gain is not None else 1.
        if impact_positions:
            position,gain = impact_positions.get(round(t*fps),(position,gain))
        mix.place(pan(level(take,db,peak=not featured)*gain,position,.54),at,
                  'crumb impact',source,begin)
    if patter:
        envelope = np.asarray(patter)
        active = np.flatnonzero(envelope[:,1]>0)
        if len(active):
            step = float(np.median(np.diff(envelope[:,0])))
            rate = np.sqrt(envelope[:,1]/envelope[:,1].max())
            groups = np.split(active,np.flatnonzero(np.diff(active)>2)+1)
            available = len(recording(source))/SR
            for i,group in enumerate(groups):
                start = max(0,envelope[group[0],0]-step)
                end = envelope[group[-1],0]+step
                duration = end-start
                begin = ([.70,1.64,2.06,6.75,15.78][k]+1.27*i) % max(.001,available-duration)
                take = edit(source,begin,begin+duration,.005,.015)
                shape = modulation(envelope[:,0]-start,rate,len(take))
                if floor_gain is not None:
                    shape *= sample_curve(floor_gain,start,len(take),1.)[:,None]
                mix.place(pan(level(take,-27.5 if featured else -33.5)*shape,sample_curve(floor_pan,start,len(take),-.04)),
                          t0+start,'fine patter',source,begin)


def twist(mix,k,t0,ev,squeeze,mold_pan=None,mold_gain=None):
    # The same analytic yaw that drives the actual mold determines when its lip rubs.
    import sys
    if str(ROOT) not in sys.path:
        sys.path.insert(0,str(ROOT))
    import common
    left,right = ev['twist']
    times = np.linspace(left,right,121)
    angle = np.array([common.lift_twist(t) for t in times])
    speed = abs(np.gradient(angle,times))
    speed[[0,-1]] = 0
    speed /= max(speed.max(),1e-9)
    for j,(begin,end) in enumerate([(left,(left+right)/2),((left+right)/2,right)]):
        seconds = end-begin
        source_start = TWIST_SHELL[k][j]-.45*seconds
        shell = edit('362774',source_start,source_start+seconds,.008,.019)
        envelope = modulation(times-begin,speed,len(shell))
        gain = np.asarray(sample_curve(mold_gain,begin,len(shell),1.))
        mix.place(pan(level(shell*envelope,-25.7-j*.9)*gain[...,None],sample_curve(mold_pan,begin,len(shell),-.06+j*.06),.55),t0+begin,
                  'plastic rim turns','362774',source_start)
        if squeeze:
            begin,end = max(begin,squeeze[0]),min(end,squeeze[1])
        if end <= begin:
            continue
        source_start = TWIST_SAND[k][j]-.45*(end-begin)
        grit = edit('349458',source_start,source_start+end-begin,.007,.012)
        envelope = modulation(times-begin,speed,len(grit))
        gain = np.asarray(sample_curve(mold_gain,begin,len(grit),1.))
        mix.place(pan(level(grit*envelope,-28.0-j*.9)*gain[...,None],sample_curve(mold_pan,begin,len(grit),-.08+j*.06),.45),t0+begin,
                  'packed sand shears under rim','349458',source_start)


def planned_chips(k,ev):
    start,end = ev['lift0'],ev['crumbs1']
    out = []
    for j,p in enumerate((.06,.16,.24,.36,.44,.57,.69,.80)):
        release = start+(end-start)*p+.018*np.sin(k*1.7+j)
        fall = .054+.145*p
        out.append(dict(s_release=release,s_first_impact=release+fall,
                        size_m=.25*(.035,.025,.045,.034,.054,.030,.043,.025)[j],
                        amp=(.68,.45,.78,.61,1.0,.53,.87,.43)[j]))
    return out


def crumble(mix,k,t0,floor,ev,data,fps):
    chips = data['chips'] if 'chips' in data else planned_chips(k,ev)
    # The release and its first floor contact are separate beats. If chunks shear
    # in the same frame, the largest makes the audible break at that frame.
    releases = {}
    for chip in chips:
        f = round(chip['s_release']*fps)
        if f not in releases or chip['size_m'] > releases[f]['size_m']:
            releases[f] = chip
    for j,(f,chip) in enumerate(sorted(releases.items())):
        size = np.clip(chip['size_m']/.012,.12,1.2)
        duration = .036+.066*size
        source_start = WET_RELEASES[k][j%len(WET_RELEASES[k])]-.018
        take = edit('662864',source_start,source_start+duration,.004,.019)
        position = chip.get('release_pan',-.14+.03*(j%9))
        mix.place(pan(level(take,-27+11*np.log10(size))*chip.get('release_gain',1.),position,.48),
                  t0+chip['s_release'],'wet sand breaks free','662864',source_start)
    impacts = list(data.get('impacts') or [])
    represented = {round(hit[0]*fps) for hit in impacts}
    impacts.extend([c['s_first_impact'],c['amp'],c['size_m']] for c in chips
                   if c.get('s_first_impact') is not None and round(c['s_first_impact']*fps) not in represented)
    patter = data.get('patter_env',[])
    if data.get('floor_patter_env') is not None:
        patter = data['floor_patter_env']
    elif patter and data['pour'].get('landed_volume_env'):
        # The aggregate solver patter includes hits inside the new mold.
        # As the camera dives past the edge, the cup's own recordings take
        # over from the parent station's hard-floor microphone.
        arrival = next((t for t,rate in data['pour']['landed_volume_env'] if rate>0),None)
        if arrival is not None:
            patter = [[t,rate*float(np.clip(1-(t-arrival)/.20,0,1))] for t,rate in patter]
    if data['cache'] is None:
        # Provisional accompaniment to each chip's arrival. The published
        # grain-impact envelope supplies the exact timing in the next pass.
        times = np.arange(0,ev['crumbs1']+1/fps,1/fps)
        rate = np.zeros_like(times)
        for chip in chips:
            since = times-chip['s_first_impact']
            rate += chip['amp'] * np.where((since>=0)&(since<.16),np.exp(-np.maximum(0,since)/.055),0)
        patter = np.column_stack((times,rate)).tolist()
    floor_hits = {}
    for chip in chips:
        if 'impact_pan' in chip:
            f = round(chip['s_first_impact']*fps)
            floor_hits.setdefault(f,[]).append((chip['impact_pan'],chip.get('impact_gain',1.),chip['amp']**2))
    positions = {}
    for f,hits in floor_hits.items():
        pans,gains,weights = zip(*hits)
        if sum(weights)>0:
            positions[f] = (float(np.average(pans,weights=weights)),float(np.average(gains,weights=weights)))
    falling_grains(mix,k,t0,floor,ev,impacts,patter,featured=True,impact_positions=positions,
                   fps=fps,floor_pan=data.get('floor_pan'),floor_gain=data.get('floor_gain'))
    rim = data.get('rim_shed_env')
    if rim is None:
        rim = [(ev['lift0'],0),(ev['lift_free'],.74),(ev['lift1'],1),(ev['crumbs1']-.12,0)]
    curve = np.asarray(rim,dtype=float)
    if curve.size and np.any(curve[:,1] > 0):
        active = np.flatnonzero(curve[:,1]>0)
        start,end = curve[max(0,active[0]-1),0],curve[min(len(curve)-1,active[-1]+1),0]
        if end > start:
            begin = WET_RELEASES[k][0]+.12
            take = edit('662864',begin,begin+end-start,.012,.024)
            env = modulation(curve[:,0]-start,np.sqrt(np.clip(curve[:,1],0,1)),len(take))
            position = sample_curve(data.get('mold_pan'),start,len(take),-.055)
            if 'mold_gain' in data:
                env *= sample_curve(data['mold_gain'],start,len(take),1.)[:,None]
            mix.place(pan(level(take,-26.7)*env,position,.52),t0+start,'sand sheds from moving rim','662864',begin)


def cup_pour(mix,k,t0,data,fps):
    pour = data['pour']
    # Equal counts of fine dust and large grains carry different sound energy.
    # The volume envelope includes the last material that the strike-off seats.
    arrivals = np.asarray(pour.get('landed_volume_env') or pour.get('arrivals_env',[]),dtype=float)
    settled = pour.get('settled_volume_env')
    if arrivals.size:
        on = np.flatnonzero(arrivals[:,1]>0)
        if not len(on):
            return
        start,end = arrivals[on[0],0],arrivals[on[-1],0]+1/fps
        if settled is not None:
            end=max(end,settled[np.flatnonzero(settled[:,1])[-1],0]+1/fps)
    else:
        start,end = pour['start'],pour['end']
    count = round((end-start)*SR)
    if count < 1:
        return
    if arrivals.size:
        shape = modulation(arrivals[:,0]-start,np.sqrt(np.clip(arrivals[:,1],0,1)),count)
    else:
        shape = event_shape(pour,start,end-start,count,'pour')
    sand_shape=shape
    if settled is not None:
        # Incoming grains start the shower against the bare shell. The softer
        # bed sound follows individual grains coming to rest inside it. The
        # direct arrivals remain audible while the remaining grains settle.
        resting=modulation(settled[:,0]-start,settled[:,1],count)
        sand_shape=np.sqrt(.70*resting+.30*shape**2)
    # The packed fraction of a star or a tapered tower can differ from its
    # height fraction. For the fine mix use the measured volume of grains that
    # have actually settled before letting the softer recording take over.
    history = np.asarray(pour.get('packed_volume_history',data.get('fill_level',[])),dtype=float)
    if history.size:
        filled = modulation(history[:,0]-start,np.clip(history[:,1],0,1),count)
        if 'packed_volume_history' in pour:
            first_contact = history[np.flatnonzero(history[:,1]>0)[0],0]
            # Start the transition on the contact frame. Linear interpolation
            # by itself would open the sand microphone during the preceding frame.
            attack = np.clip((np.arange(count)/SR+start-first_contact)/.008,0,1)
            filled *= attack[:,None]
    else:
        cumulative = np.cumsum(shape[:,0])
        filled = (cumulative/max(cumulative[-1],1e-9))[:,None]
    # The first grains excite the bare plastic; following grains hit an ever
    # deeper sand bed. Both materials are microphone recordings at their own pitch.
    # In the simulated pass the camera is beside the cup. Bring the quiet
    # first grains forward while preserving the recorded peaks and flow pauses.
    close = bool(pour.get('landed_volume_env'))
    position = pour.get('camera_pan')
    cup_pan = np.full(count,.035)
    if position is not None:
        cup_pan = modulation(position[:,0]-start,position[:,1],count)[:,0]
    layers = []
    for source,begin,label,envelope,contact,db in [
        ('445169',POURS[k],'sand onto bare plastic',shape,np.sqrt(1-filled),-17.0 if close else -20.0),
        ('627070',SAND_ON_SAND[k],'sand onto accumulated sand',sand_shape,np.sqrt(filled),-16.7 if close else -19.0),
    ]:
        take = edit(source,begin,begin+count/SR,.005,.017)
        n = min(count,len(take))
        layers.append((pan(level(take[:n],db)*envelope[:n]*contact[:n],cup_pan[:n],.68),0,label,source,begin))
    rim,offset,begin = stroke_excerpt('379278',*RIM_SWEEPS[k],shape)
    lip_pan = cup_pan[offset:offset+len(rim)] if position is not None else .015
    layers.append((pan(level(rim,-28.5)*shape[offset:offset+len(rim)],lip_pan,.55),offset,
                   'grit brushes over cup lip','379278',begin))
    gain = 1.
    if close:
        # All cups are recorded from the same near perspective. Match the
        # loudest frame by adjusting the entire cue once. This preserves quiet
        # trickles and the genuine transition from hollow plastic to packed sand.
        frame = SR//fps
        summed = np.zeros((int(np.ceil(count/frame))*frame,2))
        for take,offset,*_ in layers:
            summed[offset:offset+len(take)] += take
        peak = np.sqrt(np.mean(summed.reshape(-1,frame,2)**2,axis=(1,2))).max()
        gain = np.clip(amp(-20.3)/max(peak,1e-9),amp(-3),amp(6))
    for take,offset,label,source,begin in layers:
        mix.place(take*gain,t0+start+offset/SR,label,source,begin)


def revision_station(mix,station,ev,fps,tag,listener_path,spatial_chips,settling):
    k,t0,floor = station['index'],station['t0'],station['floor_key']
    data = load_events(k,ev,tag,listener_path,spatial_chips,settling)
    mix.contact('packed sand seats',t0+ev['land'],*PACKED,-10)
    mix.contact(floor+' floor contact',t0+ev['land'],*FLOORS[floor])
    twist(mix,k,t0,ev,data.get('squeeze',ev['twist']),data.get('mold_pan'),data.get('mold_gain'))
    for j,when,label in [(0,ev['lift0'],'shell starts lifting'),(1,ev['flip0'],'shell turns free of rim')]:
        begin = HANDLING[2*k+j]
        handled = edit('362771',begin,begin+.15,.012,.025)
        origin = data.get('mold_pan') if j==0 else data['pour'].get('camera_pan')
        position = sample_curve(origin if 'mold_pan' in data else None,when,len(handled),-.07+j*.09)
        gain = np.asarray(sample_curve(data.get('mold_gain') if j==0 else None,when,len(handled),1.))
        mix.place(pan(level(handled,-29,peak=True)*gain[...,None],position,.55),t0+when,label,'362771',begin)
    crumble(mix,k,t0,floor,ev,data,fps)
    for j,name in enumerate(STROKE_NAMES):
        take = ('379278',*STRIKE_SWEEPS[k]) if name=='level' and data['cache'] else None
        brush_stroke(mix,k,j,t0,name,data['strokes'][name],take)
    cup_pour(mix,k,t0,data,fps)
    return data['cache']


def station(mix,station,ev,fps,tag=None,listener_path=DEFAULT_LISTENER,spatial_chips=True,settling=False):
    if 'twist' in ev:
        return revision_station(mix,station,ev,fps,tag,listener_path,spatial_chips,settling)
    k,t0,floor = station['index'],station['t0'],station['floor_key']
    strokes,pour,impacts,patter,taps,cache = read_events(k,ev,tag)
    def frame(t):
        return t0+round(t*fps)/fps
    mix.contact('packed sand seats',frame(ev['land']),*PACKED,-10.0)
    mix.contact(floor+' floor contact',frame(ev['land']),*FLOORS[floor])
    for j,tap in enumerate(taps):
        wood = 'wood' in tap.get('what','').lower()
        if wood:
            source = '671469'
            hit,length = WOOD_PATS[k][j]
        else:
            source,hit = PATS[k][j]
            length=[.161,.138,.172,.127,.177,.151,.145,.135,.159,.166][2*k+j]
        strength=[-15.2,-14.7,-14.1,-15.6,-14.9][k]+16*np.log10(max(.01,tap['strength']))
        at = frame(tap['s'])
        # The brush descends through air. Keep the wood contact and cut the
        # spoon recording's preceding motion before it could sound over that gap.
        lead = .001 if wood else .006
        mix.contact(tap['name'],at,source,max(0,hit-lead),hit,hit+length,strength)
        if wood:
            body_source,body_hit = PATS[k][j]
            begin = body_hit+.045
            # Keep only the vibrating plastic after a recorded bucket strike.
            # The wooden contact supplies the attack, the shell supplies the decay.
            shell = edit(body_source,begin,begin+.095,.005,.032)
            mix.place(pan(level(shell,strength-5,peak=True),-.075,.64),at+.006,
                      'plastic shell after brush tap',body_source,begin)
    begin = HANDLING[2*k]
    lift=level(edit('362771',begin,begin+.144,.012,.028),-29,peak=True)
    mix.place(pan(lift,-.09),frame(ev['lift0']),'shell starts lifting','362771',begin)
    begin=SAND_MOVES[k][3]+.031
    release=level(edit('516923',begin,begin+.235,.021,.058),-33)
    mix.place(pan(release,-.07),frame(ev['lift_free'])-.13,'sand lets go','516923',begin)
    falling_grains(mix,k,t0,floor,ev,impacts,patter)
    for j,name in enumerate(STROKE_NAMES):
        brush_stroke(mix,k,j,t0,name,strokes[name])

    start,end = pour['start'],pour['end']
    if start is None or end is None:
        raise ValueError(f'Station {k} contains no simulated pour')
    if pour.get('env'):
        # The cache stores the last nonzero frame. Carry that frame's falling
        # grains to the following zero-rate sample, including one-frame spills.
        end += 1/fps
    begin = POURS[k]
    take = edit('445169',begin,begin+end-start,.007,.023)
    shape=event_shape(pour,start,end-start,len(take),'pour')
    mix.place(pan(level(take,-21.5)*shape,.025,.76),t0+start,'sand into plastic','445169',begin)
    rim,offset,begin = stroke_excerpt('379278',*RIM_SWEEPS[k],shape)
    rim = level(rim,-27.5)*shape[offset:offset+len(rim)]
    mix.place(pan(rim,.015,.65),t0+start+offset/SR,'sand brushed over rim','379278',begin)
    begin=HANDLING[2*k+1]
    turn=level(edit('362771',begin,begin+.165,.009,.035),-31,peak=True)
    mix.place(pan(turn,.02),frame(ev['flip0'])+.015,'shell turns free of rim','362771',begin)
    return cache


def metering(x):
    run=subprocess.run(['ffmpeg','-hide_banner','-nostdin','-f','f32le','-ar',str(SR),'-ac','2','-i','pipe:0',
                        '-af','loudnorm=I=-16:TP=-2.2:LRA=11:print_format=json','-f','null','-'],
                       input=x.astype('<f4').tobytes(),stderr=subprocess.PIPE,stdout=subprocess.DEVNULL,check=True)
    log=run.stderr.decode()
    data=json.loads(log[log.rindex('{'):log.rindex('}')+1])
    return float(data['input_i']),float(data['input_tp'])


def master(dry):
    loudness,_ = metering(dry)
    gain_db = -16-loudness
    ceiling=amp(-2.55)
    for _ in range(5):
        scaled=dry*amp(gain_db)
        req=np.minimum(1,ceiling/np.maximum(1e-9,np.max(abs(scaled),axis=1)))
        # The minimum neighbourhood envelopes isolated hard peaks. Smoothing
        # the same width preserves the ceiling and wraps through the first frame.
        win=round(.009*SR)|1
        reduction=uniform_filter1d(minimum_filter1d(req,win,mode='wrap'),win,mode='wrap')
        result=scaled*reduction[:,None]
        loudness,peak=metering(result)
        if abs(loudness+16)<.12 and peak< -2:
            break
        gain_db += -16-loudness
        if peak>=-2: ceiling*=amp(-2.4-peak)
    return result,dict(integrated_lufs=loudness,true_peak_dbtp=peak,gain_db=round(gain_db,3),
                       largest_peak_reduction_db=round(float(-20*np.log10(reduction.min())),2),
                       samples_reduced_over_1db_pct=round(float(np.mean(reduction<amp(-1))*100),3))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=ROOT/'loop.wav')
    p.add_argument('--report',type=Path,default=ROOT/'audio'/'mix-report.json')
    # revision 3: replay a recipe staged outside the root (its master beside it) before it is promoted
    p.add_argument('--recipe',type=Path,default=ROOT/'audio'/'mix-report.json',help='the saved recipe to replay')
    p.add_argument('--master',type=Path,default=ROOT/'loop.wav',help='the master that recipe made')
    p.add_argument('--listener',type=Path,default=DEFAULT_LISTENER,help='camera poses exported from the matching scene')
    p.add_argument('--settling',action=argparse.BooleanOptionalAction,
                   help='follow the packed-bed contacts as well as arrivals at the rim (default for a complete published revision)')
    source = p.add_mutually_exclusive_group()
    source.add_argument('--cache-tags',nargs='+',metavar='TAG',
                        help='use the frozen simulation version from each rendered station, in order')
    source.add_argument('--timing-only',action='store_true',help='rough mix from timing.json alone')
    args=p.parse_args()
    timing=json.loads((ROOT/os.environ.get('LOOP_TIMING','timing.json')).read_text())   # LOOP_TIMING: the worlds' floors (switch, default as delivered)
    tags = args.cache_tags or ['timing' if args.timing_only else None]*len(timing['stations'])
    pinned = None
    if args.cache_tags is None and not args.timing_only:
        # Simulation experiments change both sand_events_K.json and the
        # latest marker. Rebuild the master that is actually in place when
        # its saved recipe names immutable event files.
        saved_path,master_path = args.recipe,args.master
        if saved_path.exists():
            saved=json.loads(saved_path.read_text())
            if saved.get('input_events') and args.settling is None:
                # This performance uses the height field and curtain, with one
                # published event file for each sculpture.
                if master_path.exists() and saved.get('sha256')!=hashlib.sha256(master_path.read_bytes()).hexdigest():
                    raise ValueError('The saved field recipe does not match loop.wav.')
                cmd=[sys.executable,ROOT/'audio/field_mix.py','--listener',args.listener.resolve(),
                     '--output',args.output.resolve(),'--report',args.report.resolve()]
                if saved.get('mold_contacts'):
                    placement = ROOT/saved['mold_contacts']
                    if hashlib.sha256(placement.read_bytes()).hexdigest() != saved['mold_contacts_sha256']:
                        raise ValueError('The pinned flipping-mold contact measurements changed.')
                    cmd.extend(['--mold-contacts',placement])
                events=[]
                for station_input in saved['input_events']:
                    event=ROOT/station_input['file']
                    if hashlib.sha256(event.read_bytes()).hexdigest()!=station_input['sha256']:
                        raise ValueError(f'The published field events changed: {event}')
                    cache=event.with_name(event.name.removesuffix('_events.json')+'.npz')
                    for key,path in [('cache_sha256',cache),('spray_sha256',ROOT/station_input.get('spray',''))]:
                        if key in station_input:
                            with path.open('rb') as src:
                                if hashlib.file_digest(src,'sha256').hexdigest()!=station_input[key]:
                                    raise ValueError(f'The pinned sand cache changed: {path}')
                    events.append(event)
                    if 'grains' in station_input:
                        # revision 3: the station's fall and patter from its grain cache (audio/grain_cues.py)
                        for suffix in ('npz','pc2'):
                            source=ROOT/(station_input['grains']+'.'+suffix)
                            if hashlib.sha256(source.read_bytes()).hexdigest()!=station_input['grains_'+suffix+'_sha256']:
                                raise ValueError(f'The pinned grain cache changed: {source}')
                        cmd.extend(['--grains',f"{station_input['station']}={ROOT/station_input['grains']}"])
                    for option,key in [('--crumble-spec','crumble_spec'),('--drawn-contact','drawn_contact')]:
                        if key in station_input:
                            source=ROOT/station_input[key]
                            if hashlib.sha256(source.read_bytes()).hexdigest()!=station_input[key+'_sha256']:
                                raise ValueError(f'The pinned {key} changed: {source}')
                            cmd.extend([option,source])
                # a recipe made with the revision 3 notes' sound (fall v2, master pinned) and/or the worlds' floors
                # (LOOP_TIMING) replays with the same switches; the delivered recipe carries none of them
                if saved.get('fall') not in (None,'delivered'):
                    cmd.extend(['--fall',saved['fall']])
                if saved.get('master',{}).get('pinned_from'):
                    cmd.extend(['--pin-master',ROOT/saved['master']['pinned_from']])
                env=dict(os.environ)
                if saved.get('timing'):
                    env['LOOP_TIMING']=saved['timing']
                subprocess.run([*cmd,*events],cwd=ROOT,check=True,env=env)
                return
            entries=saved.get('event_caches',[])
            if (master_path.exists() and saved.get('seconds')==timing['loop_seconds'] and len(entries)==len(tags)
                    and all(e and e.startswith(f'sand_{k}_') for k,e in enumerate(entries))
                    and saved.get('sha256')==hashlib.sha256(master_path.read_bytes()).hexdigest()):
                pinned=saved
                for k,entry in enumerate(entries):
                    filename,digest=entry.split('@')
                    if not hashlib.sha256((ROOT/'cache'/filename).read_bytes()).hexdigest().startswith(digest):
                        raise ValueError(f'The pinned event file changed: {filename}')
                    tags[k]=filename.removeprefix(f'sand_{k}_').removesuffix('_events.json')
        if pinned is None:
            for i,station_info in enumerate(timing['stations']):
                k = station_info['index']
                marker = ROOT/'cache'/f'sand_{k}_latest.txt'
                if marker.exists():
                    name = marker.read_text().strip()
                    if (ROOT/'cache'/f'sand_{k}_{name}_events.json').is_file():
                        tags[i] = name
    if len(tags) != len(timing['stations']):
        p.error('--cache-tags needs one tag per station')
    if args.settling is None and pinned is not None:
        settling = pinned.get('settling',False)
    else:
        use_settling = args.settling
        if use_settling is None:
            use_settling = args.cache_tags is None and not args.timing_only and all(tags) and 'twist' in timing['events']
        settling = 'packed-volume' if use_settling else False
    mix=Mix(timing['loop_seconds'])
    air(mix,timing['loop_seconds'])
    caches=[station(mix,s,timing['events'],timing['fps'],tag,args.listener,settling=settling)
            for s,tag in zip(timing['stations'],tags)]
    result,stats=master(mix.data)
    with tempfile.NamedTemporaryFile(suffix='.wav',dir=args.output.parent,delete=False) as tmp:
        temp_path=Path(tmp.name)
    try:
        sf.write(temp_path,result,SR,subtype='PCM_24')
        actual=sf.info(temp_path)
        if actual.frames!=len(result) or actual.channels!=2 or actual.samplerate!=SR:
            raise ValueError('written master failed sample count or format check')
        digest=hashlib.sha256(temp_path.read_bytes()).hexdigest()
        temp_path.chmod(0o644)
        temp_path.replace(args.output)
    finally:
        temp_path.unlink(missing_ok=True)
    report=dict(sha256=digest,sample_rate=SR,channels=2,samples=len(result),seconds=len(result)/SR,
                event_caches=caches,mastering=stats,cues=sorted(mix.log,key=lambda c:c['at']))
    if 'twist' in timing['events'] and any(caches):
        report['listener_sha256']=hashlib.sha256(args.listener.read_bytes()).hexdigest()
        report['spatial_chips']=True
        if settling:
            report['settling']=settling
    args.report.write_text(json.dumps(report,indent=2)+'\n')
    print(f'{args.output} | {len(result)} samples | {len(mix.log)} cues | {stats} | event caches {caches}')


if __name__=='__main__':
    main()
