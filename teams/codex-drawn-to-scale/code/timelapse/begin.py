import bpy
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import save_step
bpy.ops.wm.read_factory_settings(use_empty=True)
save_step('empty', 'Opened an empty Blender scene before building the drafting table or the measuring tool.')
