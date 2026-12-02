"""Original geometry for an architect's working table. Unit = one tape-case width."""
import math
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT_NAME = 'Atelier | surrounding set'
STAGES = []
ACTIVE = None


def stage(slug, description):
    def record(function):
        STAGES.append((slug, description, function))
        return function
    return record


def build(through=None, on_stage=None):
    """Add every available stage through slug, preserving what has already been built."""
    global ACTIVE
    root = bpy.data.collections.get(ROOT_NAME)
    if root is None:
        root = bpy.data.collections.new(ROOT_NAME)
        bpy.context.scene.collection.children.link(root)
    for slug, description, function in STAGES:
        name = 'Atelier / ' + slug
        if name not in root.children:
            ACTIVE = bpy.data.collections.new(name)
            root.children.link(ACTIVE)
            function()
            if on_stage:
                on_stage(slug, description)
        if slug == through:
            break
    ACTIVE = None
    return root


def to_linear(hexcode):
    rgb = [int(hexcode[i:i+2], 16)/255 for i in (0, 2, 4)]
    return tuple(c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in rgb) + (1,)


def finish(name, hexcode, rough=.58, metal=0.0):
    label = 'Atelier · ' + name
    saved = bpy.data.materials.get(label)
    if saved:
        return saved
    result = bpy.data.materials.new(label)
    result.use_nodes = True
    result.diffuse_color = to_linear(hexcode)
    shader = result.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = result.diffuse_color
    shader.inputs['Roughness'].default_value = rough
    shader.inputs['Metallic'].default_value = metal
    return result


def mesh(name, verts, faces, mat=None, uvs=None):
    data = bpy.data.meshes.new('Atelier · ' + name)
    data.from_pydata(verts, [], faces)
    if uvs:
        channel = data.uv_layers.new(name='Printed face')
        for polygon in data.polygons:
            for li in polygon.loop_indices:
                channel.data[li].uv = uvs[data.loops[li].vertex_index]
    data.update()
    obj = bpy.data.objects.new(name, data)
    ACTIVE.objects.link(obj)
    if mat:
        data.materials.append(mat)
    return obj


def soften(obj, amount, segments=3):
    if amount <= 0:
        return obj
    bevel = obj.modifiers.new('Worn arris', 'BEVEL')
    bevel.width = amount
    bevel.segments = segments
    bevel.affect = 'EDGES'
    bevel.harden_normals = True
    normal = obj.modifiers.new('Broad plane normals', 'WEIGHTED_NORMAL')
    normal.keep_sharp = True
    return obj


def box(name, center, size, mat, radius=0):
    a,b,c = [v/2 for v in size]
    verts = [(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),(-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)]
    faces = [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    obj = mesh(name, verts, faces, mat)
    obj.location = center
    return soften(obj, radius)


def cylinder(name, center, radius, depth, mat, verts=48, axis=(0,0,1), bevel=0):
    pts = [(radius*math.cos(math.tau*i/verts), radius*math.sin(math.tau*i/verts), z) for z in (-depth/2,depth/2) for i in range(verts)]
    faces = [tuple(range(verts-1,-1,-1)), tuple(range(verts,2*verts))]
    faces.extend((i,(i+1)%verts,(i+1)%verts+verts,i+verts) for i in range(verts))
    obj = mesh(name,pts,faces,mat)
    obj.location=center
    obj.rotation_euler=Vector(axis).to_track_quat('Z','Y').to_euler()
    for poly in list(obj.data.polygons)[2:]: poly.use_smooth=True
    return soften(obj,bevel)


def path(name, points, radius, mat, cyclic=False):
    data=bpy.data.curves.new('Atelier · '+name, 'CURVE')
    data.dimensions='3D'; data.resolution_u=1
    data.bevel_depth=radius; data.bevel_resolution=2; data.use_fill_caps=True
    spline=data.splines.new('POLY'); spline.points.add(len(points)-1)
    for knot,point in zip(spline.points,points): knot.co=(*point,1)
    spline.use_cyclic_u=cyclic
    obj=bpy.data.objects.new(name,data); ACTIVE.objects.link(obj); data.materials.append(mat)
    return obj


@stage('bench-block','We placed the wide, thick joiner’s bench and its apron. The working surface sets the height of the tape.')
def bench_block():
    walnut=finish('Walnut at the table edge','543C30',.43)
    box('Walnut bench · worktop',(0,.15,-.25),(21,11,.45),walnut,.075)
    box('Joinery · front apron',(0,-4.99,-.70),(19.9,.29,.65),walnut,.035)
    for x in (-8.5,8.5):
        for y in (-4.5,4.4):
            box('Joinery · tapered leg',(x,y,-2.0),(.45,.46,3.4),walnut,.035)


@stage('walnut-figure','We ran the grain the length of the bench, with small changes in colour and sheen along the timber.')
def walnut_figure():
    material=finish('Walnut at the table edge','543C30',.43)
    tree=material.node_tree; nodes=tree.nodes; links=tree.links
    shader=nodes.get('Principled BSDF')
    tc=nodes.new('ShaderNodeTexCoord'); tc.location=(-820,-55)
    mult=nodes.new('ShaderNodeVectorMath'); mult.operation='MULTIPLY'; mult.location=(-670,25)
    mult.inputs[1].default_value=(.34,4.8,5.2); links.new(tc.outputs['Object'],mult.inputs[0])
    fig=nodes.new('ShaderNodeTexNoise'); fig.location=(-500,60); fig.inputs['Scale'].default_value=1
    fig.inputs['Detail'].default_value=3; fig.inputs['Roughness'].default_value=.68; fig.inputs['Distortion'].default_value=1.1
    links.new(mult.outputs[0],fig.inputs['Vector'])
    ramp=nodes.new('ShaderNodeValToRGB'); ramp.location=(-240,100)
    stops=ramp.color_ramp.elements; stops[0].position=.13; stops[0].color=to_linear('362723'); stops[1].position=.87; stops[1].color=to_linear('80634C'); mid=stops.new(.48);mid.color=to_linear('5D4638')
    links.new(fig.outputs['Fac'],ramp.inputs['Fac']);links.new(ramp.outputs['Color'],shader.inputs['Base Color'])
    grain=nodes.new('ShaderNodeTexNoise'); grain.location=(-470,-160);grain.inputs['Scale'].default_value=17;grain.inputs['Detail'].default_value=2
    links.new(mult.outputs[0],grain.inputs['Vector']); bump=nodes.new('ShaderNodeBump');bump.location=(-170,-105)
    bump.inputs['Strength'].default_value=.12;bump.inputs['Distance'].default_value=.012
    links.new(grain.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])

XMIN, XMAX, YMIN, YMAX = -4.34, 3.10, -2.30, 1.96


def paper_face(name, bounds, mat, z=0):
    x0,x1,y0,y1=bounds
    # The free edges rise very slightly, while the whole measuring lane stays flat.
    nx,ny=34,20
    vs,uv,faces=[],[],[]
    for j in range(ny+1):
        v=j/ny
        for i in range(nx+1):
            u=i/nx;x=x0+u*(x1-x0);y=y0+v*(y1-y0)
            corner=max(0,(u-.80)/.20)*max(0,(v-.79)/.21)
            left=max(0,(.12-u)/.12)*max(0,(.18-v)/.18)
            h=.073*corner**2+.026*left**2
            vs.append((x,y,z+h));uv.append((u,v))
    for j in range(ny):
        for i in range(nx):
            k=j*(nx+1)+i;faces.append((k,k+1,k+nx+2,k+nx+1))
    obj=mesh(name,vs,faces,mat,uv)
    solid=obj.modifiers.new('Cut sheet edge','SOLIDIFY');solid.thickness=.005;solid.offset=-1
    return obj


