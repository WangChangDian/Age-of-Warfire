"""Check alternate voxel grids on the same 2-bone geometry."""
from pipeline import C,R,Fixture,save,os,sys,Path
sys.path.insert(0,str(Path(os.environ['CHARACTER'])/'tools'))
import rig_geodesic_skinning as geo
g=Fixture(C/'blender_rig.glb')
mesh=dict(vertices=g.get('POSITION'),indices=[i[0] for i in g.get('idx')])
bones=[dict(id='base',jointPos=[0,0,0],tipPos=[0,1,0]),dict(id='tip',jointPos=[0,1,0],tipPos=[0,2,0])]
out={}
for n in (16,24,32,48,64,96):
    r=geo.bind(mesh,bones,resolution=n)
    out[n]={k:r[k] for k in ['surfaceVoxelCount','solidVoxelCount','unreachableVertexCount','unreachableBones','maxWeightError']}
    out[n]['interior']=r['solidVoxelCount']-r['surfaceVoxelCount']
    print(n,out[n])
save(R/'sensitivity.json',out)
