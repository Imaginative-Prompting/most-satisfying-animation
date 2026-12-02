"""Audit the actual encoded and rendered masters of one production frame rate."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

from ledger import ROOT
from production import SHAPES


HERE=Path(__file__).resolve().parent


def record(command,path):
    with path.open('w') as output:
        subprocess.run([str(x) for x in command],stdout=output,stderr=subprocess.STDOUT,check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',type=Path,required=True);p.add_argument('--fps',type=int,choices=(30,60),required=True)
    p.add_argument('--shape',choices=('landscape','portrait'),help='review one staged camera before its companion arrives')
    p.add_argument('--wav',type=Path,default=ROOT/'loop.wav');p.add_argument('--masters',type=Path)
    a=p.parse_args();work=a.work.resolve();meta=json.loads((work/'production.json').read_text());fps=a.fps
    masters=a.masters or work/f'master-{fps}p';out=work/f'qc-{fps}p';out.mkdir(parents=True,exist_ok=True)
    source=Path(meta['pinned']);patches=work/'stability-patches.json';wav=a.wav.resolve()
    if not patches.exists() or json.loads(patches.read_text())['source']!=str(source):
        record(['blender','-b','--factory-startup','-noaudio',source,'--python-exit-code','7','-P',HERE/'stability_patches.py','--','--out',patches],work/'stability-patches.log')
    files=[masters/f'loop-{aspect}.mp4' for _,aspect in SHAPES]
    for (shape,aspect),movie in zip(SHAPES,files):
        if a.shape and a.shape!=shape:continue
        target=out/shape;target.mkdir(exist_ok=True);plates=work/shape;stride=60//fps
        count=12*fps;hit=1+208*fps//30
        record([sys.executable,HERE/'verify.py',movie,'--wav',wav,'--frames',count,'--payoff',hit,'--source',plates,
                '--source-stride',stride,'--out',target,'--closure',plates/'frame-0001.png',plates/'frame-0721.png'],target/'verify.log')
        record([sys.executable,HERE/'motion_at_seam.py',movie,'--out',target/'seam-motion.json'],target/'motion.log')
        record([sys.executable,HERE/'temporal_stability.py',patches,'--shape',shape,'--source',plates,'--movie',movie,
                '--fps',fps,'--source-stride',stride,'--out',target],target/'stability.log')
    if a.shape:
        print(f'Checked the individual {a.shape} movie in {out/a.shape}');sys.exit(0)
    record([sys.executable,ROOT/'audio'/'check_motion.py','--seam-source-seconds','8.583333333',*files],out/'sound-motion.json')
    pair_report=masters/'pair-qc.json'
    record([sys.executable,HERE/'pair_check.py',*files,wav,'--fps',fps,'--frames',12*fps,'--out',pair_report],out/'pair.log')
    shutil.copyfile(pair_report,out/'pair-qc.json')
    print(f'Source, encoded picture, audio and geometry QA for {fps} fps written to {out}')
