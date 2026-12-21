"""Expert stage test-reuse contract; no project-specific build names."""
import json
from pathlib import Path

import pytest

from project_test_receipts import record_success, reuse_status, verified_receipt


def sample(root):
    (root / 'main.py').write_text('def add(a, b): return a + b\n', encoding='utf-8')
    (root / 'tests').mkdir()
    (root / 'tests' / 'test_add.py').write_text(
        'from main import add\ndef test_add(): assert add(1, 2) == 3\n', encoding='utf-8')
    return root


def test_success_receipt_is_reused_for_identical_source(tmp_path):
    source = tmp_path / 'project'
    source.mkdir()
    sample(source)
    cache = tmp_path / 'cache'
    ok, _ = reuse_status(source, directory=cache, now=100)
    assert not ok
    record_success(source, directory=cache, now=100)
    ok, reason = reuse_status(source, directory=cache, now=101)
    assert ok and 'Aynı kaynak' in reason


def test_any_source_change_invalidates_previous_test(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    sample(source)
    cache = tmp_path / 'cache'
    record_success(source, directory=cache, now=100)
    (source / 'main.py').write_text('def add(a, b): return 999\n', encoding='utf-8')
    assert reuse_status(source, directory=cache, now=101)[0] is False


def test_test_recipe_change_invalidates_previous_test(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    sample(source)
    cache = tmp_path / 'cache'
    record_success(source, directory=cache, now=100)
    (source / 'tests' / 'test_add.py').write_text('def test_changed(): assert True\n')
    assert not reuse_status(source, directory=cache, now=101)[0]


def test_bad_receipt_and_expired_receipt_are_rejected(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    sample(source)
    cache = tmp_path / 'cache'
    path = record_success(source, directory=cache, now=100)
    assert not reuse_status(source, directory=cache, now=100 + 86401)[0]
    document = json.loads(path.read_text())
    document['passed'] = False
    path.write_text(json.dumps(document))
    assert not reuse_status(source, directory=cache, now=101)[0]


def test_managed_reuse_validates_embedded_proof(tmp_path):
    from generic_job_evidence import _validate_checks
    from local_source_prepare import _file_manifest
    source = tmp_path / 'source'
    source.mkdir()
    sample(source)
    cache = tmp_path / 'cache'
    record_success(source, directory=cache, now=100)
    receipt, _ = verified_receipt(source, directory=cache, now=101)
    files, _ = _file_manifest(source)
    _validate_checks([{'kind': 'source-test-reuse', 'receipt': receipt}], files)
    receipt['inputs']['source_sha256'] = '0' * 64
    with pytest.raises(ValueError, match='kaynakla eşleşmiyor'):
        _validate_checks([{'kind': 'source-test-reuse', 'receipt': receipt}], files)


def test_expert_cli_requires_receipt_but_automatic_preserves_inline_tests():
    main = Path(__file__).resolve().parents[1] / 'src/ui/main_workflow_actions.py'
    generic = Path(__file__).resolve().parents[1] / 'src/packaging/generic_exe.py'
    assert 'require_test_evidence=True)' in main.read_text(encoding='utf-8')
    assert "command.append('--require-test-evidence')" in main.read_text(encoding='utf-8')
    assert "parser.add_argument('--require-test-evidence'" in generic.read_text(encoding='utf-8')
    assert "elif getattr(args, 'require_test_evidence', False) and not getattr(args, '_rust_original_test_gate_verified', False):" in generic.read_text(encoding='utf-8')
