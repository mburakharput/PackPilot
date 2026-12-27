"""Regression guards for the 2026-11-17 navigation and project-list fix.

The real Qt widget geometry is verified separately on Windows with PySide6.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def section(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


def test_home_navigation_is_deferred_until_startup_signals_finish():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    constructor = section(source, 'class MainWindow(', '    def _open_release_center(')
    # Startup now opens a stable dashboard directly; its deferred work must
    # never start a build or publication.
    assert 'self._open_dashboard()' in constructor
    assert 'self._set_usage_mode(self.usage_mode, persist=False)' in constructor
    assert constructor.index('self._set_usage_mode(self.usage_mode, persist=False)') < constructor.index('self._open_dashboard()')


def test_background_metadata_sync_does_not_reset_active_source_or_mode():
    source = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    method = section(source, '    def _sync_host_projects(self):', '    def _sync_display_record(')
    assert 'host._load_project_choices()' in method
    assert 'host.app_choice.blockSignals(True)' in method
    for forbidden in ('host._changed_category(', 'host._set_usage_mode(',
                      'host.stage_stack.setCurrentIndex(', 'host.source.clear('):
        assert forbidden not in method


def test_projects_are_grouped_with_real_unselectable_section_rows():
    source = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    method = section(source, '    def refresh(self):', '    def _project_row(')
    assert 'sort_projects' in method
    assert 'heading.setFlags(Qt.NoItemFlags)' in method
    assert "heading.setSizeHint(QSize(0, 28))" in method
    assert "item.setSizeHint(QSize(0, 38))" in method
    assert 'self._displayed_project_ids.append(None)' in method
    assert "item.setData(Qt.UserRole, p['id'])" in method


def test_actions_and_metadata_ignore_section_headers():
    source = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    selection = section(source, '    def _project_selection_changed(', '    def apply_execution_mode(')
    assert 'current.data(Qt.UserRole)' in selection
    assert 'selected = bool(selected_id)' in selection
    selected = section(source, '    def selected(self):', '    def fields(')
    assert 'current.data(Qt.UserRole)' in selected
    refresh = section(source, '    def update_registered_source_display(', '    def selected(')
    assert 'self._displayed_project_ids.index(app)' in refresh


def test_unselected_rows_do_not_have_button_style():
    theme = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    assert 'QWidget#registeredApplicationRow {{ background: transparent;' in theme
    assert 'QWidget#registeredApplicationRow[selected="true"]' in theme
    assert 'border-left: 2px solid {accent}' in theme

# This suite controls repository startup and project registration itself.
OWNS_PROJECT_SETUP = True
