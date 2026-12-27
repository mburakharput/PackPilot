"""Safe, Qt-free boundary regressions for r88 presentation extraction."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

import pytest

from responsive_layout_rules import automatic_card_columns, expert_card_columns


@pytest.mark.parametrize('width,expected', [(-1, 1), (0, 1), (649, 1), (650, 2), (1024, 2)])
def test_expert_stage_column_threshold(width, expected):
    assert expert_card_columns(width) == expected


@pytest.mark.parametrize('width,expected', [(-1, 1), (0, 1), (751, 1), (752, 2), (1280, 2)])
def test_automatic_card_column_threshold(width, expected):
    assert automatic_card_columns(width) == expected


def test_mainwindow_uses_pure_rules_without_changing_widget_ownership():
    main = read_window_sources(contract_anchor(__file__))
    assert 'columns = expert_card_columns(self.stage_stack.width())' in main
    assert 'columns = automatic_card_columns(width)' in main
    assert 'def _reflow_expert_stage_cards(self):' in main
    assert 'def _reflow_automatic_cards(self):' in main
