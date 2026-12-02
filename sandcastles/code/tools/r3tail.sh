#!/bin/sh
# tools/r3tail.sh <tag> [first, default 118] [last, default 209] [cropx] [cropy]
# Revision 3, the engulf line (the castle, 16:9, silent): the grains of cache/sandg_0_<tag>.* drawn until each one's
# engulf frame, the body cache/sandf_0_<tag>.* (the heap that grows by engulfing them; its brush, curtain, fill and
# strike) drawn from the delivered drawing, the castle's wall track from the delivered cache L.  Builds, freezes and
# renders through the queue (tickets well under six minutes):
#   renders/r3t_<tag>/16x9        the film's frames first..last at delivered quality
#   renders/r3t_<tag>_crop/16x9   the first second of the sweep (f118-152) as a close crop following the heap, 3x
# then encodes progress/r3-tail-16x9.mp4, its phone copy, and progress/r3-tail-sweep-crop.mp4.
cd /path/to/loop-run-5/team
export LOOP_THETA_DEG=-25
tag="$1"; a="${2:-118}"; b="${3:-209}"; cx="${4:-0.33}"; cy="${5:-0.98}"
s=scratch/r9/tail_$tag.blend; fz=scratch/r9/frozen_tail_$tag.blend
blender -b -P build.py -- --seg 0 --sandtag L --grains $tag --bodytag $tag --set grain_end=$b --save $s > scratch/r9/build_tail_$tag.log 2>&1
grep -E '^\[build\] (grain|sand surface|sand spray|sand field|body tint|bend|crumble:)|Error|Traceback|failed' scratch/r9/build_tail_$tag.log | cut -c1-200
[ -f "$s" ] || exit 1
cp $s $fz; echo "frozen $fz $(shasum -a 256 $fz | cut -c1-16)"
mid=$(( (a + b) / 2 ))
R="LOOP_THETA_DEG=-25 blender -b -P build.py -- --load $fz --seg 0 --shape 16x9"
G="2>&1 | grep -E 's/frame|Error|Traceback'"
tools/q.sh "r3 tail $tag film f$a-$mid" render "$R --res 100 --frames $a $mid 1 --tag r3t_$tag $G" 2>&1 | grep -E 's/frame|released|refused|Error' | cut -c1-110
tools/q.sh "r3 tail $tag film f$((mid+1))-$b" render "$R --res 100 --frames $((mid+1)) $b 1 --tag r3t_$tag $G" 2>&1 | grep -E 's/frame|released|refused|Error' | cut -c1-110
tools/q.sh "r3 tail $tag sweep crop f$a-152" render "$R --res 300 --mblur 0 --frames $a 152 1 --tag r3t_${tag}_crop --set cropx=$cx cropy=$cy cropw=0.3333333333 $G" 2>&1 | grep -E 's/frame|released|refused|Error' | cut -c1-110
CONV="format=rgb24,scale=1920:1080:flags=lanczos,scale=out_color_matrix=bt709:in_range=full:out_range=limited,format=yuv444p12le,colorspace=ispace=bt709:itrc=srgb:iprimaries=bt709:irange=tv:all=bt709:range=tv:format=yuv420p:dither=fsb"
PH="format=rgb24,scale=960:540:flags=lanczos,scale=out_color_matrix=bt709:in_range=full:out_range=limited,format=yuv444p12le,colorspace=ispace=bt709:itrc=srgb:iprimaries=bt709:irange=tv:all=bt709:range=tv:format=yuv420p:dither=fsb"
TAGS="-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv"
ffmpeg -y -loglevel error -framerate 30 -start_number $a -i renders/r3t_$tag/16x9/seg0_%04d.png -vf "$CONV" -c:v libx264 -preset slow -crf 12 -pix_fmt yuv420p -g 60 -movflags +faststart $TAGS progress/r3-tail-16x9.mp4
ffmpeg -y -loglevel error -framerate 30 -start_number $a -i renders/r3t_$tag/16x9/seg0_%04d.png -vf "$PH" -c:v libx264 -preset slow -crf 15 -pix_fmt yuv420p -g 60 -movflags +faststart $TAGS progress/r3-tail-16x9-phone.mp4
ffmpeg -y -loglevel error -framerate 30 -start_number $a -i renders/r3t_${tag}_crop/16x9/seg0_%04d.png -vf "$CONV" -c:v libx264 -preset slow -crf 14 -pix_fmt yuv420p -g 60 -movflags +faststart $TAGS progress/r3-tail-sweep-crop.mp4
for f in progress/r3-tail-16x9.mp4 progress/r3-tail-16x9-phone.mp4 progress/r3-tail-sweep-crop.mp4; do
  echo "$f $(shasum -a 256 $f | cut -c1-64) $(ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames,r_frame_rate,color_space,color_range:format=duration -of csv=p=0 $f | tr '\n' ' ')"
done
