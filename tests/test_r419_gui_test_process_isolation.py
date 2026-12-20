"""r419: isolated Qt pytest processes and single-owner live output."""
import json
import sys
from pathlib import Path

import pytest

from test_recipes import describe
from profile_test_cli import execute
from shared_test_execution import run_project_test


def _project(root, *, qt=True):
    (root / 'tests').mkdir()
    (root / 'requirements.txt').write_text('PySide6==6.12\n' if qt else 'requests==2\n', encoding='utf-8')
    for i in range(3):
        (root / 'tests' / f'test_ui_{i}.py').write_text(
            f'def test_ui_{i}():\n    assert True\n', encoding='utf-8')


def test_qt_project_uses_separate_pytest_process_per_file(tmp_path):
    _project(tmp_path)
    recipe = describe(tmp_path, 'generic-project', '')
    assert recipe['mode'] == 'pytest-file-isolated'
    assert len(recipe['commands']) == 3
    assert all(command[1:5] == ['-m', 'pytest', '-v', '--maxfail=1'] for command in recipe['commands'])
    assert sorted(command[-1] for command in recipe['commands']) == [
        f'tests/test_ui_{i}.py' for i in range(3)]


def test_normal_python_suite_retains_single_pytest_invocation(tmp_path):
    _project(tmp_path, qt=False)
    recipe = describe(tmp_path, 'generic-project', '')
    assert recipe['mode'] == 'pytest'
    assert len(recipe['commands']) == 1


def test_file_isolation_emits_real_file_progress_and_runs_tests(tmp_path):
    _project(tmp_path)
    events = []
    result = execute('generic-project', tmp_path, '', source_analysis=False,
                     emit=events.append, windows=False)
    assert result['command_count'] == 3
    progress = [json.loads(line.split('=', 1)[1]) for line in events
                if line.startswith('PACKAGING_PROGRESS=')]
    counts = [event['completed'] for event in progress if event.get('unit') == 'files']
    assert counts == [0, 1, 2]  # r423: file markers start each file; test item events report completion
    assert [(p['completed'], p['total']) for p in progress if p.get('unit') == 'tests'] == [(1, 3), (2, 3), (3, 3)]
    assert sum(' PASSED' in line for line in events) == 3
    assert any('Aktif test dosyası: tests/test_ui_2.py' in line for line in events)


def test_failed_file_stops_and_never_claims_next_file_done(tmp_path):
    _project(tmp_path)
    (tmp_path / 'tests' / 'test_ui_1.py').write_text('def test_ui_1(): assert False\n')
    events = []
    with pytest.raises(RuntimeError, match='Test komutu 2 başarısız'):
        execute('generic-project', tmp_path, '', source_analysis=False,
                emit=events.append, windows=False)
    progress = [json.loads(line.split('=', 1)[1]) for line in events
                if line.startswith('PACKAGING_PROGRESS=')]
    assert max(event['completed'] for event in progress if event.get('unit') == 'files') == 1
    assert not any('Aktif test dosyası: tests/test_ui_2.py' in line for line in events)


def test_explicit_project_recipe_wins_over_gui_auto_isolation(tmp_path):
    _project(tmp_path)
    contract = {'schema': 1, 'commands': [['python', '-m', 'pytest', 'tests']]}
    (tmp_path / 'packpilot-tests.json').write_text(json.dumps(contract), encoding='utf-8')
    # Contract schema is deliberately delegated to the existing strict validator.
    try:
        declared = describe(tmp_path, 'generic-project', '')
    except ValueError:
        return  # Invalid declarations are rejected, never silently executed.
    assert declared['mode'] == 'project-declared-tests'


def test_stream_output_has_one_owner_when_callback_is_present(tmp_path, capsys):
    messages = []
    result = run_project_test([sys.executable, '-c', 'print("ONE_TEST_LINE", flush=True)'],
                              source=tmp_path, on_line=lambda line: (messages.append(line), print(line)))
    assert result.returncode == 0
    assert messages == ['ONE_TEST_LINE']
    assert capsys.readouterr().out.count('ONE_TEST_LINE') == 1


def test_isolated_files_can_import_helpers_from_tests_directory(tmp_path):
    _project(tmp_path)
    (tmp_path / 'tests' / '_ass_preview_cases.py').write_text(
        'ANSWER = 42\n', encoding='utf-8')
    (tmp_path / 'tests' / 'test_ui_0.py').write_text(
        'import _ass_preview_cases as cases\n'
        'def test_helper(): assert cases.ANSWER == 42\n', encoding='utf-8')
    events = []
    result = execute('generic-project', tmp_path, '', source_analysis=False,
                     emit=events.append, windows=False)
    assert result['command_count'] == 3
    assert any('test_helper PASSED' in line for line in events)


def test_file_import_context_keeps_original_environment_and_rejects_link(tmp_path):
    import os
    from shared_test_execution import pytest_file_environment
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'update_tests').mkdir()
    before = os.environ.get('PYTHONPATH')
    env = pytest_file_environment(tmp_path, {'PYTHONPATH': 'existing_path', 'KEEP': 'value'})
    entries = env['PYTHONPATH'].split(os.pathsep)
    assert entries[:3] == [str(tmp_path), str(tmp_path / 'tests'), str(tmp_path / 'update_tests')]
    assert entries[-1] == 'existing_path'
    assert env['KEEP'] == 'value'
    assert os.environ.get('PYTHONPATH') == before


@pytest.fixture(autouse=True)
def installed_collection_interpreter(monkeypatch):
    # These fixtures exercise real pytest process isolation, not pip installation.
    # Use the current test interpreter for the generated dependency-free cases.
    import sys
    import project_test_environment
    monkeypatch.setattr(project_test_environment, 'prepare', lambda *a, **k: sys.executable)
