"""Queue small Blender image batches for the landscape or portrait camera."""
import argparse
from contextlib import ExitStack
import hashlib
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import tempfile

from PIL import Image

from ledger import GPU, WHO, render_allowance


HERE = Path(__file__).resolve().parent
CAMERAS = {"landscape": "Camera_Landscape", "portrait": "Camera_Portrait"}
SIZES = {"landscape": [1920, 1080], "portrait": [1080, 1920]}


def frame_list(value):
    frames = set()
    for group in value.split(","):
        if "-" in group:
            first, last = map(int, group.split("-", 1))
            if first < 1 or last < first:
                raise ValueError(f"invalid range {group!r}")
            frames.update(range(first, last + 1))
        else:
            f = int(group)
            if f < 1:
                raise ValueError("first frame must be at least 1")
            frames.add(f)
    return sorted(frames)


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def freeze_blend(original, checksum):
    # Every submitted frame in a version must use the exact file that was
    # approved. Artists may save a later edit while our ticket waits.
    folder = HERE / "source-cache" / checksum
    folder.mkdir(parents=True, exist_ok=True)
    snapshot = folder / original.name
    if not snapshot.exists():
        fd, name = tempfile.mkstemp(dir=folder, prefix=".copy-")
        os.close(fd)
        candidate = Path(name)
        try:
            shutil.copyfile(original, candidate)
            if digest(candidate) != checksum:
                raise RuntimeError("The scene was saved while being copied. Rerun the command to pin the new version.")
            os.replace(candidate, snapshot)
        finally:
            candidate.unlink(missing_ok=True)
    return snapshot


def frame_complete(path, size):
    if not path.is_file():
        return False
    try:
        with Image.open(path) as image:
            if image.size != size:
                return False
            image.verify()
        return True
    except (OSError, SyntaxError):
        return False


