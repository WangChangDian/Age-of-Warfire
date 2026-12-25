import os,subprocess,tempfile,shutil
from pathlib import Path
d=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp)
    for name in ('mannequin_rig.glb','check.gd'):
        shutil.copy(d/'examples'/name,t)
    shutil.copy(d/'baseline/cases/project.godot',t)
    def run(*args):
        p=subprocess.run([os.getenv('GODOT','godot'),'--headless','--path',tmp,*args],text=True,capture_output=True,timeout=90)
        if p.returncode:raise RuntimeError(p.stderr+p.stdout[-800:])
        return p.stdout
    run('--import')
    f=t/'mannequin_rig.glb.import'
    s=f.read_text()
    if '_subresources={}' not in s:raise ValueError('Inspect changed import schema')
    f.write_text(s.replace('_subresources={}', '_subresources={\n"nodes": {\n"PATH:AnimationPlayer": {\n"optimizer/enabled": false\n}\n}\n}'))
    run('--import')
    out=run('-s','res://check.gd')
    if 'MANNEQUIN_OK' not in out:raise RuntimeError(out)
    print(out)
