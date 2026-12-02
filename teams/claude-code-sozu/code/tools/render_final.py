"""Final frames, resumable, in queue-sized jobs.

  blender -b --factory-startup --python tools/render_final.py -- --shape 16x9 --start 0 --end 899 --step 2 \
        [--offset 0] [--quality final] [--scale 100] [--out renders/final_16x9] [--max-seconds 560]

Renders frames start..end with the given step (even frames first: --step 2 --start 0; then odd: --step 2 --start 1).
Skips frames that already exist, stops cleanly before --max-seconds so a job never overruns its queue slot.
"""
import bpy, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assemble, render_settings


def arg(name, default=None):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return argv[argv.index(name) + 1] if name in argv else default


shape = arg("--shape", "16x9")
quality = arg("--quality", "final")
start, end, step = int(arg("--start", "0")), int(arg("--end", "899")), int(arg("--step", "1"))
out = os.path.abspath(arg("--out", os.path.join(ROOT, "renders", f"final_{shape}")))
max_s = float(arg("--max-seconds", "560"))
os.makedirs(out, exist_ok=True)
t_all = time.time()
# a frozen version: --freeze v1 uses scene/hero_v1.blend, scene/env_v1.blend, scene/look_v1.json
freeze = arg("--freeze")
if freeze:
    hp = os.path.join(ROOT, "scene", f"hero_{freeze}.blend")
    ep = os.path.join(ROOT, "scene", f"env_{freeze}.blend")
    lp = os.path.join(ROOT, "scene", f"look_{freeze}.json")
    assemble.PARTS = [(hp, assemble.PARTS[0][1]), (ep, assemble.PARTS[1][1])]
    if os.path.exists(lp):
        os.environ["LOOK_JSON"] = lp
    print("FINAL frozen version", freeze, os.path.exists(hp), os.path.exists(ep), os.path.exists(lp))
    if not (os.path.exists(hp) and os.path.exists(ep)):
        print("FINAL refused: frozen files missing for", freeze)
        sys.exit(4)
    # one frame folder = one frozen state: remember which files the first job used, refuse to mix
    stamp = f"{os.path.getmtime(hp):.0f}-{os.path.getsize(hp)}-{os.path.getmtime(ep):.0f}-{os.path.getsize(ep)}"
    sp = os.path.join(out, "FREEZE_STAMP.txt")
    if os.path.exists(sp) and open(sp).read().strip() != stamp and "--allow-mix" not in sys.argv:
        print("FINAL refused: frozen files changed since this folder was started:", open(sp).read().strip(), "->", stamp)
        sys.exit(5)
    open(sp, "w").write(stamp)
scene, got = assemble.build(shape)
render_settings.apply(scene, shape, quality)
scene.render.resolution_percentage = int(arg("--scale", "100"))
if arg("--samples"):
    scene.eevee.taa_render_samples = int(arg("--samples"))
n = 0
times = []
for f in range(start, end + 1, step):
    path = os.path.join(out, f"f_{f:04d}.png")
    if os.path.exists(path) and os.path.getsize(path) > 1000 and "--overwrite" not in sys.argv:
        continue
    if times and (time.time() - t_all) + 2.5 * max(times[-5:]) > max_s:
        print(f"FINAL stopping at frame {f}: time budget for this job reached")
        break
    t0 = time.time()
    scene.frame_set(f)
    scene.render.filepath = path[:-4]
    bpy.ops.render.render(write_still=True)
    times.append(time.time() - t0)
    n += 1
left = [f for f in range(start, end + 1, step)
        if not os.path.exists(os.path.join(out, f"f_{f:04d}.png"))]
print(f"FINAL {shape}: rendered {n} frames in {time.time()-t_all:.1f}s "
      f"({(sum(times)/max(len(times),1)):.2f} s/frame); {len(left)} left in this pass")
