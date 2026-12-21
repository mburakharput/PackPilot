"""Behavior contracts for extraction from MainWindow._launch."""
from pathlib import Path

import pytest

from worker_operation_classification import classify_operation

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(('script', 'flags', 'expected'), [
    ('src/packaging/generic_exe.py', [], None),
    ('src/packaging/generic_exe.py', ['--test-only'], 'source_test'),
    ('src/publishing/workflow.py', ['--check-only'], 'source_check'),
    ('src/publishing/workflow.py', [], None),
    ('src/publishing/recovery_cli.py', ['import-package'], 'signed_package_review'),
    ('src/github/github_actions_import.py', [], 'actions_zip_import'),
    ('src/publishing/automatic_draft_pipeline.py', [], 'common_draft_flow'),
    ('src/publishing/ready_package_pipeline.py', [], 'common_draft_flow'),
    ('src/github/actions_setup_review.py', [], 'actions_setup_review'),
    ('src/github/local_github_pr.py', [], 'github_source_pr'),
    ('src/github/github_pr_management.py', [], 'github_source_pr'),
    ('src/github/github_pr_merge.py', [], 'github_source_pr'),
    ('src/signing/signing_cli.py', [], 'local_sign'),
    ('src/publishing/release_job_cli.py', [], 'managed_release_check'),
    ('src/publishing/universal_release.py', [], 'universal_release_review'),
])
def test_operation_kinds(script, flags, expected):
    cmd = ['python', str(ROOT / script), *flags]
    original = list(cmd)
    info = classify_operation(cmd, ROOT)
    assert info.kind == expected
    assert cmd == original


def test_generic_flags_and_record_main_workflow():
    info = classify_operation(['python', str(ROOT / 'src/packaging/generic_exe.py'), '--managed-jobs'], ROOT)
    assert (info.generic, info.generic_managed_required, info.record_main_workflow) == (True, True, True)
    assert not info.test_only
    assert classify_operation(['python', str(ROOT / 'src/packaging/tool_check.py')], ROOT).tool_diagnostics
    assert not classify_operation(['python', '/other/generic_exe.py'], ROOT).generic


def test_local_delivery_flags():
    cmd = ['python', str(ROOT / 'src/publishing/local_delivery.py'), '--build-only', '--cleanup-source']
    info = classify_operation(cmd, ROOT)
    assert info.local_delivery_mode and info.local_delivery_build_only and info.local_delivery_cleanup
    assert info.record_main_workflow


def test_unknown_and_short_command_are_safe_and_non_authorizing():
    for cmd in ([], ['python'], ['python', 'something-not-known.py']):
        info = classify_operation(cmd, ROOT)
        assert info.kind is None
        assert not info.generic and not info.tool_diagnostics
        assert not info.record_main_workflow


def test_phase_title_and_main_wiring():
    assert classify_operation(['python', str(ROOT / 'src/publishing/universal_release.py')], ROOT).phase_title == 'Yayın dosyaları hazırlanıyor'
    assert classify_operation(['python', str(ROOT / 'src/packaging/generic_exe.py')], ROOT).phase_title == 'Kaynak dosyaları hazırlanıyor'
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    launcher = (ROOT / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    assert 'start_operation(self, command, description' in source
    assert 'operation = classify_operation(command, ROOT)' in launcher
    assert 'self.operation_kind = operation.kind' in launcher
    assert 'self._record_main_workflow = operation.record_main_workflow' in launcher
