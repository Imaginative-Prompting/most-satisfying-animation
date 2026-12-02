"""Compare saved camera optics and motion across the part of the loop used in the film."""
from pathlib import Path
import sys

import bpy
import numpy as np

frames = list(range(316, 361)) + list(range(1, 146))


def path_data(path):
    bpy.ops.wm.open_mainfile(filepath=str(Path(path).resolve()), load_ui=False)
    scene = bpy.context.scene
    camera = scene.camera
    rows = []
    for frame in frames:
        scene.frame_set(int(frame),subframe=frame%1)
        dof = camera.data.dof
        focus = tuple(dof.focus_object.matrix_world.translation) if dof.focus_object else (0, 0, 0)
        values = np.array(camera.matrix_world).ravel().tolist()
        values += [camera.data.lens, camera.data.shift_x, camera.data.shift_y,
                   dof.focus_distance, dof.aperture_fstop, *focus]
        rows.append(values)
    return np.array(rows)


args = sys.argv[sys.argv.index('--')+1:]
if '--include-click' in args:
    args.remove('--include-click')
    frames=[*np.linspace(209-.105,209+.105,9),*frames]
a, b = map(path_data, args)
per_frame = np.max(np.abs(a-b), axis=1)
changed = [frame for frame, delta in zip(frames, per_frame) if delta > .00001]
print(f'CAMERA COMPARISON {Path(args[0]).stem} / {Path(args[1]).stem} '
      f'across {len(frames)} frames, {len(changed)} changed, '
      f'maximum checked component difference {per_frame.max():.8f}; '
      f'first affected source frames {changed[:9]}', flush=True)
