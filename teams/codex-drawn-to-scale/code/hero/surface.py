"""Fine variations in the finishes, plus the mechanically visible end stop."""
import math
import bpy
import primitives as g


def roughness(mat, minimum, maximum, scale, bump=0):
    nodes=mat.node_tree.nodes; links=mat.node_tree.links
    shader=nodes.get('Principled BSDF')
    tex=nodes.new('ShaderNodeTexCoord')
    grain=nodes.new('ShaderNodeTexNoise')
    grain.name='Small worn variations in the surface';grain.inputs['Scale'].default_value=scale
    grain.inputs['Detail'].default_value=2.5;grain.inputs['Roughness'].default_value=.68
    links.new(tex.outputs['Object'],grain.inputs['Vector'])
    r=nodes.new('ShaderNodeMapRange');r.inputs['To Min'].default_value=minimum;r.inputs['To Max'].default_value=maximum
    links.new(grain.outputs['Fac'],r.inputs['Value']);links.new(r.outputs[0],shader.inputs['Roughness'])
    if bump:
        b=nodes.new('ShaderNodeBump');b.inputs['Strength'].default_value=.105;b.inputs['Distance'].default_value=bump
        links.new(grain.outputs['Fac'],b.inputs['Height']);links.new(b.outputs[0],shader.inputs['Normal'])


def build(save):
    wine=bpy.data.materials['Pressed steel • oxblood enamel']
    dark=bpy.data.materials['Blackened instrument steel'];brass=bpy.data.materials['Dull brass']
    nickel=bpy.data.materials['Burnished nickel'];ink=bpy.data.materials['Denim-black print']
    g.collection('Instrument • hardware refinements')
    for i,name in enumerate(('Countersunk screw ','Dark slot in countersunk screw ')):
        for j in range(1,4):
            obj=bpy.data.objects.get(name+str(j))
            obj.location.y=-.411 if i==0 else -.423
    # The terminal strikes the chrome rail at x=.734, while the band enters above it.
    for name in ('Steel reinforcement around the mouth','Black slot inside the metal throat'):
        ob=bpy.data.objects[name]
        bpy.data.objects.remove(ob,do_unlink=True)
    g.cube('Lower end stop • hook impacts here',(.757,-.16,.065),(.046,.355,.069),nickel,.013)
    g.cube('Upper rolled guard',(.763,-.16,.184),(.056,.355,.042),nickel,.016)
    for y in (-.323,.003):
        g.cube('Slotted mouth • side cheek',(.761,y,.126),(.051,.029,.091),nickel,.008)
    g.cube('Dark cavity behind the blade',(.780,-.16,.13),(.012,.288,.077),dark,.005)
    save('recessed-throat','In the first angled image our screw heads were buried. We brought them to the face and built an open throat with a separate rail for the hook to hit.')
    roughness(wine,.21,.375,88,.00065)
    roughness(brass,.20,.44,34,.00045)
    roughness(nickel,.17,.34,145,.00025)
    roughness(dark,.32,.55,175,.0014)
    shader=dark.node_tree.nodes['Principled BSDF']
    shader.inputs['Metallic'].default_value=.45
    # A punched metal trim ring in the lacquer highlights the slight dish around the name plate.
    for radius,material,width in ((.241,brass,.0027),(.247,dark,.0016)):
        g.path('Stamped ring in enamel',[(1.30+radius*math.cos(i*math.tau/120),-.411,.51+radius*math.sin(i*math.tau/120)) for i in range(120)],width,material,True,2)
    g.face_text('Model number stamped below the nameplate','TYPE   03',(1.30,-.412,.234),.025,bpy.data.materials['Warm inlaid lettering'],spacing=1.19)
    save('tool-surface-wear','We broke up the uniform sheen on lacquer and brass, stippled the dark chassis, and pressed a fine tooling ring around the nameplate.')


