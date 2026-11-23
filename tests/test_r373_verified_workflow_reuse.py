"""Verified opt-in reuse tests; fake verifier is scoped to tests only."""
import json
import pytest
from build_contracts import resolve_contract, DELIVERABLES
from contract_workflow_executor import prepare_workflow
from verified_workflow_reuse import execute_or_reuse


def setup(tmp_path):
    plan = prepare_workflow(resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                             app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1'))
    calls = []
    def produce(contract):
        calls.append('produce')
        outputs = {}
        for role in DELIVERABLES['delta']:
            path = tmp_path / (role + '.bin')
            path.write_bytes((role + contract.target_version).encode())
            outputs[role] = path
        return outputs
    def verify(contract, outputs):
        calls.append('verify')
        return all(p.exists() for p in outputs.values())
    return plan, {'delta': produce}, {'delta': verify}, calls, tmp_path / 'receipt.json'


def test_opt_in_reuses_only_with_reverification(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    assert execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)[2] is False
    assert receipt.is_file()
    assert execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64, allow_reuse=True)[2] is True
    assert calls.count('produce') == 1
    assert calls.count('verify') == 2


def test_modified_output_forces_production(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    _, outputs, _ = execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    next(iter(outputs.values())).write_bytes(b'altered')
    assert execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64, allow_reuse=True)[2] is False
    assert calls.count('produce') == 2


def test_receipt_tampering_forces_production(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    data = json.loads(receipt.read_text())
    data['result']['publishable'] = True
    receipt.write_text(json.dumps(data))
    assert execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64, allow_reuse=True)[2] is False
    assert calls.count('produce') == 2


def test_no_reuse_by_default(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    assert calls.count('produce') == 2


def test_symlink_receipt_rejected(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    other = tmp_path / 'other.json'
    other.write_text('{}')
    receipt.symlink_to(other)
    with pytest.raises(ValueError, match='bağlantı'):
        execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64, allow_reuse=True)
    assert not calls


def test_source_contract_change_prevents_reuse(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    changed = prepare_workflow(resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                                 app_id='tr.example.app', base_version='1.0.0', target_version='1.0.2'))
    assert execute_or_reuse(changed, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64, allow_reuse=True)[2] is False
    assert calls.count('produce') == 2


def test_changed_source_digest_forces_new_production(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    assert execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt,
                            source_sha256='b'*64, allow_reuse=True)[2] is False
    assert calls.count('produce') == 2

def test_missing_source_digest_rejected(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    with pytest.raises(ValueError, match='kaynak SHA-256'):
        execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='')
    assert not calls


def test_symlink_parent_receipt_rejected(tmp_path):
    plan, p, v, calls, _ = setup(tmp_path)
    actual = tmp_path / 'actual'
    actual.mkdir()
    link = tmp_path / 'linked'
    link.symlink_to(actual, target_is_directory=True)
    with pytest.raises(ValueError, match='bağlantı'):
        execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=link/'receipt.json',
                         source_sha256='a'*64, allow_reuse=True)
    assert not calls


def test_invalid_schema_rebuilds_instead_of_aborting(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    doc = json.loads(receipt.read_text())
    doc['schema'] = 'untrusted-v0'
    receipt.write_text(json.dumps(doc))
    assert execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt,
                            source_sha256='a'*64, allow_reuse=True)[2] is False
    assert calls.count('produce') == 2

def test_verifier_rejection_rebuilds_instead_of_aborting(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    verifications = []
    def check(contract, assets):
        verifications.append(True)
        return len(verifications) > 1
    assert execute_or_reuse(plan, producers=p, verifiers={'delta': check}, receipt_path=receipt,
                            source_sha256='a'*64, allow_reuse=True)[2] is False
    assert calls.count('produce') == 2
    assert len(verifications) == 2

def test_saved_output_symlink_rebuilds_instead_of_reusing(tmp_path):
    plan, p, v, calls, receipt = setup(tmp_path)
    execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt, source_sha256='a'*64)
    doc = json.loads(receipt.read_text())
    role = next(iter(doc['outputs']))
    original = tmp_path / 'untouched.bin'
    original.write_bytes(b'untouched')
    link = tmp_path / 'linked-output.bin'
    link.symlink_to(original)
    doc['outputs'][role] = str(link)
    receipt.write_text(json.dumps(doc))
    assert execute_or_reuse(plan, producers=p, verifiers=v, receipt_path=receipt,
                            source_sha256='a'*64, allow_reuse=True)[2] is False
    assert calls.count('produce') == 2
    assert original.read_bytes() == b'untouched'
