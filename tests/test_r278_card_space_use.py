"""Regression of the observed r277 compact-card geometry problem."""
from pathlib import Path
from registered_card_breakpoints import card_layout_for_width

PAGE = (Path(__file__).resolve().parents[1] / 'src/ui/recovery_panel.py').read_text('utf-8')


def test_1000px_stacked_card_uses_one_full_width_action_row():
    assert card_layout_for_width(1000) == (True, 2)
    assert card_layout_for_width(900) == (True, 2)
    assert card_layout_for_width(830) == (False, 2)


def test_narrow_card_uses_two_or_one_column_without_horizontal_squeeze():
    assert card_layout_for_width(829) == (False, 2)
    assert card_layout_for_width(600) == (False, 2)
    assert card_layout_for_width(469) == (False, 2)


def test_wide_card_keeps_original_sketch_with_vertical_separator():
    assert card_layout_for_width(1260) == (True, 2)
    assert card_layout_for_width(1600) == (True, 2)
    assert 'self.selected_project_separator.setVisible(horizontal_card)' in PAGE


def test_actions_fill_stacked_width_without_hidden_610_or_220_caps():
    assert 'setMaximumWidth(610 if columns' not in PAGE
    assert 'button.setMaximumWidth(220)' not in PAGE
    assert 'button.setMaximumWidth(16777215)' in PAGE
    assert 'self.project_actions_container.setMaximumWidth(16777215)' in PAGE
    assert 'self.project_actions_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)' in PAGE
    assert 'self.project_actions.setColumnStretch(column, 1 if column < columns else 0)' in PAGE


def test_card_keeps_selection_clear_and_independent_button_insets():
    assert "self.clear_project_selection_button.setFixedSize(34, 34)" in PAGE
    assert "self.clear_project_selection_button.setProperty('skipButtonStandardization', True)" in PAGE
    assert 'cell_layout.setContentsMargins(6, 0, 6, 0)' in PAGE
