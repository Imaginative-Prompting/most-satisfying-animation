"""Curved steel blade, folding return lip and punched pull eye."""
import math
from pathlib import Path
import bpy
import primitives as g
from motion import CLOSED, FAR, Y, MOUTH

TONGUE=.12

def make_bracelet(name,p,rx,ry,thickness,height,metal):
    n=60; vs=[]
    for z in (-height/2,height/2):
        for a,b in ((rx,ry),(rx-thickness,ry-thickness)):
            vs.extend((p[0]+a*math.cos(i*math.tau/n),p[1]+b*math.sin(i*math.tau/n),p[2]+z) for i in range(n))
    fs=[]
    for i in range(n):
        j=(i+1)%n
        fs += [(i,j,j+2*n,i+2*n),(i+n,i+3*n,j+3*n,j+n),(i+2*n,j+2*n,j+3*n,i+3*n),(i+n,j+n,j,i)]
    return g.bevel(g.mesh(name,vs,fs,metal),.003,3)


def make(warm,silver,gun,save):
    g.collection('Instrument • graduated spring blade')
    blade=g.material('Lacquer and metric ink on spring steel','E7BD65',.34,.24,.23)
    n=36; m=12; verts=[]; faces=[]
    for i in range(n+1):
        u=i/n
        for j in range(m+1):
            v=j/m
            verts.append((CLOSED+TONGUE+(MOUTH+.054-CLOSED-TONGUE)*u,Y+(v-.5)*.278,.097+.023*u+.019*(2*v-1)**2))
    for i in range(n):
        for j in range(m):
            a=i*(m+1)+j
            faces.append((a,a+(m+1),a+(m+1)+1,a+1))
    ob=g.mesh('Continuous cupped blade',verts,faces,blade)
    for p in ob.data.polygons: p.use_smooth=True
    uv=ob.data.uv_layers.new(name='Blade coordinate in exposed section')
    for face in ob.data.polygons:
        for li in face.loop_indices:
            i,j=divmod(ob.data.loops[li].vertex_index,m+1)
            uv.data[li].uv=(i/n,j/m)
    ob.shape_key_add(name='Case closed')
    extend=ob.shape_key_add(name='Measured span')
    wave=ob.shape_key_add(name='Steel flex during return')
    for i in range(n+1):
        u=i/n
        for j in range(m+1):
            k=i*(m+1)+j
            extend.data[k].co.x+=(FAR-CLOSED)*(1-u)
            extend.data[k].co.z-=.040*math.sin(math.pi*u)**1.35
            wave.data[k].co.z+=.035*math.sin(math.pi*u)
    wave.slider_min=-1
    extend.value=1
    s=ob.modifiers.new('Silver sheared edge','SOLIDIFY');s.thickness=.005;s.material_offset=1
    ob.data.materials.append(silver)
    save('blade-cupped','We bowed the thin strip across its width and let it sag slightly between the mouth and its reaching end.')
    nt=blade.node_tree; nodes=nt.nodes; links=nt.links
    tx=nodes.new('ShaderNodeTexImage'); im=bpy.data.images.load(str(Path(__file__).with_name('graduations.png'))); im.pack()
    tx.image=im;tx.extension='EXTEND';tx.interpolation='Linear'
    coord=nodes.new('ShaderNodeTexCoord'); mult=nodes.new('ShaderNodeVectorMath');mult.operation='MULTIPLY'
    mult.inputs[1].default_value=(.83,1,1);links.new(coord.outputs['UV'],mult.inputs[0])
    add=nodes.new('ShaderNodeVectorMath');add.operation='ADD';add.inputs[1].default_value=(TONGUE*(200/3.05)/240,0,0)
    links.new(mult.outputs[0],add.inputs[0]);links.new(add.outputs[0],tx.inputs['Vector'])
    links.new(tx.outputs['Color'],nodes.get('Principled BSDF').inputs['Base Color'])
    save('blade-graduations','We printed the millimetres and centimetres on the steel, with boxed red tens and shorter marks on its opposite edge.')
    g.collection('Instrument • terminal hook')
    carrier=g.empty('Terminal • follows the loose end')
    carrier.location=(FAR,Y,0)
    def attach(obj): obj.parent=carrier;return obj
    attach(make_bracelet('Raised punched eye',(0,0,.107),.106,.084,.019,.012,silver))
    for y in (-.047,.047):
        attach(g.cube('Fold joining the eye to its shoe',(.093,y,.105),(.071,.027,.016),silver,.005))
    attach(g.cube('Bent steel lip • stops the return',(.125,0,.067),(.022,.274,.117),silver,.009))
    attach(g.cube('Upper leaf of the sliding hook',(.189,0,.1105),(.142,.257,.019),silver,.007))
    for y in (-.066,.066):
        attach(g.lathe('Domed fastening rivet',[(0,.019),(.003,.021),(.007,.017),(.009,.01)],gun,(.221,y,.119)))
    save('hook-and-eye','At the outer end we bent a steel stop, riveted its two sides and left an open horizontal eye for the point of the dividers.')
    return extend,wave,mult,carrier
