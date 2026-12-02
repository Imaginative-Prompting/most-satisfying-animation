"""Decode the edit and compare representative native-size frames with its cut list."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
import struct
import subprocess
from PIL import Image, ImageChops, ImageStat
from assemble import ROOT, SIZE, FPS, Shot, display_filter


def group_frame(rows, index):
    start=0
    for row in rows:
        end=start+row['frames']
        if start<=index<end:
            local=index-start
            # Pick a clean source frame beyond any designed dissolve.
            local=max(local,row.get('dissolve',0))
            return start+local, row, local
        start=end
    raise IndexError(index)


def verify(cut_path):
    cut=json.loads(cut_path.read_text())
    file=ROOT/cut['output']
    command=['ffprobe','-v','error','-count_frames','-show_streams','-show_format','-of','json',str(file)]
    metadata=json.loads(subprocess.check_output(command))
    streams=metadata['streams']
    if len(streams)!=1 or streams[0]['codec_type']!='video':
        raise ValueError('The process film must have one silent video stream')
    video=streams[0]
    frames=sum(row['frames'] for row in cut['shots'])
    if (video['width'],video['height'])!=SIZE or Fraction(video['avg_frame_rate'])!=FPS:
        raise ValueError('Frame geometry or cadence differs from the cut')
    if int(video['nb_read_frames'])!=frames:
        raise ValueError('Frame count differs from the cut')
    if abs(float(metadata['format']['duration'])-frames/FPS)>.001:
        raise ValueError('Container duration differs from the cut')
    transfer=cut.get('transfer','iec61966-2-1')
    if (video.get('color_space'),video.get('color_primaries'),video.get('color_transfer'))!=('bt709','bt709',transfer):
        raise ValueError('Color metadata differs from the Blender plate encoding')
    transfer_code = 1 if transfer=='bt709' else 13
    expected_tags=(1,transfer_code,1,0)
    mp4=file.read_bytes()
    start=mp4.index(b'colrnclx')+8
    colr=struct.unpack('>HHHB',mp4[start:start+7])
    trace=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','info','-i',str(file),
                          '-map','0:v:0','-c','copy','-bsf:v','trace_headers','-frames:v','1','-f','null','-'],
                         check=True,capture_output=True,text=True).stderr
    fields=('colour_primaries','transfer_characteristics','matrix_coefficients','video_full_range_flag')
    vui=tuple(int(re.search(rf'\b{field}\s+[01]+ = (\d+)',trace)[1]) for field in fields)
    if colr!=expected_tags or vui!=expected_tags or video.get('color_range')!='tv':
        raise ValueError(f'Color tags disagree: container {colr}, H.264 {vui}')
    selected=[group_frame(cut['shots'],round(u*(frames-1))) for u in (0,.09,.19,.31,.43,.52,.67,.79,.91,1)]
    # Nearby positions can map to one frame in a very short test film.
    entries={idx:(row,offset) for idx,row,offset in selected}
    indices=sorted(entries)
    expression='+'.join(f'eq(n,{idx})' for idx in indices)
    vf=f"select='{expression}',"+display_filter(transfer)
    data=subprocess.check_output(['ffmpeg','-v','error','-xerror','-filter_threads','1','-i',str(file),'-an','-vf',vf,
                                  '-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-'])
    byte_count=SIZE[0]*SIZE[1]*3
    if len(data)!=len(indices)*byte_count:
        raise ValueError('Representative decode returned the wrong number of frames')
    comparisons=[]
    for i,idx in enumerate(indices):
        row,offset=entries[idx]
        expected=Shot(row).image(offset)
        actual=Image.frombytes('RGB',SIZE,data[i*byte_count:(i+1)*byte_count])
        mean_error=ImageStat.Stat(ImageChops.difference(expected,actual)).mean
        # H.264 chroma subsampling and compression slightly alter edges.
        if max(mean_error)>4:
            raise ValueError(f'Decoded frame {idx} differs from its intended view, mean {mean_error}')
        comparisons.append(dict(frame_index=idx,mean_rgb_error=[round(x,3) for x in mean_error]))
    return dict(file=str(file.relative_to(ROOT)),decoded_frames=frames,seconds=round(frames/FPS,6),
                geometry=list(SIZE),fps=FPS,audio_streams=0,transfer=transfer,
                mp4_nclx=list(colr),h264_vui=list(vui),sources_checked=comparisons)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('cut',type=Path)
    args.add_argument('--report',type=Path)
    options=args.parse_args()
    result=verify(options.cut)
    answer=json.dumps(result,indent=2)
    if options.report:
        options.report.write_text(answer+'\n')
    print(answer)
