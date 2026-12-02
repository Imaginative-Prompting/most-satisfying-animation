"""Compare all baked animation spans and evaluated shutter poses before reusing native frames."""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scene_seam import capture


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def hash_parts(parts):
    h=hashlib.sha256()
    for k,v in sorted(parts.items()):
        h.update(k.encode()+b'\0')
        if isinstance(v,np.ndarray):h.update(v.dtype.str.encode()+str(v.shape).encode()+v.tobytes())
        else:h.update(json.dumps(v,sort_keys=True,default=str,allow_nan=False).encode())
        h.update(b'\0')
    return h.hexdigest()


def fields(ob):
    data={}
    for prop in ob.bl_rna.properties:
        key=prop.identifier
        if key in ('rna_type','session_uid','tag','select','location','dimensions','width','height','show_options','show_preview','show_texture','label','use_custom_color') or prop.is_readonly:continue
        value=getattr(ob,key)
        if prop.type in ('STRING','INT','BOOLEAN','FLOAT','ENUM'):
            if getattr(prop,"is_array",False):value=list(value)
            if isinstance(value,set):value=sorted(value)
            data[key]=value
        elif prop.type=='POINTER' and isinstance(value,bpy.types.ID):data[key]=value.name
    return data


def static_inputs():
    s=bpy.context.scene;s.frame_set(1);out={}
    for key,ob in [('cycles',s.cycles),('view',s.view_settings),('world',s.world),('render',s.render)]:out[key]=fields(ob)
    # Cache authoritative static geometry topology, UVs, color layers and per-face material IDs.
    for obj in s.objects:
        out['objects/'+obj.name]=[obj.type,obj.data.name if obj.data else None,obj.parent.name if obj.parent else None,
            [(m.name,m.type,fields(m)) for m in obj.modifiers],[(m.name,m.type,fields(m)) for m in obj.constraints],
            [m.material.name if m.material else None for m in obj.material_slots]]
    for mesh in bpy.data.meshes:
        prefix='mesh/'+mesh.name+'/';
        for key,source,field,n,dt in [('corner_vertex',mesh.loops,'vertex_index',1,np.int32),('polygon_start',mesh.polygons,'loop_start',1,np.int32),('polygon_material',mesh.polygons,'material_index',1,np.int32),('smooth',mesh.polygons,'use_smooth',1,bool)]:
            arr=np.empty(len(source)*n,dt);source.foreach_get(field,arr);out[prefix+key]=arr
        for layer in mesh.uv_layers:
            arr=np.empty(len(layer.uv)*2,np.float32);layer.uv.foreach_get('vector',arr);out[prefix+'uv/'+layer.name]=arr
        if mesh.shape_keys:
            for key in mesh.shape_keys.key_blocks:
                arr=np.empty(len(key.data)*3,np.float32);key.data.foreach_get('co',arr);out[prefix+'key/'+key.name]=arr
    for typ,blocks in [('material',bpy.data.materials),('light',bpy.data.lights),('world',bpy.data.worlds),('camera',bpy.data.cameras)]:
        for block in blocks:
            prefix=typ+'/'+block.name+'/';out[prefix+'properties']=fields(block)
            tree=getattr(block,'node_tree',None)
            if not tree:continue
            out[prefix+'links']=sorted((link.from_node.name,link.from_socket.identifier,link.to_node.name,link.to_socket.identifier) for link in tree.links)
            for n in tree.nodes:
                sockets=[]
                for socket in n.inputs:
                    if not hasattr(socket,'default_value'):continue
                    v=socket.default_value
                    if isinstance(v,bpy.types.ID):v=v.name
                    elif not isinstance(v,(type(None),int,float,str,bool)):v=list(v)
                    sockets.append((socket.identifier,v))
                out[prefix+'node/'+n.name]=[n.bl_idname,fields(n),sockets]
    for typ,blocks in [('image',bpy.data.images),('sound',bpy.data.sounds)]:
        for block in blocks:
            packed=getattr(block,'packed_file',None)
            if packed:out[typ+'/'+block.name]=hashlib.sha256(packed.data).hexdigest()
    return {key:hash_parts({key:value}) for key,value in out.items()}


