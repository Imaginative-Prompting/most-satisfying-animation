"""The sweep: fallen crumbs, the brush, the pour, the sand rising flush in the next mold.  OWNER: loop5-opus.

DELIVERED VERSION: plays back the v18 caches (cache/sand_K_v18_*, sand_K_latest.txt) with the grain bed on the sand in
the cup (OPUS_fill_bed3).  Render with SAND_SURFACE unset/0 (skin off).  sand_v18_lump.py is the superseded first-pass
variant (smooth mound), kept only to reproduce frames rendered before 23:00.

Called by build.py:
    sand.build(k, parent, sculpture_obj=None, next_sculpture_obj=None, seed=k) -> dict of objects

Everything is created in station k's level units and parented to `parent` (no extra scale).  Grains are one point
mesh ("SandGrains_k") with per-point attributes (R radius, rot euler, sq squash, tint); a Geometry Nodes modifier
instances a lumpy low-poly grain on every point.  Nothing here needs Python at render time.
"""
import importlib
import math
import os
import sys

import bpy
import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import common as C
import sand_sim
import brush as BR


def srgb(hexstr, a=1.0):
    return BR.srgb(hexstr, a)


# ------------------------------------------------------------------ materials

def grain_material():
    """Damp sand for loose grains: per-grain tint (instancer attribute) between shadowy and sunlit sand,
    a few dark mineral grains and a few clear quartz glints."""
    m = bpy.data.materials.get("OPUS_grain")
    if m:
        return m
    m, nt, bsdf = BR._new_mat("OPUS_grain")
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_type = "INSTANCER"
    at.attribute_name = "tint"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    el = ramp.color_ramp.elements
    # Neon's sand palette (sculpt.sand_material), a shade deeper: these are damp crumbs, not the sunlit face
    el[0].position, el[0].color = 0.0, srgb("#8A6A44")      # rare darker mineral grain
    el[1].position, el[1].color = 0.04, srgb("#A9844F")
    for pos_, hx in ((0.25, "#BC9862"), (0.60, "#C9A66E"), (0.90, "#D3B47F"), (0.97, "#E2CDA2")):
        e = el.new(pos_)
        e.color = srgb(hx)
    nt.links.new(at.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["From Min"].default_value = 0.95
    rr.inputs["From Max"].default_value = 0.975
    rr.inputs["To Min"].default_value = 0.90
    rr.inputs["To Max"].default_value = 0.45
    nt.links.new(at.outputs["Fac"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])
    BR._set(bsdf, Specular_IOR_Level=0.25, Diffuse_Roughness=0.8)
    return m


def _sand_material():
    try:
        sculpt = importlib.import_module("sculpt")
        return sculpt.sand_material()
    except Exception as e:
        print("[sand] sculpt.sand_material unavailable:", repr(e))
        return grain_material()


# ------------------------------------------------------------------ grain instancer (geometry nodes)

def _grain_gn():
    name = "OPUS_grain_instancer"
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")

    def named(attr, dtype):
        n = N.new("GeometryNodeInputNamedAttribute")
        n.data_type = dtype
        n.inputs["Name"].default_value = attr
        return n.outputs["Attribute"]

    # the grain: a subdivided icosphere pushed about by noise (a lumpy, slightly angular sand grain)
    ico = N.new("GeometryNodeMeshIcoSphere")
    ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Subdivisions"].default_value = 2
    pos = N.new("GeometryNodeInputPosition")
    noi = N.new("ShaderNodeTexNoise")
    noi.inputs["Scale"].default_value = 1.6
    noi.inputs["Detail"].default_value = 1.0
    noi.inputs["Roughness"].default_value = 0.4
    L.new(pos.outputs[0], noi.inputs["Vector"])
    sub = N.new("ShaderNodeMath")
    sub.operation = "MULTIPLY_ADD"
    L.new(noi.outputs["Fac"], sub.inputs[0])
    sub.inputs[1].default_value = 0.9
    sub.inputs[2].default_value = 0.55
    vs = N.new("ShaderNodeVectorMath")
    vs.operation = "SCALE"
    L.new(pos.outputs[0], vs.inputs[0])
    L.new(sub.outputs[0], vs.inputs["Scale"])
    sp = N.new("GeometryNodeSetPosition")
    L.new(ico.outputs["Mesh"], sp.inputs["Geometry"])
    L.new(vs.outputs[0], sp.inputs["Position"])
    smat = N.new("GeometryNodeSetMaterial")
    smat.inputs["Material"].default_value = grain_material()
    L.new(sp.outputs[0], smat.inputs["Geometry"])
    shs = N.new("GeometryNodeSetShadeSmooth")
    L.new(smat.outputs[0], shs.inputs["Geometry"])

    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(gi.outputs[0], iop.inputs["Points"])
    L.new(shs.outputs[0], iop.inputs["Instance"])
    e2r = N.new("FunctionNodeEulerToRotation")
    L.new(named("rot", "FLOAT_VECTOR"), e2r.inputs[0])
    L.new(e2r.outputs[0], iop.inputs["Rotation"])
    sc = N.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    L.new(named("sq", "FLOAT_VECTOR"), sc.inputs[0])
    L.new(named("R", "FLOAT"), sc.inputs["Scale"])
    L.new(sc.outputs[0], iop.inputs["Scale"])
    L.new(iop.outputs["Instances"], go.inputs[0])
    return ng


def _points_object(name, st, parent):
    n = len(st["R"])
    me = bpy.data.meshes.new(name)
    me.vertices.add(n)
    me.vertices.foreach_set("co", st["P"].reshape(-1).astype(np.float32))
    for attr, dtype, key in (("R", "FLOAT", "R"), ("tint", "FLOAT", "tint"), ("rot", "FLOAT_VECTOR", "rot"),
                             ("sq", "FLOAT_VECTOR", "sq")):
        a = me.attributes.new(attr, dtype, "POINT")
        a.data.foreach_set("value" if dtype == "FLOAT" else "vector", st[key].reshape(-1).astype(np.float32))
    a = me.attributes.new("cluster", "INT", "POINT")
    a.data.foreach_set("value", st["cluster"].astype(np.int32))
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    mod = ob.modifiers.new("grains", "NODES")
    mod.node_group = _grain_gn()
    return ob


# ------------------------------------------------------------------ playback of the simulated caches

def _cache(k, tag, part):
    return os.path.join(C.ROOT, "cache", f"sand_{k}_{tag}_{part}")


def latest_tag(k):
    p = os.path.join(C.ROOT, "cache", f"sand_{k}_latest.txt")
    if os.path.exists(p):
        t = open(p).read().strip()
        if os.path.exists(_cache(k, t, "grains.pc2")):
            return t
    return None


def _pc2_count(path):
    import struct
    with open(path, "rb") as fh:
        h = fh.read(32)
    return struct.unpack("<i", h[16:20])[0], struct.unpack("<i", h[28:32])[0]


def _pc2_frame0(path, n):
    with open(path, "rb") as fh:
        fh.seek(32)
        return np.frombuffer(fh.read(n * 12), "<f4").reshape(n, 3)


def _meshcache(ob, path):
    m = ob.modifiers.new("simcache", "MESH_CACHE")
    m.cache_format = "PC2"
    m.filepath = path
    m.frame_start = 0.0
    m.frame_scale = 1.0
    m.play_mode = "SCENE"
    m.time_mode = "FRAME"
    m.interpolation = "NONE"
    m.deform_mode = "OVERWRITE"
    return m


GRAIN_DRAW_SCALE = 1.0     # drawn at their collision radius (v30: fine sand, no popcorn)
SURFACE = False            # damp-sand skin over the grain cloud (density-driven radius from the cache aux.y)
SURF_RADIUS = 1.0          # x the per-grain skin radius the sim wrote (aux.y: crowded grains only)
if os.environ.get("SAND_SURFACE") is not None:
    SURFACE = os.environ["SAND_SURFACE"] not in ("0", "", "off")
SURF_VOXEL = 0.0011


def _grain_cache_gn():
    """3N points from the cache: [0,N) positions, [N,2N) rotation vectors, [2N,3N) (visible, 0, 0)."""
    name = "OPUS_grain_cache_instancer"
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    sN = ng.interface.new_socket("N", in_out="INPUT", socket_type="NodeSocketInt")
    sN.default_value = 1
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    idx = N.new("GeometryNodeInputIndex")
    pos = N.new("GeometryNodeInputPosition")

    def math_(op, a, b):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for k_, v in ((0, a), (1, b)):
            if isinstance(v, (int, float)):
                n.inputs[k_].default_value = v
            else:
                L.new(v, n.inputs[k_])
        return n.outputs[0]

    def sample(offset_mult):
        si = N.new("GeometryNodeSampleIndex")
        si.data_type = "FLOAT_VECTOR"
        si.domain = "POINT"
        si.clamp = True
        L.new(gi.outputs["Geometry"], si.inputs["Geometry"])
        L.new(pos.outputs[0], si.inputs["Value"])
        L.new(math_("ADD", idx.outputs[0], math_("MULTIPLY", gi.outputs["N"], offset_mult)), si.inputs["Index"])
        return si.outputs[0]

    st1 = N.new("GeometryNodeStoreNamedAttribute")
    st1.data_type = "FLOAT_VECTOR"
    st1.inputs["Name"].default_value = "drot"
    L.new(gi.outputs["Geometry"], st1.inputs["Geometry"])
    L.new(sample(1.0), st1.inputs["Value"])
    st2 = N.new("GeometryNodeStoreNamedAttribute")
    st2.data_type = "FLOAT_VECTOR"
    st2.inputs["Name"].default_value = "aux"
    L.new(st1.outputs[0], st2.inputs["Geometry"])
    L.new(sample(2.0), st2.inputs["Value"])
    # keep index < N and visible
    na = N.new("GeometryNodeInputNamedAttribute")
    na.data_type = "FLOAT_VECTOR"
    na.inputs["Name"].default_value = "aux"
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(na.outputs["Attribute"], sep.inputs[0])
    hidden = math_("LESS_THAN", sep.outputs[0], 0.5)
    beyond = math_("GREATER_THAN", idx.outputs[0], math_("SUBTRACT", gi.outputs["N"], 0.5))
    sel = math_("MAXIMUM", hidden, beyond)
    stid = N.new("GeometryNodeStoreNamedAttribute")
    stid.data_type = "INT"
    stid.inputs["Name"].default_value = "id"     # stable instance ids: motion blur matches grains across frames
    L.new(st2.outputs[0], stid.inputs["Geometry"])
    L.new(idx.outputs[0], stid.inputs["Value"])
    dg = N.new("GeometryNodeDeleteGeometry")
    dg.domain = "POINT"
    L.new(stid.outputs[0], dg.inputs["Geometry"])
    L.new(sel, dg.inputs["Selection"])
    m2p = N.new("GeometryNodeMeshToPoints")
    L.new(dg.outputs[0], m2p.inputs["Mesh"])
    # grain shape (as in the static instancer)
    ico = N.new("GeometryNodeMeshIcoSphere")
    ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Subdivisions"].default_value = 1
    p2 = N.new("GeometryNodeInputPosition")
    noi = N.new("ShaderNodeTexNoise")
    noi.inputs["Scale"].default_value = 1.3
    noi.inputs["Detail"].default_value = 2.0
    L.new(p2.outputs[0], noi.inputs["Vector"])
    sub = N.new("ShaderNodeMath")
    sub.operation = "MULTIPLY_ADD"
    L.new(noi.outputs["Fac"], sub.inputs[0])
    sub.inputs[1].default_value = 0.6
    sub.inputs[2].default_value = 0.72
    vs = N.new("ShaderNodeVectorMath")
    vs.operation = "SCALE"
    L.new(p2.outputs[0], vs.inputs[0])
    L.new(sub.outputs[0], vs.inputs["Scale"])
    sp = N.new("GeometryNodeSetPosition")
    L.new(ico.outputs["Mesh"], sp.inputs["Geometry"])
    L.new(vs.outputs[0], sp.inputs["Position"])
    smat = N.new("GeometryNodeSetMaterial")
    smat.inputs["Material"].default_value = grain_material()
    L.new(sp.outputs[0], smat.inputs["Geometry"])
    shs = N.new("GeometryNodeSetShadeSmooth")
    L.new(smat.outputs[0], shs.inputs["Geometry"])
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(m2p.outputs[0], iop.inputs["Points"])
    L.new(shs.outputs[0], iop.inputs["Instance"])
    nr = N.new("GeometryNodeInputNamedAttribute")
    nr.data_type = "FLOAT_VECTOR"
    nr.inputs["Name"].default_value = "drot"
    ln = N.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    L.new(nr.outputs["Attribute"], ln.inputs[0])
    nz = N.new("ShaderNodeVectorMath")
    nz.operation = "NORMALIZE"
    L.new(nr.outputs["Attribute"], nz.inputs[0])
    aa = N.new("FunctionNodeAxisAngleToRotation")
    L.new(nz.outputs[0], aa.inputs["Axis"])
    L.new(ln.outputs["Value"], aa.inputs["Angle"])
    L.new(aa.outputs[0], iop.inputs["Rotation"])
    sqn = N.new("GeometryNodeInputNamedAttribute")
    sqn.data_type = "FLOAT_VECTOR"
    sqn.inputs["Name"].default_value = "sq"
    rn = N.new("GeometryNodeInputNamedAttribute")
    rn.data_type = "FLOAT"
    rn.inputs["Name"].default_value = "R"
    scv = N.new("ShaderNodeVectorMath")
    scv.operation = "SCALE"
    L.new(sqn.outputs["Attribute"], scv.inputs[0])
    rs = N.new("ShaderNodeMath")
    rs.operation = "MULTIPLY"
    L.new(rn.outputs["Attribute"], rs.inputs[0])
    rs.inputs[1].default_value = GRAIN_DRAW_SCALE
    # aux.z: a stray grain shrinking away (0 = full size, 1 = gone)
    nax = N.new("GeometryNodeInputNamedAttribute")
    nax.data_type = "FLOAT_VECTOR"
    nax.inputs["Name"].default_value = "aux"
    sxz = N.new("ShaderNodeSeparateXYZ")
    L.new(nax.outputs["Attribute"], sxz.inputs[0])
    keep = N.new("ShaderNodeMath")
    keep.operation = "SUBTRACT"
    keep.inputs[0].default_value = 1.0
    L.new(sxz.outputs[2], keep.inputs[1])
    rs2 = N.new("ShaderNodeMath")
    rs2.operation = "MULTIPLY"
    L.new(rs.outputs[0], rs2.inputs[0])
    L.new(keep.outputs[0], rs2.inputs[1])
    L.new(rs2.outputs[0], scv.inputs["Scale"])
    L.new(scv.outputs[0], iop.inputs["Scale"])
    out_geo = iop.outputs["Instances"]
    if SURFACE:
        # a continuous damp-sand skin over the grains: points -> fog volume -> mesh, smoothed, Neon's sand material
        rr = N.new("GeometryNodeInputNamedAttribute")
        rr.data_type = "FLOAT_VECTOR"
        rr.inputs["Name"].default_value = "aux"
        sx = N.new("ShaderNodeSeparateXYZ")
        L.new(rr.outputs["Attribute"], sx.inputs[0])
        rmul = N.new("ShaderNodeMath")
        rmul.operation = "MULTIPLY"
        L.new(sx.outputs[1], rmul.inputs[0])
        rmul.inputs[1].default_value = SURF_RADIUS
        p2v = N.new("GeometryNodePointsToVolume")
        L.new(m2p.outputs[0], p2v.inputs["Points"])
        p2v.inputs["Density"].default_value = 1.0
        p2v.inputs["Resolution Mode"].default_value = "Size"
        p2v.inputs["Voxel Size"].default_value = SURF_VOXEL
        L.new(rmul.outputs[0], p2v.inputs["Radius"])
        v2m = N.new("GeometryNodeVolumeToMesh")
        L.new(p2v.outputs[0], v2m.inputs["Volume"])
        v2m.inputs["Resolution Mode"].default_value = "Grid"
        v2m.inputs["Threshold"].default_value = 0.5
        v2m.inputs["Adaptivity"].default_value = 0.0
        blur = N.new("GeometryNodeBlurAttribute")
        blur.data_type = "FLOAT_VECTOR"
        p3 = N.new("GeometryNodeInputPosition")
        L.new(p3.outputs[0], blur.inputs["Value"])
        blur.inputs["Iterations"].default_value = 4
        blur.inputs["Weight"].default_value = 1.0
        sp3 = N.new("GeometryNodeSetPosition")
        L.new(v2m.outputs[0], sp3.inputs["Geometry"])
        L.new(blur.outputs[0], sp3.inputs["Position"])
        sm3 = N.new("GeometryNodeSetMaterial")
        sm3.inputs["Material"].default_value = _sand_material()
        L.new(sp3.outputs[0], sm3.inputs["Geometry"])
        ss3 = N.new("GeometryNodeSetShadeSmooth")
        L.new(sm3.outputs[0], ss3.inputs["Geometry"])
        jn = N.new("GeometryNodeJoinGeometry")
        L.new(ss3.outputs[0], jn.inputs[0])
        L.new(iop.outputs["Instances"], jn.inputs[0])
        out_geo = jn.outputs[0]
    L.new(out_geo, go.inputs[0])
    return ng


def _fill_bed_gn():
    """a bed of grains over the whole sand surface in the mold (so the mound reads as the grains that just fell on
    it); each grain shrinks smoothly to nothing as its spot nears the flush rim plane (local z -> 0 in the next
    sculpture's space), so nothing pops as the sand rises past the rim and the struck-flush face stays exactly
    as it is"""
    name = "OPUS_fill_bed3"
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    # one grain per surface vertex and per face centre: fixed identities that ride the cached surface (no crawl)
    mv = N.new("GeometryNodeMeshToPoints")
    mv.mode = "VERTICES"
    L.new(gi.outputs[0], mv.inputs["Mesh"])
    mf = N.new("GeometryNodeMeshToPoints")
    mf.mode = "FACES"
    L.new(gi.outputs[0], mf.inputs["Mesh"])
    jp = N.new("GeometryNodeJoinGeometry")
    L.new(mv.outputs[0], jp.inputs[0])
    L.new(mf.outputs[0], jp.inputs[0])
    jit = N.new("FunctionNodeRandomValue")
    jit.data_type = "FLOAT_VECTOR"
    jit.inputs["Min"].default_value = (-0.007, -0.007, 0.004)    # local units; +z = into the sand
    jit.inputs["Max"].default_value = (0.007, 0.007, 0.008)
    jit.inputs["Seed"].default_value = 21
    spp = N.new("GeometryNodeSetPosition")
    L.new(jp.outputs[0], spp.inputs["Geometry"])
    L.new(jit.outputs["Value"], spp.inputs["Offset"])
    ico = N.new("GeometryNodeMeshIcoSphere")
    ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Subdivisions"].default_value = 1
    p2 = N.new("GeometryNodeInputPosition")
    noi = N.new("ShaderNodeTexNoise")
    noi.inputs["Scale"].default_value = 1.3
    L.new(p2.outputs[0], noi.inputs["Vector"])
    ma = N.new("ShaderNodeMath")
    ma.operation = "MULTIPLY_ADD"
    L.new(noi.outputs["Fac"], ma.inputs[0])
    ma.inputs[1].default_value = 1.3
    ma.inputs[2].default_value = 0.4
    vs = N.new("ShaderNodeVectorMath")
    vs.operation = "SCALE"
    L.new(p2.outputs[0], vs.inputs[0])
    L.new(ma.outputs[0], vs.inputs["Scale"])
    sp = N.new("GeometryNodeSetPosition")
    L.new(ico.outputs["Mesh"], sp.inputs["Geometry"])
    L.new(vs.outputs[0], sp.inputs["Position"])
    sm = N.new("GeometryNodeSetMaterial")
    sm.inputs["Material"].default_value = grain_material()
    L.new(sp.outputs[0], sm.inputs["Geometry"])
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(spp.outputs[0], iop.inputs["Points"])
    L.new(sm.outputs[0], iop.inputs["Instance"])
    rv = N.new("FunctionNodeRandomValue")
    rv.data_type = "FLOAT_VECTOR"
    rv.inputs["Min"].default_value = (-3.2, -3.2, -3.2)
    rv.inputs["Max"].default_value = (3.2, 3.2, 3.2)
    e2r = N.new("FunctionNodeEulerToRotation")
    L.new(rv.outputs["Value"], e2r.inputs[0])
    L.new(e2r.outputs[0], iop.inputs["Rotation"])
    rs = N.new("FunctionNodeRandomValue")
    rs.data_type = "FLOAT"
    rs.inputs["Min"].default_value = 0.016       # local units (x8): grain radius ~0.002-0.0037 in the station's
    rs.inputs["Max"].default_value = 0.030
    rs.inputs["Seed"].default_value = 3
    # fade with closeness to the flush plane: |z| / 0.03, clamped
    p3 = N.new("GeometryNodeInputPosition")
    sx = N.new("ShaderNodeSeparateXYZ")
    L.new(p3.outputs[0], sx.inputs[0])
    ab = N.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    L.new(sx.outputs[2], ab.inputs[0])
    fd = N.new("ShaderNodeMapRange")
    fd.inputs["From Min"].default_value = 0.004
    fd.inputs["From Max"].default_value = 0.035
    fd.inputs["To Min"].default_value = 0.0
    fd.inputs["To Max"].default_value = 1.0
    fd.clamp = True
    L.new(ab.outputs[0], fd.inputs["Value"])
    # and only where there is sand: depth over the empty cup's floor (rest_z, local +z is deeper) > ~0.02
    rz = N.new("GeometryNodeInputNamedAttribute")
    rz.data_type = "FLOAT"
    rz.inputs["Name"].default_value = "rest_z"
    dep = N.new("ShaderNodeMath")
    dep.operation = "SUBTRACT"
    L.new(rz.outputs["Attribute"], dep.inputs[0])
    L.new(sx.outputs[2], dep.inputs[1])
    fd2 = N.new("ShaderNodeMapRange")
    fd2.inputs["From Min"].default_value = 0.006
    fd2.inputs["From Max"].default_value = 0.030
    fd2.inputs["To Min"].default_value = 0.0
    fd2.inputs["To Max"].default_value = 1.0
    fd2.clamp = True
    L.new(dep.outputs[0], fd2.inputs["Value"])
    mn = N.new("ShaderNodeMath")
    mn.operation = "MINIMUM"
    L.new(fd.outputs["Result"], mn.inputs[0])
    L.new(fd2.outputs["Result"], mn.inputs[1])
    mul = N.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    L.new(rs.outputs["Value"], mul.inputs[0])
    L.new(mn.outputs[0], mul.inputs[1])
    L.new(mul.outputs[0], iop.inputs["Scale"])
    rt = N.new("FunctionNodeRandomValue")
    rt.data_type = "FLOAT"
    rt.inputs["Seed"].default_value = 11
    sti = N.new("GeometryNodeStoreNamedAttribute")
    sti.data_type = "FLOAT"
    sti.domain = "INSTANCE"
    sti.inputs["Name"].default_value = "tint"
    L.new(iop.outputs["Instances"], sti.inputs["Geometry"])
    L.new(rt.outputs["Value"], sti.inputs["Value"])
    jn = N.new("GeometryNodeJoinGeometry")
    L.new(gi.outputs[0], jn.inputs[0])
    L.new(sti.outputs[0], jn.inputs[0])
    L.new(jn.outputs[0], go.inputs[0])
    return ng


def _fleck_gn():
    """the dust film: per-fleck land point + timing as attributes; position and visibility from Scene Time"""
    name = "OPUS_flecks"
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")

    def attr(nm, dt="FLOAT"):
        n = N.new("GeometryNodeInputNamedAttribute")
        n.data_type = dt
        n.inputs["Name"].default_value = nm
        return n.outputs["Attribute"]

    def m(op, a_, b_=None, c_=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i_, v in enumerate((a_, b_, c_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i_].default_value = v
            else:
                L.new(v, n.inputs[i_])
        return n.outputs[0]

    def vm(op, a_, b_=None, sc=None):
        n = N.new("ShaderNodeVectorMath")
        n.operation = op
        L.new(a_, n.inputs[0])
        if b_ is not None:
            L.new(b_, n.inputs[1])
        if sc is not None:
            if isinstance(sc, (int, float)):
                n.inputs["Scale"].default_value = sc
            else:
                L.new(sc, n.inputs["Scale"])
        return n.outputs[0]

    st = N.new("GeometryNodeInputSceneTime")
    t = st.outputs["Seconds"]
    t0, t1, tr = attr("t0"), attr("t1"), attr("tr")
    u = m("DIVIDE", m("SUBTRACT", t, t0), m("MAXIMUM", m("SUBTRACT", t1, t0), 1e-4))
    uc = N.new("ShaderNodeClamp")
    L.new(u, uc.inputs["Value"])
    u = uc.outputs[0]
    om = m("SUBTRACT", 1.0, u)                      # 1 -> 0 through the fall
    pos = N.new("GeometryNodeInputPosition")
    horiz = vm("SCALE", attr("d", "FLOAT_VECTOR"), sc=om)
    hz = m("MULTIPLY", attr("h"), m("SUBTRACT", 1.0, m("MULTIPLY", u, u)))
    cz = N.new("ShaderNodeCombineXYZ")
    L.new(hz, cz.inputs["Z"])
    off = vm("ADD", vm("SCALE", horiz, sc=-1.0), cz.outputs[0])
    fid = N.new("GeometryNodeStoreNamedAttribute")
    fid.data_type = "INT"
    fid.inputs["Name"].default_value = "id"
    L.new(gi.outputs[0], fid.inputs["Geometry"])
    L.new(N.new("GeometryNodeInputIndex").outputs[0], fid.inputs["Value"])
    spn = N.new("GeometryNodeSetPosition")
    L.new(fid.outputs[0], spn.inputs["Geometry"])
    L.new(off, spn.inputs["Offset"])
    # visible from t0 until the bristles cover it
    vis = m("MULTIPLY", m("GREATER_THAN", t, t0), m("LESS_THAN", t, tr))
    hide = m("LESS_THAN", vis, 0.5)
    dg = N.new("GeometryNodeDeleteGeometry")
    dg.domain = "POINT"
    L.new(spn.outputs[0], dg.inputs["Geometry"])
    L.new(hide, dg.inputs["Selection"])
    m2p = N.new("GeometryNodeMeshToPoints")
    L.new(dg.outputs[0], m2p.inputs["Mesh"])
    ico = N.new("GeometryNodeMeshIcoSphere")
    ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Subdivisions"].default_value = 1
    p2 = N.new("GeometryNodeInputPosition")
    noi = N.new("ShaderNodeTexNoise")
    noi.inputs["Scale"].default_value = 1.1
    L.new(p2.outputs[0], noi.inputs["Vector"])
    sc_ = m("MULTIPLY_ADD", noi.outputs["Fac"], 1.2, 0.4)
    sp = N.new("GeometryNodeSetPosition")
    L.new(ico.outputs["Mesh"], sp.inputs["Geometry"])
    L.new(vm("SCALE", p2.outputs[0], sc=sc_), sp.inputs["Position"])
    smat = N.new("GeometryNodeSetMaterial")
    smat.inputs["Material"].default_value = grain_material()
    L.new(sp.outputs[0], smat.inputs["Geometry"])
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(m2p.outputs[0], iop.inputs["Points"])
    L.new(smat.outputs[0], iop.inputs["Instance"])
    rot = N.new("ShaderNodeCombineXYZ")
    L.new(m("MULTIPLY", attr("yaw"), 0.07), rot.inputs["X"])
    L.new(attr("yaw"), rot.inputs["Z"])
    e2r = N.new("FunctionNodeEulerToRotation")
    L.new(rot.outputs[0], e2r.inputs[0])
    L.new(e2r.outputs[0], iop.inputs["Rotation"])
    scl = N.new("ShaderNodeCombineXYZ")
    sz = m("MULTIPLY", attr("size"), 0.5)
    L.new(sz, scl.inputs["X"])
    L.new(m("MULTIPLY", sz, 0.75), scl.inputs["Y"])
    L.new(m("MULTIPLY", sz, attr("flat")), scl.inputs["Z"])
    L.new(scl.outputs[0], iop.inputs["Scale"])
    L.new(iop.outputs["Instances"], go.inputs[0])
    return ng


def _build_flecks(k, tag, parent):
    p = _cache(k, tag, "flecks.npz")
    if not os.path.exists(p):
        return None
    d = np.load(p)
    n = len(d["t0"])
    me = bpy.data.meshes.new(f"SandFlecks_{k}")
    me.vertices.add(n)
    me.vertices.foreach_set("co", d["land"].reshape(-1).astype(np.float32))
    for nm in ("t0", "t1", "tr", "h", "size", "yaw", "tint", "flat"):
        a = me.attributes.new(nm, "FLOAT", "POINT")
        a.data.foreach_set("value", d[nm].astype(np.float32))
    a = me.attributes.new("d", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", d["d"].reshape(-1).astype(np.float32))
    me.update()
    ob = bpy.data.objects.new(f"SandFlecks_{k}", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    mod = ob.modifiers.new("flecks", "NODES")
    mod.node_group = _fleck_gn()
    return ob


def _key_visibility(obs, vis_fn):
    """hide_render / hide_viewport keyed per frame (constant), on every object given"""
    for o in obs:
        prev = None
        for f in range(0, C.SEG_FRAMES + 1):
            v = bool(vis_fn(f / C.FPS))
            if v != prev or f in (0, C.SEG_FRAMES):
                o.hide_render = not v
                o.hide_viewport = not v
                o.keyframe_insert("hide_render", frame=f)
                o.keyframe_insert("hide_viewport", frame=f)
                prev = v
        _interp(o, "CONSTANT")


def _fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    out = []
    try:
        for layer in ad.action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out.extend(cb.fcurves)
    except Exception:
        out = list(getattr(ad.action, "fcurves", []))
    return out


def _interp(idb, mode):
    for fc in _fcurves(idb):
        for kp in fc.keyframe_points:
            kp.interpolation = mode


def _build_cached(k, tag, parent):
    sc = bpy.context.scene
    made = {}
    # grains
    gpath = _cache(k, tag, "grains.pc2")
    n3, nf = _pc2_count(gpath)
    N = n3 // 3
    st = np.load(_cache(k, tag, "static.npz"))
    me = bpy.data.meshes.new(f"SandGrains_{k}")
    me.vertices.add(n3)
    me.vertices.foreach_set("co", _pc2_frame0(gpath, n3).reshape(-1).astype(np.float32))
    for attr, dtype, arr in (("R", "FLOAT", st["R"]), ("tint", "FLOAT", st["tint"]), ("sq", "FLOAT_VECTOR", st["sq"])):
        full = np.concatenate([arr, arr, arr]).astype(np.float32)
        a = me.attributes.new(attr, dtype, "POINT")
        a.data.foreach_set("value" if dtype == "FLOAT" else "vector", full.reshape(-1))
    me.update()
    ob = bpy.data.objects.new(f"SandGrains_{k}", me)
    sc.collection.objects.link(ob)
    ob.parent = parent
    _meshcache(ob, gpath)
    gm = ob.modifiers.new("grains", "NODES")
    gm.node_group = _grain_cache_gn()
    _set_modifier_input(gm, "N", N)
    made["grains"] = ob
    # brush
    lay = _cache(k, tag, "bristle_layout.npz")
    layout = None
    if os.path.exists(lay):
        d = np.load(lay)
        layout = (d["roots"], d["tips"])
    b = BR.make_brush(f"Brush_{k}", parent, seed=k, layout=layout)
    bz = np.load(_cache(k, tag, "brush.npz"))
    root = b["root"]
    root.rotation_mode = "XYZ"
    poses = np.array(bz["pose"], dtype=float)
    poses[:, 3] = np.unwrap(poses[:, 3])          # no 2*pi jumps between frames (motion blur would spin it)
    poses[:, 4] = np.unwrap(poses[:, 4])
    for f, p in enumerate(poses):
        root.location = (p[0], p[1], p[2])
        root.rotation_euler = (p[4], p[5] if len(p) > 5 else 0.0, p[3])
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
    _interp(root, "LINEAR")
    visarr = bz["vis"]
    _key_visibility([root] + list(root.children_recursive),
                    lambda s: visarr[min(int(round(s * C.FPS)), len(visarr) - 1)])
    br = b["bristles"]
    mc = _meshcache(br, _cache(k, tag, "bristles.pc2"))
    # the cache must run before the bristle geometry nodes
    while br.modifiers[0].name != mc.name:
        bpy.context.view_layer.objects.active = br
        with bpy.context.temp_override(object=br):
            bpy.ops.object.modifier_move_up(modifier=mc.name)
    made["brush"] = root
    made["brush_parts"] = b
    # the sand rising in the next mold, in the next sculpture's own space (as build.py rides it in the mold)
    if not os.path.exists(_cache(k, tag, "fill.npz")):
        return made           # v20+: the fill is the next sculpture cut at the landed level (_build_fill_v20)
    fz = np.load(_cache(k, tag, "fill.npz"))
    fme = bpy.data.meshes.new(f"SandFill_{k}")
    rest = fz["rest"]
    faces = fz["faces"]
    fme.vertices.add(len(rest))
    fme.vertices.foreach_set("co", rest.reshape(-1).astype(np.float32))
    fme.loops.add(len(faces) * 4)
    fme.polygons.add(len(faces))
    fme.loops.foreach_set("vertex_index", faces.reshape(-1).astype(np.int32))
    fme.polygons.foreach_set("loop_start", (np.arange(len(faces)) * 4).astype(np.int32))
    fme.update(calc_edges=True)
    for p in fme.polygons:
        p.use_smooth = True
    a_ = fme.attributes.new("rest_z", "FLOAT", "POINT")
    a_.data.foreach_set("value", rest[:, 2].astype(np.float32))
    fme.materials.append(_sand_material())
    fo = bpy.data.objects.new(f"SandFill_{k}", fme)
    sc.collection.objects.link(fo)
    fo.parent = parent
    fo.location = (0.0, C.MOLD_WAIT_Y / C.SCALE, (C.Z_FLOOR + C.HM) / C.SCALE)
    fo.rotation_euler = (math.pi, 0.0, 0.0)
    s8 = 1.0 / C.SCALE
    fo.scale = (s8, s8, s8)
    _meshcache(fo, _cache(k, tag, "fill.pc2"))
    bed = fo.modifiers.new("bed", "NODES")
    bed.node_group = _fill_bed_gn()
    _key_visibility([fo], lambda s: 4.5 <= s < C.EV["flip0"] - 1e-6)
    made["fill"] = fo
    fl = _build_flecks(k, tag, parent)
    if fl is not None:
        made["flecks"] = fl
    return made


def _set_modifier_input(mod, name, value):
    ng = mod.node_group
    for item in ng.interface.items_tree:
        if getattr(item, "in_out", None) == "INPUT" and item.name == name:
            try:
                getattr(mod.properties.inputs, item.identifier).value = value
            except AttributeError:
                mod[item.identifier] = value
            return
    raise KeyError(name)


def _fill_cut_gn():
    """the next sculpture's mesh cut flat at depth d (its local z: 0 = the mold's mouth/rim, HS = the bottom), the
    depth read from an empty's z (keyed per frame from the sim's landed volume); d <= 0 gives the whole sculpture"""
    name = "OPUS_fill_cut"
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    so = ng.interface.new_socket("Level", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    oi = N.new("GeometryNodeObjectInfo")
    oi.transform_space = "ORIGINAL"
    L.new(gi.outputs["Level"], oi.inputs["Object"])
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(oi.outputs["Location"], sep.inputs[0])
    d = sep.outputs[2]
    cube = N.new("GeometryNodeMeshCube")
    cube.inputs["Size"].default_value = (6.0, 6.0, 2.0)
    add_ = N.new("ShaderNodeMath")
    add_.operation = "ADD"
    L.new(d, add_.inputs[0])
    add_.inputs[1].default_value = 1.0
    cxyz = N.new("ShaderNodeCombineXYZ")
    L.new(add_.outputs[0], cxyz.inputs["Z"])
    tr = N.new("GeometryNodeTransform")
    L.new(cube.outputs["Mesh"], tr.inputs["Geometry"])
    L.new(cxyz.outputs[0], tr.inputs["Translation"])
    mb = N.new("GeometryNodeMeshBoolean")
    mb.operation = "INTERSECT"
    try:
        mb.solver = "MANIFOLD"
    except Exception:
        pass
    L.new(gi.outputs["Geometry"], mb.inputs["Mesh 2"])
    L.new(tr.outputs["Geometry"], mb.inputs["Mesh 2"])
    whole = N.new("ShaderNodeMath")
    whole.operation = "LESS_THAN"
    L.new(d, whole.inputs[0])
    whole.inputs[1].default_value = 0.0005
    sw = N.new("GeometryNodeSwitch")
    sw.input_type = "GEOMETRY"
    L.new(whole.outputs[0], sw.inputs["Switch"])
    L.new(mb.outputs["Mesh"], sw.inputs["False"])
    L.new(gi.outputs["Geometry"], sw.inputs["True"])
    empty_ = N.new("ShaderNodeMath")
    empty_.operation = "GREATER_THAN"
    L.new(d, empty_.inputs[0])
    empty_.inputs[1].default_value = C.HS - 0.002
    dl = N.new("GeometryNodeDeleteGeometry")
    dl.domain = "POINT"
    L.new(sw.outputs[0], dl.inputs["Geometry"])
    L.new(empty_.outputs[0], dl.inputs["Selection"])
    ss = N.new("GeometryNodeSetShadeSmooth")
    L.new(dl.outputs[0], ss.inputs["Geometry"])
    ss.inputs["Shade Smooth"].default_value = True
    L.new(ss.outputs[0], go.inputs[0])
    return ng


def _build_fill_v20(k, tag, next_sculpture_obj, next_mold_obj):
    p = _cache(k, tag, "fill_level.npz")
    if not (os.path.exists(p) and next_sculpture_obj is not None and next_mold_obj is not None):
        return None
    d = np.load(p)["d_local"]
    sc = bpy.context.scene
    me = next_sculpture_obj.data.copy()
    me.name = f"SandFill_{k}"
    fo = bpy.data.objects.new(f"SandFill_{k}", me)
    sc.collection.objects.link(fo)
    fo.parent = next_mold_obj
    fo.matrix_parent_inverse.identity()
    fo.location = (0, 0, 0)
    fo.rotation_euler = (0, 0, 0)
    fo.scale = (1, 1, 1)
    fo.hide_render = False
    fo.hide_viewport = False
    lv = bpy.data.objects.new(f"SandFillLevel_{k}", None)
    sc.collection.objects.link(lv)
    lv.hide_render = True
    for f, dv in enumerate(d):
        lv.location = (0.0, 0.0, float(dv))
        lv.keyframe_insert("location", index=2, frame=f)
    _interp(lv, "CONSTANT")
    mod = fo.modifiers.new("fill", "NODES")
    mod.node_group = _fill_cut_gn()
    _set_modifier_input(mod, "Level", lv)
    return fo, lv


# ------------------------------------------------------------------ build

BRUSH_TEST_POSE = None


def build(k, parent, sculpture_obj=None, next_sculpture_obj=None, next_mold_obj=None, seed=None, tag=None):
    seed = k if seed is None else seed
    tag = tag or latest_tag(k)
    if tag:
        made = _build_cached(k, tag, parent)
        fv = _build_fill_v20(k, tag, next_sculpture_obj, next_mold_obj)
        if fv is not None:
            made["fill"], made["fill_level"] = fv
        print(f"[sand] station {k}: simulated sweep from cache tag {tag}")
        return made
    st = _scatter_cached(k, seed)
    grains = _points_object(f"SandGrains_{k}", st, parent)
    b = BR.make_brush(f"Brush_{k}", parent, seed=k)
    # blocked pose (s ~ 2.3): coming down at the back-left, about to start the first arc
    BR.pose(b["root"], -0.30, C.SCULPT_Y + 0.62, math.radians(118), tilt=math.radians(-14), z=C.Z_FLOOR + 0.05)
    if BRUSH_TEST_POSE:
        BR.pose(b["root"], *BRUSH_TEST_POSE)
    print(f"[sand] station {k}: static scatter, {len(st['R'])} grains")
    return dict(grains=grains, brush=b["root"], brush_parts=b)


def _scatter_cached(k, seed):
    p = os.path.join(C.ROOT, "cache", f"sand_scatter_{k}_s{seed}.npz")
    if os.path.exists(p):
        d = np.load(p)
        return {key: d[key] for key in d.files}
    st = sand_sim.scatter_rest(k, seed)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    np.savez_compressed(p, **st)
    return st


# ------------------------------------------------------------------ standalone test scene

def _test_scene(k=0, out=None, step=None, frame_s=2.3, shape="16x9"):
    """minimal scene: floor slab, sun, camera like build.py's, sand.build. Renders a still if out is given."""
    import bmesh
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    root = bpy.data.objects.new("L0", None)
    sc.collection.objects.link(root)
    # floor
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 5.0
        v.co.y *= 5.0
        v.co.z = (v.co.z + 0.5) * C.Z_FLOOR - 0.0
    me = bpy.data.meshes.new("floor")
    bm.to_mesh(me)
    bm.free()
    fl = bpy.data.objects.new("floor", me)
    sc.collection.objects.link(fl)
    fl.location = (0, 1.5, 0)
    m, nt, bsdf = BR._new_mat("test_marble")
    BR._set(bsdf, Base_Color=srgb("#ECE8E1"), Roughness=0.12)
    me.materials.append(m)
    # stand-in sculpture
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=0.5, radius2=0.36, depth=C.HS)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, C.HS / 2))
    me = bpy.data.meshes.new("sculpt")
    bm.to_mesh(me)
    bm.free()
    sp = bpy.data.objects.new("sculpt", me)
    sc.collection.objects.link(sp)
    sp.location = C.SCULPT_POS
    me.materials.append(_sand_material())
    made = build(k, root, sp)
    # light
    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy = 6.0
    sun_d.color = srgb("#FFD3A1")[:3]
    sun_d.angle = math.radians(2.2)
    sun = bpy.data.objects.new("sun", sun_d)
    sc.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(90 - 21), 0, math.radians(-142))
    w = bpy.data.worlds.new("w")
    sc.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    w.node_tree.nodes["Background"].inputs["Color"].default_value = srgb("#8DA9C4")
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5
    from mathutils import Vector
    cams = {"16x9": dict(pos=(1.25, -2.25, 3.00), tgt=(0.02, 0.86, 0.30), lens=47.0),
            "9x16": dict(pos=(0.95, -2.45, 3.55), tgt=(0.0, 0.80, 0.34), lens=38.0)}
    cd = cams[shape]
    cam_d = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    cam.location = cd["pos"]
    cam.rotation_euler = (Vector(cd["tgt"]) - Vector(cd["pos"])).to_track_quat("-Z", "Y").to_euler()
    cam_d.lens = cd["lens"]
    cam_d.sensor_width = 36
    cam_d.sensor_fit = "HORIZONTAL" if shape == "16x9" else "VERTICAL"
    cam_d.clip_start = 0.05
    sc.camera = cam
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 16
    sc.render.resolution_x, sc.render.resolution_y = (960, 540) if shape == "16x9" else (540, 960)
    sc.view_settings.view_transform = "AgX"
    sc.frame_set(int(round(frame_s * C.FPS)))
    if step:
        print("[sand] step ->", C.save_step(step, who="opus"))
    if out:
        sc.render.filepath = os.path.abspath(out)
        bpy.ops.render.render(write_still=True)
        print("[sand] wrote", out)
    return made


if __name__ == "__main__":
    import argparse
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--k", type=int, default=0)
    p.add_argument("--out", default=None)
    p.add_argument("--step", default=None)
    p.add_argument("--s", type=float, default=2.3)
    p.add_argument("--shape", default="16x9")
    p.add_argument("--brushtest", action="store_true")
    p.add_argument("--prep", action="store_true")
    p.add_argument("--prep-molds", action="store_true")
    a = p.parse_args(argv)
    if a.prep:
        sys.exit(0) if False else None
    if a.brushtest:
        BRUSH_TEST_POSE = (-0.66, C.SCULPT_Y - 0.05, math.radians(180), math.radians(-12), C.Z_FLOOR + 0.0)
    if not (a.prep or a.prep_molds):
        _test_scene(a.k, a.out, a.step, a.s, a.shape)


# ------------------------------------------------------------------ prep: height maps of the sculptures

HMAP_N = 256
HMAP_EXT = 0.56


def prep_heightmaps(stations=range(C.N_STATIONS)):
    """Ray-cast each sculpture (sculpt.make_sculpture(k), its own level units, base z=0) straight down on a
    HMAP_N x HMAP_N grid over [-HMAP_EXT, HMAP_EXT]^2 -> cache/sand_hmap_k.npz (H, ext).  The sand sim uses it for
    crumb collisions with sculpture k and for the cavity of mold k (as the next mold, 1/8 scale)."""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    sculpt = importlib.import_module("sculpt")
    os.makedirs(os.path.join(C.ROOT, "cache"), exist_ok=True)
    g = np.linspace(-HMAP_EXT, HMAP_EXT, HMAP_N)
    for k in stations:
        ob = sculpt.make_sculpture(k)
        dg = bpy.context.evaluated_depsgraph_get()
        ob.location = (0, 0, 0)
        ob.rotation_euler = (0, 0, 0)
        ob.scale = (1, 1, 1)
        dg.update()
        bvh = BVHTree.FromObject(ob, dg)
        H = np.zeros((HMAP_N, HMAP_N), np.float32)
        for j, y in enumerate(g):
            for i, x in enumerate(g):
                hit = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0, 0, -1)))
                if hit[0] is not None:
                    H[j, i] = max(0.0, hit[0].z)
        cell = (g[1] - g[0]) ** 2
        vol = float(H.sum() * cell)
        path = os.path.join(C.ROOT, "cache", f"sand_hmap_{k}.npz")
        np.savez_compressed(path, H=H, ext=HMAP_EXT)
        print(f"[prep] station {k}: max H {H.max():.3f}, footprint {(H > 0).sum() * cell:.3f}, "
              f"volume {vol:.4f} -> {path}")
        bpy.data.objects.remove(ob)


