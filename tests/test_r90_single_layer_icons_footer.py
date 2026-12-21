from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def test_application_rows_have_one_paint_layer():
    recovery = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    qss = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    assert 'class _ApplicationListDelegate(QStyledItemDelegate)' in recovery
    assert 'def paint(self, painter, option, index):' in recovery
    assert '        return\n' in recovery.split('class _ApplicationListDelegate', 1)[1].split('class RecoveryPanel', 1)[0]
    assert "row.setProperty('selected', False)" in recovery
    assert "row_widget.setProperty('selected', item is current and selected)" in recovery
    assert "selected = bool(selected_id)" in recovery
    assert "if item is None or not item.data(Qt.UserRole):" in recovery
    assert 'QWidget#registeredApplicationRow[selected="true"]' in qss
    assert 'QListWidget#registeredApplicationsList::item:selected {{ background: transparent; border: none;' in qss
    assert 'setItemDelegate(FocuslessApplicationDelegate' not in recovery


def test_dashboard_icons_match_sidebar_routes():
    home = (ROOT / 'src/ui/home_dashboard.py').read_text(encoding='utf-8')
    assert "('automatic', 'manual', 'release-center')" in home
    assert "('release-center', 'test-center', 'history', 'release-center')" in home
    assert "('Test Merkezi', 'test-center'" in home
    assert "('Uygulamalarım', 'release-center'" in home


def test_compact_update_footer_has_safe_check_and_success_tick():
    main = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_navigation_workspace.py')
    )
    assert "self.sidebar_update_button = QPushButton('')" in main
    assert 'self.sidebar_update_button.setFixedSize(30, 30)' in main
    assert "self.sidebar_update_button.clicked.connect(self._check_updates_from_sidebar)" in main
    assert "button.setText('✓')" in main
    assert "panel.check()  # Signed check only; never stage/install implicitly." in main
    assert "update_layout.addWidget(self.sidebar_update_button)" not in main
