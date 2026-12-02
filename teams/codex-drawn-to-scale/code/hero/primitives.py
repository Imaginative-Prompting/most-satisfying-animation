"""Small mesh primitives used to make the two measuring instruments, in case-widths."""
import math

import bpy
from mathutils import Vector

ACTIVE = None


def collection(name):
    global ACTIVE
    ACTIVE = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(ACTIVE)
    return ACTIVE


def linear(code):
    vals = [int(code[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v < .04045 else ((v+.055)/1.055)**2.4 for v in vals) + (1,)


def material(name, color, rough=.4, metal=0, coat=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = linear(color)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    for key, value in [('Base Color',mat.diffuse_color),('Metallic',metal),('Roughness',rough),('Coat Weight',coat),('Coat Roughness',.23)]:
        shader.inputs[key].default_value = value
    return mat


def mesh(name, verts, faces, mat=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    ACTIVE.objects.link(obj)
    if mat: data.materials.append(mat)
    return obj


def bevel(obj, width, segments=3):
    if not width: return obj
    mod = obj.modifiers.new("Rolled edges", 'BEVEL')
    mod.width = width
    mod.segments = segments
    mod.harden_normals = True
    mod = obj.modifiers.new("Face normals", 'WEIGHTED_NORMAL')
    mod.keep_sharp = True
    return obj


def cube(name, pos, size, mat, rounding=0):
    a,b,c = (v/2 for v in size)
    vs=[(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),(-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)]
    obj=mesh(name,vs,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],mat)
    obj.location=pos
    return bevel(obj,rounding,4)


def lathe(name, profile, mat, pos=(0,0,0), axis=(0,0,1), sides=64):
    """Turn a sequence of (height, radius) sections on a machinist's lathe."""
    vs=[(r*math.cos(math.tau*i/sides),r*math.sin(math.tau*i/sides),z) for z,r in profile for i in range(sides)]
    fs=[tuple(range(sides-1,-1,-1))]
    for j in range(len(profile)-1):
        for i in range(sides):
            a=j*sides+i; b=j*sides+(i+1)%sides
            fs.append((a,b,b+sides,a+sides))
    fs.append(tuple(range((len(profile)-1)*sides,len(profile)*sides)))
    obj=mesh(name,vs,fs,mat)
    for p in list(obj.data.polygons)[1:-1]: p.use_smooth=True
    obj.location=pos
    obj.rotation_euler=Vector(axis).to_track_quat('Z','Y').to_euler()
    return obj


def cylinder(name, pos, radius, depth, mat, axis=(0,0,1), rounding=0):
    v=Vector(axis).normalized()
    base=Vector(pos)-v*depth/2
    profile=[(0,radius),(depth,radius)]
    if rounding:
        d=min(rounding,depth*.48)
        profile=[(0,radius-d),(d*.3,radius-d*.3),(d,radius),(depth-d,radius),(depth-d*.3,radius-d*.3),(depth,radius-d)]
    return lathe(name,profile,mat,base,axis)


def path(name, points, radius, mat, loop=False, resolution=3):
    data=bpy.data.curves.new(name,'CURVE')
    data.dimensions='3D'; data.resolution_u=1
    data.bevel_depth=radius; data.bevel_resolution=resolution
    data.use_fill_caps=True
    s=data.splines.new('POLY'); s.points.add(len(points)-1)
    for p,xyz in zip(s.points,points): p.co=(*xyz,1)
    s.use_cyclic_u=loop
    obj=bpy.data.objects.new(name,data)
    ACTIVE.objects.link(obj); data.materials.append(mat)
    return obj


def empty(name):
    obj=bpy.data.objects.new(name,None)
    ACTIVE.objects.link(obj)
    obj.empty_display_type='PLAIN_AXES'; obj.empty_display_size=.09
    return obj


def face_text(name, content, pos, scale, mat, align='CENTER', spacing=1.0):
    ft=bpy.data.curves.new(name,'FONT')
    ft.body=content; ft.align_x=align; ft.align_y='CENTER'; ft.size=scale
    ft.space_character=spacing; ft.extrude=.00015; ft.resolution_u=8
    obj=bpy.data.objects.new(name,ft); ACTIVE.objects.link(obj)
    obj.location=pos; obj.rotation_euler=(math.pi/2,0,0); ft.materials.append(mat)
    return obj


def bezier_outline(segments, count=10):
    out=[]
    for a,b,c,d in segments:
        for i in range(count):
            t=i/count; u=1-t
            out.append(tuple(u**3*a[k]+3*u*u*t*b[k]+3*u*t*t*c[k]+t**3*d[k] for k in range(2)))
    return out


def casing(name, outline, rings, loc, mat):
    """Press parallel outline contours into a shell. Each ring gives Y and X/Z scale."""
    n=len(outline); vs=[]
    for y,sx,sz in rings:
        vs.extend((x*sx,y,(z-.49)*sz+.49) for x,z in outline)
    fs=[tuple(range(n))]
    for j in range(len(rings)-1):
        for i in range(n):
            a=j*n+i; b=j*n+(i+1)%n
            fs.append((a+n,b+n,b,a))
    fs.append(tuple(reversed(range((len(rings)-1)*n,len(rings)*n))))
    obj=mesh(name,vs,[tuple(reversed(f)) for f in fs],mat); obj.location=loc
    for p in list(obj.data.polygons)[1:-1]: p.use_smooth=True
    return obj
