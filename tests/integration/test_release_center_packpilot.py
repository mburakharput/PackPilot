"""Release Center r72 visual and navigation contract, without Qt."""
from tests.helpers.paths import contract_anchor
import ast
from pathlib import Path
from ui_contract_sources import read_contract_module
ROOT = Path(__file__).resolve().parents[2]

def source(name):
    return read_contract_module(contract_anchor(__file__), name)

def test_release_source_stays_within_center():
    text = source('release_center_panel.py')
    tree = ast.parse(text)
    assert "self.source_publish_index = self.tabs.addTab" in text
    assert "target == 'automatic'" not in text
    assert "self.host._set_usage_mode('automatic')" not in text
    assert 'self.host._start_automatic_stages(release=True,' in text
    # A verified GitHub draft may now be resumed explicitly. The source
    # upload flow must still never trigger final publication by itself.
    source_flow = "\n".join(ast.get_source_segment(text, n) for n in ast.walk(tree)
                            if isinstance(n, ast.FunctionDef) and n.name != "_resume_selected_draft")
    assert "self.host._publish_release_job()" not in source_flow
    assert 'self.source_release_app' in text
    assert 'self.source_release_github' in text
    assert 'self.source_release_local' in text
    assert 'self.source_release_path' in text

def test_main_and_task_screens_match_expert_visual_hierarchy():
    text = source('release_center_panel.py')
    assert 'ReleaseNavigationCard' in text
    assert 'ExpertStageMark' in text
    assert "header.setObjectName('releaseTaskCompactHeader')" in text
    assert "back.clicked.connect(lambda checked=False, page=index: self._return_to_parent(page))" in text
    assert 'self.release_hint.hide()' in text

def test_brand_only_visible_identity_changes():
    assert "APP_NAME = 'PackPilot'" in source('visual_identity.py')
    # r88 approved dashboard: brand lives once in the permanent top bar.
    dashboard = source('home_dashboard.py')
    assert "QLabel('Çalışma özeti')" in dashboard
    assert "QLabel('PackPilot')" not in dashboard
    assert "self.setWindowTitle(f'{APP_NAME} {self._installed_version()} — Çalışma Alanı')" in source('main.py')
    assert "Path.home() / '.paketleme-merkezi.json'" in source('main.py')

def test_no_bypass_of_publish_security():
    text = source('release_center_panel.py')
    assert "'publish': self.host._publish_release_job" in text
    assert "self._open_existing_release_preparation()" in text
    assert "'import-package'" in source("main.py")
    assert 'self.verify_artifact_button.setEnabled(False)' in text
def test_qt_picker_path_reuses_only_the_inspected_windows_setup(monkeypatch):
    import os
    import pytest
    from unittest.mock import Mock
    from release_center_panel import ReleaseCenterPanel, QMessageBox
    if os.name != 'nt':
        pytest.skip('Windows path separators')
    panel = Mock()
    panel.host.thread = None
    panel.host._release_preparation_context = {}
    panel._artifact_active_path = r'C:\Packages\MediAsist.exe'
    panel._artifact_result = {'name': 'MediAsist.exe', 'sha256': 'a' * 64}
    warning = Mock()
    monkeypatch.setattr(QMessageBox, 'warning', warning)
    panel.artifact_path.text.return_value = 'C:/Packages/MediAsist.exe'
    ReleaseCenterPanel._open_existing_release_preparation(panel)
    panel.host._open_release_preparation.assert_called_once()
    assert panel.host._release_preparation_context['artifact'] == panel._artifact_active_path
    panel.artifact_path.text.return_value = 'C:/Other/MediAsist.exe'
    ReleaseCenterPanel._open_existing_release_preparation(panel)
    warning.assert_called_once()
    panel.host._open_release_preparation.assert_called_once()