@stage('unprinted-cyanotype','We laid a sheet of blue print stock on the bench over two backing sheets. Its outer corners lift slightly.')
def stock():
    ivory=finish('Offcut · back of a plan','BFB798',.87)
    kraft=finish('Fibreboard under the drawings','786552',.84)
    under=paper_face('Work in progress · older drawing',(-4.42,3.10,-2.26,2.05),ivory,-.011);under.rotation_euler.z=math.radians(-2.4)
    old=paper_face('Work in progress · greyboard',(-4.57,3.18,-2.34,2.13),kraft,-.021);old.rotation_euler.z=math.radians(.75)
    blue=finish('Prussian cyanotype','2C4C65',.92)
    paper_face('Lake pavilion · working cyanotype',(XMIN,XMAX,YMIN,YMAX),blue)

@stage('registered-working-drawing','We printed the pavilion plan and its paired elevation. The two witness marks on the paper sit at the real ends of the moving tape.')
def working_drawing():
    mat=finish('Prussian cyanotype','2C4C65',.92)
    tex=mat.node_tree.nodes.new('ShaderNodeTexImage');tex.label='Original measured working drawing'
    tex.image=bpy.data.images.load(str(HERE/'lake-pavilion-cyanotype.jpg'),check_existing=True);tex.image.pack();tex.interpolation='Linear';tex.extension='EXTEND'
    shader=mat.node_tree.nodes.get('Principled BSDF');mat.node_tree.links.new(tex.outputs['Color'],shader.inputs['Base Color'])
    uv=mat.node_tree.nodes.new('ShaderNodeTexCoord');uv.location=(-600,-80);mat.node_tree.links.new(uv.outputs['UV'],tex.inputs['Vector'])
    tex.location=(-350,130);shader.inputs['Specular IOR Level'].default_value=.22

# The unbuilt lake pavilion behind its own drawing. Co-ordinates in this section
# are model co-ordinates; its front faces the same way as the hero tape measure.
MX,MY=-2.15,3.03

def mb(name,center,size,mat,radius=0):
    return box('Model · '+name,(MX+center[0],MY+center[1],center[2]),size,mat,radius)


def prism(name,perimeter,z0,z1,mat):
    n=len(perimeter)
    if sum(perimeter[i][0]*perimeter[(i+1)%n][1]-perimeter[(i+1)%n][0]*perimeter[i][1] for i in range(n))<0:perimeter=list(reversed(perimeter))
    vertices=[(x,y,z) for z in (z0,z1) for x,y in perimeter]
    faces=[tuple(range(n-1,-1,-1)),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    return mesh(name,vertices,faces,mat)


@stage('laminated-site','We cut a model base from greyboard and built a shallow shoreline in six thin plywood contours.')
def site():
    box('Scale model · fibreboard underside',(MX,MY,.03),(4.18,2.0,.11),finish('Pressed board suede','4D493D',.84),.022)
    water=finish('Model water · desaturated green perspex','455E5B',.24,.16)
    mb('painted lake insert',(0,0,.097),(4.14,1.96,.028),water,.012)
    ply=[finish('Birch cut edge '+str(i),c,.71) for i,c in enumerate(('A69470','A39378','9B896C','AE9C7D'))]
    for i in range(6):
        west=-1.99+i*.098; south=-.95+i*.018; north=.95-i*.011; east=2.045-i*.009
        contour=[(east,south),(east,north)]
        for j in range(22):
            y=north+(south-north)*j/21
            shore=west+.085*math.sin(y*3.2+i*.21)+.075*math.sin(y*5.2-i*.07)
            contour.append((shore,y))
        prism('Model · hand-cut contour %d'%(i+1),[(MX+x,MY+y) for x,y in contour],.108+i*.031,.1389+i*.031,ply[(i+1)%4])


@stage('pavilion-structure','We stood the pavilion on a floating deck. Bronze posts pick up the column grid drawn on the blue paper.')
def structure():
    stone=finish('Model · warm travertine card','AC9C80',.76)
    bronze=finish('Model · patinated bronze','4A4539',.41,.45)
    mb('terrace shadow reveal',(.10,0,.34),(3.07,1.115,.066),bronze,.005)
    mb('floating terrace',(.10,0,.386),(3.19,1.28,.067),stone,.012)
    for i in range(3):
        mb('descending terrace step %d'%(i+1),(.14,-.68-i*.052,.372-i*.032),(2.08,.095,.042),stone,.005)
    for ix in range(8):
        x=-1.295+ix*.400
        for y in (-.402,.440):
            mb('structural column %d'%(ix+1),(x,y,.759),(.029,.032,.683),bronze,.003)
    for y in (-.405,.440):mb('roof beam',(0.105,y,1.093),(2.86,.050,.047),bronze,.003)


@stage('pavilion-roof','We cantilevered a roof past the posts and made a copper fascia with a fine folded rim. Its overhang shades the glazing.')
def roof():
    basswood=finish('Model · scribed honey basswood','B5A17E',.72)
    copper=finish('Model · patinated folded roof','63736B',.46,.44)
    fawn=finish('Model · cut roof edge','B8A98C',.53)
    mb('roof soffit',(.08,.015,1.123),(3.13,1.19,.041),basswood,.011)
    mb('roof slim cut fascia',(.08,.015,1.16),(3.19,1.24,.052),fawn,.009)
    mb('sheet metal roof',(.08,.015,1.193),(3.19,1.24,.020),copper,.009)
    for i in range(12):mb('folded standing seam',(-1.43+.272*i,.015,1.208),(.009,1.18,.012),copper,.003)
    for y in (-.605,.635):mb('turned roof edge',(.08,y,1.209),(3.17,.009,.017),copper,.003)

@stage('pavilion-rooms','We partitioned the tiny interior with a birch-clad service core, then added board benches, tables and a warm rear wall.')
def interiors():
    core=finish('Model · honeyed service core','AB8A60',.58)
    lin=finish('Model · interior shadow','5F5F4F',.74)
    back=finish('Model · warm interior paper','9D8B69',.76)
    ivory=finish('Model · furniture card','C2B293',.60)
    mb('back interior wall',(.07,.405,.72),(2.71,.028,.55),back,.004)
    mb('service core',(.69,.12,.739),(.56,.48,.635),core,.01)
    for i in range(12):mb('flush birch fluting',(.426+i*.045,-.123,.74),(.009,.008,.60),lin,.001)
    for y in (.055,.215):mb('reception bench',(-.70,y,.547),(.91,.09,.027),ivory,.005)
    for x in (-1.03,-.36):
        for y in (.055,.215):mb('bench feet',(x,y,.479),(.021,.061,.12),lin,.002)
    for y in (.22,-.065):
        mb('lounge table',(-.035,y,.56),(.245,.155,.020),ivory,.005)
        mb('table plinth',(-.035,y,.488),(.038,.038,.125),lin,.003)
    for x in (-1.13,-.71,-.29,.13):mb('interior exhibition panel',(x,.382,.795),(.19,.011,.155),ivory,.004)


@stage('pavilion-windows','We glazed the front and two ends in narrow bays, keeping a band of sky glass above the warm interior.')
def windows():
    bronze=finish('Model · patinated bronze','4A4539',.41,.45)
    glass=finish('Model · smoky acrylic','678784',.19,.16)
    glass.node_tree.nodes.get('Principled BSDF').inputs['Coat Weight'].default_value=.47
    # An interior remains visible through the glazing in both Cycles and Eevee.
    nodes=glass.node_tree.nodes;links=glass.node_tree.links; base=nodes.get('Principled BSDF');output=nodes.get('Material Output')
    trans=nodes.new('ShaderNodeBsdfTransparent');mix=nodes.new('ShaderNodeMixShader');mix.inputs[0].default_value=.24
    links.new(trans.outputs[0],mix.inputs[1]);links.new(base.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],output.inputs['Surface'])
    for i in range(15):
        x=-1.295+.2*i
        if i%2:mb('glazing intermediate mullion',(x,-.415,.755),(.012,.017,.666),bronze,.0015)
    for yy in (-.419,.444):
        for z in (.48,.918,.937,1.077):mb('window transom',(.105,yy,z),(2.82,.019,.011),bronze,.0017)
    for x in (-1.295,1.505):
        for z in (.48,.927,1.077):mb('end transom',(x,.015,z),(.020,.84,.011),bronze,.0015)
        for i in range(1,4):mb('end glass bar',(x,-.40+.21*i,.755),(.019,.014,.663),bronze,.0015)
    for i in range(14):
        x=-1.295+(i+.5)*.2
        mb('front acrylic pane',(x,-.417,.701),(.192,.004,.418),glass)
        mb('clerestory acrylic pane',(x,-.417,1.006),(.192,.004,.134),glass)
    for x in (-1.295,1.505):
        for i in range(4):mb('short-end acrylic',(x,-.405+.105+.21*i,.78),(.004,.203,.594),glass)


