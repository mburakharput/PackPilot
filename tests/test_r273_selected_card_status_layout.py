"""Selected-card action alignment and non-disruptive refresh status contract."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PANEL = (ROOT / 'src/ui/recovery_panel.py').read_text('utf-8')
THEME = (ROOT / 'src/ui/theme_stylesheet.py').read_text('utf-8')


def test_status_is_in_footer_not_identity_column():
    assert 'text_layout.addWidget(self.selected_project_hint)' not in PANEL
    assert 'footer.addWidget(self.selected_project_hint, 1)' in PANEL
    assert "self.selected_project_hint.setWordWrap(False)" in PANEL
    assert 'self.selected_project_hint.setVisible(bool(message))' in PANEL
    assert 'self.selected_project_hint.hide()' in PANEL
    assert "self.selected_project_hint.setToolTip(message)" in PANEL


def test_details_actions_have_a_separator_and_gaps():
    assert "self.selected_project_separator.setFrameShape(QFrame.VLine)" in PANEL
    assert "self.selected_project_separator.setFixedWidth(1)" in PANEL
    assert 'selected_layout.addWidget(self.selected_project_separator)' in PANEL
    assert 'self.selected_project_separator.setVisible(horizontal_card)' in PANEL
    assert 'project_actions.setHorizontalSpacing(0)' in PANEL
    assert 'cell_layout.setContentsMargins(6, 0, 6, 0)' in PANEL
    assert 'self.project_actions.addWidget(cell, index // columns, index % columns)' in PANEL
    assert 'registeredSelectedProjectSeparator' in THEME
    assert 'registeredSourceRefreshStatus' in THEME


def test_selection_and_refresh_jobs_stay_bound_to_identity():
    assert 'self.selected_project_panel.setVisible(selected)' in PANEL
    assert "self._source_refresh_status[identity] = (True, 'Kaynak bilgileri güncelleniyor…')" in PANEL
    assert 'self._source_refresh_status[identity] = (False, message)' in PANEL
    assert 'self.refresh_source_button.setEnabled(selected and idle and not pending)' in PANEL
