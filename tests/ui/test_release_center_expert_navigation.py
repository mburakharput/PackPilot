"""r71 release-task navigation should match Expert Mode without altering publish rules."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_ui_contract

import ast
from pathlib import Path
from ui_contract_sources import read_contract_module

ROOT = Path(__file__).resolve().parents[2]

def code(path):
    return read_contract_module(contract_anchor(__file__), path)

def test_tasks_and_nested_hubs_share_expert_card_visuals():
    s = code('release_center_panel.py')
    card = code('release_navigation_card.py')
    ast.parse(s)
    ast.parse(card)
    assert 'class ReleaseNavigationCard(ExpertChooserCard)' in card
    assert "super().__init__(route, title" in card
    assert "self._hub_card_grid(layout" in s
    assert "self._navigation_card(title, detail, icon, featured=False)" in s
    assert "card.clicked.connect(callback)" in s

def test_task_screens_have_expert_header_and_explicit_back():
    s = code('release_center_panel.py')
    assert 'def _install_return_navigation' in s
    assert "header.setObjectName('releaseTaskCompactHeader')" in s
    assert "heading.setObjectName('releaseTaskHeading')" in s
    assert "description.setObjectName('releaseTaskSubheading')" in s
    assert "back.clicked.connect(lambda checked=False, page=index: self._return_to_parent(page))" in s
    assert 'def _default_release_parent(self, page):' in s
    assert 'def _return_to_parent(self, page=None):' in s
    assert "self.application_context.hide()" in s
    main = read_ui_contract(ROOT)
    assert 'QFrame#releaseTaskCompactHeader' in main
    assert 'QLabel#releaseTaskHeading' in main

def test_app_change_cannot_navigate_out_of_release_center():
    main = read_ui_contract(ROOT)
    assert "getattr(self, 'release_center_panel', None), getattr(self, 'recovery_panel', None)" in main
    assert "# Changing the shared application selection must never navigate away" in main

def test_publish_checks_remain_active():
    s = code('release_center_panel.py')
    assert "self._open_existing_release_preparation()" in s
    assert "'import-package'" in code("main.py")
    assert "'publish': self.host._publish_release_job" in s
    assert "self.verify_artifact_button.setEnabled(False)" in s
