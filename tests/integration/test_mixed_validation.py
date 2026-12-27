"""Python+Node full verification avoids the single-framework short circuit."""
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from test_recipes import describe
from project_test_environment import plan


def setup_project(root, *, runner=True, build=True):
    (root / 'tests').mkdir()
    (root / 'tests' / 'test_demo.py').write_text('import unittest\n')
    if runner:
        (root / 'Test-Tam-Regresyon.py').write_text('''import subprocess
from pathlib import Path
def test_files():
    return list(Path('tests').glob('test_*.py'))
subprocess.run(['python', '-m', 'unittest', 'discover'])
''')
    scripts = {'test': 'vitest run', 'typecheck': 'tsc --noEmit'}
    if build:
        scripts['build'] = 'vite build'
    (root / 'package.json').write_text(json.dumps({'scripts': scripts, 'devDependencies': {'vitest': '1', 'vite': '5', 'typescript': '5'}}))
    (root / 'package-lock.json').write_text('{}')
    (root / 'requirements-test.txt').write_text('pytest==8.3.4\n')


def recipe(root):
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'python', 'node'}}):
        return describe(root, 'kapcatch', '1.0')


def test_all_stages_present(tmp_path):
    setup_project(tmp_path)
    r = recipe(tmp_path)
    assert r['mode'] == 'python-node-full-validation'
    assert [cmd[1:] for cmd in r['commands'] if Path(cmd[0]).name.casefold() in ('npm', 'npm.cmd')] == [['ci'], ['run', 'test'], ['run', 'typecheck'], ['run', 'build']]
    assert any('Test-Tam-Regresyon.py' in cmd for cmd in r['commands'])
    assert 'requirements-test.txt' in r['fingerprints']
    assert plan(tmp_path, r['mode'], cache_root=tmp_path / 'envs') is not None


def test_no_build_without_vite_declared(tmp_path):
    setup_project(tmp_path, runner=False, build=False)
    r = recipe(tmp_path)
    assert any('-m' in cmd and 'pytest' in cmd for cmd in r['commands'])
    assert not any(cmd[-1] == 'build' for cmd in r['commands'])


def test_manifest_change_changes_fingerprint(tmp_path):
    setup_project(tmp_path)
    a = recipe(tmp_path)
    package = tmp_path / 'package.json'
    package.write_text(package.read_text().replace('vite build', 'vite build --mode staging'))
    b = recipe(tmp_path)
    assert a['fingerprints']['package.json'] != b['fingerprints']['package.json']


def test_missing_node_checks_fail_closed(tmp_path):
    setup_project(tmp_path)
    (tmp_path / 'package.json').write_text(json.dumps({'scripts': {}}))
    with pytest.raises(ValueError, match='doğrulama'):
        recipe(tmp_path)


def test_node_only_executes_test_types_and_vite(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'web', 'scripts': {'test': 'vitest run', 'typecheck': 'tsc --noEmit', 'build': 'vite build'}}))
    (tmp_path / 'package-lock.json').write_text('{}')
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'node'}}):
        result = describe(tmp_path, 'generic-project', '1.0')
    assert result['mode'] == 'node-full-validation'
    assert [c[1:] for c in result['commands']] == [['ci'], ['test'], ['run', 'typecheck'], ['run', 'build']]


def test_node_avoids_duplicate_in_test_script(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'scripts': {
        'test': 'vitest run && tsc --noEmit && vite build',
        'typecheck': 'tsc --noEmit', 'build': 'vite build'}}))
    (tmp_path / 'package-lock.json').write_text('{}')
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'node'}}):
        result = describe(tmp_path, 'generic-project', '1.0')
    assert [c[1:] for c in result['commands']] == [['ci'], ['test']]
