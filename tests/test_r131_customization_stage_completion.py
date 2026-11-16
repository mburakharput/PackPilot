"""r131: stage 3 is a successful confirmed customization, not a test result."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGES = (ROOT / 'expert_stage_layout.py').read_text(encoding='utf-8')
PANEL = (ROOT / 'package_customization_panel.py').read_text(encoding='utf-8')


def test_customization_is_stage_three_and_test_center_is_stage_four():
    assert 'if step_no == 3:' in STAGES
    assert "verified = getattr(host, '_expert_package_customization_verified', None)" in STAGES
    assert 'verified[0] == context' in STAGES
    assert 'verified[1] == current_values' in STAGES
    assert 'if step_no == 4 and tested is not None:' in STAGES
    assert 'if step_no == 3 and tested is not None:' not in STAGES


def test_only_successful_validation_sets_completion_evidence():
    assert 'host._expert_package_customization_verified = None' in PANEL
    assert 'if problems:' in PANEL
    anchor = PANEL.index('host._expert_package_customization_verified = (')
    assert PANEL.rfind('        else:', 0, anchor) > PANEL.index('if problems:')
    assert 'host._expert_profile_context(), dict(read_values())' in PANEL
    assert 'refresh_context(host)' in PANEL


def test_changed_form_fields_refresh_stage_evidence():
    assert 'widget.currentIndexChanged.connect(lambda _index: refresh_context(host))' in PANEL
    assert 'widget.textChanged.connect(lambda _value: refresh_context(host))' in PANEL
