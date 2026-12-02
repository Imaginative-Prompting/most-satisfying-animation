"""Rebuild the making-of from its actual saved Blender stages on the studio queue."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0,str(ROOT/'pipeline'))
from ledger import GPU as QUEUE, WHO, clock_line
from assemble import sequence_index


def cut_specs(cut):
    for shot in cut['shots']:
        for key in ('source','left','right','landscape','portrait'):
            if key in shot:
                spec = shot if key=='source' else shot[key]
                yield (spec if isinstance(spec,dict) else {'source':spec}),shot['frames']


def cut_sources(cut):
    for spec,_ in cut_specs(cut):
        yield spec['source']


def plate_catalogue():
    result = {}
    for path in sorted(HERE.glob('*.json')):
        raw=path.read_text()
        if not raw.lstrip().startswith('['):
            continue
        data=json.loads(raw)
        for row in data:
            if not isinstance(row,dict) or 'stage' not in row or 'out' not in row:
                continue
            name = row['out']
            if name in result and row != result[name]:
                raise ValueError(f'Conflicting render instructions for {name} in {path}')
            result[name]=row
    return result


def allowance_estimate(row):
    mode=row.get('mode','color')
    count=row.get('count',1)
    scale = row.get('size',(1920,1080))
    ratio = scale[0]*scale[1]/(1920*1080)
    if mode=='shot':
        return 1 + count*(row.get('samples',12)*.23 + 1)*ratio
    if mode=='eevee':
        return 2 + count*(.32 + row.get('samples',8)*.022)*ratio
    return 1 + count*.15*ratio


def chunks(rows):
    result=[]
    group=[]
    estimate=0
    for row in rows:
        cost=allowance_estimate(row)
        if group and estimate+cost>150:
            result.append((group,estimate))
            group=[]
            estimate=0
        group.append(row)
        estimate+=cost
    if group:
        result.append((group,estimate))
    return result


def queued(label, cmd, seconds, stills=False):
    label='timelapse '+label
    if time.time()>clock_line('Deadline'):
        label='reproduce '+label
    command=[sys.executable,str(QUEUE),'run','--who',WHO,'--label',label,
             '--est',str(round(seconds/60,2))]
    if stills:
        command+=['--kind','stills']
    subprocess.run(command+['--']+cmd,check=True,cwd=ROOT)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cut',default='final-cut.json',help='Cut-list file under timelapse')
    parser.add_argument('--plan',action='store_true',help='Locate and validate source plates without rendering')
    parser.add_argument('--reuse-plates',action='store_true',help='Use existing Blender renders and only re-encode')
    options=parser.parse_args()
    cut_path=HERE/options.cut
    cut=json.loads(cut_path.read_text())
    names=list(dict.fromkeys(cut_sources(cut)))
    catalogue=plate_catalogue()
    missing=[n for n in names if n not in catalogue]
    if missing: raise SystemExit('No saved render recipe for '+', '.join(missing))
    rows=[catalogue[n] for n in names]
    for row in rows:
        if not (ROOT/row['stage']).is_file(): raise FileNotFoundError(row['stage'])
    jobs=chunks(rows)
    frames=sum(r.get('count',1) for r in rows)
    sampled={(spec['source'],sequence_index(spec,i,count,catalogue[spec['source']].get('count',1)))
             for spec,count in cut_specs(cut) for i in range(count)}
    stage_count=len({r['stage'] for r in rows})
    print(f'{stage_count} saved stages, {len(rows)} rendered views, '
          f'{frames} native Blender frames, {len(sampled)} distinct source frames in the cut, '
          f'{len(jobs)} queue batches.')
    if options.plan:
        for i,(group,seconds) in enumerate(jobs,1):
            print(f'Batch {i}: {len(group)} views, conservative timing estimate {seconds:.0f} seconds.')
        return
    if not options.reuse_plates:
        folder=HERE/'rebuild-batches'
        folder.mkdir(exist_ok=True)
        for idx,(group,seconds) in enumerate(jobs,1):
            manifest=folder/f'{idx:02d}.json'
            manifest.write_text(json.dumps(group,indent=2)+'\n')
            cmd=['blender','-b','--factory-startup','-noaudio','--python-exit-code','1',
                 '-P',str(HERE/'render_stages.py'),'--',str(manifest)]
            queued(f'rebuild film batch {idx:02d}',cmd,seconds,stills=sum(r.get('count',1) for r in group)<=4)
    if cut_path==HERE/'final-cut.json':
        subprocess.run([sys.executable,str(HERE/'publish_film.py'),'--label','rebuild film edit'],
                       cwd=ROOT,check=True)
    else:
        queued('rebuild film edit',[sys.executable,str(HERE/'assemble.py'),str(cut_path)],30)


if __name__=='__main__':
    main()
