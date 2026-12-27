"""Approved r88 sketches: visual-only enhancements must preserve existing routes."""
from tests.helpers.paths import contract_anchor
import ast
from pathlib import Path
from ui_contract_sources import read_contract_module

ROOT = Path(__file__).resolve().parents[2]


def source(name):
    return read_contract_module(contract_anchor(__file__), name)


def test_automatic_form_aligns_source_controls_without_changing_handlers():
    text = source('main.py')
    layout = source('main_page_builders.py')
    tree = ast.parse(layout)
    method = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                  and node.name == '_build_automatic_home')
    home = ast.get_source_segment(layout, method)
    assert "source_heading = QLabel('Kaynak seçimi')" in home
    for control in ('automatic_github_source_button', 'automatic_local_source_button',
                    'automatic_source_browse', 'automatic_source_path'):
        assert f'self.{control}.setFixedHeight(44)' in home
    assert 'self.automatic_source_browse.clicked.connect(self._choose_unified_local_source)' in home
    assert 'self._reflow_automatic_selectors(width)' in text
    assert 'selector_width = max(180, min(520,' in text
    assert 'self.automatic_source_path.sourceDropped.connect(self._accept_automatic_local_source)' in home
    assert "button.setObjectName('automaticPrimaryAction')" in home
    assert 'button.clicked.connect(handler)' in home
    assert 'button.setVisible(title == \'Yeni sürüm hazırla\')' in home


def test_release_home_has_direct_actions():
    text = source('release_center_panel.py')
    tree = ast.parse(text)
    panel = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                 and node.name == 'ReleaseCenterTabsMixin')
    build = next(node for node in panel.body if isinstance(node, ast.FunctionDef)
                 and node.name == '_make_home_tab')
    body = ast.get_source_segment(text, build)
    assert "self.host._navigation_activate_route('publish-projects')" in body
    for target in ('0', '6', 'self.source_pr_management_index', '3'):
        assert f'self._open_release_task({target})' in body
    assert 'self.home_grid = grid' in body
    assert 'self.home_application.currentIndexChanged.connect(self._home_application_changed)' in body
    assert 'self.home_selection_summary' in body
    assert 'release_quick_buttons' not in text
    assert 'self.release_center_panel.tabs.tabBar().hide()' in source('main.py')


def test_visual_styles_do_not_replace_publication_gates():
    theme = source('theme_stylesheet.py')
    for name in ('automaticSectionHeading', 'automaticPrimaryAction', 'releaseQuickTab',
                 'releaseSelectionSummary'):
        assert name in theme
    release = source('release_center_panel.py')
    assert "'publish': self.host._publish_release_job" in release
    assert 'self.verify_artifact_button.setEnabled(False)' in release
