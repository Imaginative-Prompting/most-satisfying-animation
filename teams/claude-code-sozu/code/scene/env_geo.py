"""Geometry builders for the set: tube meshes (bamboo, branches), the maple leaf, appended Poly Haven models,
geometry-node scatter. Imported by env_build.py."""
import bpy
import bmesh
import math
import os
import random

import numpy as np
from mathutils import Vector, Matrix, Euler, Quaternion

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
LOOP_FRAMES = 900


# ------------------------------------------------------------------------------------------- tube meshes
class MeshAcc:
    """Accumulates tubes into one mesh, with a per-vertex colour attribute (rgb = variation, a = dark band)."""

    def __init__(self):
        self.v, self.f, self.c, self.extra = [], [], [], {}

    def tube(self, pts, radii, sides=8, col=0.5, bands=None, caps=True):
        """pts: list of Vector; radii: float or list; bands: per-ring alpha (0/1) or None."""
        n = len(pts)
        if not isinstance(radii, (list, tuple)):
            radii = [radii] * n
        base = len(self.v)
        # parallel-transport frame
        t0 = (pts[1] - pts[0]).normalized()
        ref = Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0))
        u = t0.cross(ref).normalized()
        for i in range(n):
            if i == 0:
                t = t0
            else:
                t = ((pts[min(i + 1, n - 1)] - pts[i - 1])).normalized()
                tp = (pts[i] - pts[i - 1]).normalized()
                # keep u perpendicular to the new tangent
                u = (u - t * u.dot(t))
                if u.length < 1e-6:
                    u = tp.cross(Vector((0, 0, 1)))
                u.normalize()
            w = t.cross(u).normalized()
            a = bands[i] if bands else 0.0
            for k in range(sides):
                ang = 2 * math.pi * k / sides
                self.v.append(pts[i] + (u * math.cos(ang) + w * math.sin(ang)) * radii[i])
                self.c.append((col, col, col, a))
        for i in range(n - 1):
            for k in range(sides):
                a0 = base + i * sides + k
                a1 = base + i * sides + (k + 1) % sides
                self.f.append((a0, a1, a1 + sides, a0 + sides))
        if caps:
            self.f.append(tuple(base + k for k in reversed(range(sides))))
            self.f.append(tuple(base + (n - 1) * sides + k for k in range(sides)))

    def point(self, p, **attrs):
        """A loose vertex carrying attributes (leaf anchors)."""
        self.v.append(Vector(p))
        self.c.append((0, 0, 0, 0))
        idx = len(self.v) - 1
        for k, val in attrs.items():
            self.extra.setdefault(k, {})[idx] = val

    def to_object(self, name, collection, material=None, attr="cane", smooth=True, origin=None):
        me = bpy.data.meshes.new(name)
        o = Vector(origin) if origin is not None else Vector((0, 0, 0))
        me.from_pydata([tuple(Vector(p) - o) for p in self.v], [], self.f)
        me.update()
        if smooth and me.polygons:
            me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        ca = me.color_attributes.new(name=attr, type="FLOAT_COLOR", domain="POINT")
        ca.data.foreach_set("color", [x for c in self.c for x in c])
        for k, d in self.extra.items():
            sample = next(iter(d.values()))
            if isinstance(sample, (tuple, list, Vector)):
                at = me.attributes.new(k, "FLOAT_VECTOR", "POINT")
                flat = []
                for i in range(len(self.v)):
                    flat.extend(d.get(i, (0.0, 0.0, 0.0)))
                at.data.foreach_set("vector", flat)
            else:
                at = me.attributes.new(k, "FLOAT", "POINT")
                at.data.foreach_set("value", [float(d.get(i, 0.0)) for i in range(len(self.v))])
        ob = bpy.data.objects.new(name, me)
        ob.location = o
        if material:
            me.materials.append(material)
        collection.objects.link(ob)
        return ob


def bamboo_cane(acc, base, top, r0, r1, node_gap, col, sides=6, bulge=1.07, rng=random):
    """A cane from base to top with a dark/pale band and a slight swelling at each node."""
    length = (top - base).length
    d = (top - base) / length
    pts, rad, bands = [base], [r0], [0.0]
    h = node_gap * rng.uniform(0.3, 0.9)
    while h < length - 0.02:
        r = r0 + (r1 - r0) * h / length
        for dh, m, b in ((-0.007, 1.0, 0.0), (0.0, bulge, 1.0), (0.007, 1.0, 0.0)):
            pts.append(base + d * (h + dh))
            rad.append(r * m)
            bands.append(b)
        h += node_gap * rng.uniform(0.9, 1.12)
    pts.append(top)
    rad.append(r1)
    bands.append(0.0)
    acc.tube(pts, rad, sides=sides, col=col, bands=bands)


