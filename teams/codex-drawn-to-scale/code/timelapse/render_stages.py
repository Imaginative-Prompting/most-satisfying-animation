"""Render saved Blender work stages, using separate editor-view cameras in memory.

blender -b --factory-startup -noaudio -P timelapse/render_stages.py -- <manifest.json>
Each manifest row supplies "stage", "out", and optional camera and display settings.
"""
import json
import math
from pathlib import Path
import sys
import time

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]


def resolve(value):
    return str((ROOT / value).resolve())


def viewport_grid(color=(0.10, 0.18, 0.19), span=45, step=0.50, height=0):
    def lines(name, coordinates, stroke_color, radius):
        curve = bpy.data.curves.new(name, 'CURVE')
        curve.dimensions = '3D'
        curve.resolution_u = 1
        curve.bevel_depth = radius
        curve.bevel_resolution = 0
        for p, q in coordinates:
            s = curve.splines.new('POLY')
            s.points.add(1)
            s.points[0].co = (*p, 1)
            s.points[1].co = (*q, 1)
        obj = bpy.data.objects.new(name, curve)
        obj.location.z = height
        bpy.context.collection.objects.link(obj)
        material = bpy.data.materials.new(name)
        material.diffuse_color = (*stroke_color, 1)
        obj.data.materials.append(material)

    extent = span * step
    for major in (False, True):
        indices = [i for i in range(-span, span+1) if i and (i % 5 == 0) == major]
        coords = []
        for idx in indices:
            xy = idx * step
            coords.extend([((xy, -extent, 0), (xy, extent, 0)), ((-extent, xy, 0), (extent, xy, 0))])
        lines('Major viewport grid' if major else 'Minor viewport grid', coords,
              tuple(c * (0.63 if major else 0.39) for c in color), 0.006 if major else 0.004)
    lines('Viewport X axis', [((-extent, 0, .001), (extent, 0, .001))], (.30,.106,.082), .009)
    lines('Viewport Y axis', [((0,-extent,.002), (0,extent,.002))], (.075,.25,.18), .009)


def camera_guides(scene, specs):
    """Re-create viewport camera outlines at the original saved transforms."""
    editor = scene.camera
    for spec in specs:
        cam = bpy.data.objects[spec['name']]
        matrix = cam.matrix_world
        rgb = spec['color']
        saved = (scene.render.resolution_x, scene.render.resolution_y)
        scene.render.resolution_x, scene.render.resolution_y = spec.get('size', (1920,1080))
        corners = [p * (1.15 / -p.z) for p in cam.data.view_frame(scene=scene)]
        scene.render.resolution_x, scene.render.resolution_y = saved
        paths = [corners+[corners[0]]]
        for corner in corners:
            paths.append([Vector((0,0,0)),corner])
        # The triangular top and the sightline are the same guides seen in a
        # modelling viewport. They exist only in the process-film render.
        top = max(p.y for p in corners)
        paths.append([Vector((-.17,top,-1.15)),Vector((0,top+.16,-1.15)),
                      Vector((.17,top,-1.15))])
        aim_distance = spec.get('aim_distance', cam.data.dof.focus_distance)
        distance = 1.24
        while distance < aim_distance:
            end = min(aim_distance,distance+.23)
            paths.append([Vector((0,0,-distance)),Vector((0,0,-end))])
            distance += .39
        curve = bpy.data.curves.new('Viewport outline for '+cam.name,'CURVE')
        curve.dimensions = '3D'
        curve.resolution_u = 1
        curve.bevel_depth = .016
        curve.bevel_resolution = 1
        for path in paths:
            spline = curve.splines.new('POLY')
            spline.points.add(len(path)-1)
            for pt, co in zip(spline.points,path):
                pt.co = (*(matrix @ co),1)
        obj = bpy.data.objects.new(curve.name,curve)
        scene.collection.objects.link(obj)
        material = bpy.data.materials.new('Guide • '+spec['label'])
        material.diffuse_color = (*rgb,1)
        obj.data.materials.append(material)
        label = bpy.data.curves.new(spec['label'],'FONT')
        label.body = spec['label']
        label.align_x = 'CENTER'
        label.align_y = 'CENTER'
        label.size = spec.get('label_size', .32)
        text = bpy.data.objects.new('Guide label • '+spec['label'],label)
        scene.collection.objects.link(text)
        if 'label_screen_offset' in spec:
            x,y = spec['label_screen_offset']
            text.location = cam.location + editor.rotation_euler.to_matrix() @ Vector((x,y,0))
        else:
            text.location = cam.location + Vector(spec.get('label_offset', (0,0,.37)))
        text.rotation_euler = editor.rotation_euler.copy()
        label.materials.append(material)


def viewport_materials():
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        bsdf = next((node for node in mat.node_tree.nodes if node.type == 'BSDF_PRINCIPLED'), None)
        if bsdf:
            color = bsdf.inputs.get('Base Color')
            if color and not color.is_linked:
                mat.diffuse_color = color.default_value


