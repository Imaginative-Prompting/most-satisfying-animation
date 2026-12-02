"""Time the documentary pictures to the spoken draft and its two silent margins."""
from copy import deepcopy
from pathlib import Path
import runpy

base = runpy.run_path(str(Path(__file__).with_name('extend-edit.py')))
selected=[]
P=base['P']
for raw in base['rows']:
    row=deepcopy(raw)
    source=row.get('source','')
    group=row['group']
    if source.endswith('0025-two-legs.png'):
        row['frames']=24
    if source.endswith('0026-friction-wheel.png'):
        row['frames']=14
        selected.append(row)
        selected.append(dict(source=P+'0027-first-draw',frames=58,group='The jointed dividers'))
        continue
    if group=='Opening the throat behind the blade':
        row['frames']=22
    if group=='Fitting the tracing over the sheet':
        row['frames']=36
    if group=='Trying one moving shot in both formats':
        row['frames']=62
        row['landscape']=dict(source=row['landscape'],stretch=True)
        row['portrait']=dict(source=row['portrait'],stretch=True)
        selected.append(row)
        break
    selected.append(row)


def add(source,frames,group,**kwargs):
    selected.append(dict(source=P+source,frames=frames,group=group,**kwargs))


def through(second):
    target=round(second*30)
    current=sum(row['frames'] for row in selected)
    if target<=current: raise ValueError((second,current))
    return target-current


add('0059-branch-outside.png',33,'The light outside the sash')
add('0059-shadow-on-bench.png',through(62+28/30),'The light outside the sash')
add('scale-oblique-before.png',through(65.4),'The first reading at full span',
    push=[1,1.03],focus=[.79,.55])
add('reading-first-macro.png',through(69+20/30),'The first reading at full span')
add('0067-red-twenty-arrives',86,'Registering the red twenty')
add('reading-registered-macro.png',58,'Registering the red twenty')
selected.append(dict(landscape=P+'0071-reading-wide.png',portrait=P+'0071-reading-upright.png',
                     frames=through(76+20/30),group='Holding both witness marks in both formats'))
tip_before=P+'0077-free-tip-before.png'
tip_after=P+'0079-free-tip-after.png'
tip_group='Lifting the free point clear of the silver guide'
def camera_crop(x0,y0,x1,y1):
    return [x0/1920,y0/1080,x1/1920,y1/1080]
selected.append(dict(source=tip_before,crop=camera_crop(945,352,1725,791),
                     frames=54,group=tip_group,clock='17:13',caption='The free point'))
matched=camera_crop(1032,282,1632,957)
selected.append(dict(left=dict(source=tip_before,crop=matched),right=dict(source=tip_after,crop=matched),
                     split=960,pair_captions=['Before','After the lift'],frames=90,group=tip_group))
for suffix,count in [('a',64),('b',63),('c',63)]:
    add('0074-seam-'+suffix,count,'The finished camera through the loop point')
assert sum(r['frames'] for r in selected)==2634
base['base']['write']('final-cut','timelapse-16x9.mp4',selected,transfer='bt709')
