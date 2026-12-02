#!/usr/bin/env python3
"""Verify the revision WAV or decoded movie against the source recordings and pinned events."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import nnls
from scipy.signal import correlate
import soundfile as sf

import build_mix as mix

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from check_seam import align, audio_decode, measure_loudness


class CueCapture(mix.Mix):
    def __init__(self, duration):
        super().__init__(duration)
        self.station = -1
        self.clips = defaultdict(list)

    def place(self, take, when, label, source, excerpt):
        super().place(take, when, label, source, excerpt)
        if self.station >= 0:
            self.clips[self.station].append((round(when*mix.SR), label, take))


def matching(ref, decoded, search):
    x = ref.mean(axis=1)
    x -= x.mean()
    y = decoded.mean(axis=1)
    n = len(x)
    energy = np.r_[0., np.cumsum(y*y)]
    sums = np.r_[0., y.cumsum()]
    ys = energy[n:]-energy[:-n]-(sums[n:]-sums[:-n])**2/n
    dots = correlate(y,x,mode='valid',method='fft')
    similarity = dots/np.maximum(1e-14,np.sqrt(np.maximum(ys,0.)*np.dot(x,x)))
    best = int(np.argmax(similarity))
    return best-search, round(float(similarity[best]),4)


def rms_frames(clip, frame_samples):
    n = len(clip)//frame_samples*frame_samples
    return np.sqrt(np.mean(clip[:n].reshape(-1,frame_samples,2)**2,axis=(1,2)))


def db(x):
    return round(20*float(np.log10(max(x,1e-12))),2)


def floor_identification(observed):
    def template(parts):
        out = mix.Mix(.5)
        out.contact('contact',.1,*parts)
        return out.data[int(.1*mix.SR):int(.25*mix.SR)].ravel()
    body = template((*mix.PACKED,-10))
    scores = {}
    for key,parts in mix.FLOORS.items():
        dry = template(parts)
        basis = np.column_stack((body,dry))
        coeff,error = nnls(basis,observed[:len(body)//2].ravel())
        scores[key] = 1-error**2/(1e-12+np.sum(observed[:len(body)//2]**2))
    order = sorted(scores,key=scores.get,reverse=True)
    return dict(best=order[0],score=round(float(scores[order[0]]),4),
                margin=round(float(scores[order[0]]-scores[order[1]]),4))


def analyze(presentation, master_path, report_path, listener_path=mix.DEFAULT_LISTENER):
    timing = json.loads((ROOT/os.environ.get('LOOP_TIMING','timing.json')).read_text())   # LOOP_TIMING switch, default as delivered
    layout,ev,fps = timing['stations'],timing['events'],timing['fps']
    count = round(timing['loop_seconds']*mix.SR)
    segment = round(timing['seconds_per_station']*mix.SR)
    nframe = mix.SR//fps
    master,sr = sf.read(master_path,always_2d=True)
    audio = audio_decode(presentation)[:count].astype(float)
    report = json.loads(report_path.read_text())
    spatial_chips = report.get('spatial_chips',False)
    settling = report.get('settling', False)
    assert sr == mix.SR and master.shape == audio.shape == (count,2)
    assert hashlib.sha256(master_path.read_bytes()).hexdigest() == report['sha256']
    if 'listener_sha256' in report:
        assert hashlib.sha256(listener_path.read_bytes()).hexdigest()==report['listener_sha256']
    dry = CueCapture(timing['loop_seconds'])
    mix.air(dry,timing['loop_seconds'])
    events = []
    for st,entry in zip(layout,report['event_caches'],strict=True):
        tag = 'timing'
        if entry:
            filename,saved_hash = entry.split('@')
            event_bytes = (ROOT/'cache'/filename).read_bytes()
            assert hashlib.sha256(event_bytes).hexdigest().startswith(saved_hash)
            tag = filename.split('_')[2]
        dry.station = st['index']
        actual = mix.station(dry,st,ev,fps,tag,listener_path,spatial_chips,settling)
        assert actual == entry
        events.append(mix.load_events(st['index'],ev,tag,listener_path,spatial_chips,settling))
    assert all('pat' not in cue['event'].split() and 'pats' not in cue['event'].split() for cue in dry.log)
    assert sorted(dry.log,key=lambda x:x['at']) == report['cues']
    raw_energy = np.einsum('ij,ij->i',dry.data,dry.data)
    gains = np.einsum('ij,ij->i',master,dry.data)/np.maximum(raw_energy,1e-24)
    result = []
    for st,event in zip(layout,events,strict=True):
        k = st['index']
        station_start = round(st['t0']*mix.SR)
        idx = station_start+np.arange(segment)
        stems = defaultdict(lambda:np.zeros((segment,2)))
        for start,label,clip in dry.clips[k]:
            if label.startswith(tuple(mix.STROKE_NAMES)):
                group = label.split(' ')[0]
            elif label in ('packed sand shears under rim','plastic rim turns'):
                group = 'twist'
            elif label in ('wet sand breaks free','sand sheds from moving rim'):
                group = 'shedding'
            elif label in ('fine patter','crumb impact'):
                group = 'floor grains'
            elif label == 'sand onto bare plastic':
                group = 'cup plastic'
            elif label == 'sand onto accumulated sand':
                group = 'cup sand'
            elif label == 'grit brushes over cup lip':
                group = 'cup lip'
            else:
                continue
            first = start-station_start
            lo,hi = max(first,0),min(first+len(clip),segment)
            if hi>lo:
                stems[group][lo:hi] += clip[lo-first:hi-first]
        stems['cup combined'] = sum(stems[s] for s in ('cup plastic','cup sand','cup lip'))
        data = {}
        for label,samples in stems.items():
            scaled = samples*gains[idx,None]
            active = np.flatnonzero(abs(scaled).max(axis=1)>1e-7)
            if not len(active):
                continue
            start,end = int(active[0]),int(active[-1])+1
            expect = scaled[start:end].copy()
            # Find the recorded source in the full mix first. Subtract the other
            # mastered sources separately to measure the effect of AAC coding.
            radius = nframe
            samples_window = (station_start+np.arange(start-radius,end+radius))%count
            shift,score = matching(expect,audio[samples_window],radius)
            residual = (audio[idx] - master[idx]) + scaled
            direct = np.sum(expect*residual[start:end])/np.sqrt(np.sum(expect**2)*np.sum(residual[start:end]**2))
            rms = rms_frames(scaled,nframe)
            data[label] = dict(first_audio_s=round(start/mix.SR,5),last_audio_s=round(end/mix.SR,5),
                               source_lag_samples=shift,direct_source_r=score,
                               codec_stem_r=round(float(direct),4),peak_frame=int(rms.argmax()),
                               peak_frame_dbfs=db(rms.max()))
        entry = dict(station=k,floor=st['floor_key'],floor_id=floor_identification(audio[idx]),cues=data)
        if event['cache']:
            entry['chip_events'] = len(event.get('chips',[]))
            entry['chip_first_contacts'] = sum(c.get('s_first_impact') is not None for c in event.get('chips',[]))
            if spatial_chips:
                entry['chip_positions'] = dict(releases=sum('release_pan' in c for c in event.get('chips',[])),
                                               first_contacts=sum('impact_pan' in c for c in event.get('chips',[])))
        measure = 'landed_volume_env' if event['pour'].get('landed_volume_env') else 'arrivals_env'
        curve = event['pour'].get(measure,[])
        if curve and 'cup combined' in data:
            times,rate = np.asarray(curve).T
            cup = stems['cup combined']*gains[idx,None] + audio[idx]-master[idx]
            power = np.r_[0,np.cumsum(np.mean(cup**2,axis=1))]
            centre = np.clip(np.rint(times*mix.SR).astype(int),0,len(cup)-1)
            lo,hi = np.maximum(0,centre-nframe//2),np.minimum(len(cup),centre+nframe//2)
            rms = np.sqrt(np.maximum(0,power[hi]-power[lo])/(hi-lo))
            # Include one silent frame either side of the stream.
            positive = np.flatnonzero(rate>0)
            if len(positive):
                window = slice(max(0,positive[0]-1),min(len(rate),positive[-1]+2))
                stream = rate[window]; audible = rms[window]
                entry['pour'] = dict(measure=measure,arrival_start=round(float(times[positive[0]]),4),
                                     arrival_end=round(float(times[positive[-1]]),4),
                                     peak_delay_frames=int(np.argmax(audible)-np.argmax(stream)),
                                     frame_envelope_r=round(float(np.corrcoef(audible,stream)[0,1]),4))
                # Some caches have a second deposit as the brush strikes off
                # the full cup. Compare each audible episode to its own mass peak.
                strong = np.flatnonzero(rate>=.18*rate.max())
                episodes = []
                for group in np.split(strong,np.flatnonzero(np.diff(strong)>3)+1):
                    low,high=max(0,group[0]-1),min(len(rate),group[-1]+2)
                    physical=low+int(np.argmax(rate[low:high]))
                    recorded=low+int(np.argmax(rms[low:high]))
                    episodes.append(dict(physical_peak_s=float(times[physical]),decoded_peak_s=float(times[recorded]),
                                         difference_frames=int(recorded-physical),decoded_peak_dbfs=db(rms[recorded])))
                entry['pour']['episodes']=episodes
                settled = event['pour'].get('settled_volume_env')
                if settled is not None:
                    settled_times, volume = np.asarray(settled).T
                    contact = np.flatnonzero(volume > 0)
                    sand = data.get('cup sand')
                    if len(contact) and sand:
                        last = int(contact[-1])
                        entry['pour']['bed_contact'] = dict(
                            first_settled_frame=round(float(settled_times[contact[0]])*fps),
                            last_settled_frame=round(float(settled_times[last])*fps),
                            peak_settled_frame=round(float(settled_times[np.argmax(volume)])*fps),
                            first_sound_frame=int(np.floor(sand['first_audio_s']*fps)),
                            last_sound_frame=int(np.ceil(sand['last_audio_s']*fps))-1,
                            peak_sound_frame=sand['peak_frame'])
        result.append(entry)
    return dict(sample_rate=sr,samples=len(audio),master_sha256=report['sha256'],
                decoded_lufs_dbtp=measure_loudness(audio),decoded_alignment=[align(master[:24000],audio[:24000]),
                align(master[-24000:],audio[-24000:])],source_count=len({c['source'] for c in dry.log}),
                event_caches=report['event_caches'],checks_settling=settling,stations=result)


def warnings(results,require_cache):
    issues = []
    if require_cache and not all(results['event_caches']):
        issues.append('Some stations still use timing-only cues.')
    if any(a['offset_samples'] != 0 for a in results['decoded_alignment']):
        issues.append('Decoded audio is displaced at the loop boundary.')
    for st in results['stations']:
        prefix = f"Station {st['station']}"
        if st['floor_id']['best'] != st['floor']:
            issues.append(f"{prefix}: landing matched {st['floor_id']['best']}.")
        placed=st.get('chip_positions')
        if placed and (placed['releases']!=st['chip_events'] or placed['first_contacts']!=st['chip_first_contacts']):
            issues.append(f"{prefix}: some chip sounds lack a matching position in the grain cache.")
        required = {'twist','shedding','floor grains','cup plastic','cup sand',*mix.STROKE_NAMES}
        for key in sorted(required):
            cue = st['cues'].get(key)
            if not cue:
                issues.append(f"{prefix}: no recorded {key}.")
            elif abs(cue['source_lag_samples'])>4:
                issues.append(f"{prefix}: {key} displaced by {cue['source_lag_samples']} samples.")
        if 'chip_events' in st and not st['chip_events']:
            issues.append(f"{prefix}: the cache has no chip release events.")
        bed = st.get('pour',{}).get('bed_contact')
        if results.get('checks_settling') and not bed:
            issues.append(f"{prefix}: missing measured contacts for the packed-bed sound.")
        if bed and results.get('checks_settling')=='packed-volume' and abs(bed['first_sound_frame']-bed['first_settled_frame'])>1:
            issues.append(f"{prefix}: the first bed sound is more than a frame from the first settling grains.")
        if bed and abs(bed['last_sound_frame']-bed['last_settled_frame'])>1:
            issues.append(f"{prefix}: the bed sound ends more than a frame away from the last settling grain.")
    return issues


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('presentation',type=Path)
    p.add_argument('--master',type=Path,default=ROOT/'loop.wav')
    p.add_argument('--report',type=Path,default=ROOT/'audio/mix-report.json')
    p.add_argument('--listener',type=Path,default=mix.DEFAULT_LISTENER)
    p.add_argument('--json',type=Path)
    p.add_argument('--require-cache',action='store_true',help='require published simulation timing for all five stations')
    a=p.parse_args()
    if json.loads(a.report.read_text()).get('input_events'):
        from check_field_audio import audit
        results=audit(a.presentation,a.master,a.report)
        if a.json:a.json.write_text(json.dumps(results,indent=2)+'\n')
        print(results['integrated_lufs'],results['true_peak_dbtp'],results['warnings'])
        raise SystemExit(2 if results['warnings'] else 0)
    results=analyze(a.presentation,a.master,a.report,a.listener)
    results['warnings']=warnings(results,a.require_cache)
    if a.json:
        a.json.write_text(json.dumps(results,indent=2)+'\n')
    print(results['decoded_lufs_dbtp'],results['decoded_alignment'])
    for st in results['stations']:
        print(st['station'],st['floor_id'],{k:(v['source_lag_samples'],v['direct_source_r'],v['peak_frame_dbfs'])
              for k,v in st['cues'].items()},st.get('pour',{}))
    if results['warnings']:
        print('\n'.join(results['warnings']),file=sys.stderr)
        raise SystemExit(2)
