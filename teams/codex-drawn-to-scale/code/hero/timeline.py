"""The live recording and its physical marks are visible in the editable Blender file."""
from pathlib import Path
import bpy


def add(sc,root):
    marks={1:'Mid-pull • the cut',49:'Second draw',116:'Two points on the print',155:'Relieve the tension',186:'Point frees the eye',209:'Hook hits the rail',286:'Point touches paper',309:'Draw again',361:'Following first frame'}
    for frame,name in marks.items():sc.timeline_markers.new(name,frame=frame)
    wav=Path(root)/'loop.wav'
    if wav.is_file():
        edit=sc.sequence_editor_create()
        strip=edit.strips.new_sound('Actual spring tape • twelve seconds',str(wav),channel=1,frame_start=1)
        strip.sound.pack()
        sc.render.use_sequencer=False
