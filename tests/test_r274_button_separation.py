"""Protect independent button geometry on the application registry page."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=(ROOT/'src/ui/recovery_panel.py').read_text('utf-8')
Q=(ROOT/'src/ui/theme_stylesheet.py').read_text('utf-8')

def test_category_filters_are_fixed_and_physically_separated():
    assert 'filter_cell_layout.setContentsMargins(6, 0, 6, 0)' in P
    assert "button.setFixedWidth(142 if key == 'all' else 154)" in P
    assert 'filter_row.addWidget(filter_cell, 0, len(self.project_filter_cells) - 1)' in P
    assert 'self._move_grid_widgets(self.project_filter_row, controls, positions)' in P

def test_individual_action_buttons_have_real_gap_columns():
    assert 'self.project_actions.addWidget(cell, index // columns, index % columns)' in P
    assert "cell_layout.setContentsMargins(6, 0, 6, 0)" in P
    assert "self.project_actions.addWidget(cell, index // columns, index % columns)" in P
    assert "self.project_actions.setVerticalSpacing(6)" in P

def test_each_action_has_independent_rounded_qss():
    assert "button.setObjectName('registeredProjectActionButton')" in P
    assert 'QPushButton#registeredProjectActionButton' in Q
    assert 'border-radius: 8px;' in Q

def test_actions_behaviour_is_unchanged():
    for name in ('self.edit', 'self.open_repository_settings', 'self.refresh_selected_source', 'self.remove'):
        assert f'clicked.connect({name})' in P
    assert 'self.selected_project_panel.setVisible(selected)' in P
