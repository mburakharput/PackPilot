"""Preserve the approved 900x640 automatic-mode appearance."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

SOURCE = read_window_sources(contract_anchor(__file__))


def test_800_600_reflow_never_overrides_900_640_compact_layout():
    assert 'compact_height = (self.width() <= 810 and self.height() <= 610' in SOURCE
    assert 'and viewport.height() <= 445)' in SOURCE
    assert 'self.automatic_explanation.setVisible(not compact_height)' in SOURCE
    assert 'self.automatic_source_heading.setVisible(not compact_height)' in SOURCE


def test_short_window_preserves_primary_actions_and_selections():
    block = SOURCE.split('compact_height = (self.width() <= 810', 1)[1].split('columns = automatic_card_columns(width)', 1)[0]
    for widget in ('automatic_category_choice', 'automatic_app_selection',
                   'automatic_version_input', 'automatic_github_source_button',
                   'automatic_local_source_button'):
        assert f'{widget}.hide()' not in block
        assert f'{widget}.setVisible(False)' not in block