def view(scene, row):
    if 'camera' in row:
        scene.camera = bpy.data.objects[row['camera']]
    if 'target' not in row:
        if scene.camera is None:
            raise RuntimeError('Specify editor camera target for stage without a camera')
        return
    target = Vector(row['target'])
    data = bpy.data.cameras.new('Timelapse editor lens')
    cam = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(cam)
    offset = Vector(row.get('offset', (5.8,-11,6.0))).normalized()
    height = row.get('width', 13)
    distance = height * (row['lens'] / 36 if 'lens' in row else 1.8)
    if 'position' in row:
        delta = Vector(row['position']) - target
        offset, distance = delta.normalized(), delta.length
    cam.location = target + offset * distance
    cam.rotation_euler = (-offset).to_track_quat('-Z','Y').to_euler()
    cam.data.type = 'PERSP' if 'lens' in row else 'ORTHO'
    cam.data.ortho_scale = height
    if 'lens' in row:
        cam.data.sensor_fit = row.get('sensor_fit', 'HORIZONTAL')
        cam.data.lens = row['lens']
    if 'fstop' in row:
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = ((cam.location - Vector(row['focus_target'])).length
                                       if 'focus_target' in row else distance)
        cam.data.dof.aperture_fstop = row['fstop']
    cam.data.clip_start = row.get('clip_start', .001)
    cam.data.clip_end = max(200, height * 10)
    scene.camera = cam


def render(row):
    clock = time.monotonic()
    bpy.ops.wm.open_mainfile(filepath=resolve(row['stage']), load_ui=False)
    scene = bpy.context.scene
    scene.render.use_sequencer = False
    scene.frame_set(row.get('frame', scene.frame_current))
    view(scene, row)
    if row.get('hide_prefixes'):
        prefixes = tuple(row['hide_prefixes'])
        for obj in scene.objects:
            if obj.name.startswith(prefixes):
                obj.hide_render = True
    mode = row.get('mode', 'color')
    if mode in {'color', 'clay', 'grid'}:
        scene.render.engine = 'BLENDER_WORKBENCH'
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
        scene.view_settings.exposure = 0
        scene.view_settings.gamma = 1
        shading = scene.display.shading
        shading.light = 'STUDIO'
        shading.studio_light = 'paint.sl'
        shading.show_shadows = row.get('shadows', True)
        shading.shadow_intensity = .33
        shading.show_cavity = True
        shading.cavity_type = 'WORLD'
        shading.cavity_ridge_factor = .58
        shading.cavity_valley_factor = .70
        shading.show_object_outline = False
        shading.show_specular_highlight = True
        shading.background_type = 'WORLD'
        if not scene.world:
            scene.world = bpy.data.worlds.new('Editor theme')
        scene.world.color = (.019, .032, .037)
        if mode == 'clay' and row.get('grid'):
            shading.color_type = 'MATERIAL'
            neutral = bpy.data.materials.new('Editor clay')
            neutral.diffuse_color = (.57, .53, .46, 1)
            for obj in scene.objects:
                if obj.type in {'MESH', 'CURVE', 'FONT', 'SURFACE'}:
                    obj.data.materials.clear()
                    obj.data.materials.append(neutral)
        elif mode == 'clay':
            shading.color_type = 'SINGLE'
            shading.single_color = (.57, .53, .46)
        else:
            shading.color_type = 'MATERIAL'
            viewport_materials()
        if row.get('grid', mode == 'grid'):
            viewport_grid(step=row.get('grid_step', .5), height=row.get('grid_height', 0))
        if row.get('guides'):
            camera_guides(scene,row['guides'])
        scene.display.render_aa = row.get('aa', '16')
    elif mode in {'shot', 'eevee'}:
        scene.render.film_transparent = False
        if mode == 'eevee':
            scene.render.engine = 'BLENDER_EEVEE'
            scene.eevee.taa_render_samples = row.get('samples', 8)
        elif scene.render.engine == 'CYCLES':
            scene.cycles.samples = row.get('samples', 12)
    else:
        raise ValueError(mode)
    w,h = row.get('size', (1920,1080))
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.image_settings.compression = 30
    scene.render.film_transparent = False
    dst = Path(resolve(row['out']))
    dst.parent.mkdir(parents=True, exist_ok=True)
    count = row.get('count', 1)
    if count > 1:
        dst.mkdir(exist_ok=True)
        scene.render.image_settings.file_format = 'JPEG'
        scene.render.image_settings.quality = 97
    camera = scene.camera
    target = Vector(row['target']) if 'target' in row else None
    offset = camera.location - target if target is not None else None
    initial_width = camera.data.ortho_scale
    start_frame = row.get('frame', scene.frame_current)
    for i in range(count):
        u = i / max(1, count - 1)
        if row.get('animate_source'):
            source_frame = start_frame + i * row.get('frame_step', 1)
            if 'source_period' in row:
                source_frame = 1 + (source_frame - 1) % row['source_period']
            scene.frame_set(source_frame)
        if target is not None:
            scene.camera = camera
        if target is not None and count > 1:
            yaw = math.radians(row.get('arc', 0)) * u
            cos_yaw, sin_yaw = math.cos(yaw), math.sin(yaw)
            spun = Vector((offset.x * cos_yaw - offset.y * sin_yaw,
                           offset.x * sin_yaw + offset.y * cos_yaw, offset.z))
            moved_target = target + Vector(row.get('travel', (0, 0, 0))) * u
            camera.location = moved_target + spun
            camera.rotation_euler = (-spun).to_track_quat('-Z','Y').to_euler()
            camera.data.ortho_scale = initial_width * (1 + (row.get('zoom_end', 1) - 1) * u)
        scene.render.filepath = str(dst / f'{i:04d}.jpg' if count > 1 else dst)
        bpy.ops.render.render(write_still=True)
    print(f'TIMELAPSE-PLATE {dst.name} {count} frames {time.monotonic()-clock:.3f}s', flush=True)

manifest = Path(sys.argv[sys.argv.index('--')+1])
for instruction in json.loads(manifest.read_text()):
    render(instruction)
