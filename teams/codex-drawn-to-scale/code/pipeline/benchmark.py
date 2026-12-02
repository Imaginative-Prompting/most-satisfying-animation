"""Time three adjacent real 60p frames at three sample settings in two shots."""
import argparse
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time


HERE=Path(__file__).resolve().parent


def run_inside_blender(blend,output,gpu_test=False,production=False):
    import bpy
    sys.path.insert(0,str(HERE))
    from render_worker import main as image_batch
    results=[]
    if gpu_test or production:
        from cycles.ui import has_oidn_gpu_devices
        prefs=bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type="METAL";prefs.refresh_devices()
        if not has_oidn_gpu_devices(bpy.context):
            raise RuntimeError("The installed Blender does not expose an OIDN GPU device")
        bpy.context.scene.cycles.denoising_use_gpu=True
    samples_list=(64,96,128) if production else (64,) if gpu_test else (24,40,64)
    cameras=("Camera_Portrait","Camera_Landscape") if production else ("Travel_Portrait","Travel_Landscape")
    for samples in samples_list:
        for shot,camera,size,frames in (("wide",cameras[0],[1080,1920],[231,232,233]),
                                       ("macro",cameras[1],[1920,1080],[415,416,417])):
            dest=output/f"{shot}-{samples}"
            dest.mkdir(parents=True,exist_ok=True)
            spec=dest/"benchmark-job.json"
            job={"blend":str(blend),"camera":camera,"size":size,"frames":frames,
                 "shutter":.42,"engine":"cycles","samples":samples,"scale":100,"region":None,
                 "cadence":2,"cuts":[],"output":str(dest)}
            spec.write_text(json.dumps(job,indent=2)+"\n")
            sys.argv=["blender","--","--job",str(spec)]
            t0=time.monotonic()
            image_batch()
            times=[json.loads(line)["seconds"] for line in (dest/"frame-times.jsonl").read_text().splitlines()]
            row={"shot":shot,"camera":camera,"denoiser":"GPU" if (gpu_test or production) else "CPU","samples":samples,"delivery_frames":frames,
                 "source_frames":[(n-1)/2+1 for n in frames],"full_batch_seconds":round(time.monotonic()-t0,3),
                 "individual_seconds":times[-3:],"warm_mean_seconds":round(statistics.mean(times[-2:]),3)}
            results.append(row)
            (output/"benchmark.json").write_text(json.dumps(results,indent=2)+"\n")
            print("BENCHMARK",json.dumps(row),flush=True)
    if production:
        for orientation,camera,size in (("landscape",cameras[1],[1920,1080]),("portrait",cameras[0],[1080,1920])):
            dest=output/f"closure-{orientation}";dest.mkdir(exist_ok=True)
            spec=dest/"closure-job.json"
            spec.write_text(json.dumps({"blend":str(blend),"camera":camera,"size":size,"frames":[1,721],
                "shutter":.42,"engine":"cycles","samples":64,"scale":100,"region":None,
                "cadence":2,"cuts":[],"denoise_device":"gpu","output":str(dest)},indent=2)+"\n")
            sys.argv=["blender","--","--job",str(spec)]
            image_batch()


if __name__=="__main__":
    in_blender="--" in sys.argv and "bpy" in sys.modules
    args=sys.argv[sys.argv.index("--")+1:] if in_blender else sys.argv[1:]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blend",type=Path);parser.add_argument("output",type=Path)
    parser.add_argument("--held",action="store_true")
    parser.add_argument("--gpu-test",action="store_true")
    parser.add_argument("--production",action="store_true")
    a=parser.parse_args(args)
    blend=a.blend.resolve();out=a.output.resolve()
    if in_blender:
        run_inside_blender(blend,out,a.gpu_test,a.production)
    else:
        from ledger import GPU,WHO,render_allowance
        from render import freeze_blend,digest
        out.mkdir(parents=True,exist_ok=True)
        if a.held:
            if os.getenv("GPU_WHO")!=WHO:raise RuntimeError("benchmark must acquire the shared queue")
            remaining=render_allowance()
            if remaining<10:raise RuntimeError("insufficient render allowance")
            snap=freeze_blend(blend,digest(blend))
            cmd=[shutil.which("blender"),"-b","--factory-startup","-noaudio",str(snap),"--python-exit-code","7",
                 "--python",str(Path(__file__).resolve()),"--",str(blend),str(out)]
            if a.gpu_test:cmd.append("--gpu-test")
            if a.production:cmd.append("--production")
            subprocess.run(cmd,check=True,timeout=min(86 if a.production else 42 if a.gpu_test else 115,int(remaining)))
        else:
            if (out/"benchmark.json").exists():
                raise ValueError("Choose a fresh directory for a new benchmark")
            cmd=[sys.executable,str(GPU),"run","--who",WHO,"--kind","render","--label","production candidate native 64 96 128 and closure" if a.production else "native GPU denoiser A-B" if a.gpu_test else "final sample benchmark wide and macro",
                 "--",sys.executable,str(Path(__file__).resolve()),str(blend),str(out),"--held"]
            if a.gpu_test:cmd.append("--gpu-test")
            if a.production:cmd.append("--production")
            sys.exit(subprocess.call(cmd))
