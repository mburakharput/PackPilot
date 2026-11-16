"""Approved r88 sketches: visual-only enhancements must preserve existing routes."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / name).read_text(encoding='utf-8')


def test_automatic_form_aligns_source_controls_without_changing_handlers():
    text = source('main.py')
    home = text.split('    def _build_automatic_home(self):', 1)[1].split('    def _refresh_automatic_home(self):', 1)[0]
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


def test_release_quick_tabs_use_original_four_destinations():
    text = source('release_center_panel.py')
    tree = ast.parse(text)
    panel = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                 and node.name == 'ReleaseCenterPanel')
    build = next(node for node in panel.body if isinstance(node, ast.FunctionDef)
                 and node.name == '_make_home_tab')
    body = ast.get_source_segment(text, build)
    assert "('Paket Yayını', 0), ('Kaynak Gönderimi', 7)" in body
    assert "('Sürümler / Taslaklar', 10), ('Uygulamalarım', 11)" in body
    assert 'self._open_release_task(target)' in body
    assert 'self.home_grid = grid' in body
    assert 'self.home_application.currentIndexChanged.connect(self._home_application_changed)' in body
    assert 'self.home_selection_summary' in body
    assert 'def _reflow_release_quick_tabs(self):' in text
    assert 'columns = 2 if self.width() < 750 else 4' in text
    assert 'self.release_center_panel.tabs.tabBar().hide()' in source('main.py')


def test_visual_styles_do_not_replace_publication_gates():
    theme = source('theme_stylesheet.py')
    for name in ('automaticSectionHeading', 'automaticPrimaryAction', 'releaseQuickTab',
                 'releaseSelectionSummary'):
        assert name in theme
    release = source('release_center_panel.py')
    assert "'publish': self.host._publish_release_job" in release
    assert 'self.verify_artifact_button.setEnabled(False)' in release
