"""r89 regressions: embedded list focus and compact brand/metadata surfaces."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def test_custom_application_delegate_removes_native_focus_only():
    source = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert 'class _ApplicationListDelegate(QStyledItemDelegate)' in source
    assert 'def paint(self, painter, option, index):' in source
    assert '        return' in source.split('class _ApplicationListDelegate', 1)[1].split('class RecoveryPanel', 1)[0]
    assert "row_widget.setProperty('selected', item is current and selected)" in source
    assert 'self.projects.setItemDelegate(_ApplicationListDelegate(self.projects))' in source
    assert 'self.projects.setItemWidget(item, self._project_row(p, icon))' in source


def test_sidebar_brand_mark_is_real_bundled_asset_and_updater_is_safe():
    source = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/ui/main_navigation_workspace.py')
    )
    assert (ROOT / 'assets' / 'packpilot-logo.png').is_file()
    assert "self.sidebar_brand_icon.setFixedSize(26, 26)" in source
    assert "self.sidebar_brand_name = QLabel('PackPilot')" in source
    assert 'self.sidebar_update_button.clicked.connect(self._check_updates_from_sidebar)' in source
    assert 'panel.check()  # Signed check only' in source


def test_fact_column_uses_responsive_width_and_soft_breaks():
    source = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert 'facts_panel.setMaximumWidth(430)' in source
    assert 'value.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)' in source
    assert "fact_text.replace('/', '/\\u200b')" in source
    assert 'fact_label.setToolTip(fact_text)' in source
