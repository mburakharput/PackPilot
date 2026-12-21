"""Acceptance contract: all seven expert stages share the approved stage-1 layout.

These source-level checks run without PySide6; the real Windows visual review remains separate.
"""
from ui_contract_sources import read_ui_contract

from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
CODE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = read_ui_contract(Path(__file__).resolve().parents[1])


def test_all_seven_stages_receive_compact_common_header_and_progress():
    assert 'ExpertStageMark(route, 44,' in CODE
    assert "return_to_stages = QPushButton('Aşama seçimine dön')" in CODE
    assert 'dot.setFixedSize(42, 42)' in CODE
    assert "dot.setIcon(QIcon())" in CODE
    assert "progress_divider.setObjectName('expertSourceProgressDivider')" in CODE
    assert 'description.setWordWrap(False)' in CODE
    assert 'outer.setSpacing(8)' in CODE


def test_every_stage_has_status_identity_and_compact_fields():
    assert "content.addWidget(status_heading)" in CODE
    assert "identity_separator.setFixedWidth(2)" in CODE
    assert "identity_separator.setFixedHeight(44)" in CODE
    assert "source_title.setObjectName('expertSourceStatusTitle')" in CODE
    assert "areas_heading = QLabel('BU AŞAMANIN ALANLARI')" in CODE
    assert 'context_form.setVerticalSpacing(12)' in CODE
    assert 'value.setFixedSize(520, 44)' in CODE
    assert 'caption.setFixedWidth(240)' in CODE
    for route in ('expert-config','expert-test','expert-build','expert-package','expert-sign','expert-release'):
        assert "'" + route + "': (" in CODE


def test_actions_keep_existing_handlers_and_share_button_dimensions():
    assert 'first.setParent(host.stage_panels[index][1])' in CODE
    assert 'action_row.addWidget(toggle)' in CODE
    assert 'toggle.setFixedSize(320, 44)' in CODE
    assert 'button.setFixedSize(320, 44)' in CODE
    assert "button.setObjectName('expertSourceNext')" in CODE
    assert 'button.setFixedSize(192, 44)' in CODE
    assert 'host.release_publish_button' in CODE
    assert 'host._start_expert_stage_package' in CODE
    assert 'host._release_session' in CODE


def test_common_styles_and_syntax():
    ast.parse(CODE)
    ast.parse(MAIN)
    assert 'QLabel#expertStageContextValue' in MAIN
    assert 'QPushButton#expertSourceAdvancedInline' in MAIN
