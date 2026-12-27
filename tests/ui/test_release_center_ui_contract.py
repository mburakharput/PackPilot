"""Non-Qt regression guard for release chooser usability and registry sync."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_ui_contract

import ast
from pathlib import Path
from ui_contract_sources import read_contract_module

ROOT = Path(__file__).resolve().parents[2]


def source(name):
    return read_contract_module(contract_anchor(__file__), name)


def method(name):
    tree = ast.parse(source('release_center_panel.py'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ReleaseCenterPanel')
    return next(n for n in [v for owner in tree.body if isinstance(owner, ast.ClassDef) and owner.name.startswith("ReleaseCenter") for v in owner.body] if isinstance(n, ast.FunctionDef) and n.name == name)


def test_release_selector_uses_the_same_active_catalog_as_automatic_and_expert():
    code = ast.get_source_segment(source('release_center_panel.py'), method('_sync_home_application'))
    assert "getattr(self.host, 'project_meta'" in code
    assert 'BUILTIN_APPLICATIONS' not in code
    assert 'BUILTIN_CATEGORIES' not in code
    assert "combo.addItem(icon, f'{repository}" not in code
    assert 'self.home_application.findData' not in code  # use local combo variable
    assert 'combo.findData(previous)' in code
    assert 'combo.addItem(app_icon, name, identity)' in code


def test_explicit_builtin_activation_only_not_arbitrary_custom_slug():
    code = ast.get_source_segment(source('release_center_panel.py'), method('_home_application_changed'))
    assert 'if app not in BUILTIN_APPLICATIONS.values():' not in code
    assert 'self.host.set_saved_profile(app, True)' not in code
    assert 'self.host._load_project_choices()' not in code
    assert 'self.host.selected_application_id() != app' in code


def test_combo_is_compact_and_limits_popup():
    code = ast.get_source_segment(source('release_center_panel.py'), method('_make_home_tab'))
    for statement in ('setMaximumWidth(520)', 'setFixedHeight(44)', 'setMaxVisibleItems(7)',
                      'view.setMaximumHeight(7 * 38)', 'setTextElideMode(Qt.ElideRight)'):
        assert statement in code


def test_release_card_title_and_wrappable_details_are_separate():
    code = ast.get_source_segment(source('release_center_panel.py'), method('_make_home_tab'))
    assert 'self._navigation_card(title, detail, icon, featured=False)' in code
    card = source('release_navigation_card.py')
    assert 'super().__init__(route, title, dark=dark, description=description' in card
    card = source('expert_chooser_card.py')
    assert 'label = QLabel(text)' in card
    assert 'label.setWordWrap(True)' in card
    assert 'QSizePolicy.Expanding, QSizePolicy.Fixed' in card
    assert 'grid.setColumnStretch(0, 1)' in code
    assert 'grid.setColumnStretch(1, 1)' in code


def test_window_release_mark_and_styles_match():
    main = read_ui_contract(ROOT)
    assert "self.setWindowTitle(f'{APP_NAME} {self._installed_version()} — Çalışma Alanı')" in main
    assert 'QFrame#releaseTaskPanel' in main
    assert 'QLabel#releaseTaskDescription' in main
    assert "self.release_center_panel.tabs.tabBar().hide()" in main


def test_publish_safety_unchanged():
    code = source('release_center_panel.py')
    assert "self._open_existing_release_preparation()" in code
    assert "'import-package'" in source("main.py")
    assert "'publish': self.host._publish_release_job" in code
    assert 'self.verify_artifact_button.setEnabled(False)' in code
