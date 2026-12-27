"""Final visual layout constraints do not change handlers or publication gates."""
from tests.helpers.paths import contract_anchor
import ast
from pathlib import Path
from ui_contract_sources import read_contract_module

ROOT = Path(__file__).resolve().parents[2]


def source(filename):
    return read_contract_module(contract_anchor(__file__), filename)


def test_automatic_source_choices_use_same_two_columns_without_offset():
    main = source('main.py')
    layout = main.split('    def _reflow_automatic_source_controls(self):', 1)[1].split('    def resizeEvent(self, event):', 1)[0]
    assert "grid.addWidget(label, 0, 0, 1, 2)" in layout
    assert "grid.addWidget(self.automatic_github_source_button, 1, 0)" in layout
    assert "grid.addWidget(self.automatic_local_source_button, 1, 1)" in layout
    assert "if self.source_mode == 'computer':" in layout
    assert 'grid.addWidget(self.automatic_local_picker, 2, 0, 1, 2)' in layout
    assert 'grid.setColumnStretch(0, 1)' in layout and 'grid.setColumnStretch(1, 1)' in layout
    assert 'self._choose_unified_local_source' in main
    assert 'self._accept_automatic_local_source' in main


def test_primary_auto_action_is_larger_but_retains_same_handler():
    main = source('main.py') + source('main_page_builders.py')
    assert "button.setObjectName('automaticPrimaryAction')" in main
    assert 'button.setFixedHeight(44)' in main
    assert 'self._automatic_prepare_publish' in main
    assert 'button.clicked.connect(handler)' in main
    assert 'self._automatic_action_columns' in main


def test_registered_application_buttons_use_balanced_responsive_grid():
    code = source('recovery_panel.py')
    tree = ast.parse(code)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'RecoveryPanel')
    reflow = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == '_reflow_project_actions')
    fragment = ast.get_source_segment(code, reflow)
    from registered_card_breakpoints import card_layout_for_width
    assert card_layout_for_width(380) == (False, 1)
    assert card_layout_for_width(550) == (False, 2)
    assert card_layout_for_width(1050) == (True, 2)
    assert 'card_layout_for_width(width)' in fragment
    assert 'self.project_actions.setColumnStretch(column, 1 if column < columns else 0)' in fragment
    assert 'self.remove_project_button.clicked.connect(self.remove)' in code
    assert 'self.repository_button.clicked.connect(self.open_repository_settings)' in code
    assert 'edit_button.clicked.connect(self.edit)' in code
