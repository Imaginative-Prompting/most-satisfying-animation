"""Render the real odd/even phases, encode either frame rate, and install a checked pair."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from ledger import ROOT,render_allowance
from render import digest,freeze_blend


HERE=Path(__file__).resolve().parent
SHAPES=(("landscape","16x9"),("portrait","9x16"))


def install_pair(sources, directory):
    with tempfile.TemporaryDirectory(prefix=".install-", dir=directory) as temp:
        stage = Path(temp)
        replaced = []
        for source in sources:
            target = directory/source.name
            candidate = stage/source.name
            shutil.copyfile(source, candidate)
            if digest(candidate) != digest(source):
                raise IOError(f"Copy mismatch for {source}")
            candidate.chmod(0o644)
            if target.exists():
                os.link(target, stage/(source.name+".previous"))
        try:
            for source in sources:
                target = directory/source.name
                os.replace(stage/source.name, target)
                replaced.append(target)
        except BaseException:
            for target in replaced:
                previous = stage/(target.name+".previous")
                if previous.exists():
                    os.replace(previous, target)
                else:
                    target.unlink()
            raise


def build_manifest(work,args):
    manifest=work/"production.json"
    if manifest.exists():
        existing=json.loads(manifest.read_text())
        if args.blend and digest(args.blend)!=existing["blend_sha256"]:
            raise ValueError("This production already has a different pinned scene; choose another --work directory.")
        for key in ("samples","shutter"):
            requested=getattr(args,key,None)
            if requested is not None and requested!=existing[key]:
                raise ValueError(f"This production already pins {key}={existing[key]}")
        for shape,requested in (("landscape",args.wide_camera),("portrait",args.tall_camera)):
            if requested and requested != existing["cameras"][shape]:
                raise ValueError(f"This production already pins the {shape} camera to {existing['cameras'][shape]}")
        return existing
    if args.action!="odd" or not args.blend:
        raise ValueError("Begin a fresh production with odd --blend <approved.blend>")
    src=args.blend.resolve();sha=digest(src)
    pinned=freeze_blend(src,sha)
    settings={"original":str(src),"blend_sha256":sha,"pinned":str(pinned),
              "samples":args.samples or 64,"shutter":.42 if args.shutter is None else args.shutter,
              "cameras":{"landscape":args.wide_camera or "Camera_Landscape","portrait":args.tall_camera or "Camera_Portrait"},
              "fps":60,"frames":720,"denoise_device":"gpu","closing_witness":721}
    manifest.write_text(json.dumps(settings,indent=2)+"\n")
    return settings


def render_parity(action,work,settings,args):
    first=1 if action=="odd" else 2
    if args.part=="second":first+=360
    last=360 if args.part=="first" else 720
    selected=SHAPES if not args.shape else [pair for pair in SHAPES if pair[0]==args.shape]
    for shape,_ in selected:
        cmd=[sys.executable,str(HERE/"render.py"),settings["pinned"],"--shape",shape,
             "--camera",settings["cameras"][shape],"--frames",f"{first}-{last}","--step","2","--cadence","2",
             "--engine","cycles","--samples",str(settings["samples"]),"--denoise-device","gpu","--shutter",str(settings["shutter"]),
             "--chunk",str(args.chunk),"--out",str(work/shape),"--label",f"HQ {action} {work.name}"]
        if args.reserve_seconds:cmd.extend(["--reserve-seconds",str(args.reserve_seconds)])
        if action=="odd" and args.part!="second":cmd.extend(["--witness",str(settings.get("closing_witness",721))])
        if args.reproduce:cmd.append("--reproduce")
        subprocess.run(cmd,check=True)


def encode_pair(action,work,settings,args):
    fps=30 if action.endswith("30") else 60
    count=fps*12;stride=60//fps
    intra_qp = args.intra_qp
    use_hevc = args.hevc_lossless or (fps==60 and intra_qp is None and args.predictive_qp is None)
    out=(args.output or work/f"master-{fps}p").resolve()
    out.mkdir(parents=True,exist_ok=True)
    wav=args.wav.resolve()
    pinned_wav=freeze_blend(wav,digest(wav))
    manifest=out/"pair-qc.json"
    if action.startswith("install"):
        previous=json.loads(manifest.read_text())
        if previous['wav']['sha256']!=digest(pinned_wav):
            raise ValueError("The WAV changed after encoding; encode this frame rate with the current WAV before installing it")
        for shape,aspect in SHAPES:
            if digest(out/f"loop-{aspect}.mp4")!=previous[shape]['file_sha256']:
                raise ValueError(f"The staged {shape} movie changed after it was checked")
    else:
        staging = action.startswith("stage")
        if staging and not args.shape:raise ValueError("A one-camera staging request needs --shape")
        selected = [pair for pair in SHAPES if not staging or pair[0]==args.shape]
        for shape,aspect in selected:
            sequence=work/shape
            sources=[sequence/f"frame-{1+i*stride:04}.png" for i in range(count)]
            if args.wait_for_frames:
                print(f"Waiting for {count} completed {shape} pictures",flush=True)
                while not all(source.is_file() for source in sources):
                    render_allowance(args.reproduce)
                    time.sleep(5)
            source_hash=hashlib.sha256()
            for source in sources:
                source_hash.update(source.name.encode()+bytes.fromhex(digest(source)))
            movie=out/f"loop-{aspect}.mp4"
            receipt=out/f"{shape}-encode.json"
            inputs={"scene":settings['blend_sha256'],"sequence_content_sha256":source_hash.hexdigest(),
                    "wav":digest(pinned_wav),"encoder":digest(HERE/'encode.py'),"fps":fps,"video_mode":"fixed_qp_all_intra" if intra_qp is not None else "cbr_inter"}
            if use_hevc:
                inputs.update({"video_mode":"hevc_lossless","encoder_name":"libx265","preset":"ultrafast","profile":"Main",
                               "sample_entry":"hvc1","level":"6.1","tier":"High","color_dither":"none","pixel_format":"yuv420p","keyint":120,"b_frames":0})
            elif args.predictive_qp is not None:
                inputs.update({"video_mode":"fixed_qp_predictive","qp":args.predictive_qp,"keyint":120,"b_frames":0,
                               "adaptive_quantization":False,"color_dither":"none","level":args.avc_level or "5.2","pixel_format":"yuv420p","profile":"High"})
            elif intra_qp is None:
                inputs["mbps"]=args.mbps
            else:
                inputs.update({"qp":intra_qp,"keyint":1,"adaptive_quantization":False,"pixel_format":"yuv420p","profile":"High"})
            if args.avc_level:inputs["level"]=args.avc_level
            if args.nearest_color:inputs["color_dither"]="none"
            if receipt.exists() and movie.exists():
                prior=json.loads(receipt.read_text())
                if prior.get('inputs')==inputs and prior.get('encoded_sha256')==digest(movie):
                    print(f"Reusing the checked {shape} encode in {movie}",flush=True)
                    continue
            cmd=[sys.executable,str(HERE/"encode.py"),str(sequence),str(pinned_wav),str(movie),
                 "--frames",str(count),"--fps",str(fps),"--source-stride",str(stride),
                 "--mbps",str(args.mbps),"--label",f"HQ all-intra QP{intra_qp} {fps}p {shape}" if intra_qp is not None else f"HQ encode {fps}p {shape}"]
            if use_hevc:
                cmd[-1]=f"HQ lossless HEVC {fps}p {shape}"
                cmd.append("--hevc-lossless")
            elif args.predictive_qp is not None:
                cmd[-1]=f"HQ predictive QP{args.predictive_qp} {fps}p {shape}"
                cmd.extend(["--predictive-qp",str(args.predictive_qp)])
            elif intra_qp is not None:cmd.extend(["--intra-qp",str(intra_qp)])
            cmd.extend(["--max-encode-seconds",str(args.max_encode_seconds)])
            if args.avc_level:cmd.extend(["--avc-level",args.avc_level])
            if args.nearest_color:cmd.append("--nearest-color")
            if args.reproduce:cmd.append("--reproduce")
            subprocess.run(cmd,check=True)
            receipt.write_text(json.dumps({'inputs':inputs,'encoded_sha256':digest(movie)},indent=2)+'\n')
    if action.startswith("stage"):
        print(f"Staged native {fps}p {args.shape} in {out}",flush=True)
        return
    paths=[out/f"loop-{a}.mp4" for _,a in SHAPES]
    subprocess.run([sys.executable,str(HERE/"pair_check.py"),*map(str,paths),str(pinned_wav),"--fps",str(fps),
                    "--frames",str(count),"--out",str(manifest)],check=True)
    install=args.install or action.startswith("install")
    if install:
        # Both encodes and their shared audio have passed before replacing
        # either public filename. The stage remains intact for repeat installs.
        if digest(wav) != digest(pinned_wav):
            raise RuntimeError("The public sound master changed during the two encodes; rerun this encode to use the new sound.")
        install_pair(paths,ROOT)
    print(f"Checked {fps}p pair in {out}"+(" and installed to the entry root" if install else ""),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("odd","even","stage30","stage60","encode30","encode60","install30","install60"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--blend",type=Path,help="approved self-contained scene; required for the first odd render")
    p.add_argument("--samples",type=int,help="pin the sample count at initial setup (default 64)")
    p.add_argument("--shutter",type=float,help="pin shutter fraction at initial setup (default .42)")
    p.add_argument("--wide-camera");p.add_argument("--tall-camera")
    p.add_argument("--shape",choices=("landscape","portrait"),help="render just this shape in an explicitly managed batch")
    p.add_argument("--part", choices=("first","second"), help="submit one disjoint 180-picture half of the selected parity")
    p.add_argument("--reserve-seconds",type=int,default=0,help="preserve budget for the remaining native encodes")
    p.add_argument("--chunk",type=int,default=180,help="maximum delivered images per ticket; the first odd ticket adds the closure witness")
    p.add_argument("--wav",type=Path,default=ROOT/"loop.wav")
    group=p.add_mutually_exclusive_group()
    group.add_argument("--hevc-lossless",action="store_true")
    group.add_argument("--predictive-qp",type=int,choices=range(1,52),metavar="1..51",help="I/P fixed-QP master with deterministic quantization")
    group.add_argument("--intra-qp",type=int,choices=range(1,52),metavar="1..51",help="Optionally encode the H.264 all-intra alternative at the requested QP")
    p.add_argument("--max-encode-seconds",type=int,default=660)
    p.add_argument("--nearest-color",action="store_true",help="round the 8-bit conversion without error-diffusion dither")
    p.add_argument("--avc-level",choices=("4.2","5.1","5.2","6.0","6.1","6.2"))
    p.add_argument("--mbps",type=int,default=24)
    p.add_argument("--wait-for-frames",action="store_true",help="stage each shape as soon as its source pictures are complete")
    p.add_argument("--output",type=Path,help="archive directory for this encoded pair")
    p.add_argument("--install",action="store_true",help="after verification also replace the entry-root movies")
    p.add_argument("--reproduce",action="store_true",help="after the contest deadline, run through the same queue without charging the historical allowance")
    args=p.parse_args()
    if args.samples is not None and args.samples < 1:
        p.error("--samples must be at least one")
    if args.shutter is not None and not 0 <= args.shutter <= 1:
        p.error("--shutter must be a fraction between zero and one")
    render_allowance(args.reproduce)
    work=args.work.resolve();work.mkdir(parents=True,exist_ok=True)
    with (work/".production.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        settings=build_manifest(work,args)
    if args.action in ("odd","even"):
        render_parity(args.action,work,settings,args)
    else:
        encode_pair(args.action,work,settings,args)
