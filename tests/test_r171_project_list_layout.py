"""Layout regression: project list grows while actions remain in the scroll area."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_project_list_expands_with_window_not_capped_at_460():
    panel = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert 'self.projects.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)' in panel
    assert 'project_layout.addWidget(self.projects, 1)' in panel
    assert 'self.projects.setMaximumHeight(460)' not in panel
    assert 'self.project_scroll = scrollable_content(project_tab)' in panel


def test_github_sync_is_global_and_actions_are_selection_only():
    panel = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "sync_button = QPushButton('Yenile')" in panel
    assert 'heading_row.insertWidget(heading_row.indexOf(self.projects_back_button), sync_button)' in panel
    assert 'selected_layout.addWidget(self.project_actions_container, 5)' in panel
    assert 'self.project_actions_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)' in panel
    assert 'self.selected_project_panel.setVisible(selected)' in panel
    assert 'project_layout.addWidget(self.selected_project_panel)' in panel
    assert 'sync_row.addWidget(self.sync_github_button)' not in panel


def test_project_list_background_matches_surface_with_distinct_rows():
    theme = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    assert 'QListWidget#registeredApplicationsList {{ background: {surface};' in theme
    assert 'QWidget#registeredApplicationRow {{ background: transparent;' in theme


def test_technology_label_keeps_its_lookup_identity_for_source_refresh():
    panel = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    row = panel.split('    def _project_row(', 1)[1].split('    def ', 1)[0]
    assert "kind_label.setObjectName('registeredApplicationKind')" in row
    assert "kind_label.setObjectName('registeredApplicationMeta')" not in row
    assert "row.findChild(QLabel, 'registeredApplicationKind')" in panel