if __name__ == "__main__" and "--prep" in sys.argv:
    prep_heightmaps()


def prep_mold_heightmaps(stations=range(C.N_STATIONS)):
    """top surface of each real mold (sculpt.make_mold(k), as placed over its sculpture) -> cache/sand_mhmap_k.npz"""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    sculpt = importlib.import_module("sculpt")
    ext = 0.62
    g = np.linspace(-ext, ext, HMAP_N)
    for k in stations:
        ob = sculpt.make_mold(k)
        ob.location = (0, 0, 0)
        ob.rotation_euler = (0, 0, 0)
        ob.scale = (1, 1, 1)
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        bvh = BVHTree.FromObject(ob, dg)
        H = np.zeros((HMAP_N, HMAP_N), np.float32)
        for j, y in enumerate(g):
            for i, x in enumerate(g):
                hit = bvh.ray_cast(Vector((x, y, 3.0)), Vector((0, 0, -1)))
                if hit[0] is not None:
                    H[j, i] = max(0.0, hit[0].z)
        np.savez_compressed(os.path.join(C.ROOT, "cache", f"sand_mhmap_{k}.npz"), H=H, ext=ext)
        print(f"[prep-mold] {k}: top max {H.max():.3f}")
        bpy.data.objects.remove(ob)


if __name__ == "__main__" and "--prep-molds" in sys.argv:
    prep_mold_heightmaps()
