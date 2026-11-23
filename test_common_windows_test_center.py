import pytest
from common_windows_test_center import CHECKS, LABELS, plan, verify
from build_receipt import sha256


def receipt_for(tmp_path):
    artifact = tmp_path / 'RunDows-1.0.0-Setup-x64.exe'
    data = bytearray(128)
    data[:2] = b'MZ'
    data[0x3c:0x40] = (64).to_bytes(4, 'little')
    data[64:68] = b'PE\x00\x00'
    artifact.write_bytes(data)
    return artifact, {'schema':2,'artifact':artifact.name,'version':'1.0.0','sha256':sha256(artifact),
        'delivery':{'format':'setup','name':'RunDows','app_id':'rundows','version':'1.0.0','architecture':'x64'}}


def test_plan_has_six_unexecuted_checks(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    data = plan(artifact, receipt)
    assert [c['id'] for c in data['checklist']] == list(CHECKS)
    assert all(c['status'] == 'not_run' for c in data['checklist'])
    assert set(LABELS) == set(CHECKS)
    assert not data['independently_verified']
    assert not data['publish_allowed']


def test_plan_rejects_modified_artifact(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    artifact.write_bytes(b'tampered')
    with pytest.raises(Exception):
        plan(artifact, receipt)


def test_verify_requires_actual_signed_evidence(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    with pytest.raises(ValueError, match='dosyası yok'):
        verify(artifact, receipt, tmp_path/'missing.json', tmp_path/'missing.sig', tmp_path/'missing.pub')


def test_plan_rejects_non_windows_receipt(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    receipt['kind'] = 'extension'
    with pytest.raises(Exception):
        plan(artifact, receipt)
