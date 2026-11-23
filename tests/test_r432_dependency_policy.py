"""Controlled fallback: never claim transitive metadata overrides are safe."""
import os
import json
from types import SimpleNamespace
import pytest
from project_test_environment import prepare, dependency_policy, _alternate_versions


def spec_at(tmp_path, deps):
    root = tmp_path / ('b'*24)
    return dict(root=root, python=_venv_python(root), marker=root/'packpilot-ready.json',
                key='b'*24, base_python='/usr/bin/python', python_version=(3,12,1),
                inputs={}, dependencies=deps)


def runner_for(spec, *, transitive=False):
    calls=[]
    def run(argv, *, cwd, env, on_line):
        calls.append(argv)
        if 'venv' in argv:
            from pathlib import Path
            target=_venv_python(Path(argv[-1]))
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text('fixture')
            return SimpleNamespace(returncode=0)
        if argv[-1:] == ['check']:
            return SimpleNamespace(returncode=0)
        if argv[-1] == 'mypkg==0.1.5' or (transitive and 'ffsubsync==0.5.1' in argv):
            name='auditok' if transitive else 'mypkg'
            on_line(f'ERROR: Could not find a version that satisfies the requirement {name}==0.1.5 (from versions: 0.2.0, 0.5.2)')
            on_line(f'ERROR: No matching distribution found for {name}==0.1.5')
            return SimpleNamespace(returncode=1)
        return SimpleNamespace(returncode=0)
    return run,calls


def test_strict_does_not_substitute(tmp_path):
    spec=spec_at(tmp_path,['mypkg==0.1.5'])
    run,calls=runner_for(spec)
    with pytest.raises(RuntimeError,match='mypkg==0.1.5'):
        prepare(spec,run=run,emit=lambda x:None,policy='strict')
    assert not spec['root'].exists()


def test_compatible_rejects_cross_minor_pre1(tmp_path):
    assert _alternate_versions(['ERROR: versions (from versions: 0.2.0, 0.5.2)'], 'mypkg','0.1.5','compatible')==[]


def test_experimental_retries_direct_pin_and_records_substitution(tmp_path):
    spec=spec_at(tmp_path,['mypkg==0.1.5'])
    run,calls=runner_for(spec)
    logs=[]
    exe=prepare(spec,run=run,emit=logs.append,policy='experimental')
    marker=__import__('pathlib').Path(exe).parent.parent/'packpilot-ready.json'
    info=json.loads(marker.read_text())
    assert info['substitutions']==[{'package':'mypkg','requested':'0.1.5','installed':'0.2.0'}]
    assert any('"exact": false' in x for x in logs)
    assert any('mypkg==0.2.0' in argv for argv in calls)


def test_transitive_exact_pin_fails_closed(tmp_path):
    spec=spec_at(tmp_path,['ffsubsync==0.5.1'])
    run,calls=runner_for(spec,transitive=True)
    logs=[]
    with pytest.raises(RuntimeError,match='Dolaylı bağımlılık auditok==0.1.5'):
        prepare(spec,run=run,emit=logs.append,policy='experimental')
    assert any('blocked-transitive' in x for x in logs)
    assert not spec['root'].exists()


def test_policy_validation():
    assert dependency_policy('strict')=='strict'
    assert dependency_policy('compatible')=='compatible'
    assert dependency_policy('experimental')=='experimental'
    with pytest.raises(ValueError): dependency_policy('ignore-all')


def _venv_python(root):
    """Match the production venv layout on Windows and POSIX."""
    return root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
