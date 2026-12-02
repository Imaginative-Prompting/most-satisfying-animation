"""Read the actual stem and eye through candidate landscape return moves without rendering."""
import bpy,sys,os
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
root=Path(__file__).resolve().parents[1];sys.path[:0]=[str(root),str(root/'hero')]
import cinematography as cin
from motion import move
from studio import camera,point
sc=bpy.context.scene
sc.render.resolution_x=1920;sc.render.resolution_y=1080
sc.render.resolution_percentage=100
lens=camera('Closing study',(-1,-4,2),(0,0,1),50,1)
crown=bpy.data.objects['Palm stem'];shoe=bpy.data.objects['Terminal • follows the loose end']
for start,end,rise in [(241,309,0),(230,285,0),(230,286,.12),(232,289,.22),(234,291,.32),(235,294,.45)]:
 rows=[]
 for f in [1,220,240,249,257,263,269,273,278,282,286,292,300,309,320,335,350]:
  sc.frame_set(f)
  op,far,seat=cin.WIDE['Landscape'];p,tar,mm,ap,focus=cin.pose('Landscape',f)
  if f>=220:
   p,tar,mm,ap,focus=[cin.interpolate(a,b,1-move(f,start,end)) for a,b in zip(op,seat)]
   tar.z+=rise*move(f,239,279)*(1-move(f,309,348))
  lens.location=p;point(lens,tar);lens.data.lens=mm;bpy.context.view_layer.update()
  def proj(x):return world_to_camera_view(sc,lens,x)
  top=max(proj(crown.matrix_world@v.co).y for v in crown.data.vertices)
  x,y,z=proj(shoe.matrix_world@Vector((0,0,.11)))
  rows.append(f'{f}:{top:.2f}/{y:.2f}')
 print('FRAME CHECK',start,end,rise,' '.join(rows))
