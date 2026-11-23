"""Release Center r72 visual and navigation contract, without Qt."""
import ast
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def source(name):
    return (ROOT / name).read_text(encoding='utf-8')

def test_release_source_stays_within_center():
    text = source('release_center_panel.py')
    tree = ast.parse(text)
    assert "self.source_publish_index = self.tabs.addTab" in text
    assert "target == 'automatic'" not in text
    assert "self.host._set_usage_mode('automatic')" not in text
    assert 'self.host._start_automatic_stages(release=True,' in text
    # A verified GitHub draft may now be resumed explicitly. The source
    # upload flow must still never trigger final publication by itself.
    source_flow = text.split('    def _make_source_tab(', 1)[1]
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
