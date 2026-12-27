"""Compact-height behavior supplements the real Qt geometry regression test."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

SOURCE = read_window_sources(contract_anchor(__file__))


def test_short_viewport_collapses_only_duplicate_information():
    assert 'compact_height = (self.width() <= 810 and self.height() <= 610' in SOURCE
    assert 'and viewport.height() <= 445)' in SOURCE
    assert 'self.automatic_explanation.setVisible(not compact_height)' in SOURCE
    assert 'self.automatic_source_heading.setVisible(not compact_height)' in SOURCE
    assert 'self.automatic_source_label.setVisible(not compact_height)' in SOURCE
    assert 'self.automatic_app_icon, self.automatic_app_name,' in SOURCE
    assert 'self.automatic_home_status' in SOURCE


def test_primary_controls_remain_unhidden_at_compact_height():
    compact_section = SOURCE.split('compact_height = (self.width() <= 810', 1)[1].split('columns = automatic_card_columns(width)', 1)[0]
    for name in ('automatic_category_choice', 'automatic_app_selection',
                 'automatic_version_input', 'automatic_github_source_button',
                 'automatic_local_source_button'):
        assert name + '.hide()' not in compact_section
        assert name + '.setVisible(False)' not in compact_section


def test_resize_reflows_after_viewport_settles():
    assert 'QTimer.singleShot(0, self, self._reflow_automatic_cards)' in SOURCE