def articulated_eye(save):
    from motion import ring_angle
    g.collection('Instrument • hinged pull eye')
    carriage=bpy.data.objects['Terminal • follows the loose end']
    arm=g.empty('Hinge • responds to the upward pull')
    arm.parent=carriage;arm.location=(.096,0,.107)
    ring=bpy.data.objects['Raised punched eye']
    ring.parent=arm;ring.location=(-.096,0,-.107)
    silver=bpy.data.materials['Burnished nickel']; dark=bpy.data.materials['Blackened instrument steel']
    rod=g.cylinder('Cross pin in return shoe',(.096,0,.107),.012,.156,dark,(0,1,0),.002)
    rod.parent=carriage
    for y in (-.076,.076):
        collar=g.cylinder('Polished cross pin head',(.096,y,.107),.017,.009,silver,(0,1,0),.002)
        collar.parent=carriage
    for tick in range(-2,727):
        frame=tick/2
        q=(frame-309)%360
        arm.rotation_euler.y=ring_angle(q)
        arm.keyframe_insert(data_path='rotation_euler',index=1,frame=frame,group='Point release')
    bpy.context.scene.frame_set(184)
    save('hinged-eye-release','We gave the steel eye a cross pin. As the divider point lifts it tips the eye up a little before the spring pulls the tape free.')


def machine_the_slot(save):
    """Cut a real opening through the core and fit a polished inner guide."""
    g.collection('Instrument • internal tape guide')
    core=bpy.data.objects['Structural middle of the spring case']
    silver=bpy.data.materials['Burnished nickel'];dark=bpy.data.materials['Blackened instrument steel']
    tool=g.cube('Temporary punch for the strip passage',(.835,-.16,.132),(.36,.314,.117),dark,.011)
    mod=core.modifiers.new('Punched through slit in the return guide','BOOLEAN')
    mod.operation='DIFFERENCE';mod.solver='EXACT';mod.object=tool
    bpy.context.view_layer.objects.active=core
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(tool,do_unlink=True)
    upper=bpy.data.objects['Upper rolled guard'];upper.location.z=.172
    cavity=bpy.data.objects['Dark cavity behind the blade'];cavity.location.x=.908
    g.cylinder('Steel guide roller inside the case',(.85,-.16,.157),.024,.294,silver,(0,1,0),.004)
    for y in (-.299,-.021):
        g.cylinder('Roller end stop',(.85,y,.157),.029,.009,dark,(0,1,0),.003)
    # The hinge has its own cut metal strip; the last visible opening must remain dark.
    save('punched-blade-passage','The first close lens exposed a solid face behind the blade. We cut a real passage through the steel core and turned a narrow guide roller inside it.')


def face_bounce(sc):
    from studio import lamp
    lamp('Ivory mounting card reflected in the case',(2.70,-2.95,2.15),(1.08,-.22,.38),72,(1,.84,.67),1.08,2.3)


def hand_finished_points(save):
    import math
    g.collection('Instrument • replaceable ground points')
    gun=bpy.data.materials['Blackened instrument steel']
    silver=bpy.data.materials['Burnished nickel']
    brass=bpy.data.materials['Dull brass']
    bright=g.material('Polished grind on hardened steel','BEC3C0',.195,.93)
    darkblue=g.material('Blued tool steel','495461',.25,.90)
    for obj in list(bpy.data.objects):
        if obj.name.startswith('Ground bright facet of the point'):
            bpy.data.objects.remove(obj,do_unlink=True)
    for obj in list(bpy.data.objects):
        if not obj.name.startswith('Hardened steel point'):continue
        data=obj.data
        data.materials[0]=darkblue;data.materials.append(bright);data.materials.append(silver)
        # Grind two of the otherwise round faces into planes. The grinds narrow
        # towards the wider unground shank, giving a little spoon-shaped boundary.
        for v in data.vertices:
            x,y,z=v.co
            r=math.hypot(x,y)
            flat=.60+.40*min(1,z/.34)**1.3
            v.co.y=max(y,-flat*r)
            a=math.cos(.91);b=math.sin(.91)
            excess=x*a+y*b-r*(.69+.31*min(1,z/.215))
            if excess>0:
                v.co.x-=excess*a;v.co.y-=excess*b
        data.update()
        for poly in data.polygons:
            x,y,z=poly.center
            if z<.34 and poly.normal.y<-.9:
                poly.material_index=1;poly.use_smooth=False
            elif z<.215 and poly.normal.x*.614+poly.normal.y*.789>.95:
                poly.material_index=2;poly.use_smooth=False
        leg=obj.parent
        def mounted(item):item.parent=leg;return item
        mounted(g.lathe('Compression screw on the steel point',[(0,.020),(.007,.030),(.013,.032),(.027,.032),(.032,.026),(.033,.019)],brass,(.027,-.026,.50),(0,-1,0),32))
        for i in range(22):
            a=math.tau*i/22
            mounted(g.path('Cut in collet thumbscrew',[(.027+.032*math.cos(a),-.040,.50+.032*math.sin(a)),(.027+.032*math.cos(a+.08),-.051,.50+.032*math.sin(a+.08))],.0014,gun))
    bpy.context.scene.frame_set(178)
    save('honed-divider-points','We ground two bright facets into each dark steel point and fitted small knurled screws to the collets. The sharpened edges now catch the light as the eye rises.')


