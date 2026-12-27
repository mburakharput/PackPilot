import copy
import pytest
from build_contracts import resolve_contract
from contract_job_runtime import (generic_setup_gate, freeze_job, load_frozen_job,
                                  finish_job, recheck_finished_job, resolve_verified_job)

CAPS = {'full': True, 'delta': True, 'patch_exe': False}


def contract(mode):
    return resolve_contract(mode, CAPS, app_id='tr.example.app',
                            base_version='1.0.0', target_version='1.0.1')


def test_generic_setup_gate_requires_full_only():
    assert generic_setup_gate('auto') == ('full',)
    assert generic_setup_gate('full') == ('full',)
    for mode in ('delta', 'patch_exe', 'full_patch'):
        with pytest.raises(ValueError):
            generic_setup_gate(mode)


def test_freeze_round_trip_and_settings_do_not_mutate_job():
    job = freeze_job(contract('auto'))
    assert load_frozen_job(job.record()) == job
    assert job.contract.effective == 'DELTA_ONLY'


@pytest.mark.parametrize('field,change', [
    ('requested_mode', 'full'), ('effective', 'FULL_SETUP'),
    ('outputs', ['full']), ('target_version', '1.0.2'),
    ('evidence_sha256', '0'*64),
])
def test_freeze_rejects_edit(field, change):
    frozen = freeze_job(contract('auto')).record()
    bad = copy.deepcopy(frozen)
    bad['contract'][field] = change
    with pytest.raises(ValueError):
        load_frozen_job(bad)


def test_inventory_checks_actual_delta_assets(tmp_path):
    job = freeze_job(contract('delta'))
    paths = {}
    for role in job.contract.required_assets:
        p = tmp_path / (role+'.dat')
        p.write_bytes(role.encode())
        paths[role] = p
    result = finish_job(job.record(), paths)
    assert result['publishable'] is False
    assert 'setup-exe' not in result['inventory']
    assert recheck_finished_job(result, paths) == result
    paths['delta-zip'].write_bytes(b'changed')
    with pytest.raises(ValueError):
        recheck_finished_job(result, paths)


def test_inventory_missing_and_extra_fails(tmp_path):
    job = freeze_job(contract('delta'))
    for outputs in ({}, {'setup-exe': tmp_path / 'fake.exe'}):
        with pytest.raises(ValueError):
            finish_job(job.record(), outputs)


def test_symlink_output_rejected(tmp_path):
    job = freeze_job(contract('delta'))
    target = tmp_path / 'target'
    target.write_bytes(b'payload')
    paths = {}
    for role in job.contract.required_assets:
        path = tmp_path / (role+'.dat')
        path.symlink_to(target)
        paths[role] = path
    with pytest.raises(ValueError):
        finish_job(job.record(), paths)


def test_patch_exe_not_claimed_supported():
    with pytest.raises(ValueError):
        generic_setup_gate('patch_exe')