def actions():
    curves={}
    for action in bpy.data.actions:
        for l,layer in enumerate(action.layers):
            for s,strip in enumerate(layer.strips):
                for b,bag in enumerate(strip.channelbags):
                    for f in bag.fcurves:
                        if f.modifiers or f.sampled_points:raise ValueError('Unsupported procedural or sampled animation curve')
                        if any(p.interpolation!='BEZIER' for p in f.keyframe_points):raise ValueError('Expected baked Bezier keys')
                        key=f'{action.name}/{l}/{s}/{b}/{f.data_path}/{f.array_index}'
                        points=np.array([[*p.co,*p.handle_left,*p.handle_right] for p in f.keyframe_points],dtype=np.float64)
                        curves[key]=(f.extrapolation,f.mute,points)
    return curves


def compact(values):
    spans=[]
    for lo,hi in sorted(values):
        if spans and lo<=spans[-1][1]:spans[-1][1]=max(hi,spans[-1][1])
        else:spans.append([lo,hi])
    return spans


def curve_diffs(original,revised):
    if original.keys()!=revised.keys():raise ValueError('The action channel set changed')
    changed={}
    for k,(extr,mute,a) in original.items():
        ext2,m2,b=revised[k]
        if extr!=ext2 or mute!=m2 or a.shape!=b.shape or not np.array_equal(a[:,0],b[:,0]):raise ValueError('Key timing, extrapolation, or structure changed for '+k)
        # A Bezier span is uniquely determined by its two endpoints, the
        # outgoing handle of the left key and the incoming handle of the right.
        left=np.any(a[:-1,:2]!=b[:-1,:2],axis=1)|np.any(a[:-1,4:6]!=b[:-1,4:6],axis=1)
        right=np.any(a[1:,:2]!=b[1:,:2],axis=1)|np.any(a[1:,2:4]!=b[1:,2:4],axis=1)
        spans=[(float(a[i,0]),float(a[i+1,0])) for i in np.flatnonzero(left|right)]
        if spans:changed[k]=compact(spans)
    return changed


def states(exposures):
    d={}
    for i,time in enumerate(exposures):
        state=capture(time);d[time]=hash_parts(state)
        if i%180==0:print('Evaluated',i,'/',len(exposures),flush=True)
    return d


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--other',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--safety-margin',type=float,default=.5)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);a.out.parent.mkdir(parents=True,exist_ok=True)
    old=Path(bpy.data.filepath).resolve();new=a.other.resolve();before=static_inputs();base_actions=actions();orig=hash_parts(capture(1))
    bpy.ops.wm.open_mainfile(filepath=str(new));after=static_inputs();revised=actions();changed_static=sorted(k for k in set(before)|set(after) if before.get(k)!=after.get(k));changed=curve_diffs(base_actions,revised)
    changed_intervals=compact([v for vals in changed.values() for v in vals]);half_shutter=.42/4
    nominal={i:1+(i-1)/2 for i in range(1,722)}
    affected=[i for i,t in nominal.items() if any(t+half_shutter+a.safety_margin>=lo and t-half_shutter-a.safety_margin<=hi for lo,hi in changed_intervals)]
    candidates=[i for i in range(1,722,2) if i not in affected];exposures=sorted({t+delta for i in candidates for t in (nominal[i],) for delta in (-half_shutter,0,half_shutter)})
    report={'original':str(old),'original_sha':digest(old),'revised':str(new),'revised_sha':digest(new),'static_records':len(before),'changed_static':changed_static,
            'frame1_scene_hash_equal':orig==hash_parts(capture(1)),'curve_count':len(base_actions),'changed_curve_intervals':changed,'combined_changed_intervals':changed_intervals,
            'delivered_frames_excluded':affected,'centered_shutter_source_halfwidth':half_shutter,'extra_safety_margin_source_frames':a.safety_margin,'candidate_odd_frames':candidates,'equivalent_odd_frames':[]}
    a.out.write_text(json.dumps(report,indent=2)+'\n');print('Curve support',changed_intervals,'static changes',changed_static,flush=True)
    if changed_static or not report['frame1_scene_hash_equal']:raise RuntimeError('Comparable scenes have different static inputs. See '+str(a.out))
    b=states(exposures);bpy.ops.wm.open_mainfile(filepath=str(old));o=states(exposures)
    mismatch={t for t in exposures if b[t]!=o[t]};valid=[i for i in candidates if all(nominal[i]+off not in mismatch for off in (-half_shutter,0,half_shutter))]
    report.update(complete=True,compared_times=len(exposures),mismatch_times=sorted(mismatch),equivalent_odd_frames=valid)
    a.out.write_text(json.dumps(report,indent=2)+'\n');print('Proven unchanged odd frames',len(valid),'/',len(candidates),flush=True)
