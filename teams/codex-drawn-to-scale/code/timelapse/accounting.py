"""Read actual local queue completions and count frames in their manifests."""
from pathlib import Path
import json
import re
import subprocess

HERE=Path(__file__).resolve().parent
QUEUE=Path('gpu.py')
JOBS={
    'empty-file reopen and first plate':'empty-plate',
    'saved atelier camera and wood inspection':'atelier-first',
    'workbench orbit timing':'bench-survey',
    'first sheets and registered drawing':'drawing-plates',
    'pavilion working orbit and material plate':'pavilion-plates',
    'encode ten second proof':'test-cut',
    'window and five case-making stages':'room-and-case',
    'reframe case silhouette':'case-reframe',
    'stationery and blade print':'stationery-and-strip',
    'real hook and matching divider detail':'eye-and-dividers',
    'EEVEE motion benchmark':'action-test',
    'recorded spring return with true motion':'release-study',
    'timber and lowered lakeshore comparison':'landscape-repair',
    'reworked throat and two window lights':'finish-and-light',
    'edit first complete assembly':'workcut-01',
    'check the corrected witness in a matched lens':'witness-repair',
    'two contact lights and macro camera':'camera-and-shore',
    'confirm vellum clears the raised sheet':'vellum-confirmation',
    'outside the set camera guide test':'camera-survey',
    'daylight lens survey angle corrections':'camera-survey-views',
    'fit all three real cameras to working view':'camera-survey-fit',
    'moving survey of actual lens positions':'camera-survey-motion',
    'inspect cut hardware and moored boathouse':'last-macros',
    'two true ratios on the moving camera test':'two-format-travel',
    'polished instrument study':'finished-study',
    'edit second workprint through finish study':'workcut-02',
    'outside the sash and inside its shadow':'garden-light',
    'true twenty-centimetre plan reading':'scale-verification',
    'compare the case reading at full register':'corrected-scale',
    'prove the point tows the opening tape':'pull-study',
    'the red twenty actually arrives at the mouth':'reading-story',
    'final camera seam a':'final-seam-a',
    'final camera seam b':'final-seam-b',
    'final camera seam c':'final-seam-c',
    'encode voice-timed camera and calibration film':'workcut-03',
    'verify the signed twenty in both actual cameras':'signed-witnesses',
    'signed camera seam a':'signed-seam-a',
    'signed camera seam b':'signed-seam-b',
    'signed camera seam c':'signed-seam-c',
    'before the raised point at the silver guide':'free-tip-before',
    'compare daylight after raising the free point':'free-tip-after',
    'encode signed eighty seven point eight second film':'final-cut',
}

def report():
    log=subprocess.check_output(['python3',str(QUEUE),'log','10000'],text=True)
    rows=['| Queue ended | Job | Blender frames | Edited frames | Held seconds |',
          '| --- | --- | ---: | ---: | ---: |']
    totals=[0,0,0]
    for line in log.splitlines():
        m=re.match(r'(\d\d:\d\d:\d\d) end who=os2-r4-codex label=timelapse (.+?) kind=\w+ rc=(\d+) took_s=(\d+)',line)
        if not m: continue
        when,name,exit_code,seconds=m.groups()
        if name not in JOBS:
            rows.append(f'| {when} | {name} | ? | ? | {seconds} |')
            totals[2]+=int(seconds)
            continue
        data=json.loads((HERE/(JOBS[name]+'.json')).read_text())
        if isinstance(data,list):
            made,edited=sum(row.get('count',1) for row in data),0
        else:
            made,edited=0,sum(row['frames'] for row in data['shots'])
        if exit_code!='0':
            raise RuntimeError(f'A failed render needs an actual output count: {name}')
        rows.append(f'| {when} | {name} | {made} | {edited} | {seconds} |')
        totals[0]+=made; totals[1]+=edited; totals[2]+=int(seconds)
    rows.append(f'| **Total** | | **{totals[0]}** | **{totals[1]}** | **{totals[2]}** |')
    return '\n'.join(rows)

if __name__=='__main__':
    txt=report()
    (HERE/'render-accounting.md').write_text('# Timelapse queue accounting\n\n'+txt+'\n')
    print(txt)
