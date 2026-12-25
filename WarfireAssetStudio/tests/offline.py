"""Read-only examples, fixture integrity and policy checks. No service calls."""
from pathlib import Path
import sys,json,subprocess,hashlib,struct
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'contracts'))
from payload_demo import preview,result_url,spec
assert not spec['auto_resubmit'] and spec['default']=='offline'
pics=['https://assets.invalid/%s.png'%i for i in range(6)]
assert preview('rodin',pics[:5],'空手',True)['body']['TAPose']
assert preview('trellis',pics[:1])['body']['image_url']==pics[0]
for args in [('rodin',[]),('rodin',pics),('trellis',pics[:2]),('trellis',pics[:1],'a'),('rodin',pics[:1],'a'*1025),('trellis',pics[:1],'',True),('other',pics[:1]),('rodin',pics[:1],'',False,'rigging')]:
    try:preview(*args)
    except ValueError:pass
    else:raise AssertionError(args)
for m,key in [('rodin','model_mesh'),('trellis','model_glb')]:
    assert result_url(m,{key:{'url':'x'}})=='x'
    try:result_url(m,{})
    except ValueError:pass
    else:raise AssertionError(m)
for line in (root/'ui/SHA256SUMS').read_text().splitlines():
    sha,name=line.split('  ',1)
    assert hashlib.sha256((root/'ui'/name).read_bytes()).hexdigest()==sha
assert len(json.loads((root/'ui/screens.json').read_text()))==13
b=json.loads((root/'ui/checks/batch.json').read_text())
assert [len(b['rows']),sum(x['selected'] for x in b['rows']),sum(x['expected']=='可执行' for x in b['rows'])]==[6,5,3]
for stage in ['static','rig']:
    p=(root/'examples'/('mannequin_'+stage+'.glb')).read_bytes()
    magic,v,size,n,chunk=struct.unpack_from('<4sIII4s',p)
    assert magic==b'glTF' and v==2 and size==len(p) and chunk==b'JSON'
    j=json.loads(p[20:20+n])
    if stage=='static':assert not j.get('skins') and not j.get('animations')
    else:
        assert len(j['skins'][0]['joints'])==18 and j['animations'][0]['name']=='elbow_test'
        assert {'WEIGHTS_0','JOINTS_0'}<=set(j['meshes'][0]['primitives'][0]['attributes'])
subprocess.run([sys.executable,'-B','verify.py'],cwd=root/'baseline',check=True)
print('OFFLINE_OK | UI 13 | GLB 7+2 | payload contract | batch fixture')
