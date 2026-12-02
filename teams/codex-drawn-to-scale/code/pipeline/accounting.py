"""Record final native pictures and actual queued time, including replaced renders."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import re
from pathlib import Path

from PIL import Image

from ledger import category, ledger, ROOT


def original_records(directory):
    records = []
    times = directory / 'frame-times.jsonl'
    if times.is_file():
        for row in times.read_text().splitlines():
            records.append(json.loads(row))
    return records


def tally(records, key):
    counts = Counter(
        'closing_witness' if row[key] == 721 else
        'odd' if row[key] % 2 else 'even' for row in records
    )
    return {group: counts[group] for group in ('odd', 'even', 'closing_witness')}


def shape_summary(shape, old, work):
    old_rows = original_records(old / shape)
    new_rows = original_records(work / shape)
    receipt = work / shape / 'reused-frames.json'
    reused = json.loads(receipt.read_text())['frames'] if receipt.exists() else []
    linked = {row['output'] for row in reused}
    newly_rendered = {row['frame'] for row in new_rows}
    if linked & newly_rendered:
        raise ValueError(f'{shape} has both migrated and newly rendered receipts for the same picture')
    known = linked | newly_rendered
    saved = {int(p.stem.split('-')[1]) for p in (work / shape).glob('frame-*.png')}
    if saved != known:
        raise ValueError(f'{shape} files and receipts differ: {sorted(saved ^ known)}')
    superseded = [row for row in old_rows if row['frame'] not in linked]
    return {
        'original_production_rendered': tally(old_rows, 'frame'),
        'original_production_superseded': tally(superseded, 'frame'),
        'migrated_after_equivalence_proof': tally(reused, 'output'),
        'revised_production_actually_rendered': tally(new_rows, 'frame'),
        'unique_final_deliverable_images': len(known - {721}),
        'closing_witness': 721 in known,
        'original_frame_log_seconds': round(sum(row['seconds'] for row in old_rows), 3),
        'revised_frame_log_seconds': round(sum(row['seconds'] for row in new_rows), 3)
    }


def camera_provenance(directory, original):
    rows = {row['frame']: row for row in original_records(directory)}
    receipt_path = directory/'reused-frames.json'
    if receipt_path.is_file():
        old_rows = {row['frame']: row for row in original_records(original)}
        for frame in json.loads(receipt_path.read_text())['frames']:
            row = old_rows[frame['output']]
            if row['job'] != frame['original_job']:
                raise ValueError('Original frame event differs from its migration receipt')
            rows[frame['output']] = row
    seen = {}
    sequence = hashlib.sha256()
    time_errors = []
    for n in range(1,722):
        expected = 1 + (n-1)/2
        row = rows[n]
        time_errors.append(max(abs(row['source_frame']-expected),abs(row['evaluated_scene_frame']-expected)))
        with Image.open(directory/f'frame-{n:04}.png') as image:
            pixels = hashlib.sha256(image.convert('RGB').tobytes()).hexdigest()
        if n <= 720:
            if pixels in seen:
                raise ValueError(f'Native display frames {n} and {seen[pixels]} have identical pixels')
            seen[pixels] = n
            sequence.update(n.to_bytes(2, 'big') + bytes.fromhex(pixels))
    if max(time_errors) > 1e-7:
        raise ValueError(f'A Blender frame reports a different evaluation time: {max(time_errors)}')
    return {'evaluated_times_checked_including_witness':len(time_errors),'maximum_source_time_error_frames':max(time_errors),
            'distinct_decoded_RGB_frame_hashes_in_delivery':len(seen),'decoded_RGB_sequence_sha256':sequence.hexdigest(),
            'first_delivered_source_time':1.0,'last_delivered_source_time':360.5,'witness_source_time':361.0}


def working_picture_events():
    standard = {}
    for log in sorted((ROOT/'pipeline/renders').rglob('frame-times.jsonl')):
        if log.parent.name.startswith('rebuild-proof-'):
            continue
        standard[str(log.relative_to(ROOT))] = len(original_records(log.parent))
    direct = {}
    logs = list((ROOT/'hero').glob('*.log')) + [ROOT/'progress/bridge-camera/queue.log']
    saved_png = re.compile(r"render\s+\| Saved: '([^']+\.png)'")
    for log in sorted(logs):
        paths = [Path(p) for p in saved_png.findall(log.read_text(errors='replace'))]
        # The hero and bridge tools save their original Blender renders in progress/.
        count = sum(p.is_relative_to(ROOT/'progress') for p in paths)
        if count:
            direct[str(log.relative_to(ROOT))] = count
    field = ROOT/'setting/study-01/frame-times.jsonl'
    return {'standard_frame_logs': standard, 'standard_picture_events': sum(standard.values()),
            'direct_blender_save_logs': direct, 'direct_picture_events': sum(direct.values()),
            'room_field_check': {str(field.relative_to(ROOT)):len(original_records(field.parent))}}


def rebuild_proof_events(tickets):
    views = {}
    for shape in ('landscape','portrait'):
        directory = ROOT/'pipeline/renders'/f'rebuild-proof-{shape}'
        rows = original_records(directory)
        if not rows:
            continue
        for row in rows:
            picture = directory/f"frame-{row['frame']:04}.png"
            if not picture.is_file():
                raise ValueError(f'Rebuild proof has a receipt without a saved picture: {picture}')
        prefix = f'Independent final rebuild verification {shape} '
        held = [t for t in tickets if t['label'].startswith(prefix)]
        settings = json.loads((directory/'render-settings.json').read_text())
        views[shape] = {'frame_log':str((directory/'frame-times.jsonl').relative_to(ROOT)),
                        'source_scene_sha256':settings['blend_sha256'],
                        'rendered_outputs':[r['frame'] for r in rows],
                        'evaluated_source_times':[r['evaluated_scene_frame'] for r in rows],
                        'queue_tickets':[t['label'] for t in held],
                        'held_seconds':sum(t['held_seconds'] for t in held)}
    return {'views':views, 'picture_events':sum(len(v['rendered_outputs']) for v in views.values()),
            'completed_tickets':sum(len(v['queue_tickets']) for v in views.values()),
            'held_seconds':sum(v['held_seconds'] for v in views.values())}


def snapshot(old, work, complete):
    queue = ledger()
    views = {shape: shape_summary(shape, old, work) for shape in ('landscape', 'portrait')}
    if complete and any(v['unique_final_deliverable_images'] != 720 or not v['closing_witness'] for v in views.values()):
        raise ValueError('The complete report requires 720 delivery pictures and a closing witness in each shape')
    if complete:
        for shape, view in views.items():
            view['native_provenance'] = camera_provenance(work/shape, old/shape)
    development = working_picture_events()
    native_count = sum(sum(view[k].values()) for view in views.values()
                       for k in ('original_production_rendered','revised_production_actually_rendered'))
    development_count = development['standard_picture_events'] + development['direct_picture_events'] + sum(development['room_field_check'].values())
    seconds = {name: round(value, 2) for name, value in queue['seconds'].items()}
    tickets = [{**t, 'budget': category(t['label'])} for t in queue['completed']]
    rebuild = rebuild_proof_events(tickets)
    # Keep the official held/wait values intact, separate from time measured inside Blender.
    return {'as_of': datetime.now().astimezone().isoformat(timespec='seconds'),
            'original_scene': json.loads((old/'production.json').read_text())['blend_sha256'],
            'revised_scene': json.loads((work/'production.json').read_text())['blend_sha256'],
            'views': views, 'development_picture_evidence':development,
            'postproduction_rebuild_proof':rebuild, 'native_production_picture_events':native_count,
            'all_loop_blender_picture_events':development_count+native_count+rebuild['picture_events'],
            'all_team_loop_held_seconds': seconds['loop'],
            'all_team_timelapse_held_seconds': seconds['timelapse'],
            'completed_queue_tickets': tickets}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old', type=Path, default=ROOT/'pipeline/final')
    p.add_argument('--work', type=Path, default=ROOT/'pipeline/final/revised')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--complete', action='store_true')
    args = p.parse_args()
    report = snapshot(args.old, args.work, args.complete)
    args.out.write_text(json.dumps(report, indent=2) + '\n')