@stage('pavilion-sunscreen','We gave the right end of the pavilion an exterior timber sunscreen, and set a slim chimney through the folded roof.')
def sunscreen():
    cedar=finish('Model · sunscreen cedar','9B815F',.64)
    dark=finish('Model · chimney patina','52645F',.43,.37)
    for i in range(12):
        fin=mb('fixed shading fin',(.88+i*.055,-.535,.752),(.015,.09,.537),cedar,.002);fin.rotation_euler.z=math.radians(-18)
    for z in (.478,1.025):mb('shading fin rail',(1.185,-.505,z),(.65,.035,.014),cedar,.003)
    mb('service chimney',(.69,.18,1.33),(.145,.143,.24),dark,.006)
    mb('stack shadow reveal',(.69,.18,1.465),(.127,.125,.030),dark,.002)
    mb('stack weather cap',(.69,.18,1.49),(.177,.175,.027),dark,.004)

@stage('atelier-window','We built the painted steel windows and their deep sill behind the bench. Their unevenly lit reveals give the studio a back wall.')
def window_wall():
    plaster=finish('Atelier · cool plaster','68726B',.86)
    enamel=finish('Atelier · putty window paint','9A9C86',.58,.08)
    gasket=finish('Atelier · old rubber seals','434C46',.76)
    sill=finish('Atelier · oiled window sill','786A51',.48)
    box('Atelier · wall beneath windows',(0,7.35,-1.49),(36,.44,3.25),plaster,.025)
    box('Atelier · window stool',(0,7.09,.155),(36,.94,.155),sill,.027)
    box('Atelier · sash sill',(0,7.29,.295),(36,.20,.15),enamel,.018)
    for i in range(11):
        x=-14.1+2.63*i
        box('Atelier · main window mullion %d'%i,(x,7.36,3.26),(.125,.26,6.0),enamel,.016)
        box('Atelier · glazing bead %d'%i,(x,7.210,3.26),(.042,.048,6.0),gasket,.007)
        for side in (-1,1):box('Atelier · sash glazing fillet',(x+side*.083,7.345,3.26),(.032,.09,6.0),enamel,.008)
    for z in (2.56,5.24):
        box('Atelier · window transom',(0,7.34,z),(35.7,.21,.12),enamel,.016)
        box('Atelier · inner transom shadow',(0,7.208,z+.021),(35.7,.045,.034),gasket,.006)
    for x in (-14,14):box('Atelier · window reveal',(x,7.54,3.27),(1.8,.68,6.48),plaster,.026)


def emission(name,hexcode,strength=1):
    mat=finish(name,hexcode)
    nodes=mat.node_tree.nodes;links=mat.node_tree.links
    if not nodes.get('Emission'):
        em=nodes.new('ShaderNodeEmission');em.inputs['Color'].default_value=to_linear(hexcode);em.inputs['Strength'].default_value=strength
        links.new(em.outputs[0],nodes.get('Material Output').inputs['Surface'])
    return mat


def curtain(name,y,top,bottom,material):
    n=len(top);vs=[(x,y,z) for x,z in top]+[(x,y,bottom) for x,z in top];faces=[(j,j+n,j+1+n,j+1) for j in range(n-1)];return mesh(name,vs,faces,material)


@stage('lakeshore-through-the-glass','We put a pale sky, two far ridges and the lake beyond the studio. The scenery has its own depth behind the window frames.')
def outside():
    sky=emission('Outside · autumn sky','AAC0BE',.82);tree=sky.node_tree;nodes=tree.nodes
    tex=nodes.new('ShaderNodeTexCoord');split=nodes.new('ShaderNodeSeparateXYZ');tree.links.new(tex.outputs['Generated'],split.inputs[0]);ramp=nodes.new('ShaderNodeValToRGB')
    stops=ramp.color_ramp.elements;stops[0].position=.08;stops[0].color=to_linear('C8BBA3');stops[1].position=.94;stops[1].color=to_linear('899FA9');mid=stops.new(.55);mid.color=to_linear('AEBFBC');tree.links.new(split.outputs['Z'],ramp.inputs[0]);tree.links.new(ramp.outputs['Color'],nodes.get('Emission').inputs['Color'])
    curtain('Outside · sky gradient',26,[(-46,14),(46,14)],-2,sky)
    for name,y,base,a,col in [('upper ridge',22.8,2.57,.60,'84969A'),('far wooded headland',20.4,1.55,.47,'687F80')]:
        points=[]
        for j in range(241):
            x=-42+84*j/240;z=base+a*math.cos(.24*x+.8)+.32*a*math.cos(.49*x+1.6)+.09*a*math.sin(3.12*x+.4)
            points.append((x,z))
        curtain('Outside · '+name,y,points,-.4,emission(name,col,.78))
    lake=emission('Outside · still lake','9EB5B2',.79);curtain('Outside · lake water',19.2,[(-43,1.16),(43,1.16)],-.2,lake)
    grass=emission('Outside · near bank','576C64',.73)
    points=[(-43+86*i/250, .50+.13*math.sin(i*.075)+.06*math.cos(i*.28)+.033*math.sin(i*1.56)) for i in range(251)]
    curtain('Outside · reed bank',16.8,points,-1.1,grass)


def spiral_roll(name, origin, direction, length, radius, mat, edge):
    # The tube is literally a rolled sheet. Its open end shows a continuous spiral.
    dx,dy=direction;ln=math.hypot(dx,dy);dx/=ln;dy/=ln
    right=(dy,-dx,0); ox,oy=origin
    slices=17;turns=3.18;nt=236;vs=[];uv=[];faces=[]
    for k in range(slices+1):
        u=k/slices
        for j in range(nt+1):
            t=j/nt;theta=math.tau*(turns*t-.25);r=radius*(.32+.68*t)
            along=u*length+.012*math.sin(theta+u*.6)+(.017 if k in (0,slices) else .004)*math.sin(theta*2.04+.72*u)
            cross=r*math.cos(theta);z=radius+r*math.sin(theta)*.968-.023+.008*math.sin(3.1*u)*t*t
            vs.append((ox+dx*along+right[0]*cross,oy+dy*along+right[1]*cross,z));uv.append((u,t))
    for k in range(slices):
        for j in range(nt):
            a=k*(nt+1)+j;faces.append((a,a+1,a+nt+2,a+nt+1))
    obj=mesh(name,vs,faces,mat,uv)
    for poly in obj.data.polygons:poly.use_smooth=True
    solid=obj.modifiers.new('Vellum thickness','SOLIDIFY');solid.thickness=.004;solid.offset=0
    # Nearly head-on, a faint ink edge separates the stacked layers cleanly.
    for k in (0,slices):
        pts=[vs[k*(nt+1)+j] for j in range(nt+1)]
        path(name+' · paper edge',pts,.0016,edge)
    return obj


