"""Pure operation metadata for the desktop worker's launch path.

No Qt objects, subprocesses, filesystem writes, or authorization decisions live here.
The caller still owns all UI, cancellation, provenance, and security gates.
"""
from dataclasses import dataclass
from pathlib import Path

_KIND_BY_SCRIPT = {
    'github_actions_import.py': 'actions_zip_import',
    'automatic_draft_pipeline.py': 'common_draft_flow',
    'ready_package_pipeline.py': 'common_draft_flow',
    'actions_setup_review.py': 'actions_setup_review',
    'local_github_pr.py': 'github_source_pr',
    'github_pr_gate.py': 'github_source_pr',
    'github_pr_management.py': 'github_source_pr',
    'github_pr_merge.py': 'github_source_pr',
    'signing_cli.py': 'local_sign',
    'release_job_cli.py': 'managed_release_check',
    'universal_release.py': 'universal_release_review',
    'contract_delivery_command.py': 'contract_delta',
}


@dataclass(frozen=True)
class OperationClassification:
    generic: bool
    tool_diagnostics: bool
    program: str
    test_only: bool
    kind: str | None
    record_main_workflow: bool
    local_delivery_mode: bool
    local_delivery_build_only: bool
    local_delivery_cleanup: bool
    generic_managed_required: bool
    phase_title: str


def classify_operation(command, root):
    """Classify an existing command without changing its content or evaluating it.

    Exact script paths for the generic and diagnostics guards intentionally
    match the original MainWindow._launch behavior.
    """
    root = Path(root)
    generic = len(command) > 1 and Path(command[1]) == root / 'src' / 'packaging' / 'generic_exe.py'
    diagnostics = len(command) > 1 and Path(command[1]) == root / 'src' / 'packaging' / 'tool_check.py'
    program = ('contract_delta_draft_cli.py' if len(command) > 1 and
               str(command[1]) == '--packpilot-delta-draft' else
               'contract_delivery_command.py' if len(command) > 1 and
               str(command[1]) == '--packpilot-contract-delta' else
               Path(str(command[1])).name if len(command) > 1 else '')
    test_only = generic and '--test-only' in command
    local_delivery = program == 'local_delivery.py'
    kind = ('source_test' if test_only else
            'source_check' if program == 'workflow.py' and '--check-only' in command else
            'signed_package_review' if program == 'recovery_cli.py' and 'import-package' in command else
            _KIND_BY_SCRIPT.get(program))
    return OperationClassification(
        generic=generic,
        tool_diagnostics=diagnostics,
        program=program,
        test_only=test_only,
        kind=kind,
        record_main_workflow=generic or program in {'workflow.py', 'local_delivery.py'},
        local_delivery_mode=local_delivery,
        local_delivery_build_only=local_delivery and '--build-only' in command,
        local_delivery_cleanup=local_delivery and '--cleanup-source' in command,
        generic_managed_required=generic and '--managed-jobs' in command,
        phase_title=('Yayın dosyaları hazırlanıyor' if program == 'universal_release.py'
                     else 'Kaynak dosyaları hazırlanıyor'),
    )
