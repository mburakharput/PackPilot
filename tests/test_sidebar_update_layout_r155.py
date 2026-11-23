"""Static contracts for the small sidebar update card (no Qt runtime needed)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_update_card_has_separate_sized_rows():
    source = (ROOT / 'main_navigation_workspace.py').read_text(encoding='utf-8')
    assert 'update_layout.setSpacing(7)' in source
    assert 'self.sidebar_update_status.setMinimumHeight(18)' in source
    assert 'self.sidebar_update_action.setMinimumHeight(36)' in source
    assert 'self.sidebar_update_action.setMaximumHeight(36)' in source
    assert 'self.sidebar_update_action.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)' in source
    assert 'self.sidebar_update_button.clicked.connect(self._check_updates_from_sidebar)' in source


def test_card_qss_uses_scoped_action_style_and_available_state():
    qss = (ROOT / 'theme_stylesheet.py').read_text(encoding='utf-8')
    main = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'QPushButton#sidebarUpdateAction {{' in qss
    assert 'QLabel#sidebarUpdateStatus[updateAvailable="true"]' in qss
    assert "self.sidebar_update_status.setProperty('updateAvailable', bool(available))" in main
    assert "button.setText('!')" not in main
    assert 'panel.check()  # Signed check only; never stage/install implicitly.' in main
    assert 'panel.install()  # Re-verification and explicit confirmation live in updater.' in main
