import ast
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)
MAIN = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'MainWindow')
WORKER_SOURCE = (Path(__file__).resolve().parents[1] / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
LAUNCH_SOURCE = (Path(__file__).resolve().parents[1] / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
WORKER = next(n for n in ast.parse(WORKER_SOURCE).body if isinstance(n, ast.ClassDef) and n.name == 'WorkerEventHandlersMixin')


def method(name):
    return next(n for n in (WORKER.body if name in {'_finished', '_worker_line'} else MAIN.body)
                if isinstance(n, ast.FunctionDef) and n.name == name)


def test_every_operation_locks_identity_and_workflow_mode():
    part = ast.get_source_segment(SOURCE, method('_set_operation_controls'))
    for name in ('app_choice', 'category_choice', 'local_mode_button', 'actions_mode_button'):
        assert "'" + name + "'" in part
    assert 'getattr(self, name).setEnabled(enabled)' in part


def test_starts_locked_and_unlocks_only_after_thread_cleanup():
    start = ast.get_source_segment(SOURCE, method('_launch'))
    completed = ast.get_source_segment(WORKER_SOURCE, method('_finished'))
    cleanup = ast.get_source_segment(SOURCE, method('_clear_thread'))
    assert 'start_operation(' in start
    assert 'self._set_operation_controls(False)' in LAUNCH_SOURCE
    assert 'self._set_operation_controls(True)' not in completed
    assert 'self._set_operation_controls(True)' in cleanup


def test_mode_and_project_changes_guard_active_job():
    for name in ('_set_execution_mode', '_changed_app', '_changed_category'):
        text = ast.get_source_segment(SOURCE, method(name))
        assert 'if self.thread is not None:' in text
