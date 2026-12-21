from pathlib import Path
from source_evidence_contract import evidence_contract
from source_preparation_hints import preparation_hints, preparation_hint_text


def _contract():
    snapshot = {
        'execution_authorized': False, 'identity': {'name': 'Demo'},
        'component_root': 'app',
        'evidence': [], 'capabilities': {'groups': {
            'dependencies': [{'field': 'tool', 'value': 'pytest', 'source': 'app/pyproject.toml'}],
            'build': [{'field': 'tool', 'value': 'cargo', 'source': 'app/Cargo.toml'}],
            'installer': [{'field': 'tool', 'value': 'Inno Setup', 'source': 'app/setup.iss'}],
        }},
    }
    return evidence_contract(snapshot, context=('demo','computer','a'), component='app')


def test_preparation_hints_are_bounded_and_non_executable():
    hints = preparation_hints(_contract())
    assert len(hints) == 6
    assert tuple(x[0] for x in hints) == ('dependencies', 'build', 'installer', 'quality', 'security', 'release')
    assert [x[2] for x in hints[:3]] == [1, 1, 1]
    assert [x[2] for x in hints[3:]] == [0, 0, 0]
    assert 'imza veya yayın onayı değildir' in preparation_hint_text(_contract())


def test_preparation_hints_reject_missing_or_trusted_contracts():
    assert not preparation_hints(None)
    assert not preparation_hints({'execution_authorized': True, 'groups': {}})
    assert not preparation_hints({'execution_authorized': False, 'groups': {}})


def test_component_isolation_for_preparation_hints():
    a = _contract()
    b = evidence_contract({'execution_authorized': False, 'component_root': 'other', 'capabilities': {'groups': {}}}, component='other')
    assert preparation_hints(a)[0][2] == 1
    assert preparation_hints(b)[0][2] == 0
    assert a['component'] != b['component']


def test_three_modes_share_same_preparation_hints():
    root = Path(__file__).resolve().parents[1]
    for name in ('packpilot_core/ui/automatic_mode_mixin.py', 'src/packaging/expert_profile_actions.py', 'packpilot_core/ui/release_center_source_mixin.py'):
        text = (root / name).read_text(encoding='utf-8')
        assert 'preparation_hint_text(information)' in text
