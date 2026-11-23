"""r431: Python interpreter compatibility, pip errors, incomplete cache recovery."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from project_test_environment import plan, prepare, select_python_interpreter


def test_pinned_gui_stack_prefers_compatible_python312(tmp_path):
    (tmp_path / 'requirements.txt').write_text('PySide6==6.12.0\nffsubsync==0.5.1\n')
    with patch('project_test_environment._installed_python_candidates', return_value=['/opt/python314', '/opt/python312']), patch('project_test_environment._python_version', side_effect=lambda x: (3,12,9) if x == '/opt/python312' else (3,14,0)):
        spec = plan(tmp_path, 'project-unittest-regression', cache_root=tmp_path / 'cache')
    assert spec['python_version'] == (3, 12, 9)
    assert spec['base_python'].endswith('python312')


def test_requires_python_does_not_choose_incompatible_interpreter(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]\nrequires-python = ">=3.14"\n')
    with patch('project_test_environment._installed_python_candidates', return_value=['/opt/python312', '/opt/python314']), patch('project_test_environment._python_version', side_effect=lambda x: (3,12,8) if x == '/opt/python312' else (3,14,1)):
        selected, version = select_python_interpreter(tmp_path, ['ffsubsync==0.5.1'])
    assert version == (3,14,1)


def test_failed_requirement_has_precise_error_and_no_poisoned_cache(tmp_path):
    env = tmp_path / 'cache' / ('f' * 24)
    exe = env / 'bin' / 'python'
    spec = dict(root=env, python=exe, marker=env / 'packpilot-ready.json', key='f'*24,
                base_python='/usr/bin/python', python_version=(3,12,1),
                inputs={}, dependencies=['ffsubsync==0.5.1'])
    log = []
    def runner(argv, *, cwd, env, on_line):
        if 'venv' in argv:
            exe.parent.mkdir(parents=True)
            exe.write_text('fixture')
            return SimpleNamespace(returncode=0)
        on_line('ERROR: Could not find a version that satisfies the requirement auditok==0.1.5 (from ffsubsync)')
        on_line('ERROR: No matching distribution found for auditok==0.1.5')
        return SimpleNamespace(returncode=1)
    with pytest.raises(RuntimeError, match='auditok==0.1.5'):
        prepare(spec, run=runner, emit=log.append)
    assert not env.exists()
    assert any('"status": "failed"' in item for item in log)
    # Second attempt is permitted; failed cache isn't reused.
    with pytest.raises(RuntimeError, match='auditok'):
        prepare(spec, run=runner, emit=log.append)


def test_existing_partial_environment_can_be_recovered(tmp_path):
    env = tmp_path / 'cache' / ('a'*24)
    env.mkdir(parents=True)
    (env / 'stale.txt').write_text('partial')
    spec = dict(root=env, python=env / 'bin' / 'python', marker=env/'packpilot-ready.json',
                key='a'*24, base_python='/usr/bin/python', python_version=(3,12,1),
                inputs={}, dependencies=[])
    def runner(argv, *, cwd, env, on_line):
        exe = spec['python']
        exe.parent.mkdir(parents=True)
        exe.write_text('fresh')
        return SimpleNamespace(returncode=0)
    assert prepare(spec, run=runner, emit=lambda line: None) == str(spec['python'])
    assert not (env/'stale.txt').exists()
    assert json.loads(spec['marker'].read_text())['key'] == spec['key']
