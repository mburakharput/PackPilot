"""Regression checks: app sources always originate from registered GitHub repos."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
SOURCE = '\n'.join((ROOT / name).read_text(encoding='utf-8') for name in
                   ('main.py', *WINDOW_MIXINS, 'src/ui/source_tool_controls.py', 'src/ui/main_workflow_actions.py'))
TREE = ast.parse(SOURCE)


def method(name):
    return ast.unparse(next(n for n in ast.walk(TREE) if isinstance(n, ast.FunctionDef) and n.name == name))


def test_source_field_is_read_only_and_shows_repository():
    assert 'self.source.setReadOnly(True)' in SOURCE
    assert "self.source.setText((registered_source if registered and registered_mode == 'github'" in SOURCE
    assert "source_form.addWidget(QLabel('GitHub kaynak deposu (otomatik)'))" in SOURCE
    assert "choose.clicked.connect(self._browse)" not in SOURCE


def test_controls_do_not_require_local_source_folder():
    assert 'self._source_destination(app)' in method('_sync')
    for name in ('_start', '_check_registered_source'):
        code = method(name)
        assert 'self._check_expert_source()' in code
        assert 'src/publishing/workflow.py' not in code


def test_internal_destination_is_separate_per_project():
    code = method('_source_destination')
    assert 'LOCALAPPDATA' in code
    assert "'workspace' / app" in code
