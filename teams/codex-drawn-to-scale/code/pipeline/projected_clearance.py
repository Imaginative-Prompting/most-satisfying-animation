"""Measure photographed clearance of the datum needle above the rounded upper rail."""
import argparse,csv,json,sys
from pathlib import Path
import bpy
import numpy as np
from mathutils.geometry import convex_hull_2d
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from camera_motion import CAMERAS,local_anchors,image_point


def signed_gap(outline,point):
    a=outline;b=np.roll(a,-1,axis=0);edge=b-a
    along=np.clip(np.sum((point-a)*edge,axis=1)/np.maximum(np.sum(edge*edge,axis=1),1e-18),0,1)
    d=float(np.min(np.linalg.norm(point-(a+along[:,None]*edge),axis=1)))
    cross=edge[:,0]*(point[1]-a[:,1])-edge[:,1]*(point[0]-a[:,0]);inside=np.all(cross>=-1e-6) or np.all(cross<=1e-6)
    return -d if inside else d


if __name__=='__main__':
    arg=argparse.ArgumentParser();arg.add_argument('--out',type=Path,required=True);arg.add_argument('--last',type=float,default=286)
    a=arg.parse_args(sys.argv[sys.argv.index('--')+1:]);a.out.mkdir(parents=True,exist_ok=True)
    s=bpy.context.scene;s.frame_set(1);anchor=local_anchors(s)['datum'];guard=s.objects['Upper rolled guard'];co=np.array([v.co[:] for v in guard.data.vertices]);local=np.column_stack((co,np.ones(len(co))))
    report={'source':bpy.data.filepath,'method':'Positive values denote visible air between the actual point apex and the convex outline of the upper rolled rail. Negative values denote projection into that outline. Positions come from evaluated cameras and objects.'}
    for shape,size in CAMERAS.items():
        rows=[]
        for f in np.arange(186.,a.last+.1,.5):
            s.frame_set(int(f),subframe=f%1);g=bpy.context.evaluated_depsgraph_get();camera=s.objects['Camera_'+shape.capitalize()].evaluated_get(g)
            raster=np.asarray(camera.calc_matrix_camera(g,x=size[0],y=size[1]))@np.linalg.inv(np.asarray(camera.matrix_world))
            tip=s.objects['Hardened steel point.001'].evaluated_get(g);world=(np.asarray(tip.matrix_world)@anchor)[:3];p=image_point(raster,world,size)
            clip=local@(raster@np.asarray(guard.evaluated_get(g).matrix_world)).T;xy=(clip[:,:2]/clip[:,3,None]*np.array([1,-1])+1)*np.array(size)/2
            outline=xy[list(convex_hull_2d([Vector(pt) for pt in xy]))];gap=signed_gap(outline,p)
            ob=guard.evaluated_get(g);inv=ob.matrix_world.inverted();tip_world=Vector(world);cam_world=camera.matrix_world.translation
            origin=inv@cam_world;local_target=inv@tip_world
            hit,loc,_,_=ob.ray_cast(origin,(local_target-origin).normalized());depth=None
            if hit:depth=round(((ob.matrix_world@loc-cam_world).length-(tip_world-cam_world).length)*200/3.05,4)
            close,surface,_,_=ob.closest_point_on_mesh(local_target)
            clearance=round((ob.matrix_world@surface-tip_world).length*200/3.05,4) if close else None
            center=xy.mean(axis=0);row={'source':float(f),'apex_x':float(p[0]),'apex_y':float(p[1]),'signed_gap_px':round(gap,3),
                                       'guard_ray_depth_minus_tip_mm':depth,'physical_apex_to_guide_mm':clearance,
                                       'relative_to_guide_x_px':float(p[0]-center[0]),'relative_to_guide_y_px':float(p[1]-center[1])}
            if 193<=f<=a.last:
                for millimetres in (-1,1,2,3,4,5,6,6.3,7,8):
                    elevated=world+np.array([0,0,millimetres*3.05/200]);next_p=image_point(raster,elevated,size)
                    row[f'extra_{millimetres}mm_gap_px']=round(signed_gap(outline,next_p),3)
            rows.append(row)
        with (a.out/(shape+'.csv')).open('w') as d:
            w=csv.DictWriter(d,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
        report[shape]={'selected':{str(r['source']):r['signed_gap_px'] for r in rows if r['source'] in (193,196,198,200,202,204,205,206,207,208,208.5,209,209.5,210,211,215,219,223,231)},'minimum_at_seat_205_219':min(r['signed_gap_px'] for r in rows if 205<=r['source']<=219)}
    (a.out/'gap.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
