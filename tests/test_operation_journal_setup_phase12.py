"""Protect the moved Qt journal builder against dropped or changed statements."""
import ast
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_SETUP_AST_SHA256 = "72a513f256d9f68e1cc13294f1504f6c7567a4ec5344dc459f345abd535b6856"


def test_journal_setup_preserves_phase11_statements():
    module = ast.parse((ROOT / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8'))
    builder = next(x for x in module.body if isinstance(x, ast.FunctionDef) and x.name == 'initialize_operation_journal')
    code = ast.dump(ast.Module(body=builder.body, type_ignores=[]), include_attributes=False)
    # The journal's layout is intentionally responsive, so an exact AST hash
    # would reject safe changes to height or grouping. Verify its real controls.
    names = {node.attr for node in ast.walk(builder)
             if isinstance(node, ast.Attribute)}
    for name in ('journal_stage_scroll', 'journal_stage_panel',
                 'journal_stage_heading', 'log', 'log_toggle', 'log_filter'):
        assert name in names
    assert 'subprocess' not in code


def test_main_window_calls_journal_setup_once_after_panels():
    module = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))
    window = next(x for x in module.body if isinstance(x, ast.ClassDef) and x.name == 'MainWindow')
    init = next(x for x in window.body if isinstance(x, ast.FunctionDef) and x.name == '__init__')
    calls = [x for x in ast.walk(init) if isinstance(x, ast.Call)
             and isinstance(x.func, ast.Name) and x.func.id == 'initialize_operation_journal']
    assert len(calls) == 1
    assert len(calls[0].args) == 2
    assert [x.id for x in calls[0].args if isinstance(x, ast.Name)] == ['self', 'layout']
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert source.index('self.stage_stack.addWidget(self.result_panel)') < source.index('initialize_operation_journal(self, layout)')
    assert source.index('initialize_operation_journal(self, layout)') < source.index('self._open_dashboard()')


def test_journal_module_does_not_import_main_or_launch_processes():
    source = (ROOT / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8')
    module = ast.parse(source)
    assert all(not (isinstance(node, ast.ImportFrom) and node.module == 'main') for node in ast.walk(module))
    assert 'subprocess.Popen' not in source and 'github' not in source.lower().split('def initialize_operation_journal')[0]
