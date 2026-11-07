from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def test_recovery_is_embedded_not_dialog():
    panel = (ROOT / 'recovery_panel.py').read_text(encoding='utf-8')
    main = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'class RecoveryPanel(QWidget)' in panel
    assert 'self.stage_stack.addWidget(self.recovery_panel)' in main
    assert 'self.recovery_panel.show()' not in main
    assert 'self._select_stage(7)' in main


def test_actions_use_grouped_two_column_layout():
    panel = (ROOT / 'recovery_panel.py').read_text(encoding='utf-8')
    assert "grid.addWidget(button, i // 2, i % 2)" in panel
    assert "tabs.addTab(actions_tab, 'İşlem adımları')" in panel
    assert 'QGroupBox(group_title)' in panel


def test_management_page_remains_visible_for_extensions():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'if i >= 7:' in source
