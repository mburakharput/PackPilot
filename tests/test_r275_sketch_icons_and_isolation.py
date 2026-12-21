"""Approved screenshot: identity pictograms, framed logo and distinct action surfaces."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=(ROOT/'src/ui/recovery_panel.py').read_text('utf-8')
Q=(ROOT/'src/ui/theme_stylesheet.py').read_text('utf-8')

def test_identity_icons_and_framed_centered_logo():
    assert "self.selected_project_icon.setAlignment(Qt.AlignCenter)" in P
    assert "self.selected_project_icon.setFixedSize(58, 58)" in P
    assert "fact_row('windows-logo')" in P and "fact_row('fingerprint')" in P and "fact_row('github')" in P
    assert "QLabel#registeredSelectedProjectIcon {{ background: {sidebar}; border: 1px solid {border};" in Q

def test_individual_buttons_have_real_cell_insets():
    assert 'self.project_action_cells = []' in P
    assert "cell_layout.setContentsMargins(6, 0, 6, 0)" in P
    assert 'self.project_actions.addWidget(cell, index // columns, index % columns)' in P
    assert 'self.project_actions.addWidget(cell, index // columns, index % columns)' in P
    assert "QWidget#registeredActionCell, QWidget#registeredFilterCell {{ background: transparent; border: none; }}" in Q

def test_top_actions_get_pictograms_and_spacing():
    assert "filter_cell_layout.setContentsMargins(6, 0, 6, 0)" in P
    for token in ("button.setProperty('categoryIcon', key)",
                  "sync_button.setIcon(navigation_icon('refresh'",
                  "home_button.setIcon(navigation_icon('home'",
                  "add_button.setIcon(navigation_icon('add'",
                  "button.setIcon(brand_icon(",
                  "button.setIcon(navigation_icon(action_icons[index]"):
        assert token in P

def test_selection_only_and_footer_not_inside_identity():
    assert 'self.selected_project_panel.setVisible(selected)' in P
    assert 'footer.addWidget(self.selected_project_hint, 1)' in P
    assert 'text_layout.addWidget(self.selected_project_hint)' not in P
