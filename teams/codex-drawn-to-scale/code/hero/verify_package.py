"""Audit the public competition deliverables together, including narration and scene provenance."""
import argparse
import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
from encode import media_info
from ledger import ledger
from pair_check import digest


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_film(name, size, fps, nframes, sound, directory=ROOT):
    path = directory / name
    data = media_info(path)
    streams = data['streams']
    video = next(s for s in streams if s['codec_type'] == 'video')
    require((video['width'], video['height']) == size, f'{name} dimensions')
    require(Fraction(video['avg_frame_rate']) == fps, f'{name} cadence')
    require(int(video['nb_frames']) == nframes, f'{name} count')
    duration = Fraction(video['duration_ts']) * Fraction(video['time_base'])
    require(duration == Fraction(nframes, fps), f'{name} displayed length')
    require(all(video.get(k) == 'bt709' for k in ('color_transfer','color_primaries','color_space')), f'{name} video color tags')
    audio = [s for s in streams if s['codec_type'] == 'audio']
    require(len(audio) == int(sound), f'{name} soundtrack count')
    if sound:
        a = audio[0]
        require(a['channels'] == 2 and int(a['sample_rate']) == 48000, f'{name} audio format')
        require(Fraction(a['duration_ts']) * Fraction(a['time_base']) == duration, f'{name} audio length')
        require(int(video['bit_rate']) >= 15_000_000, f'{name} bitrate')
    return dict(size=size, fps=fps, frames=nframes, seconds=float(duration), audio_tracks=len(audio), sha256=digest(path))


def check_voice(duration):
    script=(ROOT/'VO.md').read_text()
    cues=[(float(t), words.strip()) for t,words in re.findall(r'^(\d+\.\d+)\s+(.+)$',script,re.M)]
    measured=json.loads((ROOT/'hero/voice-check/timing.json').read_text())
    require(len(cues)==len(measured) and cues[0][0]>=1, 'Narration timing table and first silence')
    rates=[]
    for i, ((start,line), row) in enumerate(zip(cues,measured)):
        stop=cues[i+1][0] if i+1<len(cues) else duration-1
        require(line==row['line'] and start==row['start'], f'Measured narration is stale at {start}')
        rates.append(len(line.split())/(stop-start))
        require(row['end']<=stop and rates[-1]<=2.2, f'Voice cue at {start} overruns')
    return dict(lines=len(cues), words=sum(len(s.split()) for _,s in cues), max_words_per_second=round(max(rates),3),
                first_cue=cues[0][0], last_measured_word=measured[-1]['end'], ending_silence=round(duration-measured[-1]['end'],2))


def check_links():
    counts={}
    for filename in ['README.md','PROCESS.md','ASSETS.md','LOG.md','DESIGN.md','timelapse/steps.md','pipeline/RENDER.md']:
        p=ROOT/filename
        targets=re.findall(r'\[[^]]+\]\(([^)]+)\)',p.read_text())
        for t in targets:
            if not t.startswith(('http://','https://','#')):
                require((p.parent/unquote(t.split('#')[0])).exists(),f'Missing link in {filename} to {t}')
        counts[filename]=len(targets)
    return counts