@stage('coiled-working-prints','We rolled two drawings into real open spirals. Their darker paper edges show several turns at each mouth.')
def rolls():
    vellum=finish('Tracing roll · creamy cartridge','B7AA8A',.81)
    pale=finish('Tracing roll · northern light paper','A9AE9C',.84)
    edge=finish('Tracing roll · cut edge','897C61',.88)
    spiral_roll('Roll · amber tracing paper',(1.76,1.44),(.47,.885),3.77,.285,vellum,edge)
    spiral_roll('Roll · cool cartridge',(2.32,1.77),(.48,.878),3.34,.241,pale,edge)


def pencil_cone(name,start,axis,length,rbase,rtip,mat,n):
    direction=Vector(axis).normalized();side=Vector((-direction.y,direction.x,0)).normalized();up=direction.cross(side).normalized();first=Vector(start);vs=[]
    for lengthwise,radius in [(0,rbase),(length,rtip)]:
        for j in range(n):
            theta=math.tau*j/n+math.pi/6
            vs.append(tuple(first+direction*lengthwise+side*(radius*math.cos(theta))+up*(radius*math.sin(theta))))
    fs=[tuple(range(n-1,-1,-1)),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    return mesh(name,vs,fs,mat)


@stage('draughtsmans-pencil','We sharpened a six-sided green pencil down to a graphite point. It lies along the near edge of the drawing.')
def pencil():
    green=finish('Pencil · graphite green lacquer','3B544D',.36,.06)
    cedar=finish('Pencil · shaved cedar','B99771',.65)
    graphite=finish('Pencil · graphite tip','434847',.28,.48)
    cap=finish('Pencil · worn cap ring','AA9470',.31,.52)
    axis=Vector((.952,.305,0)).normalized();start=Vector((-4.54,-2.025,.047))
    pencil_cone('Pencil · hex lacquer',start,axis,1.78,.055,.055,green,6)
    pencil_cone('Pencil · hexagonal cedar facets',start+axis*1.78,axis,.212,.055,.012,cedar,6)
    pencil_cone('Pencil · exposed graphite point',start+axis*1.992,axis,.050,.012,.0018,graphite,10)
    pencil_cone('Pencil · stamp collar',start+axis*.056,axis,.023,.0555,.0555,cap,6)
    pencil_cone('Pencil · dipped end',start-axis*.045,axis,.047,.048,.055,graphite,6)

@stage('quiet-prussian-wash','In our first camera frame the paper looked cloudy and pale. We cut the broad variation to two fifths and developed a deeper Prussian blue.')
def quiet_blue():
    mat=finish('Prussian cyanotype','2C4C65',.92)
    tex=next(n for n in mat.node_tree.nodes if n.type=='TEX_IMAGE' and n.label=='Original measured working drawing')
    tex.image=bpy.data.images.load(str(HERE/'lake-pavilion-cyanotype-deep.jpg'),check_existing=True);tex.image.pack()
    mat.diffuse_color=to_linear('16354A')


@stage('photographed-walnut','The first wood had long, blurry stripes. We replaced it with photographed American walnut, warmed the stain and kept its real pores and figure.')
def true_walnut():
    mat=finish('Walnut at the table edge','543C30',.43)
    tree=mat.node_tree;nodes=tree.nodes;links=tree.links
    for n in list(nodes):
        if n.type not in ('BSDF_PRINCIPLED','OUTPUT_MATERIAL'):nodes.remove(n)
    shader=nodes.get('Principled BSDF');shader.inputs['Roughness'].default_value=.5
    tc=nodes.new('ShaderNodeTexCoord');tc.location=(-800,0);size=nodes.new('ShaderNodeVectorMath');size.operation='SCALE';size.inputs['Scale'].default_value=.085;size.location=(-610,0);links.new(tc.outputs['Object'],size.inputs[0])
    photos=[]
    for i,filename in enumerate(('american_walnut_veneer_diff_2k.jpg','american_walnut_veneer_rough_1k.jpg')):
        tex=nodes.new('ShaderNodeTexImage');tex.location=(-420,190-300*i);tex.projection='BOX';tex.projection_blend=.12
        tex.image=bpy.data.images.load(str(HERE/'textures'/filename),check_existing=True)
        if i:tex.image.colorspace_settings.name='Non-Color'
        tex.image.pack();links.new(size.outputs[0],tex.inputs[0]);photos.append(tex)
    stain=nodes.new('ShaderNodeMixRGB');stain.blend_type='MULTIPLY';stain.inputs[0].default_value=1;stain.inputs[2].default_value=(.79,.49,.31,1);stain.location=(-150,140)
    links.new(photos[0].outputs['Color'],stain.inputs[1]);links.new(stain.outputs[0],shader.inputs['Base Color'])
    rough=nodes.new('ShaderNodeMapRange');rough.inputs['To Min'].default_value=.34;rough.inputs['To Max'].default_value=.65;rough.location=(-150,-150)
    links.new(photos[1].outputs['Color'],rough.inputs['Value']);links.new(rough.outputs[0],shader.inputs['Roughness'])
    bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.13;bump.inputs['Distance'].default_value=.019;bump.location=(20,-270)
    links.new(photos[0].outputs['Color'],bump.inputs['Height']);links.new(bump.outputs[0],shader.inputs['Normal'])

@stage('downhill-horizon-repair','The first camera saw below the scenery and found a grey stripe. We measured both lens sightlines and lowered the shoreline beneath the high studio window.')
def descend_landscape():
    for name,drop in [('Outside · upper ridge',2.95),('Outside · far wooded headland',2.85),('Outside · lake water',3.25),('Outside · reed bank',3.22)]:
        obj=bpy.data.objects[name]
        n=len(obj.data.vertices)//2
        for vert in obj.data.vertices:
            vert.co.z=vert.co.z-drop if vert.index<n else -15.
        obj.data.update()
    sky=bpy.data.objects['Outside · sky gradient'];n=len(sky.data.vertices)//2
    for vert in sky.data.vertices:
        if vert.index>=n:vert.co.z=-15
        vert.co.x*=2.8
    sky.data.update()


def skyline(name, y, floor, silhouette, mat):
    return curtain(name,y,silhouette,floor,mat)


@stage('reed-and-waterline','We broke up the far shore with quiet tree crowns, gaps between the reeds and narrow horizontal reflections on the lake.')
def shore_details():
    import random
    rng=random.Random(41957)
    # Feathery interlocking crowns on the far headland, kept as one low-pattern mesh.
    for row,y,base,col in [(0,18.2,-2.42,'718980'),(1,17.65,-2.64,'687F73')]:
        lumps=[]
        for i in range(102):
            x=-57+i*1.07+rng.uniform(-.36,.33);width=rng.uniform(.35,1.1)
            h=rng.uniform(.12,.64)*(1 if row==0 else .90)
            lumps.append((x,width,h))
        pts=[]
        for j in range(1851):
            x=-55+111*j/1850
            vig=.74+.26*math.sin(.45*x+row*.64)
            h=max((height*(max(0,1-((x-cx)/rad)**2))**.64 for cx,rad,height in lumps if abs(x-cx)<rad),default=.0)
            z=base+.115*math.sin(.28*x+row*.62)+vig*h+.018*math.sin(7.13*x)+.019*math.sin(24.97*x+row)
            pts.append((x,z))
        skyline('Outside · soft tree crowns '+str(row+1),y,-14,pts,emission('Outside · water meadow '+str(row+1),col,.77))
    # Small breaks in the reflected sky, combined in a single mesh.
    water=emission('Outside · reflected ripples','B4C2B6',.78)
    vs=[];fs=[]
    for j in range(137):
        x=rng.uniform(-42,44);z=rng.uniform(-3.0,-2.115);w=rng.uniform(.15,.72);thick=rng.uniform(.006,.015);n=len(vs)
        vs += [(x,19.16,z),(x+w*.38,19.16,z+thick),(x+w,19.16,z+.001),(x+w*.61,19.16,z-thick*.55)]
        fs.append((n,n+1,n+2,n+3))
    mesh('Outside · fine ripples',vs,fs,water)


@stage('distant-boathouse','We set a low timber boathouse across the water and added muted shallow reflections beside its pontoons.')
def boathouse():
    siding=emission('Outside · bluegrey siding','718B8A',.72)
    roof=emission('Outside · distant slate roof','627C7D',.71)
    trim=emission('Outside · sun on distant windows','A8B9AF',.75)
    base=emission('Outside · distant pier','667B76',.72)
    x,y,z=2.00,18.86,-2.21
    box('Outside · boathouse siding',(x,y,z+.23),(2.60,.70,.43),siding)
    # Low shallow pitched roof with two actual slopes.
    verts=[(x+xx,y+yy,z+h) for xx in (-1.43,1.43) for yy,h in [(-.42,.43),(0,.65),(.42,.43)]]
    mesh('Outside · shallow boathouse roof',verts,[(0,3,4,1),(1,4,5,2),(0,1,2),(5,4,3)],roof)
    for i in range(8):box('Outside · boathouse casement',(x-1.14+.313*i,y-.356,z+.305),(.19,.012,.109),trim)
    box('Outside · waterside landing',(x+.34,y-.433,z+.037),(3.70,.25,.044),base)
    for off in (-1.18,-.48,.31,1.01,1.57):box('Outside · mooring pile',(x+off,y-.515,z-.062),(.037,.037,.31),base)

@stage('second-divider-witness','We added an offset witness circle exactly under the fixed divider point. Its fine leader runs back to the dimension axis.')
def second_witness():
    mat=finish('Prussian cyanotype','2C4C65',.92)
    tex=next(n for n in mat.node_tree.nodes if n.type=='TEX_IMAGE' and n.label=='Original measured working drawing')
    tex.image=bpy.data.images.load(str(HERE/'lake-pavilion-cyanotype-witness.jpg'),check_existing=True);tex.image.pack()


def rolled_vellum(name, origin, dir_xy, length, radius, colour, tail_length, turns):
    axis=Vector((dir_xy[0],dir_xy[1],0)).normalized();side=Vector((axis.y,-axis.x,0));origin=Vector((*origin,0))
    nu,nroll,nflat=22,246,18
    vs=[];uv=[];fs=[]
    def at(u,j):
        theta_end=-1.395
        if j<=nroll:
            t=j/nroll;theta=math.tau*(t-1)*turns+theta_end;r=radius*(.23+.77*t)
            cross=r*math.cos(theta);above=radius*.986+r*.982*math.sin(theta)
            along=u*length+(math.sin(theta*1.02+.7*u)*.009+math.sin(theta*2.0-.2*u)*.004)*(1.3 if u in (0,1) else 1)
        else:
            t=(j-nroll)/nflat;edge=tail_length*(1+.038*math.sin(5.8*u+.29))
            cross=radius*math.cos(theta_end)+edge*t
            h0=radius*(.986+.982*math.sin(theta_end))
            above=h0*(1-t)**2+.17*edge*t*math.exp(-5*t)+.006+.014*t**3*max(0,6*(u-.84))
            along=u*length+.009*math.sin(theta_end+.7*u)+.004*math.sin(2*theta_end-.2*u)
        p=origin+axis*along+side*cross
        # Beyond the two lower backing sheets the desktop is a little lower.
        distance=min(p.x-XMIN,XMAX-p.x,p.y-YMIN,YMAX-p.y)
        surface=-.022+.024*(1+math.tanh((distance+.026)*34))/2
        return (p.x,p.y,above+surface)
    width=nroll+nflat+1
    for k in range(nu+1):
        u=k/nu
        for j in range(width):vs.append(at(u,j));uv.append((u,j/(width-1)))
    for k in range(nu):
        for j in range(width-1):
            n=k*width+j;fs.append((n,n+1,n+width+1,n+width))
    obj=mesh(name,vs,fs,colour,uv)
    for face in obj.data.polygons:face.use_smooth=True
    mod=obj.modifiers.new('Thin drawing stock','SOLIDIFY');mod.thickness=.004;mod.offset=0
    edge=finish('Tracing roll · folded cut edge','827765',.87)
    for k in [0,nu]:path(name+' · spiral end',[vs[k*width+j] for j in range(width)],.0015,edge)
    return at,nroll,nflat


@stage('vellum-leaves-open','The two rolled drawings looked like pipes in portrait. We separated their axes and carried each spiral into a leaf of paper lying open on the desk.')
def free_leaves():
    old=bpy.data.collections['Atelier / coiled-working-prints']
    for o in old.objects:o.hide_render=True;o.hide_viewport=True
    vellum=finish('Tracing · warm fawn stock','9D9076',.83)
    blue=finish('Tracing · faded diazo stock','85968E',.87)
    graph=finish('Tracing · graphite construction lines','6B6B5D',.88)
    a,roll,flat=rolled_vellum('Open roll · warm fawn section',(1.92,1.98),(.87,.49),3.50,.274,vellum,.82,3.20)
    rolled_vellum('Open roll · narrow field tracing',(2.48,2.94),(.72,.69),2.91,.207,blue,.57,2.88)
    # The pale page carries real section marks across the flat portion of the tracing.
    for frac in (.26,.32,.67):
        j=roll+round(flat*frac)
        pts=[]
        for i in range(31):
            x,y,z=a(.11+.78*i/30,j);pts.append((x,y,z+.0036))
        path('Open roll · fine measured pencil line',pts,.0022,graph)
    for u in (.18,.43,.61,.81):
        pts=[]
        for j in range(roll+4,roll+12):
            x,y,z=a(u,j);pts.append((x,y,z+.0036))
        path('Open roll · section cross line',pts,.0016,graph)


@stage('paper-tape-tab','We held the near margin with a narrow tab of old drafting tape. It creases over the edges of the two sheets beneath it.')
def tape_tab():
    mat=finish('Drafting tape · dull beeswax linen','90896B',.83)
    # Tear a short strip across the near paper edge, avoiding the measured area.
    cx=.32;cy=YMIN;nu,nv=29,20;vs=[];fs=[]
    for j in range(nv+1):
        v=j/nv
        for i in range(nu+1):
            u=i/nu
            rag=(.006*math.sin(i*2.42)+.005*math.sin(i*.92))*(abs(2*v-1)**7)
            x=cx+(u-.5)*.40+.048*(v-.5)
            y=cy+(v-.5)*.27+.035*(u-.5)+rag
            # The adhesive drapes over each level of the paper stack.
            z=-.021+.010*(1+math.tanh((y-YMIN+.062)*43))*.5+.014*(1+math.tanh((y-YMIN)*95))*.5
            z+=.003+.002*math.sin(8*u)*math.exp(-((v-.46)/.30)**2)+.009*max(0,(u-.83)/.17)*max(0,(.16-v)/.16)
            vs.append((x,y,z))
    for j in range(nv):
        for i in range(nu):
            n=j*(nu+1)+i;fs.append((n,n+1,n+nu+2,n+nu+1))
    tab=mesh('Working print · torn drafting tape',vs,fs,mat)
    for face in tab.data.polygons:face.use_smooth=True
    sol=tab.modifiers.new('Linen stock','SOLIDIFY');sol.thickness=.0025;sol.offset=0

@stage('continuous-window-wall','From the oblique portrait angle the sash ended in mid-air. We extended the sill, plaster, transoms and glazing bars beyond the right-hand lens rays.')
def extend_window():
    plaster=finish('Atelier · cool plaster','68726B',.86)
    enamel=finish('Atelier · putty window paint','9A9C86',.58,.08)
    gasket=finish('Atelier · old rubber seals','434C46',.76)
    sill=finish('Atelier · oiled window sill','786A51',.48)
    # The earlier return piers remain as believable intermediate structural bays.
    for name,center,size,material,rad in [
        ('wall below extended sash',(31.99,7.35,-1.49),(28.01,.44,3.25),plaster,.025),
        ('extended window stool',(31.99,7.09,.155),(28.01,.94,.155),sill,.027),
        ('extended sash sill',(31.99,7.29,.295),(28.01,.20,.15),enamel,.018)]:box('Atelier · '+name,center,size,material,rad)
    for i in range(11,23):
        x=-14.1+2.63*i
        box('Atelier · continued mullion',(x,7.36,3.26),(.125,.26,6.0),enamel,.016)
        box('Atelier · continued bead',(x,7.210,3.26),(.042,.048,6.0),gasket,.007)
        for s in (-1,1):box('Atelier · continued fillet',(x+s*.083,7.345,3.26),(.032,.09,6.0),enamel,.008)
    for z in (2.56,5.24):
        box('Atelier · continued transom',(31.91,7.34,z),(28.14,.21,.12),enamel,.016)
        box('Atelier · continued transom gasket',(31.91,7.208,z+.021),(28.14,.045,.034),gasket,.006)


@stage('pavilion-siting','The tall camera caught only the corner of the model. We moved the whole pavilion just under one case width to the right and a little back.')
def relocate_model():
    control=bpy.data.objects.new('Pavilion · siting control',None);ACTIVE.objects.link(control);control.empty_display_size=.20
    for key in ['laminated-site','pavilion-structure','pavilion-roof','pavilion-rooms','pavilion-windows','pavilion-sunscreen']:
        for obj in bpy.data.collections['Atelier / '+key].objects:obj.parent=control
    control.location=(.93,.22,0)


@stage('photographic-wooded-shore','The hand-built ridgelines still read as stripes. We fitted a real lakeshore photograph behind the sash, kept our little boathouse, and let the lens soften the trees and reflections.')
def real_shore():
    # Retain the unsuccessful scenic cards in their own stored stages.
    for key in ['lakeshore-through-the-glass','reed-and-waterline']:
        for obj in bpy.data.collections['Atelier / '+key].objects:obj.hide_render=True;obj.hide_viewport=True
    mat=emission('Outside · real wooded lakeshore','8D9FA2',.73)
    tex=mat.node_tree.nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(HERE/'textures'/'shudu-lake-window-grade.jpg'),check_existing=True);tex.image.pack();tex.extension='EXTEND'
    mat.node_tree.links.new(tex.outputs['Color'],mat.node_tree.nodes.get('Emission').inputs['Color'])
    width=46.4;ratio=tex.image.size[1]/tex.image.size[0];left=-6.3;bottom=-7.1;y=14.24
    # The outer panels extend past the oblique lens. UV EXTEND supplies the remote edge only.
    vs=[(left+width*t,y,bottom+width*ratio*v) for v in (0,1) for t in (-1.15,0,1,1.85)]
    uv=[(t,v) for v in (0,1) for t in (-1.15,0,1,1.85)];fs=[(i,i+1,i+5,i+4) for i in range(3)]
    mesh('Outside · photographed woodland and lake',vs,fs,mat,uv)
    # A small modelled shed establishes a working shore several panes away. Keep
    # it near the photograph's own waterline and below both camera focus planes.
    bpy.context.view_layer.update()
    anchor=Vector((2.0,18.86,-2.21));offset=Vector((2.0,14.10,-.75))
    for o in bpy.data.collections['Atelier / distant-boathouse'].objects:
        for v in o.data.vertices:
            world=o.matrix_world@v.co
            v.co=(world-anchor)*.49+offset
        o.location=(0,0,0);o.rotation_euler=(0,0,0);o.scale=(1,1,1);o.data.update()

