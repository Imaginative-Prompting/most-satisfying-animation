"""Capture the current Blender scene as it stands. Call once a real change exists."""
from datetime import datetime
from pathlib import Path
import fcntl
import re
import bpy

HERE = Path(__file__).resolve().parent

def save_step(slug, description):
    """Save an independently openable numbered copy, leaving the working file active."""
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        raise ValueError('Use a short lowercase hyphenated stage name')
    if not description.strip() or '\n' in description:
        raise ValueError('Write one line describing the change')
    folder = HERE / 'steps'
    folder.mkdir(exist_ok=True)
    with (HERE / '.capture.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = sorted(folder.glob('[0-9][0-9][0-9][0-9]-*.blend'))
        existing = next((p for p in previous if p.stem[5:] == slug), None)
        if existing:
            print('CAPTURE PREVIOUSLY SAVED', existing)
            return existing
        number = int(previous[-1].name[:4]) + 1 if previous else 1
        target = folder / f'{number:04d}-{slug}.blend'
        when = datetime.now().astimezone().strftime('%H:%M:%S %Z')
        result = bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True, compress=True, relative_remap=True)
        if 'FINISHED' not in result or not target.is_file():
            raise RuntimeError(f'Could not save stage {target}')
        log = HERE / 'steps.md'
        with log.open('a') as stream:
            if stream.tell() == 0:
                stream.write('# Blender snapshots\n\nAll times are local to the studio on November 24, 2026. Each file was saved when the listed change existed.\n\n')
            stream.write(f'- {when} · [{target.name}](steps/{target.name}) · {description.strip()}\n')
        print('CAPTURE SAVED', target, flush=True)
        return target
