"""Check actual evaluated vertex motion after re-opening GLBs in Blender."""
import bpy,json
from pathlib import Path
out={}
for name in ('blender_rig','geo_rig','bob_bind'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    s.render.fps=24
    bpy.ops.import_scene.gltf(filepath=str(Path.cwd()/'cases'/(name+'.glb')))
    obj=next(o for o in s.objects if o.type=='MESH')
    def verts(k):
        s.frame_set(k)
        v=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [v.matrix_world@i.co for i in v.data.vertices]
    a,b,c=verts(0),verts(12),verts(24)
    assert len(a)==len(b)==len(c)
    def delta(i):return (a[i]-b[i]).length
    high=max(range(len(a)),key=lambda i:a[i].z)
    low=min(range(len(a)),key=lambda i:a[i].z)
    out[name]=dict(max_delta=max(map(delta,range(len(a)))),bottom_delta=delta(low),top_delta=delta(high),
                   loop_error=max((p-q).length for p,q in zip(a,c)),rest_z=[a[low].z,a[high].z])
Path('results/deform.json').write_text(json.dumps(out,indent=2))
print(out)
