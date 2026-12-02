"""Look wide enough to see the waiting stop, then travel partway with the loose eye."""
from pathlib import Path
import sys
import bpy
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'hero'))
from bridge_camera import get_pose,bridge_pose,mix_poses,apply,ease


def build(scene,originals):
    pair=[]
    for old,fmt in zip(originals,('Landscape','Portrait')):
        cam=old.copy();cam.data=old.data.copy()
        cam.animation_data_clear();cam.data.animation_data_clear()
        cam.name='Measured_'+fmt;cam.data.name='Measured return '+fmt
        scene.collection.objects.link(cam);cam.rotation_mode='QUATERNION';pair.append(cam)
    previous={}
    for f in range(1,362):
        scene.frame_set(f)
        travel=ease(f,179,207)
        # Keep the whole span available when the point lets go. The wider room
        # remains as a visual reference while the lens accompanies just part
        # of the last travel, leaving the collision visible in a larger scale.
        for old,cam,fmt in zip(originals,pair,('Landscape','Portrait')):
            held_fraction=(.94-.55*travel) if fmt=='Landscape' else (.97-.48*travel)
            weight=ease(f,149,183)*(1-ease(f,204,238))*held_fraction
            frame_pose=mix_poses(get_pose(old),bridge_pose(fmt),weight)
            q=frame_pose[5].copy()
            if fmt in previous and q.dot(previous[fmt])<0:q.negate()
            previous[fmt]=q.copy()
            apply(cam,(*frame_pose[:5],q),f)
    scene.frame_set(1)
    return pair


if __name__=='__main__':
    from capture import save_step
    scene=bpy.context.scene
    pair=build(scene,[scene.objects['Camera_Landscape'],scene.objects['Camera_Portrait']])
    scene.frame_set(196);scene.camera=pair[0]
    save_step('see-the-stop-and-ride-partway','We kept the case visible before release and traveled part of the distance with the spring. The hook grows large enough to read while the case remains a steady destination.')
    for old in [o for o in list(scene.objects) if o.type=='CAMERA' and o not in pair]:
        bpy.data.objects.remove(old,do_unlink=True)
    photo=scene.collection.children.get('Photography • two finished views')
    for ob,fmt in zip(pair,('Landscape','Portrait')):
        ob.name='Camera_'+fmt
        if photo:
            for col in list(ob.users_collection):col.objects.unlink(ob)
            photo.objects.link(ob)
    scene.camera=pair[0];scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(root/'progress'/'production-candidate-05.blend'),compress=True)
