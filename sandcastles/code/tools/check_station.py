"""Audit one station's first appearances, material transfer, overhang and strike-off.

python3 tools/check_station.py 0 v37 --scene scratch/r2/s0.blend --json /tmp/st0.json

Only the cameras and rigid source objects come from the scene. The named
tag supplies the grain, brush and fill paths. Blender runs headless, CPU only.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.grain_cache import current_drawn_reach


def capture(command, output):
    proc = subprocess.run([*command, "--json", output], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True)
    if proc.returncode:
        raise SystemExit(proc.stdout[-3000:])
    return json.loads(output.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("station", type=int)
    parser.add_argument("tag")
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--drawn-reach", type=float, default=current_drawn_reach())
    parser.add_argument("--json", type=Path, help="write every frame and the implicated grain IDs")
    args = parser.parse_args()
    scene = args.scene.resolve(strict=True)
    prefix = f"sand_{args.station}_{args.tag}_"
    sources = sorted((ROOT/"cache").glob(prefix+"*"))
    fingerprints = lambda: [(p.name,p.stat().st_size,p.stat().st_mtime_ns) for p in [scene,*sources]]
    before = fingerprints()
    base = [str(args.station), args.tag, "--drawn-reach", str(args.drawn_reach)]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        fill = capture([sys.executable,ROOT/"tools/check_fill.py",*base,"--csv",tmp/"fill.csv"],tmp/"fill.json")
        with (tmp/"fill.csv").open() as src:
            fill_rows = [{key:json.loads(value) for key,value in row.items()} for row in csv.DictReader(src)]
        rim = capture([sys.executable,ROOT/"tools/check_overhang.py",*base],tmp/"rim.json")
        origin = capture(["blender","-b",scene,"--threads","2","--python-exit-code","1",
                          "-P",ROOT/"tools/check_origins.py","--",*base],tmp/"origins.json")
    if before != fingerprints():
        raise SystemExit("A cache or the scene changed while measuring. Repeat with the pinned files.")
    events = ROOT/"cache"/(prefix+"events.json")
    both = fill["worst_packed_plus_loose"]
    summary = dict(station=args.station, tag=args.tag, scene=str(scene), drawn_reach_R=args.drawn_reach,
                   event_sha256=hashlib.sha256(events.read_bytes()).hexdigest(),
                   scene_grain_tag_matches=origin["scene_grain_tag_matches"],
                   max_baked_depth_difference=origin["max_baked_depth_difference"],
                   grain_count=origin["grain_count"], first_visibility=origin["totals"],
                   max_fill_ahead_pct=fill["peak_excess_over_max_drawn_pct"],
                   fill_ahead_frame=fill["peak_excess_over_max_drawn_frame"],
                   grid_sensitivity_pct=fill["grid_sensitivity_pct"],
                   excess_loose_plus_packed_pct=both["excess_loose_plus_packed_pct"],
                   loose_plus_packed_frame=both["frame"],
                   seen_crossing_ledge_pct=fill["flip"]["visible_ledge_crossing_volume_pct"],
                   original_stock_pct=fill["total_packed_grain_pct"], final_fill_pct=fill["flip"]["fill_pct"],
                   held_during_flip=fill["handoff"], lingering_outside_grains=rim["unique_stationary_8f"],
                   entirely_outside_below_rim=len(rim["escaped_below_plastic_ids"]),
                   longest_lingering_s=rim["longest_seconds"], rim_through_strike=rim["near_rim_through_strike"],
                   under_bristles=rim["under_bristles_through_strike"], largest_strike_loss=rim["sharpest_strike_loss"])
    if args.json:
        args.json.write_text(json.dumps(dict(summary=summary,fill=fill,fill_frames=fill_rows,
                                             overhang=rim,origins=origin),indent=2)+"\n")
    print(json.dumps(summary,indent=2))


if __name__ == "__main__":
    main()
