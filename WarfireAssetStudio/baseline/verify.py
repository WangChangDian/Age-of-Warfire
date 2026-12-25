"""Read-only, offline cross-check for the published evidence. Run before regenerating."""
import hashlib,json,re,math
from pathlib import Path
from pipeline import Fixture,C,R
def read(name):return json.loads((R/name).read_text())
for entry in Path('SHA256SUMS').read_text().splitlines():
    sha,name=entry.split('  ',1)
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==sha,name
report=read('audit.json')
assert len(report)==7
for stem,r in report.items():
    p=C/(stem+'.glb')
    assert Fixture(p).audit()==r
    assert read(stem+'.probe.json')['sha256']==hashlib.sha256(p.read_bytes()).hexdigest()
    ref=read(stem+'.character.json')
    assert ref['ok']==bool(r['joints']) and ref['clipCount']==len(r['clips'])
    if r['joints']:
        assert [j['nodeName'] for j in ref['skins'][0]['joints']]==r['joints']
        assert r['max_weight_error']<1e-5
    if not stem.startswith('bob'):assert r['images']==report['static']['images'] and r['uv']
    else:assert r['images']==[] and not r['uv']
for x in read('deform.json').values():
    assert abs(x['top_delta']-2*math.sin(math.radians(17.5)))<1e-4
    assert x['bottom_delta']<1e-5 and x['loop_error']<1e-5
for fps in [12,30]:
    for flag in ['on','off']:
        log=(R/f'godot_{fps}_{flag}.txt').read_text()
        angles=[float(k) for k in re.findall('tip_delta_deg=([0-9.]+)',log)]
        assert len(angles)==3 and all((abs(x-35)<.5)==(flag=='off') for x in angles)
        assert ('ENGINE_OK' if flag=='off' else 'ENGINE_FAIL') in log
        assert log.count(' textured=')==7
print('EVIDENCE_OK: 7 GLBs, 7 intake probes, 7 rig probes, 3 deformations, 4 Godot settings')
