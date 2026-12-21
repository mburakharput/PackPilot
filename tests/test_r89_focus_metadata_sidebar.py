from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_application_list_preserves_selection_without_native_focus_artifact():
    code = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    style = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    assert 'class _ApplicationListDelegate(QStyledItemDelegate):' in code
    delegate = code.split('class _ApplicationListDelegate', 1)[1].split('class RecoveryPanel', 1)[0]
    assert 'def paint(self, painter, option, index):' in delegate
    assert '        return' in delegate
    assert 'self.projects.setItemDelegate(_ApplicationListDelegate(self.projects))' in code
    assert 'self.projects.setItemWidget(item, self._project_row(p, icon))' in code
    assert "row_widget.setProperty('selected', item is current and selected)" in code
    assert 'QWidget#registeredApplicationRow[selected="true"]' in style


def test_metadata_wraps_full_values_without_elision():
    code = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert 'value.setWordWrap(True)' in code
    assert 'fact_label.setText(readable)' in code
    assert r"fact_text.replace('/', '/\u200b')" in code
    assert 'fact_label.setToolTip(fact_text)' in code
    assert 'elidedText(\n                    fact_text' not in code


def test_sidebar_update_keeps_safe_handler_and_compact_status():
    code = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_navigation_workspace.py')
    )
    assert 'self.sidebar_update_indicator = self.sidebar_update_button' in code
    assert 'self.sidebar_update_button.setFixedSize(30, 30)' in code
    assert "button.setText('✓')" in code
    assert 'self.sidebar_update_button.clicked.connect(self._check_updates_from_sidebar)' in code
    assert 'panel.check()  # Signed check only; never stage/install implicitly.' in code
    assert "self.sidebar_update_status.setText(label)" in code
    assert "self.sidebar_update_status.setToolTip(summary)" in code
    assert "self.sidebar_update_action.clicked.connect(self._sidebar_update_next_step)" in code
    assert "self._navigation_activate_route('settings-update')" not in code.split("def _check_updates_from_sidebar(self):", 1)[1].split("def _sidebar_update_next_step(self):", 1)[0]
    assert "button.setToolTip(summary +" in code
