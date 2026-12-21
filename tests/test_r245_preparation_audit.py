"""Scope and safety tests for advisory-only preparation evidence."""
from pathlib import Path
from source_evidence_contract import evidence_contract
from source_preparation_audit import preparation_audit, preparation_audit_text


def contract(*, conflicts=(), component='apps/one'):
    snapshot = {'execution_authorized': False, 'identity': {'name':'One'},
                'component_root': component,
                'evidence': [], 'conflicts': list(conflicts),
                'capabilities': {'groups': {
                  'build': [{'field':'tool','value':'cargo', 'source':component + '/Cargo.toml'}],
                  'dependencies': [{'field':'tool','value':'rust','source':component + '/Cargo.toml'}],
                }}}
    return evidence_contract(snapshot, context=('one','computer','source'), component=component)


def test_audit_stays_advisory_and_provenanced():
    entries = preparation_audit(contract())
    assert len(entries) == 6
    build = next(x for x in entries if x['group'] == 'build')
    assert build['sources'] == ('apps/one/Cargo.toml',)
    assert not any(entry['verified'] for entry in entries)
    assert 'doğrulanmadı' in build['state']
    assert 'bağımsız kapılar' in preparation_audit_text(contract())


def test_missing_or_authorized_contract_is_rejected():
    assert not preparation_audit(None)
    assert not preparation_audit({'execution_authorized':True, 'groups':{}})
    assert not preparation_audit({'execution_authorized':False, 'groups':{}})


def test_conflict_visible_and_component_bounded():
    one = preparation_audit(contract(conflicts=[{'field':'version'}]))
    two = preparation_audit(contract(component='apps/two'))
    assert all(x['state'] == 'çelişki incelemesi gerekli' for x in one)
    assert two[0]['state'] != 'çelişki incelemesi gerekli'


def test_untrusted_source_is_single_line_and_bounded():
    c = contract()
    c['groups']['build'] = ({'source': '<bad>\n'+'x'*300},)
    text = preparation_audit_text(c)
    assert '<bad>' not in text
    assert 'x'*100 not in text


def test_three_modes_use_same_audit():
    root = Path(__file__).resolve().parents[1]
    for name in ('packpilot_core/ui/automatic_mode_mixin.py', 'src/packaging/expert_profile_actions.py', 'packpilot_core/ui/release_center_source_mixin.py'):
        source = (root/name).read_text(encoding='utf-8')
        assert 'preparation_audit_text(information)' in source
