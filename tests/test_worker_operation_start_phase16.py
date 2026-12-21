"""Phase 16: operation-start extraction without requiring a Qt runtime."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / 'src/runner/worker_operation_start.py'


def _function(filename, function_name, *, owner=None):
    tree = ast.parse((ROOT / filename).read_text(encoding='utf-8'))
    definitions = tree.body
    if owner:
        definitions = next(n for n in definitions if isinstance(n, ast.ClassDef) and n.name == owner).body
    return next(n for n in definitions if isinstance(n, ast.FunctionDef) and n.name == function_name)


def test_launch_wrapper_preserves_gui_entrypoint_and_keyword_contract():
    method = _function('main.py', '_launch', owner='MainWindow')
    params = [a.arg for a in method.args.args + method.args.kwonlyargs]
    assert params == ['self', 'command', 'description', 'workflow_stages', 'extra_env', 'release_app']
    body = ast.unparse(method)
    assert 'start_operation(self, command, description' in body
    assert 'worker_class=PackageWorker' in body
    for param in ('workflow_stages', 'extra_env', 'release_app'):
        assert f'{param}={param}' in body


def test_operation_start_keeps_worker_and_security_signal_connections():
    source = MODULE.read_text(encoding='utf-8')
    for expected in (
        'classify_operation(command, ROOT)',
        'can_cancel(command, ROOT)',
        'Control.create(',
        'self.feedback.start(',
        'self._refresh_stage_journal()',
        'self.worker = worker_class(command)',
        'self.worker.moveToThread(self.thread)',
        'self.thread.started.connect(self.worker.run)',
        'self.worker.line.connect(self._receive_worker_line, Qt.ConnectionType.QueuedConnection)',
        'self.worker.completed.connect(self._receive_worker_result, Qt.ConnectionType.QueuedConnection)',
        'self.worker.completed.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)',
        'self.thread.finished.connect(self._clear_thread)',
        'self.thread.start()',
    ):
        assert expected in source, expected


def test_launch_avoids_main_import_and_keeps_runtime_paths():
    tree = ast.parse(MODULE.read_text(encoding='utf-8'))
    assert not any(isinstance(n, ast.ImportFrom) and n.module == 'main' for n in ast.walk(tree))
    assert not any(a.name == 'main' for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names)
    assert "Path(__file__).resolve().parent" in MODULE.read_text(encoding='utf-8')
    assert "getattr(sys, 'frozen', False)" in MODULE.read_text(encoding='utf-8')


def test_worker_signals_are_received_by_registered_mainwindow_slots():
    for name, signature, delegated in (
        ('_receive_worker_line', 'Slot(str)', 'self._worker_line(message)'),
        ('_receive_worker_result', 'Slot(int)', 'self._finished(result)'),
    ):
        method = _function('main.py', name, owner='MainWindow')
        assert any(ast.unparse(decorator) == signature for decorator in method.decorator_list)
        calls = [ast.unparse(statement) for statement in method.body]
        assert any(delegated in statement for statement in calls)
        if name == '_receive_worker_result':
            assert any('_pr_merge_succeeded = result == 0' in statement for statement in calls)
