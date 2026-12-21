"""r243: the three UI sections must consume the same scoped read-only facts."""
from source_evidence_contract import GROUPS, evidence_contract, evidence_group
from source_intelligence_summary import shared_evidence_summary, shared_group_details


def snapshot():
    return {'execution_authorized': False, 'technology': 'Python', 'component_root': 'apps/a',
            'identity': {'name': 'A', 'version': '1.2'},
            'evidence': [{'field': 'name', 'value': 'A', 'source': 'apps/a/pyproject.toml',
                          'rule': 'explicit'}],
            'capabilities': {'groups': {
                'dependencies': [{'field': 'package', 'value': 'pytest',
                                  'source': 'apps/a/pyproject.toml', 'rule': 'declared'}],
                'installer': [{'field': 'tool', 'value': 'Inno Setup',
                               'source': 'apps/a/setup.iss'}]}},
            'conflicts': []}


def test_twelve_groups_and_no_action_authority():
    contract = evidence_contract(snapshot(), context=('app', 'computer', 'A'), component='apps/a')
    assert tuple(contract['groups']) == GROUPS
    assert contract['execution_authorized'] is False
    assert contract['status'] == 'untrusted_static_preview'
    assert contract['component'] == 'apps/a'
    assert contract['identity']['version'] == '1.2'
    assert contract['group_counts']['dependencies'] == 1
    assert contract['group_counts']['rules'] == 2
    assert '3/12' in shared_evidence_summary(contract) or '4/12' in shared_evidence_summary(contract)
    assert 'yayın onayı değildir' in shared_evidence_summary(contract)
    assert len(shared_group_details(contract).splitlines()) == 13


def test_group_return_isolation():
    contract = evidence_contract(snapshot())
    selected = evidence_group(contract, 'dependencies')
    selected[0]['value'] = 'tampered'
    assert evidence_group(contract, 'dependencies')[0]['value'] == 'pytest'
    assert evidence_group(contract, 'invalid') == []


def test_reject_untrusted_or_malformed_payload():
    assert evidence_contract(None) is None
    assert evidence_contract({'execution_authorized': True, 'capabilities': {'groups': {}}}) is None
    assert evidence_contract({'execution_authorized': False, 'capabilities': {'groups': []}}) is None
    assert evidence_contract(snapshot(), component='../wrong') is None


def test_bound_and_safe_untrusted_text():
    source = snapshot()
    source['technology'] = 'P<y>\x00' + ('x' * 2000)
    source['capabilities']['groups']['dependencies'] = [
        {'field': 'package', 'value': 'x' * 1000, 'source': 'apps/a/<script>'} for _ in range(150)]
    contract = evidence_contract(source)
    assert len(contract['groups']['dependencies']) == 120
    assert len(contract['groups']['dependencies'][0]['value']) == 512
    assert len(contract['technology']) == 512


def test_ui_wiring_uses_shared_contract():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    expert = (root / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    release = (root / 'packpilot_core/ui/release_center_source_mixin.py').read_text(encoding='utf-8')
    automatic = (root / 'packpilot_core/ui/automatic_mode_mixin.py').read_text(encoding='utf-8')
    assert 'def current_source_information(self):' in expert
    assert 'current_source_information_group' in expert
    assert 'self.current_source_information()' in expert and 'shared_evidence_summary(' in expert
    assert 'self.host.current_source_information()' in release and 'shared_group_details(information)' in release
    assert 'self.current_source_information()' in automatic and 'shared_group_details(information)' in automatic
