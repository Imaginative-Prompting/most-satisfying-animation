#!/bin/sh
# tools/pops.sh <frames dir> <seg>  -- frame-to-frame PSNR along one segment; lists the frames whose change is much
# larger than their neighbours' (a pop: something appearing, vanishing or jumping in one frame).
d="$1"; k="$2"; log="scratch/pops_$$.log"
ffmpeg -hide_banner -loglevel error -framerate 30 -pattern_type glob -i "$d/seg${k}_*.png" -filter_complex "[0]scale=480:-1,split[a][b];[b]trim=start_frame=1,setpts=PTS-STARTPTS[c];[a][c]psnr=stats_file=$log" -f null - 
python3 - "$log" <<'PY'
import sys,re
v=[float(re.search(r'psnr_avg:([0-9.inf]+)',l).group(1).replace('inf','99')) for l in open(sys.argv[1])]
import statistics
out=[]
for i,x in enumerate(v):
    nb=v[max(0,i-4):i]+v[i+1:i+5]
    m=statistics.median(nb)
    if x < m-4.0: out.append((i,round(x,1),round(m,1)))
print(f"frames {len(v)+1}; min step PSNR {min(v):.1f} dB at {v.index(min(v))}->{v.index(min(v))+1}; pops (frame n->n+1, dB, neighbours' median): {out}")
PY
rm -f "$log"
