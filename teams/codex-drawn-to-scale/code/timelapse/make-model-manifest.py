"""Build the continuous editorial orbit around the snapshots of the scale model."""
import json
import math
from pathlib import Path

root = Path(__file__).resolve().parents[1]
rows = []
files = sorted((root / 'timelapse/steps').glob('*.blend'))
for number in range(6,12):
    stage = next(p for p in files if p.name.startswith(f'{number:04d}-'))
    yaw = math.radians((number-6)*2.6)
    ox, oy = -4.5,-10
    offset = [ox*math.cos(yaw)-oy*math.sin(yaw),ox*math.sin(yaw)+oy*math.cos(yaw),5.5]
    row = dict(stage=str(stage.relative_to(root)),out=f'timelapse/plates/{number:04d}-pavilion',
               mode='color',target=[-2.15,3.0,0.58],offset=offset,width=5.6,arc=2.6,count=24)
    rows.append(row)
    if number == 11:
        row = dict(row,out='timelapse/plates/0011-pavilion-finished.png',mode='shot',samples=28)
        del row['count']
        rows.append(row)
(root / 'timelapse/pavilion-plates.json').write_text(json.dumps(rows,indent=2))
