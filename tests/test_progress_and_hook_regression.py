"""Regression checks for readable progress and project-local workflow.py builds."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
from types import SimpleNamespace

import pytest

import generic_exe

ROOT = Path(__file__).resolve().parents[1]


def test_pytest_keeps_fixture_cleanup_markers_out_of_worker_progress(tmp_path):
    import os
    import subprocess
    import sys
    test = tmp_path / 'test_probe.py'
    test.write_text('def test_probe():\n    print("WORKSPACE_CLEANUP=failed")\n    print("[5] fake stage")\n')
    # Isolate nested collection from inherited pytest flags, third-party
    # auto-loaded plugins, and Windows temporary directories (including
    # short-lived PyInstaller _MEI* workspaces).
    env = {**os.environ,
           'PYTHONPATH': os.pathsep.join(filter(None, (str(ROOT), os.environ.get('PYTHONPATH')))),
           'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1'}
    env.pop('PYTEST_ADDOPTS', None)
    env.pop('PYTEST_PLUGINS', None)
    result = subprocess.run([sys.executable, '-m', 'pytest', str(test), '-q',
                             '--rootdir', str(tmp_path), '--confcutdir', str(tmp_path),
                             '--show-capture=no', '-p', 'packaging_test_progress',
                             '-p', 'no:cacheprovider', '--basetemp', str(tmp_path / 'child-temp')],
                            cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'WORKSPACE_CLEANUP=failed' not in result.stdout
    assert '[5] fake stage' not in result.stdout
    assert 'PACKAGING_PROGRESS=' in result.stdout


def test_compact_progress_is_a_real_percentage_not_indeterminate():
    text = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_workflow_actions.py', 'src/ui/operation_journal_setup.py')
    )
    assert 'def _set_stage_percentage(self, completed, total, result=None):' in text
    assert 'PACKAGING_PROGRESS=' in text
    assert 'journal_layout.addWidget(self.automatic_progress_panel)' not in text
    assert 'journal_left.addWidget(self.journal_stage_scroll)' in text
    assert text.index('journal_left.addWidget(self.journal_stage_scroll)') < text.index('progress_column.addLayout(self._journal_progress_heading)')
    assert text.index('progress_column.addLayout(self._journal_progress_heading)') < text.index('compact_footer.addLayout(log_footer, 0)')
    assert "self.operation_progress.setRange(0, 0)" in text


def test_local_workflow_overrides_third_party_pyinstaller_metadata_hook(tmp_path, monkeypatch):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'main.py').write_text('print("hello")', encoding='utf-8')
    (source / 'src/publishing/workflow.py').write_text('def run(): pass', encoding='utf-8')
    work = tmp_path / 'work'
    work.mkdir()
    commands = []
    def fake_build(command, cwd, env=None):
        commands.append(command)
        dist = work / 'dist'
        dist.mkdir()
        (dist / 'Pilotage.exe').write_bytes(b'fake build')

    # PyInstaller now streams compiler output through the owned process runner.
    # This test checks workflow.py hook precedence, not the Qt icon decoder.
    import process_tree
    import windows_icon
    monkeypatch.setattr(process_tree, 'run_owned_command_streaming',
                        lambda command, *, cwd, **kwargs: fake_build(command, cwd))
    monkeypatch.setattr(windows_icon, 'prepare_icon', lambda icon, destination: icon)
    verified = []
    monkeypatch.setattr(generic_exe, 'verify_windows_pe', verified.append)
    import generic_windows_setup
    (source / 'app.ico').write_bytes((ROOT / 'assets/packpilot.ico').read_bytes())
    monkeypatch.setattr(generic_windows_setup, 'choose_icon', lambda source, icon: source / 'app.ico')
    monkeypatch.setattr(generic_windows_setup, 'write_version_info', lambda path, *args, **kwargs: path)
    monkeypatch.setattr('importlib.util.find_spec', lambda name: object())
    args = SimpleNamespace(name='Pilotage', version='1.1.2', publisher='Publisher', icon=None,
                           window=True, cancel_file=None)
    artifact, tested = generic_exe.python_build(args, work, source, source / 'main.py')
    assert not tested
    assert artifact == work / 'dist' / 'Pilotage.exe'
    assert verified == [artifact]
    assert '--additional-hooks-dir' in commands[-1]
    hook_dir = Path(commands[-1][commands[-1].index('--additional-hooks-dir') + 1])
    assert (hook_dir / 'hook-workflow.py').exists()
    assert 'copy_metadata' not in (hook_dir / 'hook-workflow.py').read_text(encoding='utf-8')
    import pytest
    work = tmp_path / 'failed-work'
    work.mkdir()
    monkeypatch.setattr(generic_exe, 'python_project_checks', lambda *a, **kw: False)
    before = len(commands)
    with pytest.raises(ValueError, match='kurulum üretimi ve teslim engellendi'):
        generic_exe.python_build(args, work, source, source / 'main.py')
    assert len(commands) == before, 'Başarısız kaynak testi derleyiciyi başlatmamalı'


def test_python_project_checks_discover_module_and_documented_examples(tmp_path):
    import os
    import sys

    source = tmp_path / 'source'
    source.mkdir()
    work = tmp_path / 'work'
    work.mkdir()
    entry = source / 'main.py'
    entry.write_text('pass\n', encoding='utf-8')
    (source / 'helpers.py').write_text(
        '"""\n>>> double(3)\n6\n"""\n\ndef double(value):\n    return value * 2\n',
        encoding='utf-8',
    )
    (source / 'README.md').write_text(
        '# Examples\n\n```pycon\n>>> from helpers import double\n>>> double(4)\n8\n```\n',
        encoding='utf-8',
    )
    args = SimpleNamespace(cancel_file=None)
    assert generic_exe.python_project_checks(
        [sys.executable], source, entry, os.environ.copy(), work, args,
    )
    assert args.project_test_plan == [
        {'runner': 'doctest', 'source': 'helpers.py'},
        {'runner': 'doctest', 'source': 'README.md'},
    ]

    args.changed_project_files = {'README.md'}
    assert generic_exe.python_project_checks(
        [sys.executable], source, entry, os.environ.copy(), work, args,
    )
    assert [item['source'] for item in args.project_test_plan] == ['README.md', 'helpers.py']


def test_git_changes_are_scoped_to_selected_folder(tmp_path, monkeypatch):
    import shutil
    import subprocess
    import pytest

    git = shutil.which('git')
    if git is None:
        pytest.skip('Git is not installed')
    monkeypatch.setenv('GIT_CONFIG_COUNT', '1')
    monkeypatch.setenv('GIT_CONFIG_KEY_0', 'safe.directory')
    monkeypatch.setenv('GIT_CONFIG_VALUE_0', tmp_path.as_posix())
    project = tmp_path / 'project'
    project.mkdir()
    entry = project / 'main.py'
    entry.write_text('pass\n', encoding='utf-8')

    def git_run(*arguments):
        subprocess.run([git, *arguments], cwd=tmp_path, check=True, capture_output=True)

    git_run('init', '-q')
    git_run('add', '.')
    git_run('-c', 'user.name=Pilotage Test', '-c', 'user.email=test@example.invalid',
            '-c', 'commit.gpgsign=false', 'commit', '-qm', 'baseline')
    entry.write_text('print("changed")\n', encoding='utf-8')
    (project / 'README.md').write_text('# New docs', encoding='utf-8')
    (tmp_path / 'outside.py').write_text('pass\n', encoding='utf-8')
    assert generic_exe.local_git_changes(project) == {'main.py', 'README.md'}


def test_generated_behavior_checks_compare_expected_result(tmp_path):
    import json
    import os
    import sys

    source = tmp_path / 'source'
    source.mkdir()
    work = tmp_path / 'work'
    work.mkdir()
    entry = source / 'main.py'
    entry.write_text('pass\n', encoding='utf-8')
    (source / 'helpers.py').write_text('def double(value):\n    return value * 2\n', encoding='utf-8')
    contract = source / 'pilotage-behavior.json'
    case = {'name': 'double', 'module': 'helpers', 'function': 'double', 'args': [4], 'expected': 8}
    args = SimpleNamespace(cancel_file=None, changed_project_files={'helpers.py'})

    contract.write_text(json.dumps({'cases': [case]}), encoding='utf-8')
    assert generic_exe.python_project_checks([sys.executable], source, entry, os.environ.copy(), work, args)
    assert args.project_test_plan == [{'runner': 'generated-unittest', 'source': contract.name}]

    case['expected'] = 9
    contract.write_text(json.dumps({'cases': [case]}), encoding='utf-8')
    assert generic_exe.python_project_checks(
        [sys.executable], source, entry, os.environ.copy(), work, args,
    ) is False


def test_startup_analysis_checks_local_dependency_and_ignores_optional_import(tmp_path):
    import os
    import sys
    import pytest

    source = tmp_path / 'source'
    source.mkdir()
    work = tmp_path / 'work'
    work.mkdir()
    entry = source / 'main.py'
    entry.write_text(
        'import helpers\ntry:\n    import pilotage_optional_missing\nexcept ImportError:\n    pass\n',
        encoding='utf-8',
    )
    helper = source / 'helpers.py'
    helper.write_text('import json\n', encoding='utf-8')
    env = {**os.environ, 'PYTHONPATH': str(source)}
    checks = generic_exe.python_startup_checks([sys.executable], source, entry, work, env)
    assert checks == {'direct_imports': ['helpers', 'json'], 'dynamic_imports': [], 'unresolved_dynamic_imports': [], 'qt_window_probe': False}

    helper.write_text('import pilotage_required_missing\n', encoding='utf-8')
    with pytest.raises(ValueError, match='Python başlangıç kontrolü başarısız'):
        generic_exe.python_startup_checks([sys.executable], source, entry, work, env)


def test_cpp_launch_contract_runs_before_portable_archive(tmp_path, monkeypatch):
    import generic_build_plan

    source = tmp_path / 'source'
    source.mkdir()
    work = tmp_path / 'work'
    work.mkdir()
    (source / 'pilotage-launch-check.json').write_text(
        '{"args":["--self-check"],"timeout_seconds":10}', encoding='utf-8',
    )
    args = SimpleNamespace(name='CppDemo', version='1.0.0', publisher='Test',
                           window=False, cancel_file=None, package_format='portable',
                           build_tools=[])
    monkeypatch.setattr(generic_build_plan, 'plan_candidate', lambda *a, **k: {
        'output_kind': 'cpp-build-directory-candidate', 'engine': 'cmake',
        'steps': [['cmake']], 'issues': [],
    })
    monkeypatch.setattr(generic_build_plan, 'check_plan_tools', lambda plan: {
        'ready': True, 'found': [], 'missing': [],
    })
    executable = work / 'cmake-build' / 'Release' / 'CppDemo.exe'

    def fake_build(*args, **kwargs):
        executable.parent.mkdir(parents=True)
        import shutil, sys
        shutil.copy2(sys.executable, executable)

    def fake_launch(path, cwd, env, recipe):
        assert path == executable
        assert recipe == (['--self-check'], 10, 0)
        assert not (work / 'CppDemo.zip').exists()

    monkeypatch.setattr(generic_exe, 'run', fake_build)
    monkeypatch.setattr(generic_exe, 'verify_windows_pe', lambda path: None)
    monkeypatch.setattr(generic_exe, 'verify_exe_launch', fake_launch)
    assert generic_exe.planned_build(args, work, source, {}) == work / 'CppDemo.zip'
    assert args.runtime_smoke_passed is True


def test_qt_window_check_is_generated_without_project_contract(tmp_path):
    import os
    import sys
    import pytest

    pytest.importorskip('PySide6')
    source = tmp_path / 'source'
    source.mkdir()
    work = tmp_path / 'work'
    work.mkdir()
    entry = source / 'main.py'
    entry.write_text(
        'from PySide6.QtWidgets import QWidget\n'
        'def create_window() -> QWidget:\n    return QWidget()\n'
        'def build_other(required) -> QWidget:\n    raise RuntimeError("not a zero-argument factory")\n',
        encoding='utf-8',
    )
    args = SimpleNamespace(cancel_file=None)
    assert generic_exe.python_project_checks(
        [sys.executable], source, entry, os.environ.copy(), work, args,
    )
    assert args.project_test_plan == [{'runner': 'inferred-qt-window', 'source': 'main.py'}]
    assert not (source / 'pilotage-behavior.json').exists()


def test_generated_qt_scenario_clicks_button_and_checks_result(tmp_path):
    import json
    import os
    import sys
    import pytest

    pytest.importorskip('PySide6')
    source = tmp_path / 'source'
    source.mkdir()
    work = tmp_path / 'work'
    work.mkdir()
    entry = source / 'main.py'
    entry.write_text(
        'from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget\n'
        'def create_window() -> QWidget:\n'
        '    window = QWidget()\n'
        '    window.setWindowTitle("Demo")\n'
        '    layout = QVBoxLayout(window)\n'
        '    label = QLabel("Waiting")\n'
        '    label.setObjectName("status")\n'
        '    button = QPushButton("Start")\n'
        '    button.setObjectName("start")\n'
        '    field = QLineEdit()\n'
        '    field.setObjectName("message")\n'
        '    button.clicked.connect(lambda: label.setText(field.text() or "Ready"))\n'
        '    layout.addWidget(field)\n'
        '    layout.addWidget(label)\n'
        '    layout.addWidget(button)\n'
        '    return window\n',
        encoding='utf-8',
    )
    path = source / 'pilotage-behavior.json'
    case = {'name': 'start changes status', 'module': 'main', 'function': 'create_window',
            'args': [], 'qt': True, 'click': 'start',
            'expected': {'title': 'Demo', 'labels': {'status': 'Ready'}}}
    args = SimpleNamespace(cancel_file=None)
    path.write_text(json.dumps({'cases': [case]}), encoding='utf-8')
    assert generic_exe.python_project_checks([sys.executable], source, entry, os.environ.copy(), work, args)
    case['expected']['labels']['status'] = 'Waiting'
    path.write_text(json.dumps({'cases': [case]}), encoding='utf-8')
    assert generic_exe.python_project_checks(
        [sys.executable], source, entry, os.environ.copy(), work, args,
    ) is False

    case.pop('click')
    case['actions'] = [{'input': 'message', 'text': 'İşlem hazır'}, {'click': 'start'}]
    case['expected']['labels']['status'] = 'İşlem hazır'
    path.write_text(json.dumps({'cases': [case]}), encoding='utf-8')
    assert generic_exe.python_project_checks([sys.executable], source, entry, os.environ.copy(), work, args)


@pytest.mark.parametrize('binding', ['PySide6', 'PyQt6', 'PyQt5'])
def test_qt_startup_probe_uses_the_project_binding(tmp_path, monkeypatch, binding):
    import sys
    import generic_exe

    entry = tmp_path / 'main.py'
    entry.write_text(f'from {binding}.QtWidgets import QApplication\n')
    monkeypatch.setattr(generic_exe, 'run', lambda *args, **kwargs: None)
    checks = generic_exe.python_startup_checks([sys.executable], tmp_path, entry, tmp_path, {})
    assert checks['qt_window_probe']
    probe = (tmp_path / 'pilotage_startup_probe.py').read_text(encoding='utf-8')
    assert f'from {binding}.QtWidgets import QApplication, QWidget' in probe
