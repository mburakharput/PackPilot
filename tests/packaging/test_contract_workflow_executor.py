import copy
import pytest
from build_contracts import resolve_contract
from contract_workflow_executor import (prepare_workflow, execute_workflow,
                                         recheck_workflow_result)

CAPS = {'full': True, 'delta': True, 'patch_exe': False}

def make(mode):
    return resolve_contract(mode, CAPS, app_id='tr.example.app',
                            base_version='1.0.0', target_version='1.0.1')

def adapters(tmp_path, *, expected=('delta',)):
    called = []
    producers, verifiers = {}, {}
    for family in expected:
        from build_contracts import DELIVERABLES
        def produce(contract, family=family):
            called.append(family)
            outputs = {}
            for role in DELIVERABLES[family]:
                path = tmp_path / (role+'.dat')
                path.write_bytes((contract.app_id+role).encode())
                outputs[role] = path
            return outputs
        def verify(contract, outputs, family=family):
            called.append('verified-'+family)
            return True  # test stand-in: production adapters MUST verify real signatures
        producers[family] = produce
        verifiers[family] = verify
    return producers, verifiers, called

@pytest.mark.parametrize('mode,families', [('auto', ('delta',)),
                                          ('delta', ('delta',)),
                                          ('full', ('full',)),
                                          ('full_patch', ('full', 'delta'))])
def test_routes_to_exact_contract_and_checks_roles(tmp_path, mode, families):
    p, v, calls = adapters(tmp_path, expected=families)
    plan = prepare_workflow(make(mode))
    result, outputs = execute_workflow(plan, producers=p, verifiers=v)
    assert result['publishable'] is False
    assert calls == [call for family in families for call in (family, 'verified-'+family)]
    assert recheck_workflow_result(result, outputs) == result
    assert set(outputs) == set(make(mode).required_assets)


def test_missing_verifier_fails_before_production(tmp_path):
    p, v, calls = adapters(tmp_path)
    with pytest.raises(ValueError, match='doğrulayıcısı'):
        execute_workflow(prepare_workflow(make('delta')), producers=p, verifiers={})
    assert not calls


def test_forced_delta_never_runs_full(tmp_path):
    p, v, calls = adapters(tmp_path, expected=('full',))
    with pytest.raises(ValueError):
        execute_workflow(prepare_workflow(make('delta')), producers=p, verifiers=v)
    assert not calls


def test_patch_exe_unverified_cannot_be_scheduled():
    with pytest.raises(ValueError):
        resolve_contract('patch_exe', CAPS, app_id='tr.example.app',
                         base_version='1.0.0', target_version='1.0.1')


def test_verifier_rejection_prevents_receipt(tmp_path):
    p, v, calls = adapters(tmp_path)
    v['delta'] = lambda contract, outputs: False
    with pytest.raises(ValueError, match='kriptografik'):
        execute_workflow(prepare_workflow(make('delta')), producers=p, verifiers=v)


def test_extra_role_fails_before_verification(tmp_path):
    p, v, calls = adapters(tmp_path)
    original = p['delta']
    p['delta'] = lambda contract: {**original(contract), 'setup-exe': tmp_path/'extra.exe'}
    with pytest.raises(ValueError, match='sözleşmeye'):
        execute_workflow(prepare_workflow(make('delta')), producers=p, verifiers=v)
    assert 'verified-delta' not in calls


def test_output_mutation_rejected_at_handoff(tmp_path):
    p, v, _ = adapters(tmp_path)
    r, paths = execute_workflow(prepare_workflow(make('delta')), producers=p, verifiers=v)
    paths['delta-zip'].write_bytes(b'mutated')
    with pytest.raises(ValueError):
        recheck_workflow_result(r, paths)


def test_frozen_contract_tampering_rejected_before_production(tmp_path):
    p, v, calls = adapters(tmp_path)
    plan = prepare_workflow(make('delta'))
    from contract_workflow_executor import ContractWorkflowPlan
    bad = copy.deepcopy(plan.frozen_job)
    bad['contract']['target_version'] = '1.0.3'
    with pytest.raises(ValueError):
        execute_workflow(ContractWorkflowPlan(bad, plan.stages), producers=p, verifiers=v)
    assert not calls


def test_result_stage_log_tampering_rejected(tmp_path):
    p, v, _ = adapters(tmp_path)
    result, files = execute_workflow(prepare_workflow(make('delta')), producers=p, verifiers=v)
    bad = copy.deepcopy(result)
    bad['stages'].pop()
    with pytest.raises(ValueError, match='aşama'):
        recheck_workflow_result(bad, files)


def test_receipt_is_not_remote_publish_authorization(tmp_path):
    p, v, _ = adapters(tmp_path)
    result, files = execute_workflow(prepare_workflow(make('delta')), producers=p, verifiers=v)
    assert result['finished']['publishable'] is False
    bad = copy.deepcopy(result)
    bad['publishable'] = True
    with pytest.raises(ValueError):
        recheck_workflow_result(bad, files)


def test_real_signed_delta_adapter_end_to_end(tmp_path):
    from tests.security.test_signed_delivery_delta import ctx
    from contract_workflow_executor import verified_delta_adapters
    inputs = ctx.__wrapped__(tmp_path)
    contract = resolve_contract('auto', CAPS, app_id=inputs['app_id'],
                                base_version=inputs['base_version'],
                                target_version=inputs['target_version'])
    producer, verifier = verified_delta_adapters(inputs)
    result, outputs = execute_workflow(prepare_workflow(contract),
                                       producers={'delta': producer},
                                       verifiers={'delta': verifier})
    assert recheck_workflow_result(result, outputs) == result
    assert result['finished']['inventory']['delta-zip']['size'] > 0


def test_real_delta_adapter_rejects_swapped_app(tmp_path):
    from tests.security.test_signed_delivery_delta import ctx
    from contract_workflow_executor import verified_delta_adapters
    inputs = ctx.__wrapped__(tmp_path)
    contract = resolve_contract('delta', CAPS, app_id='tr.other.app',
                                base_version='1.0.0', target_version='1.0.1')
    producer, verifier = verified_delta_adapters(inputs)
    with pytest.raises(ValueError, match='uyuşmuyor'):
        execute_workflow(prepare_workflow(contract),
                         producers={'delta': producer}, verifiers={'delta': verifier})
    assert not list(inputs['output_dir'].iterdir())
