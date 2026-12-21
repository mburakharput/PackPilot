"""Approved Uygulamalarım sketch: compact filters, selection-only horizontal actions."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL = (ROOT / 'src/ui/recovery_panel.py').read_text('utf-8')
THEME = (ROOT / 'src/ui/theme_stylesheet.py').read_text('utf-8')


def test_compact_category_strip_not_full_width():
    assert "button.setFixedWidth(142 if key == 'all' else 154)" in PANEL
    assert 'filter_cell_layout.setContentsMargins(6, 0, 6, 0)' in PANEL
    assert 'filter_row.addWidget(filter_cell, 0, len(self.project_filter_cells) - 1)' in PANEL
    assert 'self._move_grid_widgets(self.project_filter_row, controls, positions)' in PANEL
    assert 'self.project_sort.setFixedWidth(170)' in PANEL


def test_selected_app_details_are_separate_with_horizontal_actions():
    for token in ('self.selected_project_title', 'self.selected_project_kind',
                  'self.selected_project_technology', 'self.selected_project_repository',
                  'selected_layout.addWidget(self.selected_project_details, 5)',
                  'selected_layout.addWidget(self.project_actions_container, 5)',
                  'horizontal_card, columns = card_layout_for_width(width)'):
        assert token in PANEL
    assert 'self.selected_project_panel.setVisible(selected)' in PANEL
    assert 'project_actions.addWidget(refresh_button, 1, 0)' not in PANEL
    assert 'self.projects.setCurrentRow(-1)' in PANEL


def test_only_real_source_check_date_not_fake_update_date():
    assert "('Son Kontrol', 2)" in PANEL
    assert "changes['source_checked_at'] = datetime.now(timezone.utc)" in PANEL
    assert "project.get('source_checked_at')" in PANEL
    assert "width >= 1110" in PANEL
    assert 'Son Güncelleme' not in PANEL
    assert "if error:" in PANEL


def test_theme_and_existing_operations():
    for tag in ('registeredSelectedProjectDetails', 'registeredSelectedProjectActions',
                'registeredSelectedProjectName', 'registeredApplicationLastChecked'):
        assert tag in THEME
    for method in ('self.edit', 'self.open_repository_settings',
                   'self.refresh_selected_source', 'self.remove'):
        assert method in PANEL
    assert "sync_button = QPushButton('Yenile')" in PANEL
