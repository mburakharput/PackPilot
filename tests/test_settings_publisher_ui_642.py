from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
SRC = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_page_builders.py', 'src/ui/source_tool_controls.py')
)

def test_publisher_in_settings_not_source_form():
    assert "profile_heading('Windows Yayıncısı')" in SRC
    assert 'source_form.addWidget(self.source_advanced_toggle)' not in SRC
    assert 'source_form.addWidget(self.source_advanced_panel)' not in SRC
    assert 'self._save_owner_publisher_profile()' in SRC
    assert 'self._save_publisher_profile()' in SRC

def test_secondary_actions_are_readable_buttons():
    stage = (Path(__file__).resolve().parents[1] / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    action_layout = (Path(__file__).resolve().parents[1] / 'src/ui/action_layout.py').read_text(encoding='utf-8')
    identity = (Path(__file__).resolve().parents[1] / 'src/ui/visual_identity.py').read_text(encoding='utf-8')
    assert "toggle = QPushButton('Gelişmiş araçlar  ▾')" in stage
    assert 'advanced_widget.hide()' in stage
    assert 'button.setMinimumHeight(40)' not in stage
    assert 'def _standardize_action_button(button):' in action_layout
    assert 'button.setFixedSize(width, ACTION_HEIGHT)' in action_layout
    assert 'ACTION_HEIGHT = 44' in action_layout
    assert '_standardize_action_button(button)' in action_layout
    assert 'standardize_buttons(self)' in SRC
    assert 'standardize_buttons(window)' not in identity


def test_no_signing_or_release_change():
    assert "self.sign_button.clicked.connect(self._sign_package)" in SRC
    assert "self._save_config()" in SRC
