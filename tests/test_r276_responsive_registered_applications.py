"""Regression contract for the responsive registered-applications page."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
QSS = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')


def test_card_switches_before_identity_facts_are_squeezed():
    assert 'horizontal_card, columns = card_layout_for_width(width)' in PAGE
    assert 'QHBoxLayout.TopToBottom' in PAGE
    assert 'self.selected_project_separator.setVisible(horizontal_card)' in PAGE
    assert 'self.project_actions.addWidget(cell, index // columns, index % columns)' in PAGE


def test_controls_flow_into_new_rows_without_recreating_signals():
    assert 'self._move_grid_widgets(self.project_filter_row, controls, positions)' in PAGE
    assert 'self._move_grid_widgets(self.project_search_row, controls, positions)' in PAGE
    assert 'toolbar_mode = 2 if width >= 850 else 1 if width >= 540 else 0' in PAGE
    assert 'search_mode = 2 if width >= 780 else 1 if width >= 490 else 0' in PAGE
    assert '(1, 0, 1, 2)' in PAGE
    assert '(2, 0, 1, 2)' in PAGE


def test_click_unused_area_and_explicit_clear_control():
    assert 'def clear_project_selection(self):' in PAGE
    assert 'self.projects.setCurrentRow(-1)' in PAGE
    assert 'self.projects.clearSelection()' in PAGE
    assert 'self.clear_project_selection_button.clicked.connect(self.clear_project_selection)' in PAGE
    assert 'self.clear_project_selection_button.setAccessibleName(\'Seçimi kaldır\')' in PAGE
    assert 'self.project_scroll.viewport().installEventFilter(self)' in PAGE
    assert 'self.project_count.installEventFilter(self)' in PAGE
    assert 'self.project_columns_header.installEventFilter(self)' in PAGE
    assert 'QPushButton#registeredClearSelectionButton' in QSS


def test_preserve_real_individual_actions_and_source_status():
    assert 'cell_layout.setContentsMargins(6, 0, 6, 0)' in PAGE
    assert 'filter_cell_layout.setContentsMargins(6, 0, 6, 0)' in PAGE
    assert 'self.selected_project_panel.setVisible(selected)' in PAGE
    assert 'footer.addWidget(self.selected_project_hint, 1)' in PAGE
