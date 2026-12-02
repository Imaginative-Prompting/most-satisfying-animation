import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
s=bpy.context.scene;dg=bpy.context.evaluated_depsgraph_get()
names=['Lake pavilion · working cyanotype','Work in progress · older drawing','Work in progress · greyboard','Walnut bench · worktop']
obstacles=[]
for name in names:
    ob=s.objects[name].evaluated_get(dg);mesh=ob.to_mesh();a=[ob.matrix_world@v.co for v in mesh.vertices];p=[f.vertices[:] for f in mesh.polygons];obstacles.append((name,BVHTree.FromPolygons(a,p)));ob.to_mesh_clear()
for name in ('Open roll · warm fawn section','Open roll · narrow field tracing'):
    ob=s.objects[name];vs=ob.data.vertices;first=246;width=265;tested=0;low=(100,'');minimum_xy=None
    for k in range(22):
        for j in range(first,first+18):
            p=[vs[k*width+j].co,vs[k*width+j+1].co,vs[(k+1)*width+j+1].co,vs[(k+1)*width+j].co]
            for a,b in ((0,0),(.5,.5),(.25,.75),(.75,.25),(1,1)):
                q=p[0].lerp(p[1],b).lerp(p[3].lerp(p[2],b),a);floor=-10;deck=''
                for lbl,bvh in obstacles:
                    loc,*_=bvh.ray_cast(Vector((q.x,q.y,1)),Vector((0,0,-1)),3)
                    if loc is not None and loc.z>floor:floor=loc.z;deck=lbl
                tested+=1
                if q.z-floor<low[0]:low=(q.z-floor,deck);minimum_xy=(q.x,q.y)
    print('VELLUM CHECK',name, tested,'samples; minimum clearance',low,'at',minimum_xy)
    assert low[0]>.002
