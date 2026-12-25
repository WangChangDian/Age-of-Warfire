"""Run from the unpacked root via blender -b --factory-startup -P fixture.py."""
import os, math, bpy, json
from pathlib import Path
D=Path.cwd()/'cases'
D.mkdir(exist_ok=True)
def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
def export(stem):
    bpy.ops.export_scene.gltf(filepath=str(D/(stem+'.glb')),export_format='GLB',export_animations=True,export_skins=True,export_texcoords=True)
def mesh():
    return next(x for x in bpy.context.scene.objects if x.type=='MESH')
clear()
bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=32,location=(0,0,1))
o=mesh()
o.name='Probe'
o.scale=(.22,.22,1)
bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
m=bpy.data.materials.new('UV_Probe')
m.use_nodes=True
im=bpy.data.images.new("SyntheticCheck",width=16,height=16)
im.pixels=[v for y in range(16) for x in range(16) for v in ((1,.3,.1,1) if (x//4+y//4)%2 else (.1,.3,1,1))]
im.pack()
tex=m.node_tree.nodes.new('ShaderNodeTexImage')
tex.image=im
m.node_tree.links.new(tex.outputs['Color'],m.node_tree.nodes.get('Principled BSDF').inputs['Base Color'])
o.data.materials.append(m)
export('static')
clear()
bpy.ops.import_scene.gltf(filepath=str(D/'static.glb'))
o=mesh()
export('blender_copy')
bpy.context.view_layer.objects.active=o
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.remove_doubles(threshold=1e-6)
bpy.ops.object.mode_set(mode='OBJECT')
o.data.validate()
bpy.ops.object.armature_add(enter_editmode=True,location=(0,0,0))
a=bpy.context.object
e=a.data.edit_bones
base=e[0];base.name='base'
tip=e.new('tip');tip.head=base.tail;tip.tail=(0,0,2);tip.parent=base;tip.use_connect=True
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.object.select_all(action='DESELECT')
o.select_set(True);a.select_set(True)
bpy.context.view_layer.objects.active=a
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
weights=[[g.weight for g in v.groups if g.weight>1e-6] for v in o.data.vertices]
pre=max(abs(sum(row)-1) for row in weights)
for v in o.data.vertices:
    pairs=[(g.group,g.weight) for g in v.groups]
    for idx,w in pairs:
        o.vertex_groups[idx].add([v.index],w/sum(y for x,y in pairs),'REPLACE')
weights=[[g.weight for g in v.groups] for v in o.data.vertices]
s=bpy.context.scene
s.render.fps=12
s.frame_start=0
s.frame_end=12
t=a.pose.bones['tip'];t.rotation_mode='XYZ'
for frame,angle in [(0,0),(6,35),(12,0)]:
    t.rotation_euler[0]=math.radians(angle)
    t.keyframe_insert(data_path='rotation_euler',frame=frame)
a.animation_data.action.name='bend'
def xyz(k):
    s.frame_set(k)
    ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [ev.matrix_world@v.co for v in ev.data.vertices]
p,q=xyz(0),xyz(6)
out=dict(before_normalize=pre,vertices=len(weights),empty=weights.count([]),mixed=sum(len(w)>1 for w in weights),max_sum_error=max(abs(sum(w)-1) for w in weights),max_delta=max((x-y).length for x,y in zip(p,q)))
print(out)
(Path('results')/'blender_weights.json').write_text(json.dumps(out,indent=2))
assert out['empty']==0 and out['mixed']>0 and out['max_delta']>.1
s.frame_set(0)
export('blender_rig')
