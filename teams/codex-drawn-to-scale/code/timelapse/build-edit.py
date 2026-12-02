"""Build the cut list and its frame-accurate cue sheet from real source images."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLATES = 'timelapse/plates/'
rows = []

def shot(file, frames, group, **kw):
    rows.append(dict(source=PLATES+file,frames=frames,group=group,**kw))

def caption(clock, words):
    return dict(clock=clock,caption=words)

shot('0001-empty.png',30,'The drawing board')
shot('0002-outer-bench',20,'The drawing board',**caption('15:08–15:12','Drawn to Scale'))
shot('0003-atelier-walnut-figure.png',33,'The drawing board',**caption('15:08–15:12','Drawn to Scale'))
shot('0004-unprinted.png',22,'The drawing board',**caption('15:08–15:12','Drawn to Scale'))
shot('0005-working-drawing.png',48,'The drawing board',**caption('15:08–15:12','Drawn to Scale'))
for n in range(6,12):
    shot(f'{n:04d}-pavilion',24,'Building the miniature',**caption('15:13','The pavilion model'))
shot('0011-pavilion-finished.png',36,'Building the miniature',dissolve=7,
     **caption('15:13','The pavilion model'))
shot('0012-through-window.png',24,'The window and the lake')
shot('0013-through-window.png',36,'The window and the lake')
for n in range(14,19):
    shot(f'{n:04d}-case-framed',30,'The case and the enamel',**caption('15:15','The spring case'))
shot('0018-case-framed-polished.png',42,'The case and the enamel',dissolve=7)
shot('0019-paper-rolls.png',30,'The desk in use')
shot('0020-graphite.png',24,'The desk in use')
shot('0021-plain-strip.png',30,'Printing the spring steel')
shot('0022-printed-strip.png',54,'Printing the spring steel',push=[1,1.025])
shot('0023-punched-eye.png',42,'Threading the eye')
shot('0024-engaged-eye.png',51,'Threading the eye')
shot('0025-two-legs.png',51,'The jointed dividers',push=[1,1.035],focus=[.47,.38])
shot('0026-friction-wheel.png',45,'The jointed dividers')
shot('0027-first-release',120,'The original recorded spring',
     wave=dict(first_frame=151,wav='audio/sources/467207-thunderquads.mp3',
               take=[10.750,12.13],source_offset=11.51975-(208/30+.003),
               label='Original tape recording'))
shot('0028-seat-detail.png',42,'The original recorded spring')
shot('0029-bench-corner.png',25,'Paper and walnut')
shot('0030-bench-corner.png',30,'Paper and walnut')
shot('0030-downhill-view.png',22,'Bringing the lake into sight',**caption('15:18–15:19','Through the studio window'))
shot('0031-downhill-view.png',30,'Bringing the lake into sight',**caption('15:18–15:19','Through the studio window'))
shot('0032-downhill-view.png',21,'Bringing the lake into sight',**caption('15:18–15:19','Through the studio window'))
shot('0033-downhill-view.png',36,'Bringing the lake into sight',**caption('15:18–15:19','Through the studio window'))
shot('0034-seat-detail.png',24,'The end stop and worn enamel')
shot('0035-seat-detail.png',36,'The end stop and worn enamel')
shot('0035-window-light.png',42,'Two kinds of daylight',**caption('15:20','First light'))
shot('0036-window-light.png',84,'Two kinds of daylight',**caption('15:20','Low western light'))

def write(plan_name, movie, selected=rows, transfer=None):
    target=ROOT/'timelapse'
    edition=dict(output=movie,shots=selected)
    if transfer:
        edition['transfer']=transfer
    (target/f'{plan_name}.json').write_text(json.dumps(edition,indent=2)+'\n')
    frames=0
    sections=[]
    for row in selected:
        if not sections or sections[-1][0]!=row['group']:
            sections.append([row['group'],frames,frames])
        frames+=row['frames']
        sections[-1][2]=frames
    lines=['# Picture cues','',f'{frames} frames, {frames/30:.2f} seconds at thirty frames per second.','']
    for name,first,end in sections:
        lines.append(f'- {first/30:.2f}–{end/30:.2f} seconds · {name}.')
    (target/f'{plan_name}-cues.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines))

if __name__=='__main__':
    write('workcut-01','timelapse/workcut-01.mp4')
