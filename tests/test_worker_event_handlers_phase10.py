"""Static guarantees of GUI worker-handler extraction without importing Qt."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HANDLERS = ('_worker_line', '_finished')


def _owner(filename, class_name):
    tree = ast.parse((ROOT / filename).read_text(encoding='utf-8'))
    return next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)


def test_handlers_own_journal_updates_and_release_evidence():
    owner = _owner('src/runner/worker_event_handlers.py', 'WorkerEventHandlersMixin')
    methods = {node.name: ast.unparse(node) for node in owner.body if isinstance(node, ast.FunctionDef)}
    assert 'self.operation_log_lines.append(message)' in methods['_worker_line']
    assert 'self._refresh_stage_journal()' in methods['_worker_line']
    assert 'matching_release_receipt(' in methods['_finished']
    assert 'require_target=True' in methods['_finished']
    assert 'self._refresh_stage_journal(result)' in methods['_finished']


def test_main_inherits_handlers_instead_of_shadowing_them():
    main = _owner('main.py', 'MainWindow')
    assert not any(isinstance(node, ast.FunctionDef) and node.name in HANDLERS
                   for node in main.body)
    assert any(isinstance(base, ast.Name) and base.id == 'WorkerEventHandlersMixin'
               for base in main.bases)
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'from worker_event_handlers import WorkerEventHandlersMixin' in source
    launcher = (ROOT / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    assert 'start_operation(self, command, description' in source
    assert 'self.worker.line.connect(self._receive_worker_line, Qt.ConnectionType.QueuedConnection)' in launcher
    assert 'self.worker.completed.connect(self._receive_worker_result, Qt.ConnectionType.QueuedConnection)' in launcher


def test_worker_handlers_do_not_import_main_or_start_new_authorization_paths():
    tree = ast.parse((ROOT / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8'))
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert all(node.module != 'main' for node in imports)
    assert all(alias.name != 'main' for node in ast.walk(tree)
               if isinstance(node, ast.Import) for alias in node.names)
    assert (ROOT / 'src/runner/worker_event_handlers.py').is_file()
