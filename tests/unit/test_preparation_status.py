import json
import subprocess
import pytest
import preparation_status


def test_python_missing_setup_tool_is_reported_without_execution(tmp_path, monkeypatch):
    (tmp_path / 'main.py').write_text('raise RuntimeError("must never execute during preflight")')
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: pytest.fail('Readiness executed a command'))
    monkeypatch.setattr(preparation_status, 'find_spec', lambda _: object())
    report = preparation_status.inspect(tmp_path, package_format='setup',
                                       tools={'iscc': {'installed': False}})
    assert report['ready_to_attempt'] is False
    assert 'Inno Setup' in report['blocking'][0]
    assert report['tests_verified'] is False and report['release_eligible'] is False


def test_portable_python_never_requires_inno_or_claims_tests_passed(tmp_path, monkeypatch):
    (tmp_path / 'main.py').write_text('pass')
    monkeypatch.setattr(preparation_status, 'find_spec', lambda _: object())
    report = preparation_status.inspect(tmp_path, package_format='portable',
                                       tools={'iscc': {'installed': False}})
    assert report['ready_to_attempt'] is True
    assert report['tests_verified'] is False
    assert 'henüz yok' in report['test_recipe']


def test_node_missing_tools_and_present_recipe_are_distinct(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'scripts': {'test': 'node --test', 'build': 'vite build'}}))
    (tmp_path / 'package-lock.json').write_text('{}')
    report = preparation_status.inspect(tmp_path, tools={}, locator=lambda _: None)
    assert report['ready_to_attempt'] is False
    assert any('npm' in item for item in report['blocking'])
    assert 'henüz çalıştırılmadı' in report['test_recipe']
    assert report['tests_verified'] is False
