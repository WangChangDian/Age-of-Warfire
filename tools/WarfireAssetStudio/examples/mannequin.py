"""Synthetic T-pose. Blender 4.3.2. Coordinates supplied, never inferred."""
import bpy, math, json
from pathlib import Path
d=Path(__file__).resolve().parent
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
def export(name):
    bpy.ops.export_scene.gltf(filepath=str(d/(name+'.glb')),export_format='GLB',export_skins=True,export_animations=True)
reset()
points=[]; edges=[]; names={}; radii=[]
def add(name,x,y,z,size,parent=None):
    names[name]=len(points)
    if parent: edges.append((names[parent],len(points)))
    points.append((x,y,z)); radii.append(size)
add('hips',0,0,.91,.114)
add('waist',0,0,1.12,.106,'hips')
add('chest',0,0,1.38,.152,'waist')
add('neck',0,0,1.53,.064,'chest')
add('head',0,0,1.65,.132,'neck')
add('top',0,0,1.77,.092,'head')
for side,k in [('L',1),('R',-1)]:
    add('shoulder'+side,.205*k,0,1.38,.08,'chest')
    add('elbow'+side,.49*k,0,1.38,.059,'shoulder'+side)
    add('wrist'+side,.74*k,0,1.38,.042,'elbow'+side)
    add('palm'+side,.84*k,0,1.38,.055,'wrist'+side)
    add('leg'+side,.132*k,0,.85,.091,'hips')
    add('knee'+side,.15*k,0,.48,.073,'leg'+side)
    add('ankle'+side,.175*k,0,.096,.051,'knee'+side)
    add('toe'+side,.175*k,-.156,.074,.069,'ankle'+side)
mesh=bpy.data.meshes.new('WAS')
mesh.from_pydata(points,edges,[]);mesh.update()
obj=bpy.data.objects.new('Mannequin',mesh)
bpy.context.collection.objects.link(obj);obj.select_set(True);bpy.context.view_layer.objects.active=obj
obj.modifiers.new('Surface','SKIN')
for i,r in enumerate(radii):
    v=mesh.skin_vertices[0].data[i];v.radius=(r,r);v.use_root=i==0
obj.modifiers.new('Subdivision','SUBSURF').levels=2
bpy.ops.object.convert(target='MESH')
for p in obj.data.polygons:p.use_smooth=True
mat=bpy.data.materials.new('Jade');mat.diffuse_color=(.18,.60,.56,1);obj.data.materials.append(mat)
export('mannequin_static')
reset()
bpy.ops.import_scene.gltf(filepath=str(d/'mannequin_static.glb'))
obj=next(o for o in bpy.context.scene.objects if o.type=='MESH')
bpy.ops.object.armature_add(enter_editmode=True,location=(0,0,0))
a=bpy.context.object;a.name='ProbeSkeleton'
e=a.data.edit_bones;e.remove(e[0])
def bone(name,h,t,parent=None):
    b=e.new(name);b.head=points[names[h]];b.tail=points[names[t]]
    if parent:b.parent=e[parent]
bone('hips','hips','waist')
bone('spine','waist','chest','hips')
bone('neck','chest','neck','spine')
bone('head','neck','top','neck')
for s in 'LR':
    for n,h,t,parent in [('clavicle','chest','shoulder','spine'),('upper_arm','shoulder','elbow','clavicle.'+s),('forearm','elbow','wrist','upper_arm.'+s),('hand','wrist','palm','forearm.'+s),('thigh','leg','knee','hips'),('shin','knee','ankle','thigh.'+s),('foot','ankle','toe','shin.'+s)]:
        bone(n+'.'+s,h if h=='chest' else h+s,t+s,parent)
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True);a.select_set(True);bpy.context.view_layer.objects.active=a
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
for v in obj.data.vertices:
    pairs=sorted(((g.weight,g.group) for g in v.groups),reverse=True)[:4]
    total=sum(w for w,i in pairs)
    assert total>0
    for g in list(obj.vertex_groups):g.remove([v.index])
    for w,i in pairs:obj.vertex_groups[i].add([v.index],w/total,'REPLACE')
scene=bpy.context.scene;scene.render.fps=12;scene.frame_start=0;scene.frame_end=12
arm=a.pose.bones['forearm.R'];arm.rotation_mode='XYZ'
for frame,deg in [(0,0),(6,65),(12,0)]:
    arm.rotation_euler[0]=math.radians(deg)
    arm.keyframe_insert(data_path='rotation_euler',frame=frame)
a.animation_data.action.name='elbow_test'
def verts(t):
    scene.frame_set(t)
    ob=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [ob.matrix_world@v.co for v in ob.data.vertices]
p,q,r=map(verts,(0,6,12))
metrics=dict(bones=len(a.data.bones),vertices=len(p),unweighted=sum(not v.groups for v in obj.data.vertices),
 max_error=max(abs(sum(g.weight for g in v.groups)-1) for v in obj.data.vertices),
 right_tip=max((x-y).length for x,y in zip(p,q) if x.x<-.76),
 left_tip=max((x-y).length for x,y in zip(p,q) if x.x>.76),
 loop_error=max((x-y).length for x,y in zip(p,r)))
print(metrics)
assert metrics['right_tip']>.1 and metrics['left_tip']<.01 and metrics['max_error']<.00001 and metrics['loop_error']<.001
(d/'mannequin_result.json').write_text(json.dumps(metrics,indent=2))
scene.frame_set(0)
export('mannequin_rig')