def held(job_path):
    job = json.loads(job_path.read_text())
    if os.getenv("GPU_WHO") != WHO:
        raise RuntimeError("The shared queue must launch the render worker.")
    # Sum the official held seconds at acquisition time. A second pending job
    # from this team might have used the allowance since this one was submitted.
    remaining = render_allowance(job.get("post_contest",False))
    allowance = min(job["max_seconds"], int(remaining) - (0 if job.get("post_contest") else job.get("reserve_seconds", 0)))
    if allowance < 10:
        raise RuntimeError(f"Only {remaining:.1f} render seconds remain.")
    cmd = [shutil.which("blender") or "blender", "-b", "--factory-startup", "-noaudio", job.get("snapshot", job["blend"]), "--python-exit-code", "7",
           "--python", job.get("worker_snapshot",str(HERE / "render_worker.py")), "--", "--job", str(job_path)]
    print(f"Render deadline inside queue ticket: {allowance}s", flush=True)
    started = time.monotonic()
    try:
        subprocess.run(cmd, check=True, timeout=allowance)
    except subprocess.TimeoutExpired:
        return 75
    # A final native camera exposure may also finish the input to a movie.
    # Keeping this short encode in that camera's existing ticket gives the
    # director the interim cut without waiting through the queued even phase.
    finish = job.get("stage_after")
    if finish:
        work = Path(job["output"]).parent
        camera_dir = work/finish["shape"]
        fps = finish["fps"]
        count, stride = fps*12, 60//fps
        complete = all((camera_dir/f"frame-{1+n*stride:04}.png").is_file() for n in range(count))
        if complete:
            limit = min(job["max_seconds"] - (time.monotonic()-started),
                        render_allowance(job.get("post_contest",False)))
            if limit < 10:
                raise RuntimeError("Native pictures are complete; the queued movie encode needs at least ten more seconds")
            stage = [sys.executable, str(HERE/"production.py"), f"stage{fps}", "--work", str(work),
                     "--shape", finish["shape"], "--output", finish["output"], "--wav", finish["wav"]]
            if job.get("post_contest"):stage.append("--reproduce")
            process = subprocess.Popen(stage, start_new_session=True)
            try:
                code = process.wait(timeout=limit)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait()
                raise RuntimeError("The movie was left unstaged at the end of its ticket")
            if code:raise subprocess.CalledProcessError(code, stage)
    return 0


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--held":
        return held(Path(sys.argv[2]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blend", type=Path)
    parser.add_argument("--shape", choices=CAMERAS, required=True)
    parser.add_argument("--camera", help="override the standard camera name")
    parser.add_argument("--cadence", type=int, choices=(1,2), default=1, help="2 renders 60 fps from a 30 fps scene using true Blender half-frames")
    parser.add_argument("--cut", nargs=2, action="append", default=[], metavar=("SOURCE_FRAME","CAMERA"),
                        help="switch to a camera at this source scene frame; can be repeated")
    parser.add_argument("--frames", required=True, help="inclusive list, for example 1-360 or 1,2,188-193,360")
    parser.add_argument("--step", type=int, default=1, help="take every Nth frame of the requested list")
    parser.add_argument("--witness", type=int, help="add this extra non-delivered validation picture to the first ticket")
    parser.add_argument("--out", type=Path, required=True, help="versioned image sequence directory")
    parser.add_argument("--scale", type=int, default=100, choices=range(1, 101), metavar="1..100")
    parser.add_argument("--denoise-device",choices=("scene","gpu","cpu"),default="scene",help="set the Cycles Open Image Denoise device")
    parser.add_argument("--shutter",type=float,help="override motion-blur shutter in output frames; zero disables it")
    parser.add_argument("--region", type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"), help="render and crop this pixel window in the scaled image")
    parser.add_argument("--samples", type=int, default=0, help="0 preserves the blend's sample count")
    parser.add_argument("--engine", choices=("scene", "eevee", "cycles", "workbench"), default="scene")
    parser.add_argument("--chunk", type=int, default=60, help="maximum images per queue ticket")
    parser.add_argument("--reserve-seconds", type=int, default=0, help="leave this much contest time for later encoding tickets")
    parser.add_argument("--max-seconds", type=int, default=650, help="release ticket at this held time and resume the next missing image")
    parser.add_argument("--label", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--reproduce",action="store_true",help="post-deadline reproduction through the same machine queue")
    args = parser.parse_args()
    if not args.blend.is_file():
        parser.error(f"could not open {args.blend}")
    if args.chunk < 1 or args.step < 1 or args.reserve_seconds < 0 or not 10 <= args.max_seconds <= 690:
        parser.error("chunk and step must be positive, and max-seconds must be in [10, 690]")
    frames = frame_list(args.frames)[::args.step]
    if args.witness is not None:
        if args.witness<1:parser.error("the witness must have a positive frame number")
        frames=sorted(set(frames+[args.witness]))
    output = args.out.resolve()
    blend = args.blend.resolve()
    worker_file=HERE/"render_worker.py"
    prior_file=output/"render-settings.json"
    if prior_file.exists():
        prior=json.loads(prior_file.read_text())
        prior_worker=HERE/"source-cache"/prior["worker_sha256"]/"render_worker.py"
        if prior_worker.exists() and digest(prior_worker)==prior["worker_sha256"]:
            worker_file=prior_worker
    cuts = sorted([[float(frame), camera] for frame,camera in args.cut])
    if len({frame for frame,_ in cuts}) != len(cuts):
        parser.error("camera cuts must have distinct source frame positions")
    options = {"blend": str(blend), "blend_sha256": digest(blend), "worker_sha256": digest(worker_file),
               "camera": args.camera or CAMERAS[args.shape], "size": SIZES[args.shape],
               "scale": args.scale, "engine": args.engine, "samples": args.samples, "region": args.region, "cadence": args.cadence, "cuts": cuts, "shutter": args.shutter, "denoise_device": args.denoise_device}
    effective = tuple(d * args.scale // 100 for d in options["size"])
    if args.region:
        left, top, right, bottom = args.region
        if not (0 <= left < right <= effective[0] and 0 <= top < bottom <= effective[1]):
            parser.error(f"region must be inside {effective[0]} × {effective[1]} pixels at this --scale")
        effective = (right-left, bottom-top)
    if args.dry_run:
        print(json.dumps({"settings": options, "frames": frames, "image_size": effective}, indent=2))
        return 0
    render_allowance(args.reproduce)
    snapshot = freeze_blend(blend, options["blend_sha256"])
    worker_snapshot = freeze_blend(worker_file, options["worker_sha256"])
    output.mkdir(parents=True, exist_ok=True)
    # A camera can have several disjoint tickets in line at once. Lock by
    # output parity and 360-frame block, sharing the same locks between a
    # complete-run request and a request for only one of its halves.
    groups = sorted({(f % 2, (f - 1) // 360) for f in frames})
    with ExitStack() as stack:
        for parity, block in groups:
            lock = stack.enter_context((output / f".render-{parity}-{block}.lock").open("a"))
            fcntl.flock(lock, fcntl.LOCK_EX)
        return render_batches(args, options, output, effective, frames, snapshot, worker_snapshot)


def render_batches(args, options, output, effective, frames, snapshot, worker_snapshot):
    manifest = output / "render-settings.json"
    if manifest.exists() and json.loads(manifest.read_text()) != options:
        parser.error("Output contains a different scene or set of render options; choose a new --out directory.")
    if not manifest.exists():
        manifest.write_text(json.dumps(options, indent=2) + "\n")
    jobdir = output / "jobs"
    jobdir.mkdir(exist_ok=True)
    pending = [f for f in frames if not frame_complete(output / f"frame-{f:04}.png", effective)]
    kind = "stills" if len(frames) <= 8 else "render"
    while pending:
        batch = pending[:args.chunk]
        if args.witness in pending and args.witness not in batch:
            batch=sorted(batch+[args.witness])
        stamp = f"{time.time_ns()}-{batch[0]:04}-{batch[-1]:04}"
        spec = jobdir / f"{stamp}.json"
        job = dict(options, output=str(output), snapshot=str(snapshot), worker_snapshot=str(worker_snapshot), post_contest=args.reproduce, frames=batch, max_seconds=args.max_seconds, reserve_seconds=args.reserve_seconds)
        spec.write_text(json.dumps(job, indent=2) + "\n")
        label = f"{args.label} {args.shape} {batch[0]:04}-{batch[-1]:04}"
        if args.reproduce:label="reproduce "+label
        cmd = [sys.executable, str(GPU), "run", "--who", WHO, "--kind", kind, "--label", label,
               "--", sys.executable, str(Path(__file__).resolve()), "--held", str(spec)]
        print(f"Queueing {label}: {len(batch)} images, {len(pending)} remaining", flush=True)
        # Retain queue, Blender, timing and warning output exactly as received.
        with (jobdir / f"{stamp}.log").open("w") as log:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            for line in proc.stdout:
                log.write(line)
                log.flush()
                if line.startswith(("[gpu", "FRAME_TIME", "Render deadline")) or "Error" in line:
                    print(line.rstrip(), flush=True)
            result = proc.wait()
        complete = [f for f in batch if frame_complete(output / f"frame-{f:04}.png", effective)]
        if result not in (0, 75) or not complete:
            raise RuntimeError(f"Queue job exited {result}, finished {len(complete)}/{len(batch)} images. See {log.name}.")
        if result == 0 and len(complete) != len(batch):
            raise RuntimeError(f"Renderer returned success but only wrote {len(complete)}/{len(batch)} verified images.")
        completed = set(complete)
        pending = [f for f in pending if f not in completed]
    print(f"All {len(frames)} requested frames verified in {output}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
