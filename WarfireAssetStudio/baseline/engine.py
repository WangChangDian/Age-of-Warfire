"""Controlled import in new temporary projects, leaving original fixtures unchanged."""
from pathlib import Path
import tempfile,shutil,subprocess,os
def godot(d,*args):
    return subprocess.run([os.getenv('GODOT','godot'),'--headless','--path',str(d),*args],capture_output=True,text=True,timeout=120)
def test(fps,opt):
    name=f'godot_{fps}_{"on" if opt else "off"}'
    with tempfile.TemporaryDirectory() as temp:
        t=Path(temp)
        for pat in ['project.godot','check.gd','*.glb']:
            for p in Path('cases').glob(pat):shutil.copy2(p,t/p.name)
        r=godot(t,'--import')
        assert not r.returncode,r.stderr
        if not opt or fps!=30:
            for base in ['blender_rig','geo_rig','bob_bind']:
                p=t/(base+'.glb.import')
                raw=p.read_text()
                assert 'animation/fps=30' in raw and '_subresources={}' in raw
                raw=raw.replace('animation/fps=30',f'animation/fps={fps}')
                if not opt:raw=raw.replace('_subresources={}', '_subresources={\n"nodes": {\n"PATH:AnimationPlayer": {\n"optimizer/enabled": false\n}\n}\n}')
                p.write_text(raw)
            r=godot(t,'--import')
            assert not r.returncode,r.stderr
        r=godot(t,'-s','res://check.gd')
        print(name,r.returncode,r.stderr[-250:],flush=True)
        Path('results',name+'.txt').write_text(r.stdout+r.stderr)
        assert 'ENGINE_' in r.stdout
        return r.returncode
if __name__=='__main__':
    out={(fps,opt):test(fps,opt) for fps in (30,12) for opt in (True,False)}
    assert out[12,False]==0
