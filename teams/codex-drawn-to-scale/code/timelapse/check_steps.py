"""Open the genuine saved steps without rendering and audit their external media."""
import fcntl
import hashlib
import json
from pathlib import Path
import re
import bpy

ROOT = Path(__file__).resolve().parents[1]
folder = ROOT / 'timelapse'
target = folder / 'independent-check.json'
previous = {row['file']: row for row in json.loads(target.read_text())} if target.is_file() else {}
with (folder / '.capture.lock').open('a+') as lock:
    fcntl.flock(lock, fcntl.LOCK_SH)
    paths = sorted((folder / 'steps').glob('*.blend'))
    entries = re.findall(
        r'^- (\d\d:\d\d:\d\d) [A-Z]+ · \[([^\]]+)\]\(steps/([^\)]+)\) · (.+)$',
        (folder / 'steps.md').read_text(), flags=re.MULTILINE)
names = [path.name for path in paths]
if names != [row[1] for row in entries] or names != [row[2] for row in entries]:
    raise ValueError('The numbered Blender files and the working notes disagree')
if not set(previous).issubset(names):
    raise ValueError('A previously verified step is missing')
times = [row[0] for row in entries]
if times != sorted(times) or [int(name[:4]) for name in names] != list(range(1, len(names)+1)):
    raise ValueError('The recorded times or file numbers are out of sequence')
checks = []
for path, when in zip(paths, times):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    recorded = previous.get(path.name, {}).get('sha256')
    if recorded and recorded != digest:
        raise ValueError(f'A previously verified snapshot has changed: {path.name}')
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    issues = []
    packed = 0
    local = 0
    resources = list(bpy.data.images) + list(bpy.data.sounds) + list(bpy.data.fonts)
    for data in resources:
        if data.name == 'Bfont Regular' or getattr(data, 'is_builtin', False):
            continue
        source = getattr(data, 'source', 'FILE')
        if source not in {'FILE','MOVIE','SEQUENCE','TILED'}:
            continue
        f = getattr(data,'filepath','')
        if not f or f == '<builtin>':
            continue
        if getattr(data,'packed_file',None) is not None:
            packed += 1
            continue
        resolved = Path(bpy.path.abspath(f, library=data.library)).resolve()
        if resolved.is_file() and resolved.is_relative_to(ROOT):
            local += 1
        else:
            issues.append(f'{data.name}: {resolved}')
    for library in bpy.data.libraries:
        file=Path(bpy.path.abspath(library.filepath)).resolve()
        if not file.is_file() or not file.is_relative_to(ROOT):
            issues.append(f'{library.name}: {file}')
    checks.append(dict(file=path.name,studio_time=when,sha256=digest,objects=len(scene.objects),cameras=sum(o.type=='CAMERA' for o in scene.objects),
                       packed_media=packed,entry_relative_media=local,issues=issues))
bad=[(row['file'],row['issues']) for row in checks if row['issues']]
print(f'STEP AUDIT {len(checks)} opened, {len(bad)} with missing or external-only media', flush=True)
for item in bad: print(item,flush=True)
if bad:
    raise ValueError('A saved file requires missing media or an external dependency')
temp=target.with_suffix('.writing')
temp.write_text(json.dumps(checks,indent=2)+'\n')
temp.replace(target)
