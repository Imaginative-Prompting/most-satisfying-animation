"""Encode and independently check the finished making-of before replacing its workprint."""
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from assemble import ROOT, FPS, display_filter
from check_closing_join import examine
from check_voice_cues import make_sheet
from rebuild_film import cut_sources, plate_catalogue, queued
from verify_edit import verify

HERE=Path(__file__).resolve().parent


def check_plates(edition,decode=False):
    catalogue=plate_catalogue()
    checksum=hashlib.sha256()
    count_checked=0
    for name in sorted(set(cut_sources(edition))):
        row=catalogue[name]
        path=ROOT/name
        count=row.get('count',1)
        if count==1:
            if not path.is_file(): raise FileNotFoundError(path)
            files=[path]
        else:
            files=sorted(path.glob('*.jpg'))
            if [p.name for p in files]!=[f'{i:04d}.jpg' for i in range(count)]:
                raise ValueError(f'Incomplete Blender sequence {name}')
        if decode:
            size=tuple(row.get('size',(1920,1080)))
            for image_path in files:
                with Image.open(image_path) as image:
                    image.load()
                    if image.size!=size or image.mode!='RGB':
                        raise ValueError(f'Unexpected plate geometry or channel layout in {image_path}')
                checksum.update(str(image_path.relative_to(ROOT)).encode()+b'\0')
                checksum.update(hashlib.sha256(image_path.read_bytes()).digest())
        count_checked+=len(files)
    return dict(native_images=count_checked,decoded=decode,
                image_set_sha256=checksum.hexdigest() if decode else None)


def clearance_thumbnail(candidate,edition,target):
    start=0
    for row in edition['shots']:
        if 'After the lift' in row.get('pair_captions',[]):
            break
        start+=row['frames']
    else:
        raise ValueError('The free-tip comparison is absent from the signed cut')
    index=start+row['frames']//2
    vf=display_filter(edition['transfer'])+',scale=320:180:flags=lanczos'
    data=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-filter_threads','1',
        '-ss',f'{(index-.01)/FPS:.6f}','-i',str(candidate),'-frames:v','1','-vf',vf,
        '-c:v','png','-f','image2pipe','-'])
    with Image.open(BytesIO(data)) as image:
        if image.size!=(320,180):raise ValueError(image.size)
    target.write_bytes(data)
    return index


def publish(label):
    edition=json.loads((HERE/'final-cut.json').read_text())
    check_plates(edition)
    output=ROOT/edition['output']
    with tempfile.TemporaryDirectory(dir=HERE,prefix='.verified-') as tmp:
        work=Path(tmp)
        candidate=work/'candidate.mp4'
        spec=dict(edition,output=str(candidate.relative_to(ROOT)))
        plan=work/'cut.json'
        plan.write_text(json.dumps(spec,indent=2)+'\n')
        queued(label,[sys.executable,str(HERE/'assemble.py'),str(plan)],45)
        stream=verify(plan)
        seam=examine(spec)
        make_sheet(candidate,work/'cues.jpg')
        stream['clearance_thumbnail_frame']=clearance_thumbnail(candidate,edition,work/'gap.png')
        stream['sha256']=hashlib.sha256(candidate.read_bytes()).hexdigest()
        for record,name in [(stream,'stream.json'),(seam,'seam.json')]:
            record['file']=edition['output']
            (work/name).write_text(json.dumps(record,indent=2)+'\n')
        os.replace(candidate,output)
        os.replace(work/'stream.json',HERE/'final-verification.json')
        os.replace(work/'seam.json',HERE/'final-seam-verification.json')
        os.replace(work/'cues.jpg',HERE/'plates/voice-cue-proof.jpg')
        os.replace(work/'gap.png',HERE/'plates/free-tip-final-thumbnail.png')
    print(json.dumps(stream,indent=2),flush=True)
    print(json.dumps(seam,indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',default='encode signed eighty seven point eight second film')
    parser.add_argument('--check-inputs',action='store_true',help='Decode and fingerprint every selected Blender render')
    options=parser.parse_args()
    if options.check_inputs:
        result=check_plates(json.loads((HERE/'final-cut.json').read_text()),decode=True)
        print(json.dumps(result,indent=2))
    else:
        publish(options.label)
