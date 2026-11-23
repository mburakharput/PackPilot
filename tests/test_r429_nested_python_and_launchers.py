"""r429: nested Python components and opaque Windows launchers."""
import json
from unittest.mock import patch
import pytest
from test_recipes import describe
from project_test_environment import plan


def recipe(root, tech=('python',)):
    with patch('technology_detection.detect_project', return_value={'root_technologies': set(tech)}):
        return describe(root, 'demo', '1.0')


def test_nested_python_suite_is_selected_and_fingerprinted(tmp_path):
    suite = tmp_path / 'installer' / 'tests'
    suite.mkdir(parents=True)
    (suite / 'test_build.py').write_text('def test_ok(): assert 1')
    r = recipe(tmp_path)
    assert r['mode'] == 'python-multi-project-validation'
    assert any('installer/tests' in cmd for cmd in r['commands'])
    assert 'installer/tests/test_build.py' in r['fingerprints']


def test_nested_python_and_node_execute_both(tmp_path):
    suite = tmp_path / 'backend' / 'tests'
    suite.mkdir(parents=True)
    (suite / 'test_api.py').write_text('def test_ok(): assert 1')
    node = tmp_path / 'extension'
    node.mkdir()
    (node / 'package.json').write_text(json.dumps({'scripts': {'test': 'vitest run', 'typecheck': 'tsc --noEmit'}}))
    (node / 'package-lock.json').write_text('{}')
    r = recipe(tmp_path, ('python', 'node'))
    assert r['mode'] == 'python-node-full-validation'
    assert any('backend/tests' in command for command in r['commands'])
    assert any('extension' in command and 'test' in command for command in r['commands'])


def test_nested_requirements_are_hashed_and_venv_is_planned(tmp_path):
    suite = tmp_path / 'installer' / 'tests'
    suite.mkdir(parents=True)
    (suite / 'test_build.py').write_text('def test_ok(): assert 1')
    (tmp_path / 'installer' / 'requirements-test.txt').write_text('pytest==8.4.0\n')
    r = recipe(tmp_path)
    assert 'installer/requirements-test.txt' in r['fingerprints']
    spec = plan(tmp_path, r['mode'], cache_root=tmp_path / 'cache')
    assert spec and 'pytest==8.4.0' in spec['dependencies']
    assert 'installer/requirements-test.txt' in spec['inputs']


def test_opaque_windows_test_launcher_fails_closed(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_one.py').write_text('def test_ok(): assert True')
    (tmp_path / 'installer').mkdir()
    (tmp_path / 'installer' / 'run-tests.cmd').write_text('@echo off\npython missing.py\n')
    with pytest.raises(ValueError, match='Özel tam test başlatıcısı'):
        recipe(tmp_path)


def test_known_unittest_runner_does_not_double_run_nested_helper(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_one.py').write_text('import unittest\n')
    (tmp_path / 'installer' / 'tests').mkdir(parents=True)
    (tmp_path / 'installer' / 'tests' / 'run_tests.py').write_text(
        'import subprocess, unittest\ndef test_files():\n    pass\n'
        'subprocess.run(["python", "-m", "unittest", "discover"])\n')
    r = recipe(tmp_path)
    assert r['mode'] == 'project-unittest-regression'
    assert len(r['commands']) == 1


def test_opaque_launcher_does_not_override_known_regression(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_one.py').write_text('import unittest\n')
    (tmp_path / 'Test-Tam-Regresyon.py').write_text(
        'import subprocess, unittest\ndef test_files():\n    pass\n'
        'subprocess.run(["python", "-m", "unittest", "discover"])\n')
    (tmp_path / 'Tam-Testi-Baslat.bat').write_text('@echo off\npython Test-Tam-Regresyon.py\n')
    r = recipe(tmp_path)
    assert r['mode'] == 'project-unittest-regression'
    assert 'Tam-Testi-Baslat.bat' in r['fingerprints']
