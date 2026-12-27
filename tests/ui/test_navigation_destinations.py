"""Unified six-entry navigation regression (source-level, no Qt required)."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import ast
from navigation_structure import NAVIGATION_GROUPS, group_for

ROOT = Path(__file__).resolve().parents[2]
MAIN_SOURCE = read_window_sources(contract_anchor(__file__))
WORKSPACE_SOURCE = (ROOT / 'src/ui/main_navigation_workspace.py').read_text(encoding='utf-8')
SOURCE = MAIN_SOURCE + '\n' + WORKSPACE_SOURCE + '\n' + (ROOT / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8')
NAV_SOURCE = (Path(__file__).resolve().parents[2] / 'src/packaging/navigation_controller.py').read_text(encoding='utf-8')


def _method(name):
    file_source = (NAV_SOURCE if name.startswith('_navigation_') else
                   (ROOT / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8') if name == '_launch' else
                   MAIN_SOURCE)
    tree = ast.parse(file_source)
    cls_name = 'NavigationControllerMixin' if name.startswith('_navigation_') else 'MainWindow'
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls_name)
    node = next((n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name), None)
    if node is None:
        node = next((n for c in tree.body if isinstance(c, ast.ClassDef) and c.name.endswith('Mixin')
                     for n in c.body if isinstance(n, ast.FunctionDef) and n.name == name), None)
    if node is None and name == '_launch':
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'start_operation')
    return ast.get_source_segment(file_source, node)


def test_six_main_destinations_keep_real_callbacks():
    assert [key for key, _, _ in NAVIGATION_GROUPS] == [
        'home', 'automatic', 'manual', 'test-center', 'release-center', 'history', 'settings']
    for label in ('Ana Sayfa', 'Otomatik Mod', 'Uzman Modu', 'Yayın Merkezi', 'İşlem Geçmişi', 'Ayarlar'):
        assert label in [caption for _, caption, _ in NAVIGATION_GROUPS]
    assert 'nav_button.clicked.connect(lambda checked=False, k=key: self._navigation_activate_primary(k))' in SOURCE
    assert 'workspace.addWidget(self.primary_navigation, 0)' in SOURCE


def test_all_secondary_entries_use_same_horizontal_tab_navigation():
    assert 'self.section_tabs_scroll = QScrollArea()' in SOURCE
    assert "button.setObjectName('sectionTabButton')" in NAV_SOURCE
    assert "button.setProperty('navigationOnly', True)" in NAV_SOURCE
    assert 'self._navigation_activate_route(r)' in NAV_SOURCE
    assert not any('nested_layout.addWidget' in SOURCE for _ in [0])
    assert group_for('expert-release') == 'manual'
    assert group_for('publish-jobs') == 'release-center'


def test_workflow_retains_primary_menu_and_journal():
    assert 'self._update_primary_navigation_layout()' in (ROOT / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    assert 'self._update_primary_navigation_layout()' in _method('_return_to_automatic_home')
    assert 'compact_footer.addLayout(log_footer, 0)' in SOURCE


def test_settings_stays_embedded_with_navigation_guard():
    assert "self._mark_primary_navigation('settings')" in _method('_open_settings')
    assert '_settings_form_values()' in _method('_navigation_can_leave')
    assert 'self._navigation_can_leave(group_for(route))' in _method('_navigation_activate_route')
