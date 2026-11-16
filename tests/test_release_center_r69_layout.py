"""Source-level layout contracts; live Qt smoke tests are Windows-only."""
from ui_contract_sources import read_ui_contract

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source(filename):
    return (ROOT / filename).read_text('utf-8')


def test_four_primary_release_tasks_not_eight():
    tree = ast.parse(source('release_center_panel.py'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ReleaseCenterPanel')
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == '_make_home_tab')
    assignments = [node for node in ast.walk(method) if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'cards' for t in node.targets)]
    cards = ast.literal_eval(assignments[0].value)
    assert len(cards) == 4
    assert [entry[0] for entry in cards] == [
        'Hazır EXE Yayımla', 'Kaynaktan Yayımla',
        'Yayınlar ve Taslaklar', 'Uygulama ve Depo Yönetimi']
    assert [entry[2] for entry in cards] == [0, 7, 10, 11]  # r72: four internal routes


def test_nested_pages_preserve_existing_release_handlers():
    s = source('release_center_panel.py')
    assert 'self.publications_index = self.tabs.addTab' in s
    assert 'self.management_index = self.tabs.addTab' in s
    for name in ('_make_publications_hub', '_make_management_hub', '_make_new_tab',
                 '_verify_artifact_evidence', '_run_existing_release_action'):
        assert f'def {name}(' in s
    assert 'self.release_center_panel.tabs.tabBar().hide()' in source('main.py')


def test_redundant_global_release_subtabs_hidden_legacy_routes_maintained():
    s = read_ui_contract(ROOT)
    assert "self.section_navigation.setVisible(release_home or" in s
    from navigation_structure import NAVIGATION_GROUPS, group_for
    children = next(children for key, _, children in NAVIGATION_GROUPS if key == 'release-center')
    assert children == (('publish-home', 'İşlem Seçimi'),)
    assert group_for('publish-drafts') == group_for('publish-new') == 'release-center'


def test_release_requires_explicit_final_approval_and_evidence():
    s = source('release_center_panel.py')
    assert "self._open_existing_release_preparation()" in s
    assert "'import-package'" in source("main.py")
    assert "'publish': self.host._publish_release_job" in s
    assert 'self.verify_artifact_button.setEnabled(False)' in s
    assert 'self.verify_artifact_button.setEnabled(is_setup)' in s
