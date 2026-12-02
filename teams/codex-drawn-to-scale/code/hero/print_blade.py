"""Original artwork for the enamelled steel strip. SVG uses millimetres directly."""
from pathlib import Path
import subprocess
import random

HERE=Path(__file__).resolve().parent
parts=['<svg xmlns="http://www.w3.org/2000/svg" width="4800" height="440" viewBox="0 0 240 22">','<defs><linearGradient id="lacquer" x1="0" y1="0" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop offset="0" stop-color="#b08a4e"/><stop offset=".035" stop-color="#dbab57"/><stop offset=".08" stop-color="#e7b34f"/><stop offset=".45" stop-color="#e6b14b"/><stop offset=".94" stop-color="#e4af4b"/><stop offset="1" stop-color="#bb975a"/></linearGradient></defs><rect width="240" height="22" fill="url(#lacquer)"/>',
       '<path d="M0,.4 H240 M0,21.6 H240" fill="none" stroke="#b08a4e" stroke-width=".3"/>']
rng=random.Random(4061)
for i in range(42):
    x=rng.uniform(0,233)
    y=rng.choice((rng.uniform(.45,1.55),rng.uniform(20.25,21.55)))
    length=rng.uniform(1.2,21)
    parts.append(f'<path d="M{x:.2f},{y:.2f} q{length*.4:.2f},.09 {length:.2f},.08" fill="none" stroke="#efe5c9" stroke-width=".065" stroke-opacity=".31"/>')
for mm in range(241):
    length=5.65 if mm%10==0 else (4.15 if mm%5==0 else 2.40)
    thick=.35 if mm%10==0 else (.25 if mm%5==0 else .18)
    parts.append(f'<path d="M{mm},.7 v{length:.2f} M{mm},21.4 v-{length*.72:.2f}" fill="none" stroke="#302f29" stroke-width="{thick}"/>')
for cm in range(1,24):
    x=cm*10
    if cm%10==0:
        parts.append(f'<rect x="{x-9.25}" y="6.8" width="8.9" height="7.7" rx=".7" fill="#914633"/>')
        col='#fbefd1'
    else: col='#272b29'
    parts.append(f'<text x="{x-4.80 if cm%10==0 else x-3.55}" y="13.24" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="6.85" font-weight="bold" fill="{col}">{cm}</text>')
parts.extend(['<text x="6.2" y="16.5" font-family="Arial" font-size="2.5" fill="#563f2a">cm</text>','</svg>'])
(HERE/'graduations.svg').write_text('\n'.join(parts))
subprocess.run(['rsvg-convert',str(HERE/'graduations.svg'),'-o',str(HERE/'graduations.png')],check=True)
