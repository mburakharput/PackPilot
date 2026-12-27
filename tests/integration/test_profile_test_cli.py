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


def test_nested_recipe_does_not_inherit_parent_operation_control(tmp_path, monkeypatch):
    """A child pytest must not mistake its fixture jobs for the parent app."""
    import os
    import sys
    (tmp_path / 'recipe.txt').write_text('fixed', encoding='utf-8')
    recipe = {'commands': [[sys.executable, '-c',
        "import os; assert 'PILOTAGE_CONTROL_FILE' not in os.environ; "
        "assert 'PILOTAGE_CONTROL_TOKEN' not in os.environ"]],
        'fingerprints': {'recipe.txt': hashlib.sha256(b'fixed').hexdigest()},
        'mode': 'pytest'}
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *args: recipe)
    monkeypatch.setattr('project_test_environment.plan', lambda *a, **k: None)
    monkeypatch.setenv('PILOTAGE_CONTROL_FILE', str(tmp_path / 'outer-operation.json'))
    monkeypatch.setenv('PILOTAGE_CONTROL_TOKEN', 'f' * 32)
    result = profile_test_cli.execute('packpilot', tmp_path, '1.3.24',
                                      emit=lambda _: None, source_analysis=False)
    assert result['command_count'] == 1
    assert os.environ['PILOTAGE_CONTROL_TOKEN'] == 'f' * 32


def test_nested_recipe_injected_runner_receives_isolated_environment(tmp_path, monkeypatch):
    (tmp_path / 'recipe.txt').write_text('fixed', encoding='utf-8')
    recipe = {'commands': [['python', '-m', 'pytest']],
              'fingerprints': {'recipe.txt': hashlib.sha256(b'fixed').hexdigest()},
              'mode': 'pytest'}
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *args: recipe)
    monkeypatch.setenv('PILOTAGE_CONTROL_FILE', 'outer.json')
    monkeypatch.setenv('PILOTAGE_CONTROL_TOKEN', 'a' * 32)
    calls = []
    def runner(command, **kwargs):
        calls.append(kwargs)
        return subprocess.CompletedProcess(command, 0, '', '')
    profile_test_cli.execute('packpilot', tmp_path, '1.3.24', runner=runner,
                             emit=lambda _: None, windows=False, source_analysis=False)
    assert 'PILOTAGE_CONTROL_FILE' not in calls[0]['env']
    assert 'PILOTAGE_CONTROL_TOKEN' not in calls[0]['env']


def test_real_runner_streams_named_events_before_child_exits(tmp_path, monkeypatch):
    import sys
    import threading
    (tmp_path / 'marker.txt').write_text('stable', encoding='utf-8')
    recipe = {'mode': 'pytest', 'commands': [[sys.executable, '-u', '-c',
        'import time; print("TEST_CASE=birinci", flush=True); '
        'time.sleep(0.35); print("TEST_CASE=ikinci", flush=True)']],
        'fingerprints': {'marker.txt': hashlib.sha256(b'stable').hexdigest()}}
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *args: recipe)
    monkeypatch.setattr('project_test_environment.plan', lambda *a, **k: None)
    first_line = threading.Event()
    messages = []
    def emit(message):
        messages.append(message)
        if message == 'TEST_CASE=birinci':
            first_line.set()
    thread = threading.Thread(target=lambda: profile_test_cli.execute(
        'other', tmp_path, '1.0', emit=emit, windows=False, source_analysis=False))
    thread.start()
    assert first_line.wait(3), 'Alt süreç çalışırken ilk çıktı ulaşmalı'
    assert thread.is_alive(), 'İlk çıktı komutun sonunu beklememeli'
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert 'TEST_CASE=ikinci' in messages
    assert 'Test tarifi geçti: pytest · 1 komut' in messages


def test_real_runner_keeps_failure_output_and_stops(tmp_path, monkeypatch):
    import sys
    recipe = {'mode': 'pytest', 'commands': [[sys.executable, '-u', '-c',
        'import sys; print("FAIL_TEST_NAME", flush=True); sys.exit(3)']],
        'fingerprints': {}}
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *args: recipe)
    monkeypatch.setattr('project_test_environment.plan', lambda *a, **k: None)
    output = []
    with pytest.raises(RuntimeError, match='kod 3'):
        profile_test_cli.execute('other', tmp_path, '1.0', emit=output.append,
                                 windows=False, source_analysis=False)
    assert 'FAIL_TEST_NAME' in output


def test_pytest_recipe_lists_cases_instead_of_dot_progress(tmp_path, monkeypatch):
    from test_recipes import describe
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_example.py').write_text(
        'def test_example(): assert True\n', encoding='utf-8')
    monkeypatch.setattr('technology_detection.detect_project',
                        lambda _: {'root_technologies': ['python']})
    recipe = describe(tmp_path, 'generic-project', '1.0')
    assert recipe['commands'][0][1:4] == ['-m', 'pytest', '-v']