def run(staged=False):
    work=ROOT/'pipeline/final'
    pinned=json.loads((work/'revised/production.json').read_text())
    scene_sha=digest(ROOT/'drawn-to-scale.blend')
    require(scene_sha==pinned['blend_sha256'],'Render and public Blender file differ')
    require(pinned['samples']==96 and pinned['fps']==60, 'Unexpected final render settings')
    pair=json.loads((work/'master-60p/pair-qc.json').read_text())
    require(not pair['errors'], 'Encoded pair verification')
    movies={}
    boundary=json.loads((ROOT/'progress/encoded-join/after.json').read_text())
    apple={r['sha256']:r for r in json.loads((ROOT/'audio/apple-edit-final.json').read_text())}
    for shape,aspect,size in [('landscape','16x9',(1920,1080)),('portrait','9x16',(1080,1920))]:
        name=f'loop-{aspect}.mp4'
        movie_folder=work/'master-60p' if staged else ROOT
        movies[name]=check_film(name,size,60,720,True,movie_folder)
        sha=movies[name]['sha256']
        require(sha==pair[shape]['file_sha256'],f'{name} differs from checked pair')
        join=boundary[shape]
        require(join['movie_sha256']==sha, f'{name} full-resolution boundary check is stale')
        ratio=join['decoded_ffmpeg_gray']['join_over_immediate_neighbor_mean']
        raw_ratio=join['source_png_gray']['join_over_immediate_neighbor_mean']
        require(abs(ratio-raw_ratio)<0.03,f'{name} has an isolated grayscale jump at the file boundary')
        full_round=json.loads((ROOT/f'progress/full-round-audit/native-60p-{shape}/summary.json').read_text())
        require(full_round['pictures']==720 and full_round['sha256']==sha,f'{name} per-frame comparison is stale')
        measurements=json.loads((work/f'revised/qc-60p/{shape}/report.json').read_text())
        sound=measurements['sound']
        require(sound['source_to_AAC_sample_lag']==0 and sound['true_peak_dBTP']<-1.5,f'{name} decoded audio')
        edit=apple[sha]
        require(edit['timeline_audio_gap_or_overlap_samples']==0 and edit['video_frames_single_and_composition']==[720,1440],f'{name} native edit')
        require(edit['relocated_edit_vs_continuous_original']['source_lag_samples']==0,f'{name} shifted edit')
        movies[name].update(integrated_LUFS=sound['integrated_LUFS'], true_peak_dBTP=sound['true_peak_dBTP'],
                            join_over_neighbor_motion=ratio, native_join_over_neighbor_motion=raw_ratio,
                            median_frame_rgb_error=full_round['median_full_frame_error'],
                            edit_samples=edit['single_and_composition_pcm_frames'])
        if not staged:
            channel=json.loads((ROOT/f'progress/channel-edit/public-{aspect}.json').read_text())
            require(channel['sha256']==sha and channel['pictures_decoded']==780 and
                    channel['source_frames_read_again_and_luma_matched']==60,f'{name} thirteen-second edit')
            require(channel['decoded_first_lap_luma_sha256']==channel['ffmpeg_first_lap_luma_sha256'],
                    f'{name} Apple and FFmpeg decode differently')
            residual=json.loads((ROOT/f'progress/codec-residuals/final-{shape}.json').read_text())
            require(residual['sha256']==sha and residual['pictures']==720 and
                    residual['spatial_mean_absolute_error']['maximum']==0 and
                    residual['temporal_mean_absolute_error']['maximum']==0,f'{name} lost input luma detail')
            movies[name]['channel_edit_seconds']=channel['seconds']
            movies[name]['lossless_luma_frames']=residual['pictures']
    tl='timelapse-16x9.mp4'
    movies[tl]=check_film(tl,(1920,1080),30,2634,False)
    tl_proof=json.loads((ROOT/'timelapse/final-verification.json').read_text())
    require(tl_proof['published_file_reopened'] and tl_proof['sha256']==movies[tl]['sha256'],'Timelapse differs from signed cut')
    wav=digest(ROOT/'loop.wav')
    require(pair['wav']['sha256']==wav and pair['wav']['samples']==576000 and pair['wav']['codec']=='pcm_s24le','WAV master check')
    result=subprocess.run(['blender','-b',str(ROOT/'drawn-to-scale.blend'),'-t','2','--python-exit-code','7','-P',str(ROOT/'hero/inspect_delivery.py')],check=True,capture_output=True,text=True)
    scene=json.loads(next(line[14:] for line in result.stdout.splitlines() if line.startswith('DELIVERY_JSON ')))
    require(not scene['unpacked_images'] and scene['used_images']==9 and len(scene['cameras'])==2 and scene['cycles_samples']==96,'Packed editable scene')
    require(len(scene['used_sounds'])==1 and scene['used_sounds'][0]['sha256']==wav,'Packed editable soundtrack')
    steps=sorted((ROOT/'timelapse/steps').glob('*.blend'))
    audited=json.loads((ROOT/'timelapse/independent-check.json').read_text())
    require(len(steps)>=40 and len(steps)==len(audited),'Snapshot coverage')
    counts=ledger()
    for key,maximum in [('loop',4800),('timelapse',900)]:
        require(counts['seconds'][key]<=maximum,f'{key} render allowance')
    longest=max(row['held_seconds'] for row in counts['completed'])
    require(longest<=720, 'A ticket exceeded twelve minutes')
    return dict(loop_location='staging' if staged else 'entry root',movies=movies,wav_sha256=wav,scene_sha256=scene_sha,scene=scene,snapshots=len(steps),voice=check_voice(movies[tl]['seconds']),
                links=check_links(),queue_seconds=counts['seconds'],longest_ticket_seconds=longest)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged',action='store_true',help='audit the staged 60 fps pair before the delivery window')
    args=parser.parse_args()
    report=run(args.staged)
    name='staged-package-check.json' if args.staged else 'final-package-check.json'
    path=ROOT/'progress'/name
    path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
