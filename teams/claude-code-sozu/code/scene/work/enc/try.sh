#!/bin/zsh
# try.sh <name> <extra x264 args...> : encode v2 16:9 with variant settings and print size + seam line
cd /path/to/loop-run-4/claude
name=$1; shift
ls renders/v2_16x9/f_[0-9][0-9][0-9][0-9].png | sort | awk '{print "file '"'"'" ENVIRON["PWD"] "/" $0 "'"'"'\nduration 0.0166666667"}' > scene/work/enc/list.txt
ffmpeg -hide_banner -loglevel error -y -r 60 -f concat -safe 0 -i scene/work/enc/list.txt -i loop.wav -vf "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv" -c:v libx264 -preset slow -tune grain "$@" -profile:v high -pix_fmt yuv420p -r 60 -movflags +faststart -t 15 -c:a aac -b:a 320k -ar 48000 scene/work/enc/$name.mp4
echo "== $name: $(ls -la scene/work/enc/$name.mp4 | awk '{printf "%.1f MB", $5/1e6}')"
python3 audio/tools/check_mp4.py scene/work/enc/$name.mp4 2>&1 | grep "picture seam" | cut -c1-170
