"""Test harness for these fixtures only. No network access."""
import json,struct,os,hashlib,subprocess,sys,tempfile
from pathlib import Path
C,R=Path('cases'),Path('results')
def save(p,data):
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def run(*args,expected=0,where='.',env=None):
    p=subprocess.run(args,cwd=where,capture_output=True,text=True,env=env)
    if p.returncode!=expected: raise RuntimeError((args,p.returncode,p.stderr[-700:],p.stdout[-500:]))
    return p.stdout
class Fixture:
    # One mesh, one primitive, plain little endian GLB, Y up, identity mesh transform.
    def __init__(self,path):
        self.b=bytearray(path.read_bytes())
        mag,ver,n,l,typ=struct.unpack_from('<4sIII4s',self.b)
        assert mag==b'glTF' and ver==2 and n==len(self.b) and typ==b'JSON'
        self.j=json.loads(self.b[20:20+l]); self.base=28+l
        self.p=self.j['meshes'][0]['primitives'][0];self.a=self.p['attributes']
        self.names=[self.j['nodes'][i]['name'] for i in self.j.get('skins',[{}])[0].get('joints',[])]
    def layout(self,k):
        a=self.j['accessors'][self.p['indices'] if k=='idx' else self.a[k]]
        v=self.j['bufferViews'][a['bufferView']]
        fmt='<'+{'SCALAR':'1','VEC2':'2','VEC3':'3','VEC4':'4'}[a['type']]+{5121:'B',5123:'H',5125:'I',5126:'f'}[a['componentType']]
        assert not a.get('normalized') and 'sparse' not in a
        return fmt,self.base+v.get('byteOffset',0)+a.get('byteOffset',0),a['count'],v.get('byteStride',struct.calcsize(fmt))
    def get(self,k):
        fmt,start,n,stride=self.layout(k)
        return [struct.unpack_from(fmt,self.b,start+i*stride) for i in range(n)]
    def set(self,k,rows):
        fmt,start,n,stride=self.layout(k)
        assert len(rows)==n
        for i,row in enumerate(rows):struct.pack_into(fmt,self.b,start+i*stride,*row)
    def audit(self):
        j=self.j
        images=[]
        for im in j.get('images',[]):
            v=j['bufferViews'][im['bufferView']];start=self.base+v.get('byteOffset',0)
            images.append(hashlib.sha256(self.b[start:start+v['byteLength']]).hexdigest())
        w=self.get('WEIGHTS_0') if 'WEIGHTS_0' in self.a else []
        if w:
            assert all(0<=x<len(self.names) for row in self.get('JOINTS_0') for x in row)
            assert all(0<=x<=1 for row in w for x in row)
        return dict(vertices=len(self.get('POSITION')),triangles=len(self.get('idx'))//3,uv='TEXCOORD_0' in self.a,images=images,
             color_texture='baseColorTexture' in j.get('materials',[{}])[self.p.get('material',0)].get('pbrMetallicRoughness',{}),
             joints=self.names,clips=[a.get('name') for a in j.get('animations',[])],
             mixed=sum(sum(x>1e-6 for x in r)>1 for r in w),max_weight_error=max((abs(sum(r)-1) for r in w),default=None))
def geodesic(plugin):
    glb=Fixture(C/'blender_rig.glb')
    assert glb.names==['base','tip']
    mesh=dict(vertices=glb.get('POSITION'),indices=[r[0] for r in glb.get('idx')])
    bones=[dict(id='base',jointPos=[0,0,0],tipPos=[0,1,0]),dict(id='tip',jointPos=[0,1,0],tipPos=[0,2,0])]
    with tempfile.TemporaryDirectory() as temp:
        m,b,w=[Path(temp)/(x+'.json') for x in ['mesh','bones','weights']]
        save(m,mesh);save(b,bones)
        run(sys.executable,plugin/'rig_geodesic_skinning.py',m,'--bones',b,'--resolution','48','--out',w)
        r=json.loads(w.read_text())
        assert r['boneOrder']==glb.names and r['unreachableVertexCount']==0
        glb.set('WEIGHTS_0',r.pop('skinWeights'));glb.set('JOINTS_0',r.pop('skinIndices'))
        save(R/'geodesic.json',r)
        (C/'geo_rig.glb').write_bytes(glb.b)
def audit():
    rows={p.stem:Fixture(p).audit() for p in sorted(C.glob('*.glb'))}
    save(R/'audit.json',rows)
    for name,row in rows.items():
        print(name,row['triangles'],row['uv'],len(row['images']),row['joints'],row['clips'],row['mixed'],row['max_weight_error'])
    assert len(rows)==7
    for name,r in rows.items():
        textured=not name.startswith('bob')
        rig=name in ['bob_bind','geo_rig','blender_rig']
        assert r['uv']==bool(r['images'])==r['color_texture']==textured
        assert bool(r['joints'])==bool(r['clips'])==rig
        assert r['triangles']==1984
        if rig: assert r['max_weight_error']<1e-5
def full():
    R.mkdir(exist_ok=True)
    bob=os.environ['BOB']
    plugin=Path(os.environ['CHARACTER'])/'tools'
    forge=Path(os.environ['IMG2THREEJS'])/'forge'
    assert Path(os.environ['IMG2_HOME'],'harness','img2_core').is_dir()
    print(run(bob,'version'))
    for p in sorted(C.glob('*.pipe')):
        ans=run(bob,'eval','--scene','--json','--out',p.stem+'.glb',p.name,where=C)
        save(R/(p.stem+'.bob.json'),json.loads(ans))
    geodesic(plugin)
    audit()
    for p in sorted(C.glob('*.glb')):
        rig=bool(Fixture(p).names)
        for key,tool,rc in [('probe',forge/'stage1_intake/probe_glb.py',0),
                ('character',plugin/'rig_glb_reference.py',0 if rig else 1)]:
            path=R/(p.stem+'.'+key+'.json')
            run(sys.executable,tool,p,'--out',path,expected=rc)
            raw=path.read_text().replace(str(Path.cwd())+os.sep,'')
            result=json.loads(raw)
            if key=='character':
                assert result['ok']==rig and result['clipCount']==int(rig)
                if not rig: assert 'no skin' in result['structuralFailure']
            else: assert result['sha256']==hashlib.sha256(p.read_bytes()).hexdigest()
            path.write_text(raw)
    print('TOOL_PROBE_OK')
if __name__=='__main__':
    if '--full' in sys.argv:full()
    else:audit()
