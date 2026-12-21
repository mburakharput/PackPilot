"""r132: successful Test Center proof survives *only* allowed private Setup metadata edits."""
import json
from pathlib import Path
import pytest
from local_source_prepare import _file_manifest, _source_fingerprint
from project_test_receipts import record_success, verified_receipt
from generic_job_evidence import validate_source_test_transform, _validate_checks


def project(tmp_path):
    root = tmp_path/'source'; root.mkdir()
    (root/'main.py').write_text('def value(): return 1\n', encoding='utf-8')
    (root/'tests').mkdir()
    (root/'tests'/'test_main.py').write_text('from main import value\ndef test_value(): assert value() == 1\n', encoding='utf-8')
    (root/'setup.iss').write_text('[Setup]\nAppName=App\nAppVersion=1.2.4\nAppPublisher=Old\n', encoding='utf-8')
    return root


def test_preverified_receipt_survives_private_inno_setup_metadata(tmp_path):
    root=project(tmp_path); cache=tmp_path/'receipts'
    record_success(root, directory=cache, now=100)
    proof, reason=verified_receipt(root, directory=cache, now=101)
    assert proof is not None, reason
    before,_=_file_manifest(root)
    (root/'setup.iss').write_text('[Setup]\nAppName=App\nAppVersion=3.6\nAppPublisher=mburakharput\n', encoding='utf-8')
    after,_=_file_manifest(root)
    assert verified_receipt(root, directory=cache, now=101)[0] is None
    assert validate_source_test_transform(before, after, ('setup.iss',)) == ['setup.iss']
    check={'kind':'source-test-reuse', 'receipt':proof,
           'source_transform':{'original_files':before,'authorized_installers':['setup.iss']}}
    _validate_checks([check], after)
    tampered = json.loads(json.dumps(check))
    tampered['source_transform']['original_files']['main.py']['sha256']='0'*64
    with pytest.raises(ValueError,match='uygulama kodu|eşleşmiyor'):
        _validate_checks([tampered],after)


def test_code_or_test_changes_cannot_reuse_original_proof(tmp_path):
    root=project(tmp_path)
    before,_=_file_manifest(root)
    (root/'main.py').write_text('def value(): return 999\n',encoding='utf-8')
    after,_=_file_manifest(root)
    with pytest.raises(ValueError,match='uygulama kodu'):
        validate_source_test_transform(before,after,('setup.iss',))


def test_new_or_removed_files_cannot_reuse_original_proof(tmp_path):
    root=project(tmp_path)
    before,_=_file_manifest(root)
    (root/'extra.txt').write_text('new')
    after,_=_file_manifest(root)
    with pytest.raises(ValueError, match='eklendi veya silindi'):
        validate_source_test_transform(before,after,('setup.iss',))


def test_unauthorized_iss_edits_cannot_reuse_original_proof(tmp_path):
    root=project(tmp_path)
    before,_=_file_manifest(root)
    (root/'setup.iss').write_text('[Setup]\nAppVersion=999\n')
    after,_=_file_manifest(root)
    with pytest.raises(ValueError,match='yeni test gerekli'):
        validate_source_test_transform(before,after,())


def test_test_gate_happens_before_release_retarget():
    source=(Path(__file__).resolve().parents[1]/'src/packaging/generic_exe.py').read_text(encoding='utf-8')
    assert source.index('preexisting_test_receipt, preexisting_test_reason = verified_receipt(source)') < source.index('retarget_release(')
    assert 'original_source_files, _ = _file_manifest(source)' in source
    assert 'baseline_files=original_source_files' in source
