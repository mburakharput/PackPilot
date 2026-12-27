"""The EXE page uses one evidence action and one inspection action."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
from pathlib import Path
import ast

SOURCE = read_release_sources(contract_anchor(__file__))

def test_desktop_two_equal_action_buttons_without_wrapping():
    assert 'columns = 1 if self.width() < 665 else 2' in SOURCE
    assert 'self.artifact_actions_grid.addWidget(button, index // columns, index % columns)' in SOURCE
    assert 'self.artifact_actions_grid.setColumnStretch(column, int(column < columns))' in SOURCE
    for name in ('review_artifact_button', 'verify_artifact_button'):
        assert f'self.{name}' in SOURCE

def test_actual_buttons_keep_original_handlers_and_safety_gates():
    tree = ast.parse(SOURCE)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ReleaseCenterTabsMixin')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_make_new_tab')
    text = ast.get_source_segment(SOURCE, method)
    assert 'review_button.clicked.connect(self._inspect_artifact)' in text
    assert 'self.verify_artifact_button.clicked.connect(self._verify_artifact_evidence)' in text
    assert 'self.existing_release_button' not in text
    assert 'self.verify_artifact_button.setEnabled(False)' in text
    assert 'self.verify_artifact_button.setEnabled(is_setup)' in SOURCE
