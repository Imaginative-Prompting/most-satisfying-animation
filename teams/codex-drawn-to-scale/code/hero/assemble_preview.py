"""Join unchanged full-round proxy images to the tested camera revision at their source times."""
from pathlib import Path
import argparse
import os
from PIL import Image

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--clearance',action='store_true',help='substitute the final free-point lift')
parser.add_argument('--fold',action='store_true',help='keep the point lifted until the dividers fold')
args=parser.parse_args()
for shape in ('landscape','portrait'):
    source=root/'pipeline/renders'
    version='folded-preview' if args.fold else ('cleared-preview' if args.clearance else 'approved-preview')
    out=source/f'{version}-{shape}'
    files=[]
    for frame in range(1,361):
        family='partial-proxy' if 143<=frame<=243 else 'final-proxy'
        if (args.clearance or args.fold) and 183<=frame<=234:
            family='clearance-proxy'
        if args.fold and 215<=frame<=290:
            family='fold-proxy'
        filename=f'frame-{frame:04d}.png'
        path=source/f'{family}-{shape}'/filename
        if not path.is_file():
            raise SystemExit(f'Waiting for {path}')
        files.append(path)
    out.mkdir(exist_ok=True)
    for path in files:
        with Image.open(path) as im:im.verify()
        dest=out/path.name
        if not dest.exists():os.link(path,dest)
        elif not os.path.samefile(path,dest):raise ValueError(f'Unexpected prior image at {dest}')
    print(shape,len(files),out)
