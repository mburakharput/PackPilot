"""Regression checks: app sources always originate from registered GitHub repos."""
from pathlib import Path
import ast

SOURCE = Path(__file__).resolve().parents[1].joinpath('main.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)


def method(name):
    return ast.unparse(next(n for n in ast.walk(TREE) if isinstance(n, ast.FunctionDef) and n.name == name))


def test_source_field_is_read_only_and_shows_repository():
    assert 'self.source.setReadOnly(True)' in SOURCE
    assert "self.source.setText(REPOSITORIES.get(app, ''))" in SOURCE
    assert "source_form.addWidget(QLabel('GitHub kaynak deposu (otomatik)'))" in SOURCE
    assert "choose.clicked.connect(self._browse)" not in SOURCE


def test_controls_do_not_require_local_source_folder():
    for name in ('_sync', '_start', '_check_registered_source'):
        code = method(name)
        assert 'self._source_destination(app)' in code
        assert 'self.source.text()' not in code
    assert "str(ROOT / 'workflow.py')" in method('_start')
    assert "'--check-only'" in method('_start')


def test_internal_destination_is_separate_per_project():
    code = method('_source_destination')
    assert 'LOCALAPPDATA' in code
    assert "'workspace' / app" in code
