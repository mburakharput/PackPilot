"""Source ZIP version is not rewritten by a previously saved release target."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = read_window_sources(contract_anchor(__file__))
PROFILE = (ROOT / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf8')
STAGES = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf8')

def test_inspection_keeps_unchanged_source_profile():
    assert 'self._expert_source_detected_profile = dict(detected)' in PROFILE
    assert 'self._expert_source_detected_profile = {}' in PROFILE
    from expert_profile_state import inspected_profile
    facts, values = inspected_profile({'name':'Source','version':'1.0'},
                                      ('app','computer','/src'), {},
                                      {'name':'Saved', 'version':'2.0'})
    assert facts['version'] == values['version'] == '1.0'
    assert values['name'] == 'Saved'

def test_source_summary_uses_immutable_inspection():
    assert "detected = getattr(self, '_expert_source_detected_profile', {}) if valid else {}" in MAIN
    assert "source_discovered = getattr(host, '_expert_source_detected_profile', {})" in STAGES
    assert 'version = display_version(source_discovered, pending=pending, error=error)' in STAGES
    assert 'visible_profile = dict(source_discovered)' in STAGES

def test_source_label_and_package_target_are_independent():
    from source_identity_version import display_version
    original = {'version': '0.4.0-rc1', 'name': 'Kapcatch'}
    chosen_target = {'version': '1.0.0', 'name': 'Kapcatch'}
    assert display_version(original) == '0.4.0-rc1'
    assert display_version(original) != chosen_target['version']
