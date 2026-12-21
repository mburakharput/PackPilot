"""r131: stage 3 is a successful confirmed customization, not a test result."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGES = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
PANEL = (ROOT / 'src/ui/package_customization_panel.py').read_text(encoding='utf-8')


def test_customization_is_stage_three_and_test_center_is_stage_four():
    # The eight-stage bar now derives completion from source-bound evidence,
    # not from legacy numbered conditions hardcoded in the widget.
    gate = (ROOT / 'src/packaging/expert_stage_gate.py').read_text(encoding='utf-8')
    from expert_stage_gate import ORDER
    from core_workflow_evidence import ROUTES
    assert ORDER is ROUTES
    assert ORDER[:4] == ('expert-source', 'expert-config', 'expert-customize', 'expert-test')
    assert "verified = getattr(host, '_expert_package_customization_verified', None)" in gate
    assert 'verified[0] == context' in gate
    assert 'verified[1] == host.package_customization_read()' in gate
    assert 'tested = bool(customization and bound_test_state(' in gate
    assert 'stage_evidence = expert_evidence(host)' in STAGES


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
