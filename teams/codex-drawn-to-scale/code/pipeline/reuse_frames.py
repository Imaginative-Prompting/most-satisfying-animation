"""Link verified native frames into a new version whose shutter-time proof passed."""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace

from production import build_manifest
from render import digest,frame_complete


def migrate(old,new,scene,report_path,shape):
    proof=json.loads(report_path.read_text());previous=json.loads((old/'production.json').read_text())
    if not proof.get('complete') or proof['changed_static'] or proof['mismatch_times'] or not proof['frame1_scene_hash_equal']:
        raise ValueError('The full static, curve and shutter-time comparison must pass before migration')
    if proof['original_sha']!=previous['blend_sha256'] or digest(Path(previous['pinned']))!=proof['original_sha']:
        raise ValueError('The old production differs from the scene evaluated in the reuse proof')
    if proof['revised_sha']!=digest(scene):raise ValueError('The new scene differs from the exact scene in the reuse proof')
    if new.resolve()==old.resolve():raise ValueError('The new production must use its own manifest directory')
    new.mkdir(parents=True,exist_ok=True)
    args=SimpleNamespace(action='odd',blend=scene,samples=previous['samples'],shutter=previous['shutter'],wide_camera=previous['cameras']['landscape'],tall_camera=previous['cameras']['portrait'])
    current=build_manifest(new,args);source=old/shape;target=new/shape;target.mkdir(exist_ok=True)
    old_settings=json.loads((source/'render-settings.json').read_text())
    if old_settings['blend_sha256']!=previous['blend_sha256'] or old_settings['camera']!=previous['cameras'][shape]:raise ValueError('Source plate manifest does not match the prior production')
    options=dict(old_settings,blend=current['pinned'],blend_sha256=current['blend_sha256'])
    setting_file=target/'render-settings.json'
    if setting_file.exists() and json.loads(setting_file.read_text())!=options:raise ValueError('Destination already contains other render settings')
    setting_file.write_text(json.dumps(options,indent=2)+'\n');size=tuple(v*options['scale']//100 for v in options['size'])
    old_times={row['frame']:row for row in (json.loads(s) for s in (source/'frame-times.jsonl').read_text().splitlines())}
    reused=[]
    for n in proof['equivalent_odd_frames']:
        src=source/f'frame-{n:04}.png';dst=target/src.name
        if not src.exists():continue
        if not frame_complete(src,size) or n not in old_times:raise ValueError(f'Original complete-frame proof missing for {src}')
        sha=digest(src)
        if dst.exists():
            if digest(dst)!=sha:raise ValueError(f'Destination differs for {dst}')
        else:os.link(src,dst)
        reused.append({'output':n,'source_frame':old_times[n]['source_frame'],'original_job':old_times[n]['job'],'sha256':sha,'original':str(src.resolve())})
    result={'source_work':str(old.resolve()),'destination_work':str(new.resolve()),'proof':str(report_path.resolve()),'proof_sha256':digest(report_path),
            'source_scene_sha256':proof['original_sha'],'revised_scene_sha256':proof['revised_sha'],'shape':shape,'count_including_witness':len(reused),'frames':reused}
    (target/'reused-frames.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--old',required=True,type=Path);p.add_argument('--new',required=True,type=Path)
    p.add_argument('--scene',required=True,type=Path);p.add_argument('--proof',required=True,type=Path);p.add_argument('--shape',choices=('landscape','portrait'),required=True)
    a=p.parse_args();result=migrate(a.old.resolve(),a.new.resolve(),a.scene.resolve(),a.proof.resolve(),a.shape);print('Reused',result['count_including_witness'],'native frames including any closing witness')
