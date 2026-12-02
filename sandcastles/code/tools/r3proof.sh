#!/bin/sh
# tools/r3proof.sh <grain tag> <cut frame> <cropx> <cropy> [first frame, default 40]
# Revision 3's one proof (the castle, 16:9, silent): builds the station with the grain solve cache/sandg_0_<tag>.*,
# freezes the scene, and renders through the queue, each ticket well under six minutes:
#   renders/r3_<tag>/16x9        the film's frames first..cut at delivered quality
#   renders/r3_<tag>_crop/16x9   the same frames as a close crop of the foot: 3x the film's scale, no motion blur
#   renders/r3_<tag>_plate/16x9  clean-floor plates (everything but the sand) from f60 to the cut, for the census
# then encodes progress/r3-proof-16x9.mp4 (1920x1080, last frame held half a second), its phone copy and the crop.
cd /path/to/loop-run-5/team
export LOOP_THETA_DEG=-25
tag="$1"; cut="$2"; cx="$3"; cy="$4"; a="${5:-40}"
b=scratch/r9/$tag.blend; fz=scratch/r9/frozen_$tag.blend
blender -b -P build.py -- --seg 0 --sandtag L --grains $tag --set grain_end=$cut --save $b > scratch/r9/build_$tag.log 2>&1
grep -E '^\[build\] (grain|sand_grains)|Error|Traceback|failed' scratch/r9/build_$tag.log | cut -c1-200
[ -f "$b" ] || exit 1
cp $b $fz; echo "frozen $fz $(shasum -a 256 $fz | cut -c1-16)"
mid=$(( (a + cut) / 2 ))
R="LOOP_THETA_DEG=-25 blender -b -P build.py -- --load $fz --seg 0 --shape 16x9"
G="2>&1 | grep -E 's/frame|Error|Traceback'"
tools/q.sh "r3 proof $tag film f$a-$mid" render "$R --res 100 --frames $a $mid 1 --tag r3_$tag $G" 2>&1 | grep -E 's/frame|released|refused|Error' | cut -c1-110
tools/q.sh "r3 proof $tag film f$((mid+1))-$cut" render "$R --res 100 --frames $((mid+1)) $cut 1 --tag r3_$tag $G" 2>&1 | grep -E 's/frame|released|refused|Error' | cut -c1-110
tools/q.sh "r3 proof $tag plates f60-$cut" render "$R --res 100 --frames 60 $cut 1 --tag r3_${tag}_plate --set hide_grains=1 $G" 2>&1 | grep -E 's/frame|released|refused|Error' | cut -c1-110
tools/q.sh "r3 proof $tag foot crop f$a-$mid" render "$R --res 300 --mblur 0 --frames $a $mid 1 --tag r3_${tag}_crop --set cropx=$cx cropy=$cy cropw=0.3333333333 $G" 2>&1 | grep -E 's/frame|released|refused|Error' | cut -c1-110
tools/q.sh "r3 proof $tag foot crop f$((mid+1))-$cut" render "$R --res 300 --mblur 0 --frames $((mid+1)) $cut 1 --tag r3_${tag}_crop --set cropx=$cx cropy=$cy cropw=0.3333333333 $G" 2>&1 | grep -E 's/frame|released|refused|Error' | cut -c1-110
CONV="format=rgb24,scale=out_color_matrix=bt709:in_range=full:out_range=limited,format=yuv444p12le,colorspace=ispace=bt709:itrc=srgb:iprimaries=bt709:irange=tv:all=bt709:range=tv:format=yuv420p:dither=fsb"
TAGS="-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv"
ffmpeg -y -loglevel error -framerate 30 -start_number $a -i renders/r3_$tag/16x9/seg0_%04d.png -vf "tpad=stop_mode=clone:stop_duration=0.5,$CONV" -c:v libx264 -preset slow -crf 12 -pix_fmt yuv420p -g 60 -movflags +faststart $TAGS progress/r3-proof-16x9.mp4
ffmpeg -y -loglevel error -framerate 30 -start_number $a -i renders/r3_$tag/16x9/seg0_%04d.png -vf "tpad=stop_mode=clone:stop_duration=0.5,scale=960:-2:flags=lanczos,$CONV" -c:v libx264 -preset slow -crf 15 -pix_fmt yuv420p -g 60 -movflags +faststart $TAGS progress/r3-proof-16x9-phone.mp4
ffmpeg -y -loglevel error -framerate 30 -start_number $a -i renders/r3_${tag}_crop/16x9/seg0_%04d.png -vf "tpad=stop_mode=clone:stop_duration=0.5,$CONV" -c:v libx264 -preset slow -crf 14 -pix_fmt yuv420p -g 60 -movflags +faststart $TAGS progress/r3-proof-foot-crop.mp4
for f in progress/r3-proof-16x9.mp4 progress/r3-proof-16x9-phone.mp4 progress/r3-proof-foot-crop.mp4; do
  echo "$f $(shasum -a 256 $f | cut -c1-64) $(ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames,r_frame_rate,color_space,color_range:format=duration -of csv=p=0 $f | tr '\n' ' ')"
done
