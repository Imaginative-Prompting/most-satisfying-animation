"""Current longer edit through the hardware and travel-camera tests."""
from copy import deepcopy
from pathlib import Path
import runpy

base = runpy.run_path(str(Path(__file__).with_name('build-edit.py')))
rows = deepcopy(base['rows'])
P = 'timelapse/plates/'

# Bring the first recognizable tool forward while keeping every early build step.
for row in rows:
    src=row['source']
    if '-pavilion' in src and not src.endswith('.png'):
        row.update(frames=18,stretch=True)
    elif src.endswith('0011-pavilion-finished.png'):
        row['frames']=26
    elif 'through-window.png' in src:
        row['frames']=18
    elif src.endswith('-case-framed'):
        row.update(frames=25,stretch=True)
    elif src.endswith('0036-window-light.png'):
        row['frames']=47

def add(src,frames,group,**kw):
    rows.append(dict(source=P+src,frames=frames,group=group,**kw))

def compare(left,right,frames,group,labels,center=(.5,.5)):
    rows.append(dict(left=dict(source=P+left,center=center),right=dict(source=P+right,center=center),
                     split=960,pair_captions=labels,frames=frames,group=group))

add('0037-fixed-witness.png',21,'Placing the drawing points')
add('0038-unrolling-vellum.png',23,'Placing the drawing points')
compare('0024-engaged-eye.png','0040-registered-tip.png',114,'The missed mark, corrected',
        ['First placement','Point on the cross'],(.35,.5))
add('0041-hinged-eye.png',46,'Giving the eye a hinge',push=[1,1.035],focus=[.73,.45])
add('0042-cool-contact.png',30,'Choosing the window light',clock='15:25',caption='North window')
add('0043-warm-contact.png',34,'Choosing the window light',clock='15:25',caption='West window')
add('0043-moving-camera-survey',72,'Locating the cameras')
add('0043-close-camera.png',42,'Locating the cameras')
add('0046-wooded-shore.png',33,'Replacing the hillside study')
add('0048-blade-passage.png',37,'Opening the throat behind the blade')
compare('0038-unrolling-vellum.png','0049-vellum-clears-blueprint.png',55,'Fitting the tracing over the sheet',
        ['Paper intersection','Raised over the curl'],(.65,.5))
rows.append(dict(landscape=P+'0050-travel-wide',portrait=P+'0050-travel-tall',frames=84,
                 group='Trying one moving shot in both formats'))
add('0055-screw-slot.png',34,'Machining the set screws')
add('0057-boathouse-reflection.png',29,'The last changes to the room')
add('0058-finished-study.png',74,'The finished study',push=[1,1.025],focus=[.46,.53])

if __name__=='__main__':
    base['write']('workcut-02','timelapse/workcut-02.mp4',rows)