@stage('breath-on-the-lake','We confined one slow ripple to water well below the shore. The real reflection shifts by a fraction of a percent and meets itself after twelve seconds.')
def lake_breath():
    mat=finish('Outside · real wooded lakeshore','8D9FA2');tree=mat.node_tree;n=tree.nodes;links=tree.links
    tex=next(node for node in n if node.type=='TEX_IMAGE')
    uv=n.new('ShaderNodeTexCoord').outputs['UV'];split=n.new('ShaderNodeSeparateXYZ');links.new(uv,split.inputs[0]);u,v=split.outputs['X'],split.outputs['Y']
    def operator(name,op,a,b=None):
        node=n.new('ShaderNodeMath');node.label=name;node.operation=op
        for inp,val in [(node.inputs[0],a),(node.inputs[1],b)]:
            if val is None:continue
            if isinstance(val,(int,float)):inp.default_value=val
            else:links.new(val,inp)
        return node.outputs[0]
    def transition(name,source,lo,hi,reverse=False):
        node=n.new('ShaderNodeMapRange');node.label=name;node.interpolation_type='SMOOTHSTEP';node.clamp=True
        node.inputs['From Min'].default_value=lo;node.inputs['From Max'].default_value=hi
        node.inputs['To Min'].default_value=1.0 if reverse else 0.0;node.inputs['To Max'].default_value=0.0 if reverse else 1.0
        links.new(source,node.inputs['Value']);return node.outputs[0]
    mask_v=operator('only the water below the reed line','MULTIPLY',transition('lower water feather',v,.018,.071),transition('upper water feather',v,.168,.207,True))
    mask_u=operator('a patch of reflected sky','MULTIPLY',transition('left reflection feather',u,.05,.17),transition('right reflection feather',u,.70,.86,True))
    mask=operator('still shoreline and sky','MULTIPLY',mask_v,mask_u)
    angular=n.new('ShaderNodeValue');angular.label='one revolution in twelve seconds';driver=angular.outputs[0].driver_add('default_value').driver
    driver.expression='6.283185307179586*((frame-1)%360)/360'
    lateral=operator('diagonal wind across the water','MULTIPLY',u,2.65);cross=operator('short fronts in reflection','MULTIPLY',v,74.5)
    distance=operator('position on the water','ADD',lateral,cross);phase=operator('travelling wind','ADD',distance,angular.outputs[0]);wave=operator('gentle crest','SINE',phase)
    only_water=operator('fade before the shore','MULTIPLY',wave,mask)
    dv=operator('vertical movement under two source pixels','MULTIPLY',only_water,.0017)
    du=operator('very slight wind shear','MULTIPLY',only_water,.00029)
    dest=n.new('ShaderNodeCombineXYZ');links.new(operator('photographed horizontal position','ADD',u,du),dest.inputs['X']);links.new(operator('photographed vertical position','ADD',v,dv),dest.inputs['Y']);links.new(dest.outputs[0],tex.inputs['Vector'])
    # Modulate the photographed sky glints by seven percent at most; the dark
    # wooded reflections and every pixel of shoreline keep their original value.
    lum=n.new('ShaderNodeRGBToBW');links.new(tex.outputs['Color'],lum.inputs[0]);high=transition('only existing silver reflections',lum.outputs[0],.095,.36)
    sheen=operator('a trace of changing silver','MULTIPLY',operator('light inside the moving patch','MULTIPLY',only_water,high),.056)
    links.new(operator('keep the photograph exposure','ADD',sheen,.73),n.get('Emission').inputs['Strength'])
    photo=bpy.data.objects['Outside · photographed woodland and lake'];photo.visible_diffuse=False;photo.visible_shadow=False;photo.visible_volume_scatter=False


