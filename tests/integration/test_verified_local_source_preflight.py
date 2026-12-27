"""Pre-test, project-agnostic verification/build of local private Python packages."""
import os
import sys
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tarfile
import zipfile

import pytest
from test_local_package_sources import verified_sources, matching_verified_source
from project_test_environment import plan, prepare


def fixture(tmp_path, *, version='0.5.1+custom.1', sha=None, archive_name='private.tar.gz'):
    root = tmp_path / 'project'
    vendor = root / 'vendor'
    vendor.mkdir(parents=True)
    archive = vendor / archive_name
    with tarfile.open(archive, 'w:gz') as pack:
        content = b'[build-system]\nrequires=["setuptools"]\nbuild-backend="setuptools.build_meta"\n'
        info = tarfile.TarInfo('private/pyproject.toml')
        info.size = len(content)
        pack.addfile(info, io.BytesIO(content))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (root / 'packpilot-test-wheels.json').write_text(json.dumps({'schema': 1, 'packages': [
        {'name': 'example-private', 'version': version, 'source': 'vendor/' + archive_name, 'sha256': sha or digest}
    ]}))
    (root / 'requirements.txt').write_text('example-private==' + version + '\n')
    return root, archive


def make_wheel(path, version):
    name = 'example_private-' + version + '-py3-none-any.whl'
    dist = 'example_private-' + version + '.dist-info'
    path.mkdir(parents=True, exist_ok=True)
    dest = path / name
    with zipfile.ZipFile(dest, 'w') as z:
        z.writestr(dist+'/METADATA', 'Metadata-Version: 2.1\nName: example-private\nVersion: '+version+'\n')
        z.writestr(dist+'/WHEEL', 'Wheel-Version: 1.0\nTag: py3-none-any\n')
        z.writestr(dist+'/RECORD', '')
    return dest


def test_verified_source_available(tmp_path):
    root, archive = fixture(tmp_path)
    records = verified_sources(root)
    assert matching_verified_source(records, 'example_private', '0.5.1+custom.1')['path'] == archive
    assert matching_verified_source(records, 'other', '0.5.1+custom.1') is None


def test_hash_mismatch_blocks_before_pip(tmp_path):
    root, _ = fixture(tmp_path, sha='a'*64)
    with pytest.raises(ValueError, match='SHA-256'):
        verified_sources(root)


def test_archive_traversal_rejected(tmp_path):
    root, archive = fixture(tmp_path)
    with tarfile.open(archive, 'w:gz') as z:
        content = b'bad'; info=tarfile.TarInfo('../bad'); info.size=len(content)
        z.addfile(info, io.BytesIO(content))
    data=json.loads((root/'packpilot-test-wheels.json').read_text())
    data['packages'][0]['sha256']=hashlib.sha256(archive.read_bytes()).hexdigest()
    (root/'packpilot-test-wheels.json').write_text(json.dumps(data))
    with pytest.raises(ValueError, match='dosya yolu'):
        verified_sources(root)


def test_plan_digest_invalidates_on_local_source_change(tmp_path):
    root,archive=fixture(tmp_path)
    spec1=plan(root,'project-unittest-regression',interpreter=sys.executable,cache_root=tmp_path/'cache')
    (root/'vendor'/'other.txt').write_text('unrelated')
    spec2=plan(root,'project-unittest-regression',interpreter=sys.executable,cache_root=tmp_path/'cache')
    assert spec1['key']==spec2['key']
    archive.write_bytes(archive.read_bytes()+b'x')
    with pytest.raises(ValueError,match='SHA-256'):
        plan(root,'project-unittest-regression',interpreter=sys.executable,cache_root=tmp_path/'cache')


def test_verified_local_source_built_before_install_and_tests(tmp_path):
    source, _ = fixture(tmp_path)
    root = tmp_path / ('f'*24)
    spec={'source': str(source), 'root':root, 'python':_venv_python(root),
          'marker':root/'packpilot-ready.json', 'key':'f'*24,
          'base_python':'/bin/python3', 'python_version':(3,12,0),
          'dependencies':['example-private==0.5.1+custom.1'], 'inputs':{}}
    commands=[]; events=[]
    def runner(args, *, cwd, env, on_line):
        commands.append(list(map(str,args)))
        if 'venv' in args:
            exe=_venv_python(Path(args[-1]));exe.parent.mkdir(parents=True,exist_ok=True);exe.touch()
        if 'wheel' in args:
            make_wheel(Path(args[args.index('--wheel-dir')+1]),'0.5.1+custom.1')
        return SimpleNamespace(returncode=0)
    prepare(spec,run=runner,emit=events.append,policy='strict')
    calls=[' '.join(cmd) for cmd in commands]
    assert next(i for i,s in enumerate(calls) if ' pip wheel ' in s) < next(i for i,s in enumerate(calls) if ' pip install ' in s)
    assert any('TEST_LOCAL_WHEEL=' in e and 'verified' in e for e in events)
    assert any(' pip check' in s for s in calls)
    assert any(' pip install ' in s and '.whl' in s and 'example-private==0.5.1+custom.1' not in s for s in calls)
    assert (source/'requirements.txt').read_text()=='example-private==0.5.1+custom.1\n'
    assert (root/'packpilot-ready.json').exists()


def test_wrong_wheel_version_fails_and_removes_venv(tmp_path):
    source,_=fixture(tmp_path)
    root=tmp_path/('e'*24)
    spec={'source':str(source),'root':root,'python':_venv_python(root),'marker':root/'packpilot-ready.json',
          'key':'e'*24,'base_python':'/bin/python3','python_version':(3,12,0),
          'dependencies':['example-private==0.5.1+custom.1'],'inputs':{}}
    def runner(args,*,cwd,env,on_line):
        if 'venv' in args:
            exe=_venv_python(Path(args[-1]));exe.parent.mkdir(parents=True,exist_ok=True);exe.touch()
        if 'wheel' in args:
            make_wheel(Path(args[args.index('--wheel-dir')+1]),'0.5.1')
        return SimpleNamespace(returncode=0)
    with pytest.raises(RuntimeError,match='sürümü beklenenle eşleşmiyor'):
        prepare(spec,run=runner,emit=lambda _:None,policy='strict')
    assert not root.exists()


def _venv_python(root):
    """Match the production venv layout on Windows and POSIX."""
    return root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
