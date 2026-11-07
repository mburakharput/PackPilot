import hashlib
import subprocess

import pytest

import profile_test_cli


def _recipe(root, *files):
    fingerprints = {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                    for name in files}
    return {'mode': 'ci-workflow-checks', 'commands': [
        ['npm', 'ci'], ['npx', 'tsc', '--noEmit']], 'fingerprints': fingerprints}


def test_profile_test_cli_runs_registered_commands_in_order(tmp_path, monkeypatch):
    (tmp_path / 'package.json').write_text('{}', encoding='utf-8')
    (tmp_path / 'package-lock.json').write_text('{}', encoding='utf-8')
    recipe = _recipe(tmp_path, 'package.json', 'package-lock.json')
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *args: recipe)
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, 'ok', '')

    result = profile_test_cli.execute('ogretmen-asistani', tmp_path, '1.0.1',
                                       runner=runner, emit=lambda _: None, windows=False)
    assert calls == [['npm', 'ci'], ['npx', 'tsc', '--noEmit']]
    assert result['command_count'] == 2
    assert result['mode'] == 'ci-workflow-checks'


def test_profile_test_cli_stops_after_failed_test_command(tmp_path, monkeypatch):
    (tmp_path / 'package.json').write_text('{}', encoding='utf-8')
    recipe = _recipe(tmp_path, 'package.json')
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *args: recipe)
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 1, '', 'test failed')

    with pytest.raises(RuntimeError, match='Test komutu 1 başarısız oldu'):
        profile_test_cli.execute('ogretmen-asistani', tmp_path, '1.0.1',
                                 runner=runner, emit=lambda _: None, windows=False)
    assert len(calls) == 1


def test_profile_test_cli_rejects_test_input_changes(tmp_path, monkeypatch):
    package = tmp_path / 'package.json'
    package.write_text('{}', encoding='utf-8')
    recipe = _recipe(tmp_path, 'package.json')
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *args: recipe)

    def runner(command, **kwargs):
        package.write_text('{"changed":true}', encoding='utf-8')
        return subprocess.CompletedProcess(command, 0, '', '')

    with pytest.raises(ValueError, match='Test girdisi değişti'):
        profile_test_cli.execute('ogretmen-asistani', tmp_path, '1.0.1',
                                 runner=runner, emit=lambda _: None, windows=False)


def test_windows_npm_commands_are_resolved_to_cmd_files():
    resolved = {'npm.cmd': r'C:\node\npm.cmd', 'npx.cmd': r'C:\node\npx.cmd'}
    which = lambda name: resolved.get(name)
    assert profile_test_cli._command_for_platform(['npm', 'ci'], windows=True, which=which)[0] == resolved['npm.cmd']
    assert profile_test_cli._command_for_platform(['npx', 'tsc'], windows=True, which=which)[0] == resolved['npx.cmd']

def test_profile_runs_python_source_analysis_without_repeating_recipe(tmp_path, monkeypatch):
    import sys

    (tmp_path / 'requirements.txt').write_text('', encoding='utf-8')
    (tmp_path / 'main.py').write_text('"""\n>>> len("Pilotage")\n9\n"""\nimport sys\n', encoding='utf-8')
    recipe = {'commands': [[sys.executable, '-c', 'pass']], 'fingerprints': {}, 'mode': 'pytest'}
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *args: recipe)
    calls, messages = [], []

    def recipe_runner(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, '', '')

    result = profile_test_cli.execute('rundows', tmp_path, '1.0.0', runner=recipe_runner,
                                      emit=messages.append, windows=False)
    assert calls == recipe['commands']
    assert result['source_analysis']['startup']['direct_imports'] == ['sys']
    assert result['source_analysis']['behavior_tests_passed'] is False
    assert any(line.startswith('PROFILE_PROJECT_TESTS_FAILED=') for line in messages)
    assert any(line.startswith('PROFILE_SOURCE_ANALYSIS=') for line in messages)