def stack_envelope(x,y):
    # Paper bridges over a raised edge. Continue its crest just beyond the edge
    # with a gentle fall-off, instead of letting the tracing fall through a corner.
    levels=[((XMIN,XMAX,YMIN,YMAX),0,0),((-4.42,3.10,-2.26,2.05),-.011,-2.4),((-4.57,3.18,-2.34,2.13),-.021,.75)]
    highest=-.025
    for (x0,x1,y0,y1),base,angle in levels:
        a=math.radians(angle);px=x*math.cos(a)+y*math.sin(a);py=-x*math.sin(a)+y*math.cos(a)
        ix=max(x0,min(x1,px));iy=max(y0,min(y1,py));outside=math.hypot(px-ix,py-iy)
        u=(ix-x0)/(x1-x0);v=(iy-y0)/(y1-y0)
        corner=max(0,(u-.80)/.20)*max(0,(v-.79)/.21);left=max(0,(.12-u)/.12)*max(0,(.18-v)/.18)
        highest=max(highest,base+.073*corner**2+.026*left**2-.23*outside)
    return highest


def old_roll_surface(x,y):
    distance=min(x-XMIN,XMAX-x,y-YMIN,YMAX-y)
    return -.022+.024*(1+math.tanh((distance+.026)*34))/2


