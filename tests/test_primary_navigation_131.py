"""Persistent primary navigation: source-level regression, no Qt dependency."""
from pathlib import Path
import ast

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def _method(name):
    tree = ast.parse(SOURCE)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'MainWindow')
    node = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
    return ast.get_source_segment(SOURCE, node)


def test_main_navigation_always_visible_when_switching_modes():
    mode = _method('_set_usage_mode')
    assert 'self._update_primary_navigation_layout()' in mode
    assert 'self._update_workflow_visibility()' in mode


def test_navigation_buttons_have_live_callbacks():
    for name in ('Projeden paket hazırla', 'Projelerim', 'Otomatik Mod', 'Manuel Mod',
                 'İşlem Geçmişi', 'Windows Test Merkezi', 'Ayarlar'):
        assert repr(name) in SOURCE
    assert 'nav_button.clicked.connect(handler)' in SOURCE
    assert 'workspace.addWidget(self.primary_navigation, 0)' in SOURCE


def test_workflow_does_not_hide_primary_menu():
    assert 'self._update_primary_navigation_layout()' in _method('_launch')
    assert 'self._update_primary_navigation_layout()' in _method('_return_to_automatic_home')


def test_journal_layout_does_not_pass_unsupported_alignment_argument():
    assert 'journal_body.addLayout(log_footer, 0)' in SOURCE
    assert 'journal_body.addLayout(log_footer, 0, Qt.AlignBottom)' not in SOURCE


def test_settings_uses_embedded_page_and_primary_menu():
    assert "self._mark_primary_navigation('settings')" in _method('_open_settings')
