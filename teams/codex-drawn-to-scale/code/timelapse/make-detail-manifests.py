"""Render matched material closeups and the true state sequence of the tool."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
stages=sorted((ROOT/'timelapse/steps').glob('*.blend'))

def plate(n, slug, target, offset, width, **kwargs):
    stage=next(p for p in stages if p.name.startswith(f'{n:04d}-'))
    return dict(stage=str(stage.relative_to(ROOT)),out=f'timelapse/plates/{n:04d}-{slug}.png',
                mode='shot', target=target, offset=offset, width=width, lens=kwargs.pop('lens',58),
                samples=kwargs.pop('samples',24), **kwargs)

stationery=[
 plate(19,'paper-rolls',[2.0,1.72,.23],[-2,-10,3.9],2.5,fstop=6),
 plate(20,'graphite',[-3.37,-1.70,.04],[-1.5,-6,7],2.95,fstop=7),
 plate(21,'plain-strip',[-.64,-.16,.11],[-1.2,-4,5.9],4.20,fstop=8),
 plate(22,'printed-strip',[-.64,-.16,.11],[-1.2,-4,5.9],4.20,fstop=8),
]
eye=[
 plate(23,'punched-eye',[-2.20,-.16,.125],[-.65,-1.2,.82],.83,lens=80,samples=36,fstop=8),
 plate(24,'engaged-eye',[-2.20,-.16,.125],[-.65,-1.2,.82],.83,lens=80,samples=36,fstop=8),
 plate(25,'two-legs',[-.62,-.16,.76],[-1.9,-8,3.1],4.55,lens=54,samples=26,fstop=8),
 plate(26,'friction-wheel',[-.78,-.287,1.41],[-3.3,-10,3.2],.97,lens=72,samples=36,fstop=8),
]
for name,group in [('stationery-and-strip',stationery),('eye-and-dividers',eye)]:
    (ROOT/f'timelapse/{name}.json').write_text(json.dumps(group,indent=2))