@stage('vellum-crosses-the-curled-edge','The close camera found a blue wedge through the unfurled tracing. We lifted each coil and its drawn lines over the actual curled profiles of all three sheets.')
def conform_vellum():
    group=bpy.data.collections['Atelier / vellum-leaves-open'];nu,nroll,nflat=22,246,18;width=nroll+nflat+1
    for name in ('Open roll · warm fawn section','Open roll · narrow field tracing'):
        obj=group.objects[name];verts=obj.data.vertices
        for k in range(nu+1):
            ring=[verts[k*width+j].co for j in range(nroll+1)];lift=max(0,max(stack_envelope(p.x,p.y)+.008-p.z for p in ring))
            for j in range(nroll+1):verts[k*width+j].co.z+=lift
            for j in range(nroll+1,width):
                p=verts[k*width+j].co;s=(j-nroll)/nflat
                delta=stack_envelope(p.x,p.y)+.009-old_roll_surface(p.x,p.y)
                w=min(1,s*3);w=w*w*(3-2*w)
                p.z+=max(stack_envelope(p.x,p.y)+.008-p.z,(1-w)*lift+w*delta)
        obj.data.update()
        edges=[o for o in group.objects if o.name.startswith(name+' · spiral end')];edges.sort(key=lambda o:o.name)
        for k,edge in zip((0,nu),edges):
            for j,point in enumerate(edge.data.splines[0].points):point.co=(*verts[k*width+j].co,1)
    for curve in group.objects:
        if curve.name.startswith(('Open roll · fine measured pencil line','Open roll · section cross line')):
            for point in curve.data.splines[0].points:
                x,y,z,_=point.co;point.co.z=z+stack_envelope(x,y)+.009-old_roll_surface(x,y)

@stage('sun-reaches-the-water','The lake looked a stop darker than the sunny desk. We raised its exposure by four fifths of a stop and let the brighter water take a little of the evening warmth.')
def lake_exposure():
    mat=finish('Outside · real wooded lakeshore','8D9FA2');tree=mat.node_tree;nodes=tree.nodes;links=tree.links
    em=nodes.get('Emission');strength=em.inputs['Strength'].links[0].from_socket
    gain=nodes.new('ShaderNodeMath');gain.label='four fifths of a stop';gain.operation='MULTIPLY';gain.inputs[1].default_value=2**.82;links.new(strength,gain.inputs[0]);links.new(gain.outputs[0],em.inputs['Strength'])
    current=em.inputs['Color'].links[0].from_socket
    lum=nodes.new('ShaderNodeRGBToBW');links.new(current,lum.inputs[0]);weight=nodes.new('ShaderNodeMapRange');weight.interpolation_type='SMOOTHSTEP';weight.inputs['From Min'].default_value=.09;weight.inputs['From Max'].default_value=.56;links.new(lum.outputs[0],weight.inputs['Value'])
    warmth=nodes.new('ShaderNodeMixRGB');warmth.label='pale sunlight on the distant shore';warmth.blend_type='MULTIPLY';warmth.inputs[2].default_value=(1.07,1.022,.94,1)
    links.new(weight.outputs[0],warmth.inputs[0]);links.new(current,warmth.inputs[1]);links.new(warmth.outputs[0],em.inputs['Color'])


@stage('right-atelier-return','The long release lens could see out of the side of the set. We enclosed it with a plaster return, painted wainscot and a raised rail running into the window surround.')
def right_hand_wall():
    plaster=finish('Room · smoke green lime plaster','797B6D',.88)
    panels=finish('Room · linseed enamel wainscot','52605B',.62)
    joint=finish('Room · shadow in panel joint','46514D',.71)
    trim=finish('Room · trimmed painted return','6C7467',.57)
    box('Atelier · plaster side return',(12.35,-6.10,2.0),(.38,27.02,20.0),plaster,.025)
    box('Atelier · wainscot return',(12.115,-6.10,-2.06),(.09,27.02,4.88),panels,.012)
    box('Atelier · chair rail',(12.064,-6.10,.411),(.095,27.0,.091),trim,.019)
    box('Atelier · rail shadow line',(12.070,-6.10,.348),(.064,27.0,.020),joint,.004)
    for k in range(17):
        y=7.20-k*1.59
        box('Atelier · vertical panel joint',(12.065,y,-2.03),(.014,.010,4.74),joint,.002)
    box('Atelier · window corner trim',(12.135,7.135,3.0),(.126,.12,6.11),trim,.014)


def round_square(rx,ry,power,angle):
    c,s=math.cos(angle),math.sin(angle)
    r=(abs(c/rx)**power+abs(s/ry)**power)**(-1/power)
    return r*c,r*s


def bottle_profile(name,rings,mat,segments=88,flutes=0):
    # Profile rings run up the exterior and back down the interior of the bottle.
    flags=[];verts=[];faces=[]
    for z,rx,ry,num in rings:
        for j in range(segments):
            theta=math.tau*j/segments;xx,yy=round_square(rx,ry,num,theta)
            rr=1-(.020*(1+math.cos(flutes*theta)) if flutes else 0)
            verts.append((xx*rr,yy*rr,z))
    for k in range(len(rings)-1):
        for j in range(segments):
            a=k*segments+j;b=k*segments+(j+1)%segments
            faces.append((a,b,b+segments,a+segments))
            flags.append(True)
    faces+=[tuple(range(segments-1,-1,-1)),tuple((len(rings)-1)*segments+i for i in range(segments))]
    obj=mesh(name,verts,faces,mat)
    for face in list(obj.data.polygons)[:-2]:face.use_smooth=True
    return obj


