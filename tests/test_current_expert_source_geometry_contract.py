"""Current expert source geometry and stage identity contract.

Consolidates the r12, r15, r16, r17 and r22 source-only snapshots.
The Qt geometry/interaction suite independently checks runtime behavior.
"""
from pathlib import Path
import re

from ui_contract_sources import read_ui_contract

ROOT = Path(__file__).resolve().parents[1]
MAIN = read_ui_contract(ROOT)
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
IDENTITY = (ROOT / 'src/ui/visual_identity.py').read_text(encoding='utf-8')
ACTION = (ROOT / 'src/ui/action_layout.py').read_text(encoding='utf-8')
SOURCE_FORM = MAIN.split('expert_source_layout = QGridLayout(expert_source)', 1)[1].split(
    'self.expert_source_panel = expert_source', 1)[0]


def test_source_form_retains_approved_geometry():
    for fragment in (
    'expert_source_layout.setColumnMinimumWidth(0, 240)',
    'expert_source_layout.setColumnStretch(1, 0)',
    'expert_source_layout.setColumnStretch(2, 1)',
    'self.expert_app_selection.setFixedWidth(source_control_width)',
    'self.expert_source_repository.setFixedWidth(source_control_width)',
    'source_area.setFixedWidth(source_control_width)',
    'source_control_width = 520',
    'source_mode_width = 480',
    'self.expert_github_source_button.setFixedSize((source_mode_width - 8) // 2, 44)',
    'self.expert_local_source_button.setFixedSize((source_mode_width - 8) // 2, 44)',
    'choice_row.addStretch(1)',
    'expert_source_layout.setVerticalSpacing(12)',
    'self.expert_app_selection.setFixedHeight(44)',
    'self.expert_source_repository.setFixedHeight(44)',
    'self.expert_source_path.setFixedHeight(44)',
    'self.expert_source_path.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)',
    'choice_group.setFixedHeight(44)',
    'source_area.setFixedHeight(44)',
    'self.expert_github_source_button.setCheckable(True)',
    'self.expert_local_source_button.setCheckable(True)',
):
        assert fragment in SOURCE_FORM, fragment


def test_stage_navigation_and_status_controls():
    for fragment in (
    'content.setSpacing(12)',
    'dot.setFixedSize(42, 42)',
    "progress_divider.setObjectName('expertSourceProgressDivider')",
    'toggle.setFixedSize(320, 44)',
    'host._navigation_activate_route(r)',
    "source_title.setObjectName('expertSourceStatusTitle')",
    "status.setObjectName('expertSourceStatusDetail')",
    "button.setObjectName('expertSourceNext')",
    'dot.setIcon(QIcon())',
    "return_to_stages = QPushButton('Aşama seçimine dön')",
    'ExpertStageMark(route, 44,',
    'return_to_stages.setFixedSize(208, ACTION_HEIGHT)',
    'return_to_stages.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)',
    '_standardize_action_button(button)',
):
        assert fragment in STAGE, fragment


def test_progress_dots_survive_visual_identity_refresh():
    assert "if button.objectName() in ('expertStageProgressDot'," in IDENTITY
    assert 'button.setIcon(QIcon())' in IDENTITY


def test_stage_has_single_header_and_return_to_overview():
    for fragment in (
        'self.section_navigation.hide()  # expert page has its own complete heading',
        'self.section_navigation.show()  # restore overview',
        'heading.show()',
    ):
        assert fragment in MAIN


def test_source_button_and_progress_styles_remain_distinct():
    for fragment in (
        'QPushButton#expertSourcePrimaryAction {{ min-height: 44px; max-height: 44px;',
        'QPushButton#workflowModeButton:checked:enabled {{ background: {accent};',
        'QPushButton#workflowModeButton:!checked {{ background: {surface};',
        'QPushButton#expertStageProgressDot[currentStageDot="true"] {{ background: {accent};',
        'QPushButton#expertSourceNext',
    ):
        assert fragment in MAIN


def test_return_button_matches_common_action_height_without_padding_shift():
    assert re.search(r'ACTION_HEIGHT\s*=\s*44', ACTION)
    rule = re.search(r'QPushButton#expertSourceReturn \{\{([^}]+)', MAIN)
    assert rule is not None
    assert 'padding: 0px 14px;' in rule[1]
    assert 'min-height:' not in rule[1] and 'max-height:' not in rule[1]


def test_source_application_combo_has_real_520_by_44_frame():
    for token in (
        'app_choice_frame.setFixedSize(source_control_width, 44)',
        'self.expert_app_selection.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)',
        'app_choice_frame_layout.setContentsMargins(0, 0, 0, 0)',
        'app_choice_frame_layout.setSpacing(0)',
        'expert_source_layout.addWidget(app_choice_frame, 2, 1)',
        'choice_group.setFixedWidth(source_mode_width)',
    ):
        assert token in MAIN
    assert 'QComboBox#expertSourceApplicationChoice {{ min-width: 320px' not in MAIN


def test_qt_styles_do_not_override_fixed_combo_height():
    assert ('QComboBox#expertSourceApplicationChoice, QLineEdit#expertSourceRepository, '
            'QLineEdit#expertSourceDropField {{ padding-top: 0px; '
            'padding-bottom: 0px; min-height: 0px;') not in MAIN
    assert ('QComboBox#expertSourceApplicationChoice, QLineEdit#expertSourceRepository, '
            'QLineEdit#expertSourceDropField {{ padding-top: 0px; '
            'padding-bottom: 0px; }}') in MAIN


def test_source_actions_share_explicit_sizes_without_stylesheet_padding():
    assert 'host.go.setFixedSize(320, 44)' in STAGE
    assert 'toggle.removeEventFilter(toggle._caption_filter)' in STAGE
    rule = MAIN.split('QPushButton#expertSourceAdvancedInline {{', 1)[1].split('}}', 1)[0]
    assert 'padding: 0px' in rule and 'min-width: 320px' not in rule


def test_next_button_and_identity_divider_stay_compact():
    for token in (
        "button.setText('Sonraki aşama   →')",
        'button.setFixedSize(192, 44)',
        'identity_separator.setFixedWidth(2)',
        'identity_separator.setFixedHeight(44)',
        'identity_row.setSpacing(12)',
        'identity_row.addWidget(identity_separator)',
        'identity_row.addLayout(identity_text, 3)',
    ):
        assert token in STAGE
    assert "button.objectName() == 'expertSourceNext'" in IDENTITY
    assert 'padding: 0px' in MAIN.split('QPushButton#expertSourceNext {{', 1)[1].split('}}', 1)[0]
    assert 'QFrame#expertSourceIdentityDivider {{ background: #637A9A; border: none; }}' in MAIN