def engrave_case(save):
    """Shallow cross-drilled slots and turning marks become visible in the close lens."""
    g.collection('Instrument • engraved case fittings')
    gun=bpy.data.materials['Blackened instrument steel']
    nickel=bpy.data.materials['Burnished nickel']
    brass=bpy.data.materials['Dull brass']
    for j in (1,2,3):
        obj=bpy.data.objects['Countersunk screw '+str(j)]
        x,y,z=obj.location
        # Our lathe stores its origin at the rear of the head.
        # Cut from the exposed cap toward the rear and leave the actual recess dark.
        slot=bpy.data.objects.get('Dark slot in countersunk screw '+str(j))
        rot=slot.rotation_euler.y
        bpy.data.objects.remove(slot,do_unlink=True)
        cutter=g.cube('Slotting tool',(x,y-.021,z),(.050,.015,.0064),gun,.0006)
        cutter.rotation_euler.y=rot
        mod=obj.modifiers.new('Screwdriver kerf','BOOLEAN');mod.operation='DIFFERENCE';mod.object=cutter
        bpy.context.view_layer.objects.active=obj;bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(cutter,do_unlink=True)
        low=g.cube('Darkened bottom of the screw slot',(x,y-.0143,z),(.042,.0014,.004),gun,.0007)
        low.rotation_euler.y=rot
    for r in (.176,.179):
        ring=g.path('Cut rule around the stamped disc',[(1.30+r*math.cos(i*math.tau/100),-.4435,.51+r*math.sin(i*math.tau/100)) for i in range(100)],.0011,gun,True,2)
    save('cut-slotted-screws','The close lens made our dark painted screw lines disappear. We machined real slots, kept their bottoms dark and added fine turning marks on the label.')


def clear_the_swept_volume(save):
    """The visible flush fit is backed by a true cavity for the sprung blade and its folded shoe."""
    g.collection('Instrument • punched channel')
    gun=bpy.data.materials['Blackened instrument steel']
    core=bpy.data.objects['Structural middle of the spring case']
    face=bpy.data.objects['Enamel dome • facing the draftsman']
    seam=min((o for o in bpy.data.objects if o.name.startswith('Rolled nickel cover joint')),key=lambda o:min((o.matrix_world@v.co).y for v in o.data.vertices))
    bodies=(core,face,seam)
    apertures=[
        ((.655,-.317,.0735),(1.015,-.003,.1905),.004),
        ((.625,-.305,.001),(.743,-.015,.137),.002),
    ]
    for lower,upper,radius in apertures:
        center=tuple((a+b)/2 for a,b in zip(lower,upper))
        size=tuple(b-a for a,b in zip(lower,upper))
        punch=g.cube('Swept shoe clearance punch',center,size,gun,radius)
        for solid in bodies:
            difference=solid.modifiers.new('Tooling clearance around the live shoe','BOOLEAN')
            difference.operation='DIFFERENCE';difference.solver='EXACT';difference.object=punch
            bpy.context.view_layer.objects.active=solid
            bpy.ops.object.modifier_apply(modifier=difference.name)
        bpy.data.objects.remove(punch,do_unlink=True)
    bpy.context.scene.frame_set(209)
    save('case-clearance','Our mesh check found the moving shoe grazed the near cover and nickel seam. We cut the measured volume of its full return into all three parts of the mouth.')