# ------------------------------------------------------------------------------------------- maple leaf
def maple_leaf_mesh(name, lobes_detail=2, size=0.062):
    """A Japanese maple leaf (7 pointed lobes) lying in XY, stem at the origin, tip toward +Y, face up."""
    lobes = [(0, 1.00), (40, 0.90), (-40, 0.90), (82, 0.68), (-82, 0.68), (128, 0.40), (-128, 0.40)]
    lobes.sort(key=lambda x: x[0])
    c = Vector((0.0, 0.30, 0.0))  # where the lobes meet, a little up from the stem end
    outline = []
    for i, (ang, ln) in enumerate(lobes):
        a = math.radians(ang)
        d = Vector((-math.sin(a), math.cos(a), 0))
        side = Vector((d.y, -d.x, 0))
        tip = c + d * ln * 0.75
        w = 0.105 * ln + 0.03
        # right flank (toward smaller angle), tip, left flank
        if lobes_detail >= 2:
            outline += [c + d * ln * 0.30 + side * w, c + d * ln * 0.52 + side * w * 0.72, tip,
                        c + d * ln * 0.52 - side * w * 0.72, c + d * ln * 0.30 - side * w]
        else:
            outline += [c + d * ln * 0.34 + side * w, tip, c + d * ln * 0.34 - side * w]
        # the sinus between this lobe and the next
        if i < len(lobes) - 1:
            a2 = math.radians((ang + lobes[i + 1][0]) / 2)
            outline.append(c + Vector((-math.sin(a2), math.cos(a2), 0)) * 0.13)
    verts = [c.copy()] + outline
    # gentle cupping: the lobes lift a little toward their tips
    for v in verts:
        r = (v - c).length
        v.z = 0.10 * r * r + 0.02 * math.sin(v.x * 9.0)
    faces = [(0, 1 + k, 1 + (k + 1)) for k in range(len(outline) - 1)]
    # close the fan at the base (between the two lowest lobes), and add the stem
    n0 = len(verts)
    verts += [Vector((-0.012, 0.0, 0.0)), Vector((0.012, 0.0, 0.0)), Vector((0.010, 0.30, 0.0)), Vector((-0.010, 0.30, 0.0))]
    faces.append((n0, n0 + 1, n0 + 2, n0 + 3))
    faces.append((0, 1 + len(outline) - 1, 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v * size) for v in verts], [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    return ob


# ------------------------------------------------------------------------------------------- GN: leaves on anchors
def _gn_group(name):
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    return ng, gi, go


def _named(ng, name, dtype="FLOAT"):
    n = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n.data_type = dtype
    n.inputs["Name"].default_value = name
    return n.outputs["Attribute"]


def _m(ng, op, a, b=None, c=None):
    n = ng.nodes.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if hasattr(v, "is_linked"):
            ng.links.new(v, n.inputs[i])
        else:
            n.inputs[i].default_value = v
    return n.outputs[0]


def gn_leaves(name, leaf_obj, flutter=0.10, cycles=(3, 4, 5)):
    """Instances `leaf_obj` on the loose vertices marked isleaf=1, with rotation 'rot', scale 'scl', and a
    per-leaf flutter that repeats exactly every LOOP_FRAMES frames (whole numbers of cycles only)."""
    ng, gi, go = _gn_group(name)
    L = ng.links.new
    m2p = ng.nodes.new("GeometryNodeMeshToPoints")
    m2p.mode = "VERTICES"
    L(gi.outputs[0], m2p.inputs["Mesh"])
    sel = ng.nodes.new("FunctionNodeCompare")
    sel.data_type = "FLOAT"
    sel.operation = "GREATER_THAN"
    L(_named(ng, "isleaf"), sel.inputs[0])
    sel.inputs[1].default_value = 0.5
    L(sel.outputs["Result"], m2p.inputs["Selection"])
    oi = ng.nodes.new("GeometryNodeObjectInfo")
    oi.inputs["Object"].default_value = leaf_obj
    oi.inputs["As Instance"].default_value = True
    iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    L(m2p.outputs["Points"], iop.inputs["Points"])
    L(oi.outputs["Geometry"], iop.inputs["Instance"])
    e2r = ng.nodes.new("FunctionNodeEulerToRotation")
    L(_named(ng, "rot", "FLOAT_VECTOR"), e2r.inputs["Euler"])
    L(e2r.outputs["Rotation"], iop.inputs["Rotation"])
    L(_named(ng, "scl"), iop.inputs["Scale"])
    # flutter: angle = A * sin(2*pi*(k*frame/LOOP + ph)), k a whole number chosen per leaf
    tm = ng.nodes.new("GeometryNodeInputSceneTime")
    ph = _named(ng, "ph")
    k = _m(ng, "ADD", _m(ng, "FLOOR", _m(ng, "MULTIPLY", ph, float(len(cycles)))), float(cycles[0]))
    theta = _m(ng, "MULTIPLY", _m(ng, "ADD", _m(ng, "MULTIPLY", _m(ng, "DIVIDE", tm.outputs["Frame"], float(LOOP_FRAMES)), k),
                                  _m(ng, "MULTIPLY", ph, 7.0)), 2 * math.pi)
    amp = _m(ng, "MULTIPLY", _named(ng, "flut"), flutter)
    cx = ng.nodes.new("ShaderNodeCombineXYZ")
    L(_m(ng, "MULTIPLY", _m(ng, "SINE", theta), amp), cx.inputs[0])
    L(_m(ng, "MULTIPLY", _m(ng, "SINE", _m(ng, "ADD", theta, 1.3)), _m(ng, "MULTIPLY", amp, 0.6)), cx.inputs[1])
    L(_m(ng, "MULTIPLY", _m(ng, "SINE", _m(ng, "ADD", theta, 2.1)), _m(ng, "MULTIPLY", amp, 0.5)), cx.inputs[2])
    e2r2 = ng.nodes.new("FunctionNodeEulerToRotation")
    L(cx.outputs[0], e2r2.inputs["Euler"])
    rot = ng.nodes.new("GeometryNodeRotateInstances")
    L(iop.outputs["Instances"], rot.inputs["Instances"])
    L(e2r2.outputs["Rotation"], rot.inputs["Rotation"])
    join = ng.nodes.new("GeometryNodeJoinGeometry")
    L(gi.outputs[0], join.inputs[0])
    L(rot.outputs["Instances"], join.inputs[0])
    L(join.outputs[0], go.inputs[0])
    return ng


def gn_scatter(name, collection, density, seed=1, scale=(0.8, 1.5), mask_attr="fuzz", align=0.7):
    """Scatters the objects of `collection` on the faces of the input mesh, density scaled by the point attribute
    `mask_attr` (0..1). Outputs only the instances (the surface itself is another object)."""
    ng, gi, go = _gn_group(name)
    L = ng.links.new
    dp = ng.nodes.new("GeometryNodeDistributePointsOnFaces")
    dp.distribute_method = "RANDOM"
    L(gi.outputs[0], dp.inputs["Mesh"])
    dp.inputs["Density"].default_value = density
    L(_m(ng, "MULTIPLY", _named(ng, mask_attr), density), dp.inputs["Density"])
    dp.inputs["Seed"].default_value = seed
    ci = ng.nodes.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = collection
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    L(dp.outputs["Points"], iop.inputs["Points"])
    L(ci.outputs["Instances"], iop.inputs["Instance"])
    iop.inputs["Pick Instance"].default_value = True
    # upright with a random turn, leaning partly with the surface
    rv = ng.nodes.new("FunctionNodeRandomValue")
    rv.data_type = "FLOAT_VECTOR"
    rv.inputs["Min"].default_value = (-0.35, -0.35, 0.0)
    rv.inputs["Max"].default_value = (0.35, 0.35, 6.2832)
    rv.inputs["Seed"].default_value = seed + 11
    e2r = ng.nodes.new("FunctionNodeEulerToRotation")
    L(rv.outputs["Value"], e2r.inputs["Euler"])
    L(e2r.outputs["Rotation"], iop.inputs["Rotation"])
    rs = ng.nodes.new("FunctionNodeRandomValue")
    rs.data_type = "FLOAT"
    rs.inputs["Min"].default_value = scale[0]
    rs.inputs["Max"].default_value = scale[1]
    rs.inputs["Seed"].default_value = seed + 23
    L(rs.outputs["Value"], iop.inputs["Scale"])
    L(iop.outputs["Instances"], go.inputs[0])
    return ng


# ------------------------------------------------------------------------------------------- appended assets
def append_objects(blend_rel, names):
    """Append named objects from assets/models/<blend_rel>; returns {name: object} (not linked to any collection)."""
    path = os.path.join(ASSETS, "models", blend_rel)
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [n for n in names if n in src.objects]
    out = {}
    for o in dst.objects:
        if o is not None:
            o.location = (0, 0, 0)
            out[o.name] = o
    return out


def place(src, name, collection, loc, rot=(0, 0, 0), scale=1.0):
    """A new object sharing src's mesh."""
    ob = bpy.data.objects.new(name, src.data)
    ob.location = loc
    ob.rotation_euler = rot
    ob.scale = (scale, scale, scale) if not isinstance(scale, (tuple, list)) else scale
    collection.objects.link(ob)
    return ob


def loop_driver(ob, path, index, amp, cycles, phase=0.0, base=0.0):
    """value = base + amp*sin(2*pi*cycles*frame/LOOP + phase): repeats exactly over the loop."""
    fc = ob.driver_add(path, index)
    fc.driver.type = "SCRIPTED"
    fc.driver.expression = f"{base:.6f}+{amp:.6f}*sin(6.283185307*{int(cycles)}*frame/{LOOP_FRAMES}+{phase:.4f})"
    return fc
