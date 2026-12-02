"""Verify Blender's evaluated driver and the value/slope of the lake at the seam."""
from math import sin,cos
import bpy
scene=bpy.context.scene
mat=bpy.data.materials['Atelier · Outside · real wooded lakeshore'];node=next(n for n in mat.node_tree.nodes if n.label=='one revolution in twelve seconds')
results={}
for frame in [0,1,2,360,361,362]:
    scene.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get();evaluated=mat.evaluated_get(dg)
    phase=evaluated.node_tree.nodes[node.name].outputs[0].default_value
    wavelength=2.65*.4+74.5*.14
    moment=sin(phase+wavelength)
    results[frame]=moment
    print('WATER',frame,'phase',phase,'displacement_v',.0017*moment,'slope',.0017*6.283185307179586/360*cos(phase+wavelength))
assert results[1]==results[361] and results[0]==results[360] and results[2]==results[362]
assert results[2]!=results[1] and results[1]!=results[0]
print('Matched exact values and two-sided sampled derivatives at frames 1 and 361.')
