#!/bin/sh
# tools/proof2.sh <frame dir with seg0_0000..0239.png> <out.mp4> [width]
# One station's frames -> a silent phone-size mp4 (default 960 px on the long side), 30 fps, every frame,
# pixels converted from Blender's sRGB to BT.709 limited range and tagged (the same filter chain as tools/encode.py).
d="$1"; out="$2"; w="${3:-960}"
n=$(ls "$d"/seg0_0*.png | wc -l | tr -d ' ')
ffmpeg -y -loglevel error -framerate 30 -start_number 0 -i "$d/seg0_%04d.png" \
  -vf "scale='if(gt(iw,ih),$w,-2)':'if(gt(iw,ih),-2,$w)':flags=lanczos,scale=out_color_matrix=bt709:in_range=full:out_range=limited,format=yuv444p12le,colorspace=ispace=bt709:itrc=srgb:iprimaries=bt709:irange=tv:all=bt709:range=tv:format=yuv420p:dither=fsb" \
  -c:v libx264 -preset slow -crf 15 -pix_fmt yuv420p -g 60 -movflags +faststart \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv "$out" || exit 1
echo "$out: $n frames in; $(ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames,r_frame_rate,color_space,color_transfer,color_primaries,color_range -show_entries format=duration -of csv=p=0 "$out" | tr '\n' ' ')"
