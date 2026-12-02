"""Pad-print a tiny oxide-red index directly on the rounded silver guide."""
import bpy
from primitives import linear

def finish():
    old=bpy.data.objects.get('Lacquer index on the lip')
    if old:
        bpy.data.objects.remove(old,do_unlink=True)
    guard=bpy.data.objects['Upper rolled guard']
    metal=guard.data.materials[0].copy()
    metal.name='Burnished nickel with a flush oxide-red index'
    guard.data.materials[0]=metal
    nodes=metal.node_tree.nodes;link=metal.node_tree.links.new
    shader=nodes.get('Principled BSDF')
    coord=nodes.new('ShaderNodeTexCoord')
    separate=nodes.new('ShaderNodeSeparateXYZ')
    link(coord.outputs['Object'],separate.inputs[0])
    def math_node(op,left,right=0):
        node=nodes.new('ShaderNodeMath');node.operation=op
        for socket,value in zip(node.inputs,(left,right)):
            if isinstance(value,(int,float)):socket.default_value=value
            else:link(value,socket)
        return node.outputs[0]
    # The triangle narrows to the exact front face. The rolled surface bends
    # through the colour; the virtual paint adds no thickness or silhouette.
    along=math_node('ADD',separate.outputs['X'],.028)
    radius=math_node('MULTIPLY',along,.30)
    off=math_node('ABSOLUTE',math_node('SUBTRACT',separate.outputs['Y'],.130))
    width=math_node('LESS_THAN',off,radius)
    length=math_node('LESS_THAN',along,.028)
    upper=math_node('GREATER_THAN',separate.outputs['Z'],.003)
    mask=math_node('MULTIPLY',math_node('MULTIPLY',width,length),upper)
    mix=nodes.new('ShaderNodeMixRGB');mix.name='Red index silkscreen'
    mix.inputs[1].default_value=shader.inputs['Base Color'].default_value[:]
    mix.inputs[2].default_value=linear('AE4936')
    link(mask,mix.inputs[0]);link(mix.outputs[0],shader.inputs['Base Color'])
    # Opaque ink covers the metallic response precisely where the mark is printed.
    metal_amount=math_node('MULTIPLY',math_node('SUBTRACT',1,mask),shader.inputs['Metallic'].default_value)
    link(metal_amount,shader.inputs['Metallic'])
