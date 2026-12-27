import copy
import pytest

from build_contracts import (resolve_contract, validate_contract_record,
                             validate_output_inventory)
from delivery_output_engine import produce_verified_delivery

APP = 'tr.example.app'


def make(mode, caps):
    return resolve_contract(mode, caps, app_id=APP, base_version='1.0.0', target_version='1.0.1')


@pytest.mark.parametrize('mode,capabilities,effective,outputs', [
    ('auto', {'full': True, 'delta': True, 'patch_exe': False}, 'DELTA_ONLY', ('delta',)),
    ('auto', {'full': True, 'delta': False, 'patch_exe': True}, 'PATCH_EXE_ONLY', ('patch_exe',)),
    ('auto', {'full': True, 'delta': False, 'patch_exe': False}, 'FULL_SETUP', ('full',)),
    ('delta', {'full': True, 'delta': True, 'patch_exe': False}, 'DELTA_ONLY', ('delta',)),
    ('patch_exe', {'full': True, 'delta': False, 'patch_exe': True}, 'PATCH_EXE_ONLY', ('patch_exe',)),
    ('full', {'full': True, 'delta': True, 'patch_exe': True}, 'FULL_SETUP', ('full',)),
    ('full_patch', {'full': True, 'delta': True, 'patch_exe': True}, 'FULL_PLUS_PATCH', ('full', 'delta')),
    ('full_patch', {'full': True, 'delta': False, 'patch_exe': True}, 'FULL_PLUS_PATCH_EXE', ('full', 'patch_exe')),
])
def test_contract_resolution(mode, capabilities, effective, outputs):
    contract = make(mode, capabilities)
    assert contract.effective == effective
    assert contract.outputs == outputs
    assert validate_contract_record(contract.record()) == contract


def test_full_not_require_base():
    contract = resolve_contract('full', {'full': True, 'delta': False, 'patch_exe': False},
                                app_id=APP, target_version='1.0.1')
    assert contract.base_version is None


@pytest.mark.parametrize('mode', ['delta', 'patch_exe', 'full_patch'])
def test_unsupported_method_never_falls_back(mode):
    with pytest.raises(ValueError):
        make(mode, {'full': True, 'delta': False, 'patch_exe': False})


def test_stale_or_missing_base_denied():
    caps = {'full': True, 'delta': True, 'patch_exe': False}
    for base in [None, '1.0.1', '1.1.0']:
        with pytest.raises(ValueError):
            resolve_contract('delta', caps, app_id=APP, base_version=base, target_version='1.0.1')


def test_contract_record_is_frozen_against_settings_changes():
    contract = make('auto', {'full': True, 'delta': True, 'patch_exe': False})
    first = contract.record()
    first['requested_mode'] = 'full'
    with pytest.raises(ValueError):
        validate_contract_record(first)
    assert contract.record()['requested_mode'] == 'auto'


@pytest.mark.parametrize('field,value', [
    ('effective', 'FULL_SETUP'), ('outputs', ['full']),
    ('required_assets', ['setup-exe']), ('schema', 'unknown'),
    ('evidence_sha256', '0'), ('base_version', None),
])
def test_tampered_job_contract_rejected(field, value):
    record = make('delta', {'full': True, 'delta': True, 'patch_exe': False}).record()
    record[field] = value
    with pytest.raises(ValueError):
        validate_contract_record(record)


def test_delta_only_asset_inventory_does_not_ask_for_setup():
    c = make('delta', {'full': True, 'delta': True, 'patch_exe': False})
    assert c.required_assets == ('delta-zip', 'delta-manifest', 'delta-signature')
    inventory = {key: {'name': key+'.bin', 'size': 100, 'sha256': 'a'*64} for key in c.required_assets}
    assert validate_output_inventory(c, inventory)
    inventory['setup-exe'] = {'name':'setup.exe','size':100,'sha256':'a'*64}
    with pytest.raises(ValueError):
        validate_output_inventory(c, inventory)


def test_producer_denies_patch_exe_without_builder():
    c = make('patch_exe', {'full': False, 'delta': False, 'patch_exe': True})
    with pytest.raises(ValueError):
        produce_verified_delivery(c)


def test_contracted_delta_candidate_links_real_signed_assets(tmp_path):
    from tests.security.test_signed_delivery_delta import ctx
    c = ctx.__wrapped__(tmp_path)
    from delivery_delta_builder import build_signed_delivery_delta
    from delivery_delta_release_plan import (prepare_contracted_delta_candidate,
                                             recheck_contracted_delta_candidate)
    paths = build_signed_delivery_delta(**c)
    args = dict(assets=paths, app_id=c['app_id'], base_version=c['base_version'],
                target_version=c['target_version'], installed_updater=c['installed_updater'],
                pinned_public_key=c['pinned_public_key'], capability_raw=c['capability_raw'],
                capability_signature=c['capability_signature'])
    wrapped = prepare_contracted_delta_candidate(**args)
    assert wrapped['contract']['effective'] == 'DELTA_ONLY'
    assert wrapped['publishable'] is False
    check = {key: args[key] for key in ('pinned_public_key', 'installed_updater',
                                       'capability_raw', 'capability_signature')}
    assert recheck_contracted_delta_candidate(wrapped, **check) == wrapped
    wrapped['inventory']['delta-zip']['sha256'] = '0' * 64
    with pytest.raises(ValueError):
        recheck_contracted_delta_candidate(wrapped, **check)
