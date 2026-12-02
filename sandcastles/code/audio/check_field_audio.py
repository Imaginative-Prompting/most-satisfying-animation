"""Verify the 40-second field mix against its recordings, source events and PCM master."""
import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
from scipy.signal import welch

from build_mix import ROOT, SR, recording
from check_mix import floor_identification, matching
sys.path.insert(0,str(ROOT/'tools'))
from check_seam import align, audio_decode, measure_loudness
from encode import probe, seconds


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def take_match(cue, samples):
    # Compare the three strongest nonoverlapping 60-ms source sections. One
    # can fall under a louder synchronized layer, especially on the landing.
    length=round(cue['duration']*SR)
    source_start=round(cue['source_start']*SR)
    source=recording(cue['source'])
    ref=source[source_start:source_start+length]
    width=min(len(ref),round(.06*SR))
    if width<64:return None
    starts=np.arange(0,len(ref)-width+1,max(1,width//2))
    strength=np.array([np.mean(ref[i:i+width]**2) for i in starts])
    base=round(cue['at']*SR)
    search=100
    matches=[]
    for idx in np.argsort(-strength)[:3]:
        start=int(starts[idx])
        obs=samples[(base+start+np.arange(-search,width+search))%len(samples)]
        lag,correlation=matching(ref[start:start+width].astype(float),obs,search)
        matches.append(dict(lag_samples=lag,correlation=correlation))
    return max(matches,key=lambda m:m['correlation'])


def band_centroid(samples):
    freq,power=welch(samples.mean(axis=1),SR,nperseg=1024)
    return round(float(np.sum(power*freq)/max(1.e-16,power.sum())),1)


def dbfs(samples):
    return round(10*float(np.log10(max(1.e-16,np.mean(samples**2)))),2)


def audit(presentation, master, report_file, stems=None):
    recipe=json.loads(report_file.read_text())
    master_hash=digest(master)
    if recipe['sha256']!=master_hash:raise ValueError('The mix report SHA differs from the PCM master.')
    samples=audio_decode(presentation)
    sr=probe(presentation)['streams']
    stream=next(s for s in sr if s['codec_type']=='audio')
    timing=json.loads((ROOT/os.environ.get('LOOP_TIMING','timing.json')).read_text())   # LOOP_TIMING switch, default as delivered
    duration=timing['loop_seconds']
    if seconds(stream)!=Fraction(str(duration)) or stream['sample_rate']!=str(SR) or stream['channels']!=2:
        raise ValueError('The presented audio track must span 40 s in 48 kHz stereo.')
    decoded_count=len(samples)
    if recipe.get('mold_contacts') and decoded_count!=round(duration*SR):
        raise ValueError(f'Decoder returned {decoded_count} samples instead of exactly {round(duration*SR)}.')
    samples=samples[:round(duration*SR)]
    ref=audio_decode(master)
    if len(ref)!=len(samples):raise ValueError('The PCM length differs from the presented audio.')
    nframes=int(timing['seconds_per_station']*timing['fps'])
    n=nframes*SR//timing['fps']
    issues=[]
    loudness,peak=measure_loudness(samples)
    if abs(loudness+16)>.5 or peak>=-1.5:issues.append('Program loudness or true peak is outside the target.')
    offset=[align(ref[:24000],samples[:24000]),align(ref[-24000:],samples[-24000:])]
    if any(r['offset_samples']!=0 for r in offset):issues.append('Decoded sound is displaced at a loop endpoint.')
    wrap_jump=float(np.max(np.abs(samples[0]-samples[-1])))
    context=np.r_[samples[-SR//200:],samples[:SR//200]]
    neighbour=float(np.percentile(np.max(np.abs(np.diff(context,axis=0)),axis=1),95))
    if wrap_jump>max(.01,1.5*neighbour):issues.append('Unusual sample jump at the loop point.')
    cues=recipe['groups']
    minutes=timing['seconds_per_station']
    rows=[]
    input_records=recipe.get('input_events',[])
    if not input_records and not recipe.get('reference_only'):raise ValueError('No published events or explicit rehearsal provenance.')
    if input_records and [e['station'] for e in input_records]!=list(range(len(timing['stations']))):
        raise ValueError('This audit requires all five stations in playback order.')
    brush_track=audio_decode(stems/'brush.wav') if stems else None
    landings={}
    if recipe.get('mold_contacts'):
        source=ROOT/recipe['mold_contacts']
        if digest(source)!=recipe['mold_contacts_sha256']:
            raise ValueError('The measured placement cue file changed.')
        landings={v['receiving_station']:v for v in json.loads(source.read_text())['landings']}
    for st in timing['stations']:
        k=int(st['index']); floor=st['floor_key']; at=k*minutes
        segment=samples[k*n:(k+1)*n]
        measured=landings.get(k)
        expected=k*n if measured is None else measured['from_station']*n+round(measured['touch_frame']*SR/timing['fps'])
        impact=samples[(expected+np.arange(round(.2*SR)))%len(samples)]
        fit=floor_identification(impact)
        if fit['best']!=floor:issues.append(f'Station {k} landing matches {fit["best"]} more closely than {floor}.')
        landing=next(c for c in cues['shell'] if c['event']==floor+' contact')
        if landing['contact_sample']!=expected:issues.append(f'Station {k}: landing source transient at the wrong sample.')
        selected={}
        for group in ('shell','crack','sand','patter','brush','pour','strike'):
            selected[group]=[c for c in cues[group] if round((c.get('contact_sample',round(c['at']*SR)))/SR-at,6)>=0
                             and c.get('contact_sample',round(c['at']*SR))<(k+1)*n]
        matched={}
        for c in selected['shell']+selected['crack']+selected['brush']+selected['strike']:
            m=take_match(c,samples)
            if m:
                matched[c['event']]=m
                if (c['event'].endswith('bristles') or c['event'].endswith(' contact')) and (abs(m['lag_samples'])>1 or m['correlation']<.25):
                    issues.append(f'Station {k}: recording {c["event"]} has an uncertain onset ({m}).')
        put={'landing_samples':landing['contact_sample']-expected}
        if measured and measured.get('settle_frame') is not None:
            settle=next(c for c in cues['shell'] if c['event']==floor+' settles')
            put['settle_samples']=settle['contact_sample']-measured['from_station']*n-round(measured['settle_frame']*SR/timing['fps'])
        if input_records:
            pin=input_records[k]
            epath=Path(pin['file']);cache=epath.with_name(epath.name.removesuffix('_events.json')+'.npz')
            if digest(epath)!=pin['sha256'] or digest(cache)!=pin['cache_sha256']:raise ValueError(f'Station {k} event/field pin changed.')
            e=json.loads(epath.read_text())
            fps=int(e['fps'])
            if 'crumble_spec' in pin:
                cp=Path(pin['crumble_spec'])
                if digest(cp)!=pin['crumble_spec_sha256']:raise ValueError(f'Station {k} break specification changed.')
                crack=json.loads(cp.read_text())['times']['crack'][0]
                put['crack_samples']=selected['crack'][0]['contact_sample']-round((at+crack)*SR)
            with np.load(cache) as data:
                f=data['frames'];land=data['parcels'][:,0]
                rates=np.array(e['pour']['volume_per_frame'])
                cup=int(f[np.flatnonzero(rates>rates.max()*.0005)[0]])
            patter=int(min(land))
            if pin.get('drawn_contact'):
                touch=Path(pin['drawn_contact'])
                if digest(touch)!=pin['drawn_contact_sha256']:raise ValueError(f'Station {k} first-contact report changed.')
                contact=json.loads(touch.read_text())
                patter=contact.get('first_evaluated_trickle_on_floor',contact.get('first_evaluated_trickle_on_marble'))
            put['floor_patter_frames']=round((selected['patter'][0]['at']-at)*fps)-patter
            put['first_plastic_arrival_frames']=round((next(c for c in selected['pour'] if c['event']=='sand filling plastic')['at']-at)*fps)-cup
            for stroke in e['strokes']:
                group=selected['strike'] if stroke['name']=='level' else selected['brush']
                cue=next(c for c in group if c['event']==('short strike across the rim' if stroke['name']=='level' else stroke['name']+' bristles'))
                put[stroke['name']+'_frames']=round((cue['at']-at)*fps)-stroke['f0']
            if any(abs(v)>(0 if name.endswith('samples') else 1) for name,v in put.items()):
                issues.append(f'Station {k}: one or more cues differ from the pinned events: {put}')
        sound=brush_track[k*n:(k+1)*n] if brush_track is not None else segment
        sweep=next(c for c in selected['brush'] if c['event'].endswith('bristles'))
        start=round((sweep['at']-at)*SR)
        brushing=sound[start:start+round(sweep['duration']*SR)]
        rows.append(dict(station=k,floor=floor,floor_id=fit,landing_centroid_hz=band_centroid(impact[:7200]),
                         landing_dbfs=dbfs(impact[:4800]),sweep_centroid_hz=band_centroid(brushing),sweep_dbfs=dbfs(brushing),
                         recording_matches=matched,offsets=put))
    return dict(master_sha256=master_hash,presentation_sha256=digest(presentation),sample_frames=len(samples),sample_rate=SR,
                integrated_lufs=loudness,true_peak_dbtp=peak,wrap_jump=wrap_jump,neighbour_p95=neighbour,alignment=offset,
                stations=rows,warnings=issues)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('presentation',type=Path);p.add_argument('--master',required=True,type=Path)
    p.add_argument('--report',required=True,type=Path);p.add_argument('--stems',type=Path)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args();result=audit(a.presentation,a.master,a.report,a.stems)
    a.out.write_text(json.dumps(result,indent=2)+'\n')
    print(result['integrated_lufs'],result['true_peak_dbtp'],result['warnings'])
    sys.exit(2 if result['warnings'] else 0)