@stage('amber-drawing-ink','We added a low inkwell on the far walnut. It has thick amber glass, a partly filled dark body and a fluted black screw cap.')
def ink_bottle():
    glass=finish('Ink · amber glass','DBA365',.095)
    nt=glass.node_tree;bs=nt.nodes.get('Principled BSDF');bs.inputs['Transmission Weight'].default_value=1;bs.inputs['IOR'].default_value=1.51
    absorption=nt.nodes.new('ShaderNodeVolumeAbsorption');absorption.inputs['Color'].default_value=(.84,.34,.069,1);absorption.inputs['Density'].default_value=1.65;nt.links.new(absorption.outputs[0],nt.nodes.get('Material Output').inputs['Volume'])
    ink=finish('Ink · carbon black India ink','211B14',.16)
    liquid=ink.node_tree.nodes.get('Principled BSDF');liquid.inputs['IOR'].default_value=1.335;liquid.inputs['Transmission Weight'].default_value=.10;liquid.inputs['Coat Weight'].default_value=.26
    cap=finish('Ink · black bakelite','292921',.31);cap.node_tree.nodes.get('Principled BSDF').inputs['Coat Weight'].default_value=.17
    top=finish('Ink · worn cap rim','3D3B2D',.35)
    root=bpy.data.objects.new('Ink bottle · optional accent',None);ACTIVE.objects.link(root);root.empty_display_size=.15;root.location=(3.69,1.57,-.024);root.rotation_euler.z=math.radians(-17)
    body=[(.004,.162,.144,3.4),(.014,.187,.160,3.65),(.035,.213,.183,3.9),(.066,.217,.186,3.9),(.326,.217,.186,3.9),(.350,.213,.182,3.8),(.375,.199,.170,3.5),(.407,.166,.145,3.0),(.429,.123,.113,2.5),(.446,.11,.105,2.05),(.488,.11,.105,2.05),(.496,.118,.113,2.1),(.507,.119,.114,2.1),(.512,.106,.102,2.0),(.512,.085,.080,2.0),(.499,.087,.083,2.0),(.449,.087,.083,2.0),(.420,.13,.117,2.55),(.373,.173,.146,3.45),(.331,.194,.162,3.85),(.088,.191,.161,3.85),(.069,.180,.152,3.45)]
    bottle_profile('Ink bottle · hollow amber glass',body,glass).parent=root
    fill=[(.071,.178,.151,3.4),(.089,.188,.159,3.85),(.288,.190,.159,3.84),(.294,.19,.160,3.85),(.298,.184,.155,3.8),(.293,.172,.145,3.7),(.291,.13,.108,3.65)]
    bottle_profile('Ink bottle · liquid and meniscus',fill,ink).parent=root
    capshape=[(.460,.129,.129,2),(.468,.137,.137,2),(.482,.137,.137,2),(.490,.141,.141,2),(.595,.140,.140,2),(.609,.135,.135,2),(.615,.125,.125,2)]
    bottle_profile('Ink bottle · fine black screw-cap knurling',capshape,cap,216,36).parent=root
    cylinder('Ink bottle · flush cap medallion',(0,0,.614),.118,.006,cap,64,bevel=.002).parent=root
    # A thin flared lower collar catches a rib of window light below the cap.
    bottle_profile('Ink bottle · screw-cap collar',[(.458,.132,.132,2),(.461,.138,.138,2),(.472,.138,.138,2),(.475,.132,.132,2)],top,80).parent=root
    label=finish('Ink · stained paper label','938A6D',.82);tex=label.node_tree.nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(HERE/'ink-bottle-label.jpg'),check_existing=True);tex.image.pack();label.node_tree.links.new(tex.outputs['Color'],label.node_tree.nodes.get('Principled BSDF').inputs['Base Color'])
    vs=[];uv=[];fs=[];nx=19
    for iz,z in enumerate((.101,.291)):
        for j in range(nx):
            u=j/(nx-1);x=-.158+.316*u;ry=.186;rx=.217;y=-ry*(1-abs(x/rx)**3.9)**(1/3.9)-.0019
            vs.append((x,y,z+.0015*math.sin(9.2*u)));uv.append((u,iz))
    for j in range(nx-1):fs.append((j,j+1,j+1+nx,j+nx))
    mesh('Ink bottle · original drawing-ink label',vs,fs,label,uv).parent=root

@stage('joinery-correction','We circled one junction in pale carpenter’s pencil, drew the rebated joint beside it and let a small crease catch light at the handled front margin.')
def pencil_correction():
    mat=finish('Prussian cyanotype','2C4C65',.92);tree=mat.node_tree;nodes=tree.nodes;links=tree.links
    art=next(n for n in nodes if n.type=='TEX_IMAGE' and n.label=='Original measured working drawing')
    art.image=bpy.data.images.load(str(HERE/'lake-pavilion-field-correction.jpg'),check_existing=True);art.image.pack()
    relief=nodes.new('ShaderNodeTexImage');relief.label='small crease beside the unprinted margin';relief.image=bpy.data.images.load(str(HERE/'paper-crease-height.png'),check_existing=True);relief.image.colorspace_settings.name='Non-Color';relief.image.pack();relief.extension='EXTEND';links.new(art.inputs['Vector'].links[0].from_socket,relief.inputs['Vector'])
    bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.40;bump.inputs['Distance'].default_value=.009;links.new(relief.outputs['Color'],bump.inputs['Height']);links.new(bump.outputs['Normal'],nodes.get('Principled BSDF').inputs['Normal'])

@stage('boathouse-meets-the-water','In the magnified window view the boathouse floated over the lake. We matched its wood to the distant bank and broke its dark reflection into the photographed ripples beneath the piles.')
def reflected_shed():
    # Subjects hundreds of metres away lose saturation and sit near their woods.
    for name,c in [('Outside · bluegrey siding','6C736D'),('Outside · distant slate roof','5F6967'),('Outside · sun on distant windows','88978F'),('Outside · distant pier','57645F')]:
        m=bpy.data.materials['Atelier · '+name];m.diffuse_color=to_linear(c);m.node_tree.nodes.get('Emission').inputs['Color'].default_value=to_linear(c)
    mat=emission('Outside · reflected boathouse','46595A',1.0);tree=mat.node_tree;nodes=tree.nodes;links=tree.links;output=nodes.get('Material Output');em=nodes.get('Emission')
    tex=nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(HERE/'boathouse-reflection.png'),check_existing=True);tex.image.pack();tex.extension='CLIP';trans=nodes.new('ShaderNodeBsdfTransparent');mix=nodes.new('ShaderNodeMixShader');links.new(tex.outputs['Color'],em.inputs['Color']);links.new(tex.outputs['Alpha'],mix.inputs[0]);links.new(trans.outputs[0],mix.inputs[1]);links.new(em.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],output.inputs['Surface'])
    y=13.81;x0,x1,z0,z1=1.06,3.24,-1.34,-.829
    o=mesh('Outside · broken boathouse reflection',[(x0,y,z0),(x1,y,z0),(x1,y,z1),(x0,y,z1)],[(0,1,2,3)],mat,[(0,0),(1,0),(1,1),(0,1)])
    o.visible_diffuse=False;o.visible_shadow=False;o.visible_volume_scatter=False

@stage('separate-inkwell-silhouette','The first ink cap lined up with the red case. We checked both moving lenses and moved the bottle behind the coiled plans, onto clear walnut, so its whole outline reads separately.')
def ink_to_rear():
    bpy.data.objects['Ink bottle · optional accent'].location=(3.90,5.10,-.024)

@stage('drawing-scale-agrees-with-the-steel','The tape measured twenty centimetres on a one-to-fifty plan. We changed the printed facade dimension to ten metres and made its five-metre scale bar exactly half the span.')
def measured_scale():
    mat=finish('Prussian cyanotype','2C4C65',.92)
    printed=next(n for n in mat.node_tree.nodes if n.type=='TEX_IMAGE' and n.label=='Original measured working drawing')
    printed.image=bpy.data.images.load(str(HERE/'lake-pavilion-field-measured.jpg'),check_existing=True);printed.image.pack()

@stage('quieter-edge-of-the-drawing','A pale tab at the cropped edge kept pulling the eye away from the moving brass. We kept its crease and darkened the old warm masking tape by thirty percent.')
def toned_drafting_tape():
    material=bpy.data.materials['Atelier · Drafting tape · dull beeswax linen']
    original=to_linear('90896B')
    # Preserve the warm beeswax tint and reduce scene-linear luminance exactly 30%.
    colour=tuple(v*.70 for v in original[:3])+(1,)
    material.diffuse_color=colour
    material.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=colour