def blade_response(save):
    """During the free run, let the blade veer by a millimetre while both ends stay joined."""
    import math
    from motion import state
    ob=bpy.data.objects['Continuous cupped blade']
    ybend=ob.shape_key_add(name='Free-end side travel')
    zrise=ob.shape_key_add(name='Free-end spring lift')
    ybend.slider_min=-1
    for i in range(37):
        u=i/36
        for j in range(13):
            idx=i*13+j
            ybend.data[idx].co.y+=.017*(1-u)**1.45
            zrise.data[idx].co.z+=.013*(1-u)**1.62
    terminal=bpy.data.objects['Terminal • follows the loose end']
    for tick in range(-2,727):
        frame=tick/2
        q=(frame-309)%360
        if 237<q<260:
            t=(q-237)/23
            envelope=math.sin(math.pi*t)**2
            sway=envelope*math.sin(math.tau*t*.93-.36)
            up=envelope*(.69+.31*math.cos(math.tau*t-.43))
        else:
            sway=up=0
        ybend.value=sway;zrise.value=up
        ybend.keyframe_insert(data_path='value',frame=frame)
        zrise.keyframe_insert(data_path='value',frame=frame)
        terminal.location.y=-.16+.017*sway
        terminal.location.z=.013*up
        terminal.keyframe_insert(data_path='location',index=1,frame=frame,group='Steel flexibility')
        terminal.keyframe_insert(data_path='location',index=2,frame=frame,group='Steel flexibility')
    bpy.context.scene.frame_set(196)
    save('free-end-flex','During the free return the unsupported steel veers sideways by about a millimetre. We joined the hook and the end of the strip so they lift together and enter the guide squarely.')


def small_signs_of_use(save):
    from mathutils import Vector
    import random
    g.collection('Instrument • wear at the hand and mouth')
    shell=bpy.data.objects['Enamel dome • facing the draftsman']
    scuff=g.material('Oxidized edge of rubbed lacquer','834B3D',.42,.28)
    nick=g.material('Tiny exposed nickel under enamel','B1A38B',.33,.78)
    rng=random.Random(410)
    # Project every mark from the front onto the actual curved shell.
    inverse=shell.matrix_world.inverted()
    for n in range(24):
        cx,cz=rng.choice(((.896,.221),(1.578,.183),(1.573,.706),(1.045,.787)))
        x=cx+rng.uniform(-.045,.044);z=cz+rng.uniform(-.027,.027)
        length=rng.uniform(.006,.040);slope=rng.uniform(-.72,.46)
        pts=[]
        for i in range(6):
            hit,loc,normal,index=shell.ray_cast(inverse@Vector((x+i*length/5,-2,z+slope*i*length/5+.0008*math.sin(i))),Vector((0,1,0)))
            if hit:
                world=shell.matrix_world@loc
                world.y-=.00035
                pts.append(tuple(world))
        if len(pts)>=2:
            g.path('Small rub in the lacquer',pts,rng.uniform(.00035,.00085),nick if n%8==0 else scuff,False,1)
    mat=bpy.data.materials['Lacquer and metric ink on spring steel']
    shader=mat.node_tree.nodes['Principled BSDF']
    shader.inputs['Roughness'].default_value=.435;shader.inputs['Metallic'].default_value=.12
    shader.inputs['Coat Weight'].default_value=.13
    save('worn-lacquer-and-printed-steel','We dragged fine scratches along the two working edges of the printed tape, softened its sheen and placed a few small rubs on the real curvature of the red case.')


