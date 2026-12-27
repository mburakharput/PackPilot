"""Approved clean Auto/Registered Applications screen, keeping original actions."""
from tests.helpers.paths import contract_anchor
from pathlib import Path
from ui_contract_sources import read_contract_module
ROOT = Path(__file__).resolve().parents[2]


def source(name):
    return read_contract_module(contract_anchor(__file__), name)


def test_automatic_selection_uses_two_columns_and_compact_fallback():
    code = source('main.py') + source('main_page_builders.py')
    assert 'self.automatic_selection_grid = automatic_selection' in code
    assert 'self._reflow_automatic_selectors(width)' in code
    # The active viewport width is used here (not the outer window width):
    # 800x600 leaves about 710 px for the paired selectors, so collapse only
    # when the viewport is narrower than the 640 px compact-layout threshold.
    assert 'compact = width < 640' in code
    for key in ('automatic_category_label', 'automatic_app_label'):
        assert f'self.{key}' in code
    assert 'self.automatic_version_input.setFixedHeight(44)' in code
    assert 'self.automatic_source_label = source_label' in code
    assert 'label = self.automatic_source_label' in code
    assert 'self.automatic_source_path.sourceDropped.connect(self._accept_automatic_local_source)' in code
    assert "button.clicked.connect(handler)" in code


def test_projects_page_keeps_real_callbacks_without_floating_job_widgets():
    code = source('recovery_panel.py')
    assert "self.job.hide()  # The Expert Source stage owns the visible job selector." in code
    assert "self.job_status.hide()  # Do not float over the Uygulamalarım header." in code
    assert "self.project_filter.setPlaceholderText('Uygulamalarda ara...')" in code
    assert 'self.projects.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)' in code
    assert 'self.remove_project_button.clicked.connect(self.remove)' in code
    assert 'edit_button.clicked.connect(self.edit)' in code
    assert 'self.repository_button.clicked.connect(self.open_repository_settings)' in code
    assert "selected = self.selected()" in code
    assert "save_project(self.registry, updated, replace=True)" in code
    route = code.split('def open_repository_settings(self):', 1)[1].split('def _sync_host_projects', 1)[0]
    assert route.index("selected.get('source_type') == 'local'") < route.index('panel._open_release_task(2)')
    assert "panel.mapping_app.findData(selected['id'])" in route
    assert 'self.projects.currentItemChanged.connect(self._project_selection_changed)' in code


def test_publishing_safety_handlers_remain_separate():
    code = source('release_center_panel.py')
    assert "'publish': self.host._publish_release_job" in code
    assert 'self.verify_artifact_button.setEnabled(False)' in code
    assert 'self.verify_artifact_button.setEnabled(is_setup)' in code
