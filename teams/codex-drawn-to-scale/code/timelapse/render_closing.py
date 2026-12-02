"""Render the selected closing shot in short, independently queued parts."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
QUEUE = Path('gpu.py')


def render(label, manifest, minutes, stills=False):
    command = [sys.executable, str(QUEUE), 'run', '--who', 'os2-r4-codex',
               '--label', 'timelapse '+label, '--est', str(minutes)]
    if stills:
        command += ['--kind', 'stills']
    command += ['--', 'blender', '-b', '--factory-startup', '-noaudio', '--python-exit-code', '1',
                '-P', 'timelapse/render_stages.py', '--', 'timelapse/'+manifest+'.json']
    subprocess.run(command, cwd=ROOT, check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--signed', action='store_true')
    options = parser.parse_args()
    if options.signed:
        render('verify the signed twenty in both actual cameras', 'signed-witnesses', .35, stills=True)
    label = 'signed camera seam' if options.signed else 'final camera seam'
    manifest = 'signed-seam' if options.signed else 'final-seam'
    for suffix in 'abc':
        render(label+' '+suffix, manifest+'-'+suffix, .7)