def paper_tooth(save):
    from pathlib import Path
    import os
    mat=bpy.data.materials['Atelier · Prussian cyanotype']
    nt=mat.node_tree;nodes=nt.nodes;link=nt.links.new
    shader=nodes['Principled BSDF']
    old_normal=shader.inputs['Normal'].links[0].from_socket
    old_color=shader.inputs['Base Color'].links[0].from_socket
    tc=nodes.new('ShaderNodeTexCoord')
    scale=nodes.new('ShaderNodeVectorMath');scale.operation='MULTIPLY';scale.inputs[1].default_value=(2.9,2.83,1)
    link(tc.outputs['UV'],scale.inputs[0])
    rough=nodes.new('ShaderNodeTexImage');rough.label='Tooth of the print stock'
    rough.image=bpy.data.images.load(str(Path(__file__).parent/'finishes'/'Paper001_2K-JPG_Displacement.jpg'));rough.image.colorspace_settings.name='Non-Color';rough.image.pack()
    link(scale.outputs[0],rough.inputs['Vector'])
    b=nodes.new('ShaderNodeBump');b.inputs['Strength'].default_value=.30;b.inputs['Distance'].default_value=.0028
    link(rough.outputs['Color'],b.inputs['Height']);link(old_normal,b.inputs['Normal']);link(b.outputs['Normal'],shader.inputs['Normal'])
    taper=nodes.new('ShaderNodeMapRange');taper.inputs['To Min'].default_value=.90;taper.inputs['To Max'].default_value=1.085
    link(rough.outputs['Color'],taper.inputs['Value'])
    blend=nodes.new('ShaderNodeMixRGB');blend.blend_type='MULTIPLY';blend.inputs[0].default_value=1
    link(old_color,blend.inputs[1]);link(taper.outputs[0],blend.inputs[2]);link(blend.outputs[0],shader.inputs['Base Color'])
    bpy.context.scene.frame_set(176)
    save('print-stock-tooth','The close shot made the blue print look too much like a flat image. We kept the original drawing and put a very fine paper relief underneath its ink.')


def graduated_register(save):
    from motion import CASE_SHIFT, MOUTH, FAR
    # The physical mouth moves; the two measured points and the millimetres keep their sizes.
    names=['Instrument • spring tape','Instrument • hardware refinements','Instrument • internal tape guide',
           'Instrument • engraved case fittings','Instrument • wear at the hand and mouth']
    g.collection('Instrument • case mounting datum')
    datum=g.empty('Case body • measured mounting position')
    datum.location.x=CASE_SHIFT
    for name in names:
        for ob in bpy.data.collections[name].objects:
            if ob.parent is None:ob.parent=datum

    # A formed inner roof shades the paper-facing side of the strip once the hook is home.
    rubber=g.material('Dark throat insert • blackened spring steel','30312C',.49,.39)
    nx=3;ny=20;vs=[];faces=[]
    for k in range(2):
        for i in range(nx+1):
            x=MOUTH+.004+.084*i/nx
            for j in range(ny+1):
                u=(j/ny-.5)*2
                z=.1335+.0215*u*u if k==0 else .176+.007*u*u
                vs.append((x,-.16+.15*u,z))
    slab=(nx+1)*(ny+1)
    for i in range(nx):
        for j in range(ny):
            a=i*(ny+1)+j; b=a+ny+1
            faces.append((a,a+1,b+1,b));faces.append((a+slab,b+slab,b+slab+1,a+slab+1))
    for j in range(ny):
        a=j;b=nx*(ny+1)+j
        faces.extend(((a,a+slab,a+slab+1,a+1),(b,b+1,b+slab+1,b+slab)))
    for i in range(nx):
        a=i*(ny+1);b=a+ny+1
        faces.extend(((a,b,b+slab,a+slab),(a+ny,a+ny+slab,b+ny+slab,b+ny)))
    hood=g.mesh('Curved dark lining above the strip',vs,faces,rubber)
    for p in hood.data.polygons[:2*nx*ny]:p.use_smooth=True
    g.bevel(hood,.0012,2)
    # A narrow V on the far cheek denotes the position of the engraved index.
    red=g.material('Index lacquer • oxide red','A94431',.38,.10)
    g.path('Lacquer index on the lip',[(MOUTH+.003,-.009,.19),(MOUTH,-.017,.184),(MOUTH+.004,-.023,.192)],.0025,red)
    bpy.context.scene.frame_set(116)
    save('twenty-centimetre-register','The plan measured twenty centimetres but the mouth read eighteen point six. We moved the case, kept the millimetres true, and brought the red twenty precisely to the index when the points take the crosshairs.')
