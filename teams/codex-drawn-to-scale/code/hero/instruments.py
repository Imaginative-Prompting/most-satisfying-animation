"""Build the tape measure and the pair of architects' dividers."""
import math
import os
import bpy
import primitives as g
from capture import save_step

CASE_X=1.25
BLADE_Y=-.16

def snapshot(slug,note):
    if os.environ.get('CAPTURE','0')=='1':
        save_step(slug,note)


def outline():
    return g.bezier_outline([
        ((-.49,.035),(-.51,.035),(-.525,.056),(-.525,.085)),
        ((-.525,.085),(-.525,.19),(-.478,.27),(-.47,.41)),
        ((-.47,.41),(-.46,.70),(-.365,.948),(-.105,.985)),
        ((-.105,.985),(.135,1.023),(.333,.950),(.438,.779)),
        ((.438,.779),(.539,.618),(.548,.393),(.523,.223)),
        ((.523,.223),(.51,.102),(.465,.038),(.362,.036)),
        ((.362,.036),(.09,.033),(-.28,.035),(-.49,.035))])


def build():
    case=g.collection('Instrument • spring tape')
    wine=g.material('Pressed steel • oxblood enamel','873F35',.29,.27,.33)
    nickel=g.material('Burnished nickel','BAB8A8',.23,.89)
    graphite=g.material('Blackened instrument steel','302F2B',.37,.67)
    brass=g.material('Dull brass','B09259',.27,.79)
    ink=g.material('Denim-black print','212525',.46,.04)
    pale=g.material('Warm inlaid lettering','DDD1A7',.37,.38)
    curve=outline()
    loc=(CASE_X,0,0)
    g.casing('Structural middle of the spring case',curve,[(-.28,.965,.956),(-.25,1,.99),(.13,1,.99),(.16,.965,.956)],loc,graphite)
    snapshot('tape-chassis','We shaped the spring housing from a pressed, rounded D. The left corner sits low so the strip can emerge along the drawing.')
    g.casing('Enamel dome • facing the draftsman',curve,[(-.409,.79,.755),(-.402,.86,.83),(-.385,.92,.89),(-.35,.98,.96),(-.317,1,.99),(-.285,1,1),(-.273,.985,.98)],loc,wine)
    g.casing('Enamel dome • back',curve,[(.14,.98,.98),(.17,1,.99),(.205,.985,.97),(.24,.93,.92),(.259,.83,.81)],loc,wine)
    snapshot('tape-enamel','Two molded oxblood covers gave the pocket instrument a broad polished face and a darker edge around the spring.')
    for y in (-.279,.147):
        g.casing('Rolled nickel cover joint',curve,[(y-.012,.987,.98),(y-.007,1.004,.999),(y+.007,1.004,.999),(y+.012,.987,.98)],loc,nickel)
    g.cube('Vulcanized foot',(1.27,-.063,.027),(.82,.47,.052),graphite,.019)
    g.cube('Steel reinforcement around the mouth',(.749,BLADE_Y,.133),(.081,.364,.144),nickel,.026)
    g.cube('Black slot inside the metal throat',(.706,BLADE_Y,.126),(.014,.307,.078),graphite,.007)
    snapshot('tape-throat','We folded narrow silver seams around the covers and fitted a dark slot in a reinforced metal mouth.')
    center=(1.30,-.413,.51)
    g.lathe('Turned nameplate bezel',[(0,.208),(.002,.220),(.010,.224),(.017,.220),(.021,.214),(.020,.202)],brass,center,(0,-1,0))
    g.cylinder('Inset in the medallion',(1.30,-.433,.51),.202,.009,graphite,(0,-1,0),.003)
    g.cylinder('Satin brass label',(1.30,-.439,.51),.190,.007,brass,(0,-1,0),.002)
    g.face_text('Foundry mark','S P A N',(1.30,-.444,.545),.092,ink)
    g.face_text('Measuring capacity','3 METRES',(1.30,-.444,.456),.037,ink,spacing=1.23)
    for x in (1.216,1.382):
        g.cylinder('Engraver’s divider dot',(x,-.445,.501),.005,.004,ink,(0,-1,0))
    snapshot('tape-nameplate','On the enamel face we turned a stepped brass medallion, then added the stamped name and three-metre capacity.')
    for j,(x,z) in enumerate(((.916,.242),(1.622,.23),(1.578,.745))):
        g.cylinder('Countersunk screw '+str(j+1),(x,-.385,z),.033,.022,nickel,(0,-1,0),.005)
        s=g.cube('Dark slot in countersunk screw '+str(j+1),(x,-.398,z),(.045,.002,.005),graphite,.001)
        s.rotation_euler.y=[-.48,.83,.34][j]
    g.cube('Recessed slide lock',(1.28,-.07,.982),(.33,.27,.046),graphite,.022)
    g.cube('Thumb pad',(1.29,-.07,1.014),(.255,.21,.061),brass,.026)
    for i in range(8):
        g.cube('Fine crosscut in the thumb pad',(1.21+i*.023,-.07,1.044),(.007,.143,.004),graphite,.0015)
    snapshot('tape-fasteners','Countersunk screws hold the covers and eight narrow ridges let a thumb find the lock by touch.')
    import blade
    import dividers
    strip=blade.make(brass,nickel,graphite,snapshot)
    legs=dividers.make(brass,nickel,graphite,ink,snapshot)
    dividers.animate(legs,strip,snapshot)
