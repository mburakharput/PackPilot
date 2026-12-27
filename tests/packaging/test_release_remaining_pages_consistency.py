"""Non-Qt contracts for r88 Release Center subpage design refresh."""
from tests.helpers.paths import contract_anchor
from pathlib import Path
from ui_contract_sources import read_contract_module
import ast

ROOT = Path(__file__).resolve().parents[2]


def read(name):
    data = read_contract_module(contract_anchor(__file__), name)
    ast.parse(data)
    return data


def test_source_publish_retains_safe_callbacks_and_grows_fields():
    s = read('release_center_panel.py')
    for handler in ('_choose_source_publish_path', '_start_source_publish',
                    '_register_local_release_source', '_set_source_publish_mode'):
        assert f'def {handler}(' in s
    assert 'form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)' in s
    assert "'Kaynak ön kontrolü'" in s
    assert "'Kaynağı test et ve paketle'" in s
    assert 'self.host._start_automatic_stages(release=True,' in s


def test_source_pr_has_inline_folder_picker_and_no_unreviewed_upload():
    s = read('release_center_panel.py')
    assert 'self.source_action_grid = controls' in s
    assert 'self._reflow_source_actions()' in s
    assert "self.source_action_buttons = (download, inspect, upload)" in s
    assert "self.source_folder_choose_button.clicked.connect(self._choose_source_upload_path)" in s
    assert "upload.clicked.connect(lambda: self._source_action(True))" in s
    assert 'self.host._local_to_github_pr(upload, source=source,' in s
    assert 'taslak PR olarak gönderilebilir' in s
    assert 'Ön inceleme ve açık kullanıcı onayı zorunludur' in s


def test_versions_keep_three_real_modes_and_read_only_theming():
    s = read('release_center_panel.py')
    assert "self._style_release_versions_table(self.versions_table)" in s
    assert "self._style_release_versions_table(table)" in s
    assert 'table.setSelectionBehavior(QAbstractItemView.SelectRows)' in s
    # The current version filter is a pure helper shared by all three views.
    policy = read('release_center_version_views.py')
    assert 'filtered_versions(self._version_records, mode)' in s
    assert 'def filtered_versions(' in policy
    assert "record['draft']" in policy
    assert 'worker = VersionListWorker(app, self)' in s


def test_projects_crud_and_navigation_are_intact():
    s = read('recovery_panel.py')
    for callback in ('self.edit', 'self.remove', 'self.open_repository_settings',
                     'self.add_from_github', 'self.add_local'):
        assert callback in s
    assert 'self.project_action_buttons = [edit_button, self.repository_button, refresh_button, self.remove_project_button]' in s
    # Custom row widgets own their background and selection border.
    # Alternating native item backgrounds would reintroduce white edge artifacts.
    assert "self.projects.setAlternatingRowColors(False)" in s
    assert "self.projects.setItemDelegate(_ApplicationListDelegate(self.projects))" in s
    assert "self.projects.currentItemChanged.connect(self._project_selection_changed)" in s
    assert "row_widget.setProperty('selected', item is current and selected)" in s
    theme = read('theme_stylesheet.py')
    assert "QListWidget#registeredApplicationsList::item:selected {{ background: transparent; border: none; outline: none; }}" in theme
    assert 'QWidget#registeredApplicationRow[selected="true"]' in theme
    assert "self.selected_project_hint.setObjectName('registeredSourceRefreshStatus')" in s


def test_release_security_and_theme_preserved():
    s = read('release_center_panel.py')
    theme = read('theme_stylesheet.py')
    assert "'publish': self.host._publish_release_job" in s
    assert 'self.verify_artifact_button.setEnabled(False)' in s
    assert "'releaseVersionsTable'" in s
    for selector in ('releaseSectionPanel', 'releaseVersionsTable', 'registeredApplicationsList'):
        assert selector in theme
    assert 'selection-background-color: {accent}' in theme
