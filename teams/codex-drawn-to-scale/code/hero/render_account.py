"""Count original Blender photographs separately from edited video frames and uncharged queue waits."""
import json
import sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'pipeline'))
from ledger import ledger, category

def group_job(label):
    if label.startswith('Independent final rebuild verification'):return 'Independent rebuild proofs'
    if label.startswith('HQ ') or label=='HEVC final headers and packet framing':return 'Full-size final and encoded masters'
    if label.startswith(('full prefinal','audition ','approved full preview','clearance preview')):return 'Final camera previews and alternatives'
    if label.startswith(('complete camera and contact preview','second complete measured preview')):return 'Second complete preview'
    if label.startswith(('rough all frames','rough encode','rough virtual')):return 'First full rough and closure'
    return 'Look, movement and material tests'

def group_file(name):
    if name.startswith('rebuild-proof-'):return group_job('Independent final rebuild verification')
    if name.startswith('rough-v1-'):return group_job('rough all frames')
    if name.startswith('refined-preview-'):return group_job('complete camera and contact preview')
    if name.startswith(('final-proxy-','partial-proxy-','bridge-proxy-','clearance-proxy-','fold-proxy-')):return group_job('full prefinal')
    return group_job('tests')

report=ledger()
rows={}
def row(name):
    return rows.setdefault(name,dict(blender_images=0,held_seconds=0,completed_tickets=0))
for job in report['completed']:
    if category(job['label'])=='loop':
        r=row(group_job(job['label']));r['held_seconds']+=job['held_seconds'];r['completed_tickets']+=1
for folder in (root/'pipeline/renders').iterdir():
    if not folder.is_dir():continue
    if folder.name.startswith(('approved-preview-','cleared-preview-','folded-preview-')):continue
    count=sum(len(p.read_text().splitlines()) for p in folder.rglob('frame-times.jsonl'))
    row(group_file(folder.name))['blender_images']+=count
for generation in (root/'pipeline/final',root/'pipeline/final/revised'):
    for p in generation.glob('*/frame-times.jsonl'):
        row(group_job('HQ '))['blender_images']+=len(p.read_text().splitlines())
for p in (root/'setting/study-01').rglob('frame-times.jsonl'):
    row(group_job('tests'))['blender_images']+=len(p.read_text().splitlines())
for p in [*(root/'hero').glob('*.log'),root/'progress/bridge-camera/queue.log']:
    if p.exists():
        row(group_job('tests'))['blender_images']+=sum(line.startswith('STUDY FRAME ') for line in p.open(errors='replace'))
total={k:sum(r[k] for r in rows.values()) for k in ('blender_images','held_seconds','completed_tickets')}
result=dict(rows=rows,total=total,team_ledger_seconds=report['seconds'],longest_loop_ticket=max(j['held_seconds'] for j in report['completed'] if category(j['label'])=='loop'))
path=root/'progress/loop-render-accounting.json'
path.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
