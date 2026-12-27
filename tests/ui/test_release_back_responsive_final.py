"""Focused source contracts; real Qt geometry is covered in Windows acceptance."""
from tests.helpers.paths import contract_anchor
import ast
from pathlib import Path
from ui_contract_sources import read_contract_module

ROOT = Path(__file__).resolve().parents[2]


def code(name):
    source = read_contract_module(contract_anchor(__file__), name)
    ast.parse(source)
    return source


def test_every_release_subpage_has_a_true_parent_back_route():
    release = code('release_center_panel.py')
    assert 'for index in range(self.tabs.count()):' in release
    assert "if index == self.home_tab_index:" in release
    assert "back.clicked.connect(lambda checked=False, page=index: self._return_to_parent(page))" in release
    assert 'self._release_return_stack.append(current)' in release
    assert 'self._release_return_stack.pop()' in release
    assert 'self._release_return_stack.clear()' in release
    assert 'return self.publications_index' in release
    assert 'return self.management_index' in release
    assert 'return self.home_tab_index' in release


def test_applications_have_a_return_to_release_home():
    projects = code('recovery_panel.py')
    assert 'self.projects_back_button.clicked.connect(self.host._open_release_center)' in projects
    assert 'home_button.clicked.connect(self.host._open_dashboard)' in projects


def test_release_pages_disable_pagewide_horizontal_scrolling_without_disabling_table_scrolling():
    release = code('release_center_panel.py')
    projects = code('recovery_panel.py')
    assert 'def _install_release_responsive_viewports(self):' in release
    assert 'scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)' in release
    assert 'content.layout().setSizeConstraint(QLayout.SetDefaultConstraint)' in release
    assert 'scroll.viewport().installEventFilter(self)' in release
    assert 'table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)' in release
    assert 'self.project_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)' in projects
    assert 'self.projects.setTextElideMode(Qt.ElideRight)' in projects


def test_verified_jobs_use_coherent_responsive_actions_but_original_handlers():
    release = code('release_center_panel.py')
    action = code('action_layout.py')
    assert 'self.verified_job_action_grid = QGridLayout()' in release
    assert 'self.verified_job_lookup_grid = job_controls' in release
    assert "columns = 2 if width >= 620 else 1" in release
    assert "button.setObjectName('releaseResponsiveAction')" in release
    assert "'releaseResponsiveAction'" in action
    for command in ('resume', 'draft', 'verify', 'publish'):
        assert f"self._run_existing_release_action('{command}')" in release
    assert "'publish': self.host._publish_release_job" in release


def test_projects_selection_survives_refresh_and_stays_linked_to_details():
    projects = code('recovery_panel.py')
    assert 'self._displayed_project_ids = []' in projects
    assert "self._displayed_project_ids.append(p['id'])" in projects
    assert 'self.projects.setCurrentRow(index)' in projects
    assert 'self.projects.scrollToItem(self.projects.item(index))' in projects
    assert 'self._project_selection_changed' in projects
    assert 'self.remove_project_button.clicked.connect(self.remove)' in projects


def test_source_preview_hides_unselected_empty_placeholder():
    release = code('release_center_panel.py')
    assert 'self.source_release_detected.hide()  # No empty placeholder before source inspection.' in release
    assert "self.source_release_detected.setText('Proje bilgileri okunuyor…')" in release
    assert 'self.source_release_detected.show()' in release
