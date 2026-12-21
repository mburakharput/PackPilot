"""Keep the approved one-column advanced tools in Expert stages 1–7."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
STYLE = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')


def test_every_advanced_stage_uses_full_width_headers():
    assert "single_column=True" in STAGE
    assert 'grid.setColumnStretch(0, 1)' in STAGE
    assert 'grid.setAlignment(Qt.AlignTop)' in STAGE
    assert "frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)" in STAGE
    assert "header.setObjectName('expertAdvancedGroupHeader')" in STAGE
    assert "trigger.setObjectName('expertAdvancedGroupDisclosure')" in STAGE
    assert "description.setObjectName('expertAdvancedGroupDescription')" in STAGE


def test_seven_stage_groups_preserve_existing_actions_and_gate():
    for route in ('expert-config', 'expert-test', 'expert-build',
                  'expert-package', 'expert-sign', 'expert-release'):
        assert f"'{route}': (" in STAGE
    assert 'button.setParent(body)' in STAGE
    assert "final = legacy_content.findChild(QFrame, 'finalPublicationApproval')" in STAGE
    assert "trigger.toggled.connect" in STAGE
    assert "content.hide()" in STAGE


def test_dark_light_theme_defines_matching_advanced_styles():
    for selector in ('QFrame#expertAdvancedToolGroup',
                     'QWidget#expertAdvancedGroupHeader',
                     'QPushButton#expertAdvancedGroupDisclosure',
                     'QLabel#expertAdvancedGroupDescription'):
        assert selector in STYLE
    assert "other_description.setVisible(single_column and available >= 900)" in STAGE
