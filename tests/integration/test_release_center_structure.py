"""Non-Qt structure tests for the revised release-center integration.

Behavioral Qt testing is required on a Windows workstation with PySide6.
"""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_ui_contract

import ast
from pathlib import Path
from ui_contract_sources import read_contract_module

ROOT = Path(__file__).resolve().parents[2]


def source(name):
    return read_contract_module(contract_anchor(__file__), name)


def test_release_center_retains_all_existing_pages_and_adds_task_chooser():
    content = source('release_center_panel.py')
    ast.parse(content)
    assert "self.home_tab_index = self.tabs.addTab" in content
    assert 'self.repository_import_index = self.tabs.addTab' in content
    for label in ('Paket Yayını', 'Kaynaktan paket hazırla', 'İmzalı Paketten Devam',
                  'GitHub Taslakları', 'Kaynak Gönderimi', 'GitHub Projesi Tanıt'):
        assert label in content
    assert 'self.tabs.setCurrentIndex(self.home_tab_index)' in content


def test_artifact_hash_off_ui_and_evidence_gate_reused():
    tree = ast.parse(source('release_center_panel.py'))
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    assert 'ArtifactInspectionWorker' in classes
    ui = {node.name: node for owner in classes.values() if owner.name.startswith('ReleaseCenter') for node in owner.body if isinstance(node, ast.FunctionDef)}
    assert {'_inspect_artifact', '_artifact_inspected', '_verify_artifact_evidence'} <= ui.keys()
    assert not any(isinstance(node, (ast.For, ast.While)) for node in ast.walk(ui['_inspect_artifact']))
    code = source('release_center_panel.py')
    assert "self._open_existing_release_preparation()" in code
    assert "'import-package'" in source("main.py")
    assert "'--approve-draft'" not in code  # No publishing from the inspection button.
    assert "self.verify_artifact_button.setEnabled(False)" in code
    assert 'self.verify_artifact_button.setEnabled(is_setup)' in code


def test_navigation_and_button_sizing_explicitly_support_release_cards():
    main = read_ui_contract(ROOT)
    assert "route == 'publish-home'" in main
    assert "self.release_center_panel.tabs.tabBar().hide()" in main
    assert "'_artifact_worker'" in source('qt_close_state.py')
    assert "'releaseTaskCard', 'releaseReturnButton'" in source('action_layout.py')
    assert 'QPushButton#releaseTaskCard' in main
