#!/usr/bin/env python3
"""Check one station's field cache, decoded camera movement, phone sheets and spray against the plastic.

python3 tools/check_field_station.py cache/sandf_0_f8.npz --out CHECK_DIR \
    --view wide 16x9 WIDE.mp4 STATION.blend --view tall 9x16 TALL.mp4 STATION.blend

A view can be a station clip or the complete loop, including a 15 fps rough
containing every second source frame. A patch selects a different bake for an
inclusive interval of local source frames. Exit 2 preserves checks with warnings.
Use --scene BAKE without --view to check the geometry before any frames exist.
For a turned bake set LOOP_THETA_DEG to the NPZ's nesting angle in degrees.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np

TOOLS = Path(__file__).resolve().parent


def run(command, log, accepted=(0,)):
    with log.open('w') as output:
        result = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT)
    if result.returncode not in accepted:
        raise RuntimeError(f'{command[0]} returned {result.returncode}. See {log}')


def islands(frame):
    height = round(480*frame.shape[0]/frame.shape[1])
    image = cv2.resize(frame, (480,height), interpolation=cv2.INTER_AREA)
    b, g, r = image.transpose(2,0,1).astype(np.float32)
    cyan = (g>45)&(r<.83*g)&(b<1.1*g)&(b>.5*g)
    ring = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27,27))
    shell = cv2.morphologyEx(cyan.astype(np.uint8), cv2.MORPH_CLOSE, ring).astype(bool)
    surrounded = cv2.boxFilter(cyan.astype(np.float32), -1, (21,21))>.65
    warm = shell & surrounded & (r>.88*g) & (r>100) & (r>.9*b)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(warm.astype(np.uint8))
    candidates = []
    for i in range(1,count):
        x, y, w, h, area = stats[i].tolist()
        if 2<=area<=180 and max(w,h)<=25:
            yy, xx = np.where(labels[y:y+h,x:x+w]==i)
            points = [[x+int(xx[j]),y+int(yy[j])] for j in np.linspace(0,area-1,min(10,area),dtype=int)]
            candidates.append(dict(box=[x,y,w,h], area=area, points=points))
    return candidates


def view_check(view, patches, event, cache, seconds, folder):
    label, shape, movie_path, scene_path = view
    movie = Path(movie_path).resolve(strict=True)
    scene = Path(scene_path).resolve(strict=True)
    folder.mkdir(parents=True, exist_ok=True)
    capture = cv2.VideoCapture(str(movie))
    source_fps = int(event['fps'])
    fps = round(capture.get(cv2.CAP_PROP_FPS))
    station = int(event['station'])
    segment = seconds*fps
    count = round(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    width, height = (capture.get(i) for i in (cv2.CAP_PROP_FRAME_WIDTH,cv2.CAP_PROP_FRAME_HEIGHT))
    if (fps<1 or source_fps%fps or abs(capture.get(cv2.CAP_PROP_FPS)-fps)>.0001
            or (shape=='16x9')!=(width>height) or count<segment or count%segment):
        raise ValueError(f'{movie} has an unexpected aspect, duration or frame rate')
    stride = source_fps//fps
    start = 0 if count==segment else station*segment
    if start+segment>count:
        raise ValueError(f'{movie} does not contain station {station}')
    rates = np.asarray(event['pour']['volume_per_frame'])
    arriving = np.flatnonzero(rates>rates.max()*.0005)
    fill_start = int(event['frame0']+arriving[0])-8 if len(arriving) else seconds*source_fps
    first_release = min((x['t0'] for x in event['trickles']), default=0.)*source_fps
    strike_end = max((s['f1'] for s in event['strokes'] if s['name']=='level'), default=seconds*source_fps-1)
    packets = {scene: []}
    for _, _, patch in patches:
        packets.setdefault(patch, [])
    capture.set(cv2.CAP_PROP_POS_FRAMES, start)
    try:
        for encoded in range(segment):
            ok, image = capture.read()
            if not ok:
                raise ValueError(f'Unreadable frame {start+encoded} in {movie}')
            frame = encoded*stride
            early = frame<first_release
            if not early and not fill_start<=frame<=strike_end:
                continue
            found = islands(image)
            if found:
                bake = next((p for lo,hi,p in patches if lo<=frame<=hi), scene)
                packets[bake].append(dict(frame=frame, mold='mold_L0' if early else 'mold_L1',
                                          phase='before release' if early else 'fill', islands=found))
    finally:
        capture.release()
    evidence = []
    for i, (bake, rows) in enumerate(packets.items()):
        path = folder/f'ray-candidates-{i}.json'
        path.write_text(json.dumps(rows)+'\n')
        result = folder/f'ray-hits-{i}.json'
        run(['blender','-b',bake,'-t','2','--python-exit-code','1','-P',TOOLS/'field_pixel_rays.py','--',
             shape,path,result,'--cache',cache.absolute()], folder/f'rays-{i}.log')
        evidence.extend(json.loads(result.read_text()))
    camera_file = folder/'camera.json'
    run([sys.executable,TOOLS/'camnum.py',movie,'--station-seconds',str(seconds),'--json',camera_file,
         '--csv',folder/'camera.csv',*(['--wrap'] if count>segment else [])],folder/'camera.log')
    camera = json.loads(camera_file.read_text())['summary'][f'station {start//segment}']
    for i in range(seconds):
        run([sys.executable,TOOLS/'phone_sheet.py',movie,str(start//fps+i),'--w','480','--columns','5',
             '--out',folder/f'second-{i}.png'],folder/f'second-{i}.log')
    return dict(view=label, movie=str(movie), first_file_frame=start, station_frames=segment,
                decoded_fps=fps, source_frame_stride=stride,
                edge_px_960={k:camera[k] for k in ('mean_px','p95_px','max_px','reversals')},
                candidate_frames=sum(map(len,packets.values())), confirmed_spray_islands=len(evidence),
                suspect_pixels=[row for row in evidence if row['issue']],
                geometry_sources=[str(bake) for bake in packets])


def drawn_fill(views, patches, cache, frames, out, curtain):
    """Measure a bake once, then select the actual geometry used for each frame."""
    by_view = {}
    ranges = {}
    for label, _, _, original in views:
        frame_scenes = [Path(original).resolve(strict=True)]*frames
        for lo, hi, bake in patches[label]:
            frame_scenes[lo:hi+1] = [bake]*(hi-lo+1)
        by_view[label] = frame_scenes
        for frame, bake in enumerate(frame_scenes):
            first, last = ranges.get(bake, (frame,frame))
            ranges[bake] = min(frame,first), max(frame,last)
    results = {}
    for i, (scene, (first,last)) in enumerate(ranges.items()):
        folder = out/f'fill-{i}'
        command = [sys.executable,TOOLS/'check_field_fill.py',cache,scene,folder,'--retimed',
                   '--from-frame',str(first),'--to-frame',str(last)]
        if curtain:
            command.extend(['--curtain-sidecar',curtain])
        run(command,out/f'fill-{i}.log')
        rows = json.loads((folder/'drawn-field.json').read_text())['frames']
        results[scene] = {row['frame']:row for row in rows}
    verdicts = {}
    for label, scenes in by_view.items():
        rows = [results[bake][f] for f,bake in enumerate(scenes)]
        nonempty = [row for row in rows if row['drawn_pct']>1.e-8]
        closest = max(nonempty,key=lambda row:row['gap_to_landed_loose_pts']) if nonempty else None
        verdicts[label] = dict(frames=len(rows), nonempty=len(nonempty),
                               worst_frame=closest['frame'] if closest else None,
                               margin_cast_points=-closest['gap_to_landed_loose_pts'] if closest else None,
                               lead_frames=[r['frame'] for r in rows if r['gap_to_landed_loose_pts']>1.e-5])
    return verdicts


def main():
    parser = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('cache',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--view',nargs=4,action='append',default=[],metavar=('NAME','SHAPE','MP4','BLEND'))
    parser.add_argument('--scene',type=Path,help='run both cameras against the baked cup and pocket without rendering')
    parser.add_argument('--patch',nargs=4,action='append',default=[],metavar=('NAME','FIRST','LAST','BLEND'))
    parser.add_argument('--station-seconds',type=int,default=8)
    parser.add_argument('--spray-radius',type=float,default=0.,help='drawn trickle radius for the raw field check')
    parser.add_argument('--rail-height',type=float,help='physical rail height for a historical bake')
    parser.add_argument('--crumble-spec',type=Path,help='published one-source sculpture-loss spec')
    parser.add_argument('--drawn-fill',action='store_true',help='integrate the actual baked fill on each frame against landed sand')
    parser.add_argument('--curtain-sidecar',type=Path,help='optional per-point rim crossings for the drawn fill report')
    parser.add_argument('--half-shutter',type=float,default=.2,help='half width of the centered shutter in frames')
    args = parser.parse_args()
    if not args.view and not args.scene:
        parser.error('Supply --scene or at least one --view.')
    event = json.loads(args.cache.with_name(args.cache.stem+'_events.json').read_text())
    views = [v[0] for v in args.view]
    if len(set(views))!=len(views) or any(not s or Path(s).name!=s or s in ('.','..') for s in views):
        parser.error('Use distinct single-directory view names.')
    if args.station_seconds<1 or args.spray_radius<0 or any(v[1] not in ('16x9','9x16') for v in args.view):
        parser.error('Check the duration, spray radius and view shapes.')
    patches = {v:[] for v in views}
    for label, first, last, path in args.patch:
        lo,hi = int(first),int(last)
        if label not in patches or not 0<=lo<=hi<args.station_seconds*event['fps']:
            parser.error('A patch must name a view and an inclusive station-local frame range.')
        if any(lo<=b and a<=hi for a,b,_ in patches[label]):
            parser.error('Scene patches overlap.')
        patches[label].append((lo,hi,Path(path).resolve(strict=True)))
    out = args.out
    out.mkdir(parents=True,exist_ok=True)
    rail = [] if args.rail_height is None else ['--rail-height',str(args.rail_height)]
    contract = [] if args.crumble_spec is None else ['--crumble-spec',args.crumble_spec]
    sidecar = [] if args.curtain_sidecar is None else ['--curtain-sidecar',args.curtain_sidecar]
    run([sys.executable,TOOLS/'check_field.py',args.cache,'--funnel','--spray-radius',str(args.spray_radius),
         '--json',out/'field.json','--half-shutter',str(args.half_shutter),*rail,*contract,*sidecar],out/'field.log',accepted=(0,2))
    warnings = json.loads((out/'field.json').read_text())['warnings']
    reports = [view_check(view,patches[view[0]],event,args.cache,args.station_seconds,out/view[0]) for view in args.view]
    summary = dict(station=event['station'], cache=str(args.cache), field_warnings=warnings, views=reports)
    geometry_warning = False
    geometry_views = list(args.view)
    if args.scene:
        shutter = out/'shutter.json'
        run([sys.executable,TOOLS/'check_curtain_shutter.py',args.cache,shutter,'--half-shutter',str(args.half_shutter)],out/'shutter.log')
        trace = json.loads(shutter.read_text())
        summary['shutter_after_launch'] = trace
        ray_report = out/'scene-rays.json'
        run(['blender','-b',args.scene,'-t','2','--python-exit-code','1','-P',TOOLS/'field_scene_rays.py',
             '--',args.cache,ray_report,*sidecar,'--exposure-offsets',str(-args.half_shutter),'0',str(args.half_shutter),
             '--field-report',out/'field.json','--shutter-report',shutter],out/'scene-rays.log',accepted=(0,2))
        geometry = json.loads(ray_report.read_text())
        totals = geometry['totals']
        summary['baked_camera_rays'] = totals
        crossings = geometry['baked_crossings']
        summary['baked_crossings'] = crossings
        geometry_warning = trace['floor_hits'] or bool(crossings and crossings['outside_baked_aperture']) or any(v[k] for v in totals.values() for k in ('lip_buried','plastic_buried','exterior_overlay'))
        early = out/'before-release.json'
        run(['blender','-b',args.scene,'-t','2','--python-exit-code','1','-P',TOOLS/'field_scene_rays.py',
             '--',args.cache,early,'--before-release'],out/'before-release.log',accepted=(0,2))
        early_hits = {shape:v['early_mold_speck'] for shape,v in json.loads(early.read_text())['totals'].items()}
        summary['pre_release_mold_pixels'] = early_hits
        geometry_warning = geometry_warning or any(early_hits.values())
        if args.crumble_spec:
            run(['blender','-b',args.scene,'-t','2','--python-exit-code','1','-P',TOOLS/'check_crumble.py',
                 '--',args.crumble_spec,out/'crumble.json','--field',args.cache],out/'crumble.log')
            summary['crumble'] = json.loads((out/'crumble.json').read_text())['actual']
            run([sys.executable,TOOLS/'check_crumble_path.py',args.cache,args.crumble_spec,
                 '--out',out/'stream.json'],out/'stream.log')
            summary['stream_centroid_offset'] = json.loads((out/'stream.json').read_text())['centroid_offset']
            spec = json.loads(args.crumble_spec.read_text())
            if isinstance(spec.get('source'), dict) and spec['source'].get('z_range') is not None:
                birth_mesh = out/'birth-mesh.json'
                run(['blender','-b',args.scene,'-t','2','--python-exit-code','1','-P',TOOLS/'check_stream_birth_mesh.py',
                     '--',args.crumble_spec,birth_mesh],out/'birth-mesh.log')
                summary['first_visible_specks_on_upper_break'] = json.loads(birth_mesh.read_text())
        geometry_views.append(('_unrendered_scene',None,None,args.scene))
        patches['_unrendered_scene'] = []
    fill_warning = False
    if args.drawn_fill:
        fill = drawn_fill(geometry_views,patches,args.cache,args.station_seconds*event['fps'],out,args.curtain_sidecar)
        summary['drawn_fill'] = fill
        fill_warning = any(row['lead_frames'] for row in fill.values())
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(out/'summary.json', flush=True)
    return 2 if warnings or geometry_warning or fill_warning or any(r['suspect_pixels'] for r in reports) else 0


if __name__=='__main__':
    sys.exit(main())
