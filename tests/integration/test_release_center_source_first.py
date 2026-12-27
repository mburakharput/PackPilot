"""r73: source-first release and concise chooser UI contract."""
from tests.helpers.paths import contract_anchor
import ast
from pathlib import Path
from ui_contract_sources import read_contract_module

BASE = Path(__file__).resolve().parents[2]
SRC = read_contract_module(contract_anchor(__file__), 'release_center_panel.py')
TREE = ast.parse(SRC)
CLASS = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'ReleaseCenterPanel')

def method(name):
    return next(n for n in [v for owner in TREE.body if isinstance(owner, ast.ClassDef) and owner.name.startswith("ReleaseCenter") for v in owner.body] if isinstance(n, ast.FunctionDef) and n.name == name)

def test_no_duplicate_heading_or_footer_on_chooser():
    home = ast.get_source_segment(SRC, method('_make_home_tab'))
    assert 'Ne yapmak istiyorsun?' not in home
    assert "('Paket Yayını'" in home
    assert 'outer.addLayout(grid)' in home
    assert 'self.release_hint.hide()' in SRC

def test_browse_does_not_require_app_identity():
    browser = ast.get_source_segment(SRC, method('_choose_source_publish_path'))
    assert '_choose_unified_local_source(independent=not bool(app))' in browser
    assert '_start_source_publish' not in browser
    assert 'Kaynak seçimi başarılı' not in browser

def test_source_preparation_uses_shared_setup_engine_without_publishing():
    prepare = ast.get_source_segment(SRC, method('_start_source_publish'))
    assert 'self.host._start_automatic_stages(release=True,' in prepare
    assert '_prepare_full_draft' not in prepare
    assert 'self.host._publish_release_job()' not in prepare

def test_source_fields_only_show_when_needed():
    screen = ast.get_source_segment(SRC, method('_make_source_publish_tab'))
    assert 'self.source_release_version.hide()' in screen
    assert 'self.source_release_app.hide()' in screen
    assert "QPushButton('Klasör / ZIP')" in screen
    assert "QPushButton('Kaynağı test et ve paketle')" in screen
    assert "QPushButton('Seç…')" in screen
