"""Regression: test-generated files do not invalidate the immutable source proof."""
import json
from pathlib import Path

import pytest

from local_source_prepare import _file_manifest, copy_project
from project_test_receipts import describe_inputs, record_success, verified_receipt


def project(root):
    root.mkdir()
    (root / 'main.py').write_text('def result(): return 3\n', encoding='utf-8')
    (root / 'tests').mkdir()
    (root / 'tests' / 'test_main.py').write_text('def test_ok(): assert True\n', encoding='utf-8')
    return root


def baseline(root):
    inputs = describe_inputs(root)
    files, _ = _file_manifest(root)
    return inputs, files


def test_successful_test_generated_report_binds_to_original_source(tmp_path):
    original = project(tmp_path / 'original')
    workspace = tmp_path / 'workspace'
    copy_project(original, workspace)
    inputs, files = baseline(workspace)
    (workspace / 'run-report.txt').write_text('626 tests passed')
    cache = tmp_path / 'cache'
    record_success(workspace, directory=cache, now=100,
                   baseline_inputs=inputs, baseline_files=files)
    proof, reason = verified_receipt(original, directory=cache, now=101)
    assert proof is not None, reason
    assert proof['inputs'] == inputs


def test_test_changed_existing_source_file_must_fail(tmp_path):
    root = project(tmp_path / 'source')
    inputs, files = baseline(root)
    (root / 'main.py').write_text('def result(): return 999\n')
    with pytest.raises(ValueError, match='özgün kaynak değişti'):
        record_success(root, directory=tmp_path / 'cache', now=100,
                       baseline_inputs=inputs, baseline_files=files)


def test_test_changed_recipe_must_fail(tmp_path):
    root = project(tmp_path / 'source')
    inputs, files = baseline(root)
    (root / 'tests' / 'test_extra.py').write_text('def test_extra(): assert True\n')
    with pytest.raises(ValueError, match='test tarifi'):
        record_success(root, directory=tmp_path / 'cache', now=100,
                       baseline_inputs=inputs, baseline_files=files)


def test_user_source_change_still_invalidates_receipt(tmp_path):
    root = project(tmp_path / 'source')
    inputs, files = baseline(root)
    record_success(root, directory=tmp_path / 'cache', now=100,
                   baseline_inputs=inputs, baseline_files=files)
    (root / 'main.py').write_text('def result(): return 4\n')
    assert verified_receipt(root, directory=tmp_path / 'cache', now=101)[0] is None


def test_source_copy_progress_is_bounded_and_final(tmp_path):
    root = project(tmp_path / 'source')
    for i in range(80):
        (root / f'module_{i:03}.py').write_text(f'number = {i}\n')
    messages = []
    copy_project(root, tmp_path / 'destination', progress=messages.append)
    events = [json.loads(row.split('=', 1)[1]) for row in messages
              if row.startswith('PACKAGING_PROGRESS=')]
    assert events and len(events) < 83
    assert events[-1]['files_completed'] == events[-1]['files_total']
