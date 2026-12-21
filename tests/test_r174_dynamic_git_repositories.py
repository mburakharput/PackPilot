"""r174: a subprocess must resolve projects.json without any built-in app catalog."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from github_sync import repositories
from project_registry import save_project


def test_no_embedded_repository_defaults():
    from catalog import APPLICATIONS, VERIFIED_BUILD
    assert APPLICATIONS == {}
    assert VERIFIED_BUILD == set()


def test_new_python_process_loads_user_git_repositories(tmp_path):
    # Only source module is copied, never the user's real projects.json.
    root = Path(__file__).resolve().parents[1]
    shutil.copy2(root / 'src/github/github_sync.py', tmp_path / 'github_sync.py')
    path = tmp_path / 'local-state' / 'projects.json'
    path.parent.mkdir()
    save_project(path, {'id': 'gh-demo', 'name': 'Demo',
                        'repository': 'test-owner/demo', 'kind': 'windows'})
    save_project(path, {'id': 'gh-hidden', 'name': 'Disabled',
                        'repository': 'test-owner/disabled', 'kind': 'windows',
                        'enabled': False})
    command = [sys.executable, '-c',
               'import json,project_registry; project_registry.registry_path=lambda *a,**k: __import__("pathlib").Path.cwd()/"local-state"/"projects.json"; import github_sync; print(json.dumps(github_sync.REPOSITORIES))']
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join([str(tmp_path), str(root), str(root / 'packpilot_core' / 'modules'), *(str(root / 'src' / g) for g in ('ui', 'packaging', 'publishing', 'runner', 'signing', 'github'))])}
    result = subprocess.run(command, cwd=tmp_path, env=env, text=True,
                            capture_output=True, check=True, timeout=15)
    assert json.loads(result.stdout) == {'gh-demo': 'test-owner/demo'}


def test_source_has_no_preloaded_project_files():
    root = Path(__file__).resolve().parents[1]
    # A user's local-state/projects.json may legitimately be created by the GUI.
    # The contract is that the distributed SOURCE never contains preloaded apps.
    manifest = json.loads((root / 'PACKAGE_FILES_SHA256.json').read_text(encoding='utf-8'))
    assert 'local-state/projects.json' not in manifest
    assert not any(name.startswith('local-state/') for name in manifest)

