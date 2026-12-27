"""Contracts for the three source submission actions and resilient layout."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = read_release_sources(contract_anchor(__file__))
LAYOUT = (ROOT / 'src/ui/action_layout.py').read_text(encoding='utf-8')


def test_source_actions_are_three_equal_columns_at_usable_width():
    assert 'columns = 3 if width >= 740 else (2 if width >= 520 else 1)' in PANEL
    assert 'controls.setColumnStretch(index, 1)' in PANEL
    assert 'controls.setHorizontalSpacing(10)' in PANEL
    assert 'controls.setVerticalSpacing(8)' in PANEL
    assert "self.source_action_buttons = (download, inspect, upload)" in PANEL


def test_source_buttons_do_not_inherit_fixed_320px_global_size():
    start = PANEL.index('self.source_action_buttons = (download, inspect, upload)')
    end = PANEL.index('self.source_action_grid = controls', start)
    snippet = PANEL[start:end]
    assert "button.setProperty('skipButtonStandardization', True)" in snippet
    assert 'button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)' in snippet
    assert "button.setMinimumWidth(0)" in snippet
    assert "button.property('skipButtonStandardization')" in LAYOUT


def test_source_actions_reflow_without_persistent_hidden_columns():
    start = PANEL.index('def _reflow_source_actions(self):')
    end = PANEL.index('    def ', start + 5)
    snippet = PANEL[start:end]
    assert 'for button in self.source_action_buttons:' in snippet
    assert 'self.source_action_grid.removeWidget(button)' in snippet
    assert 'self.source_action_grid.setColumnStretch(index, 1 if index < columns else 0)' in snippet
    assert 'self.source_action_grid.setColumnMinimumWidth(index, 0)' in snippet
