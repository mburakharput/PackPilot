from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

SOURCE = read_window_sources(contract_anchor(__file__))
PRECHECK = (Path(__file__).resolve().parents[2] / 'src/ui/precheck_panel_actions.py').read_text(encoding='utf-8')
QSS = (Path(__file__).resolve().parents[2] / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')


def test_precheck_tools_button_opens_tools_tab():
    assert 'settings.clicked.connect(self._open_required_tools_settings)' in PRECHECK
    section = SOURCE.split('def _open_required_tools_settings(self):', 1)[1].split('def _save_settings_publisher(', 1)[0]
    assert 'self._open_settings()' in section
    assert 'if self.stage_stack.currentWidget() is self.settings_page:' in section
    assert 'self.settings_tabs.setCurrentWidget(self.tools_tab)' in section


def test_active_stage_is_visibly_highlighted_in_both_themes():
    assert 'QPushButton#stageHeader:checked' in QSS
    style = QSS.split('QPushButton#stageHeader:checked {{', 1)[1].split('}}', 1)[0]
    assert 'background:' in style and '{accent}' in style
    assert 'border-left: 5px' in style
    assert 'font-weight: 700' in style


def test_navigation_keeps_exclusive_checked_state():
    assert 'button.setChecked(position == index)' in SOURCE
