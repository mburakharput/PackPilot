"""r433: private-wheel discovery and offline, test-only metadata repair."""
import os
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile
from types import SimpleNamespace

import pytest
from test_wheel_recovery import wheel_candidates, safe_wheel_metadata, rewrite_wheel_requirement
from project_test_environment import prepare


def make_wheel(folder, filename='ffsubsync-0.5.1-py3-none-any.whl', requires='auditok==0.1.5'):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / filename
    dist = 'ffsubsync-0.5.1.dist-info'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr(dist+'/METADATA', 'Metadata-Version: 2.1\nName: ffsubsync\nVersion: 0.5.1\nRequires-Dist: '+requires+'\n')
        z.writestr(dist+'/WHEEL', 'Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        z.writestr(dist+'/RECORD','')
    return path


def test_local_private_version_discovery(tmp_path):
    root=tmp_path/'source'
    file=make_wheel(root/'wheelhouse', 'ffsubsync-0.5.1+mediasist.1-py3-none-any.whl')
    # Test fixture metadata must match local-versioned filename.
    with zipfile.ZipFile(file) as src:
        entries={n:src.read(n) for n in src.namelist()}
    entries['ffsubsync-0.5.1.dist-info/METADATA']=entries['ffsubsync-0.5.1.dist-info/METADATA'].replace(b'Version: 0.5.1\n',b'Version: 0.5.1+mediasist.1\n')
    with zipfile.ZipFile(file,'w') as dst:
        for n,d in entries.items(): dst.writestr(n,d)
    assert wheel_candidates(root,'ffsubsync','0.5.1+mediasist.1')==[file]
    assert safe_wheel_metadata(file,'ffsubsync','0.5.1+mediasist.1')['version']=='0.5.1+mediasist.1'


def test_rewrite_metadata_isolated_and_record_integrity(tmp_path):
    source=make_wheel(tmp_path/'source')
    original=hashlib.sha256(source.read_bytes()).hexdigest()
    changed=rewrite_wheel_requirement(source,tmp_path/'temporary','auditok','0.1.5','0.5.2')
    assert changed!=source
    assert hashlib.sha256(source.read_bytes()).hexdigest()==original
    assert safe_wheel_metadata(source)['requires']==['auditok==0.1.5']
    assert safe_wheel_metadata(changed)['requires']==['auditok==0.5.2']
    with zipfile.ZipFile(changed) as z:
        record=next(n for n in z.namelist() if n.endswith('/RECORD'))
        for name,digest,size in csv.reader(io.StringIO(z.read(record).decode())):
            if name==record: continue
            assert len(z.read(name))==int(size)
            assert digest.startswith('sha256=')


def test_rewrite_refuses_other_constraints(tmp_path):
    source=make_wheel(tmp_path/'src',requires='auditok>=0.1.5')
    with pytest.raises(ValueError,match='kesin ve tekil'):
        rewrite_wheel_requirement(source,tmp_path/'out','auditok','0.1.5','0.5.2')


def test_local_wheel_is_passed_to_pip(tmp_path):
    base=tmp_path/'source'
    make_wheel(base/'wheelhouse')
    root=tmp_path/('b'*24)
    spec={'source':str(base),'root':root,'python':_venv_python(root),'marker':root/'packpilot-ready.json',
          'key':'b'*24,'base_python':'/bin/python3','python_version':(3,12,0),'inputs':{},
          'dependencies':['ffsubsync==0.5.1']}
    calls=[]
    def fake(argv,*,cwd,env,on_line):
        calls.append(argv)
        if 'venv' in argv:
            executable=_venv_python(Path(argv[-1]))
            executable.parent.mkdir(parents=True,exist_ok=True)
            executable.touch()
        return SimpleNamespace(returncode=0)
    prepare(spec,run=fake,emit=lambda _:None,policy='strict')
    assert any('--find-links' in cmd for cmd in calls)


def test_private_version_then_transitive_recovery(tmp_path):
    """Private local version missing -> public upstream -> auditok override."""
    src = tmp_path / 'source'
    root = tmp_path / ('d'*24)
    spec = {'source':str(src), 'root':root, 'python':_venv_python(root),
            'marker':root/'packpilot-ready.json', 'key':'d'*24,
            'base_python':'/bin/python3', 'python_version':(3,12,0),
            'inputs':{}, 'dependencies':['ffsubsync==0.5.1+mediasist.1']}
    calls=[]
    logs=[]
    def runner(argv, *, cwd, env, on_line):
        calls.append(list(argv))
        if 'venv' in argv:
            py = _venv_python(Path(argv[-1]))
            py.parent.mkdir(parents=True,exist_ok=True)
            py.touch()
            return SimpleNamespace(returncode=0)
        if 'download' in argv:
            dest=Path(argv[argv.index('--dest')+1])
            make_wheel(dest)
            return SimpleNamespace(returncode=0)
        if 'install' in argv:
            if 'ffsubsync==0.5.1+mediasist.1' in argv:
                on_line('ERROR: No matching distribution found for ffsubsync==0.5.1+mediasist.1 (from versions: 0.5.0, 0.5.1)')
                return SimpleNamespace(returncode=1)
            if 'ffsubsync==0.5.1' in argv:
                on_line('ERROR: No matching distribution found for auditok==0.1.5 (from versions: 0.2.0, 0.5.2)')
                return SimpleNamespace(returncode=1)
            if any('patched-' in str(arg) and str(arg).endswith('.whl') for arg in argv):
                return SimpleNamespace(returncode=0)
            return SimpleNamespace(returncode=1)
        return SimpleNamespace(returncode=0)
    py = prepare(spec, run=runner, emit=logs.append, policy='experimental')
    marker=json.loads((Path(py).parent.parent/'packpilot-ready.json').read_text())
    assert len(marker['substitutions'])==2
    assert marker['substitutions'][0]['package']=='ffsubsync'
    assert marker['substitutions'][1]['package']=='auditok'
    assert marker['substitutions'][1]['kind']=='experimental-wheel-metadata'
    assert any('trying-transitive-experimental' in item for item in logs)
    assert any('check' in cmd for cmd in calls)


def _venv_python(root):
    """Match the production venv layout on Windows and POSIX."""
    return root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
