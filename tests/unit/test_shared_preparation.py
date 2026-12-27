from types import SimpleNamespace
from source_evidence_contract import evidence_contract, evidence_group
from source_preparation_plan import preparation_plan, validate_plan_binding, apply_missing_identity


def sample():
    return {'execution_authorized': False, 'component_root': 'apps/one', 'identity': {'name': 'One', 'version': '1.2.3'},
            'evidence': [{'field': 'name', 'value': 'One', 'source': 'apps/one/package.json', 'rule': 'package.name'}],
            'capabilities': {'groups': {'build': [{'field': 'system', 'value': 'Inno Setup',
                'source': 'apps/one/installer/setup.iss', 'rule': 'project.inno'}]}}}


def test_revision_commit_and_component_are_bound():
    one = evidence_contract(sample(), context=('app', 'github', 'owner/repo'), component='apps/one', revision=1, commit='a'*40)
    plan = preparation_plan(one)
    assert plan['tools_to_check'] == ['iscc']
    assert validate_plan_binding(plan, one)
    assert not validate_plan_binding(plan, evidence_contract(sample(), context=one['context'], component='apps/one', revision=2, commit='a'*40))
    assert not validate_plan_binding(plan, evidence_contract(sample(), context=one['context'], component='apps/one', revision=1, commit='b'*40))
    assert evidence_contract(sample(), component='apps/two') is None
    assert plan['execution_authorized'] is False and plan['publish_authorized'] is False


def test_root_selection_and_mutation_isolation():
    snapshot = sample()
    snapshot['component_root'] = '.'
    contract = evidence_contract(snapshot, component='.')
    assert contract['schema'] == 2
    copied = evidence_group(contract, 'build')
    copied[0]['value'] = 'wrong'
    assert evidence_group(contract, 'build')[0]['value'] == 'Inno Setup'
    assert apply_missing_identity({'name': 'User', 'version': '2.0.0'}, contract)['version'] == '2.0.0'
    assert apply_missing_identity({}, contract)['name'] == 'One'


def test_common_ui_context_uses_immutable_serialized_cache():
    from expert_profile_actions import ExpertProfileActionsMixin
    context = ('app', 'computer', 'source')
    host = SimpleNamespace(_profile_inspection_id=4, _source_information_request=4,
        _source_evidence_commit='', _expert_profile_context=lambda: context,
        selected_source_component=lambda: 'apps/one', current_source_intelligence=sample)
    first = ExpertProfileActionsMixin.current_source_information(host)
    first['identity']['name'] = 'Mutated'
    second = ExpertProfileActionsMixin.current_source_information(host)
    assert second['identity']['name'] == 'One'
    host._profile_inspection_id = 5
    assert ExpertProfileActionsMixin.current_source_information(host) is None


def test_wrapped_zip_keeps_selected_component_evidence(tmp_path):
    import json
    from zipfile import ZipFile
    from source_intelligence import inspect_zip_identity, inspect_zip_component_identity
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as output:
        output.writestr('wrapper/apps/one/package.json', json.dumps({'name':'One','version':'1.2.3'}))
        output.writestr('wrapper/apps/two/package.json', json.dumps({'name':'Two','version':'9.0.0'}))
    component = next(name for name in inspect_zip_identity(archive)['components'] if name.endswith('one'))
    snapshot = inspect_zip_component_identity(archive, component)
    contract = evidence_contract(snapshot, component=component)
    assert contract['group_counts']['identity'] > 0
    assert contract['identity']['name'] == 'One'
    assert 'Two' not in str(contract)
