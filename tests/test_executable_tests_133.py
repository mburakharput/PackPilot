import json
from types import SimpleNamespace

import pytest

from build_receipt import sha256
from executable_tests import read_contract, run_contract
from generic_exe import completed_project_checks


def setup_case(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    contract = source / 'pilotage-executable-tests.json'
    contract.write_text(json.dumps({'schema': 1, 'cases': [
        {'args': ['--self-check'], 'expected_exit_code': 0, 'stdout_contains': 'ASSERTIONS_PASSED'}]}))
    executable = tmp_path / 'App.exe'
    executable.write_bytes(b'generated executable placeholder')
    return source, contract, executable


def test_actual_stdout_and_exit_are_required(tmp_path, monkeypatch):
    source, contract, executable = setup_case(tmp_path)
    monkeypatch.setattr('process_tree.run_owned_command', lambda *a, **k: SimpleNamespace(returncode=0, stdout='ASSERTIONS_PASSED\n'))
    proof = run_contract(source, executable, tmp_path, {}, expected_contract_sha256=sha256(contract))
    assert proof['passed'] and proof['application_sha256'] == sha256(executable)
    monkeypatch.setattr('process_tree.run_owned_command', lambda *a, **k: SimpleNamespace(returncode=0, stdout='no assertions'))
    with pytest.raises(ValueError, match='beklentisi'):
        run_contract(source, executable, tmp_path, {})


def test_changed_contract_blocks_execution(tmp_path, monkeypatch):
    source, contract, executable = setup_case(tmp_path)
    monkeypatch.setattr('process_tree.run_owned_command', lambda *a, **k: pytest.fail('execution should be blocked'))
    with pytest.raises(ValueError, match='sözleşmesi değişti'):
        run_contract(source, executable, tmp_path, {}, expected_contract_sha256='0' * 64)


def test_binary_mutation_fails_test_evidence(tmp_path, monkeypatch):
    source, contract, executable = setup_case(tmp_path)
    def changed(*args, **kwargs):
        executable.write_bytes(b'changed executable')
        return SimpleNamespace(returncode=0, stdout='ASSERTIONS_PASSED')
    monkeypatch.setattr('process_tree.run_owned_command', changed)
    with pytest.raises(ValueError, match='EXE değişti'):
        run_contract(source, executable, tmp_path, {})


def test_compiled_contract_cannot_mask_existing_project_test_failure(tmp_path, monkeypatch):
    source, contract, executable = setup_case(tmp_path)
    (source / 'tests').mkdir()
    digest = sha256(contract)
    args = SimpleNamespace(compiled_test_contract_sha256=digest,
                           compiled_test_evidence={'passed': True, 'contract_sha256': digest})
    monkeypatch.setattr('generic_exe.planned_project_checks', lambda *a: False)
    assert completed_project_checks(args, source, {}) is False


def test_no_test_evidence_cannot_be_accepted(tmp_path):
    source, contract, executable = setup_case(tmp_path)
    with pytest.raises(ValueError, match='doğrulanmadı'):
        completed_project_checks(SimpleNamespace(compiled_test_contract_sha256=sha256(contract)), source, {})


def test_boolean_schema_and_empty_expectation_are_rejected(tmp_path):
    source, contract, executable = setup_case(tmp_path)
    data = json.loads(contract.read_text())
    data['schema'] = True
    contract.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        read_contract(source)
    data['schema'] = 1
    data['cases'][0]['stdout_contains'] = ''
    contract.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        read_contract(source)
