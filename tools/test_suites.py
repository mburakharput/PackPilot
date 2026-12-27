"""Curated test profiles for daily work; the full suite is never pruned.

Lists are explicit to prevent an old version-named module from silently
entering a quick check, and to preserve security coverage during refactors.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUICK = (
    'tests/ui/test_source_hygiene.py',
    'tests/integration/test_github_pr_gate.py',
    'tests/integration/test_github_pr_merge.py',
    'tests/unit/test_optional_ci_user_choice.py',
    'tests/security/test_artifact_guard.py',
    'tests/security/test_signature_verify.py',
    'tests/ui/test_clear_selection.py',
    'tests/ui/test_layout_and_optional_ci.py',
    'tests/unit/test_manual_suite_and_receipt.py',
    'tests/unit/test_suite_profiles.py',
)
STANDARD_EXTRA = (
    'tests/integration/test_application_context_sync.py',
    'tests/unit/test_app_badges.py',
    'tests/security/test_attestation_issuer.py',
    'tests/ui/test_approved_setup.py',
    'tests/integration/test_auto_release_readiness.py',
    'tests/security/test_automatic_signing.py',
    'tests/packaging/test_build_recipes.py',
    'tests/ui/test_candidate_validation.py',
    'tests/unit/test_ci_test_discovery.py',
    'tests/packaging/test_draft_cli_adapter.py',
    'tests/unit/test_generic_test_receipt.py',
    'tests/integration/test_github_pr_management.py',
    'tests/integration/test_github_source_sync.py',
    'tests/security/test_installer_policy.py',
    'tests/ui/test_local_github_pr_automation.py',
    'tests/integration/test_managed_draft_pipeline.py',
    'tests/ui/test_registered_app_screen.py',
    'tests/ui/test_card_and_test_center.py',
    'tests/ui/test_compact_card_source_pr.py',
    'tests/ui/test_brand_icons_and_version_badge.py',
    'tests/integration/test_release_candidate.py',
    'tests/security/test_release_version_guard.py',
    'tests/security/test_signed_package_import.py',
    'tests/security/test_signing_attestation.py',
    'tests/security/test_signing_manager.py',
    'tests/packaging/test_source_archive_formats.py',
    'tests/integration/test_test_center_checks.py',
    'tests/ui/test_ui_regressions.py',
    'tests/security/test_general_hardening.py',
    'tests/integration/test_execution_state_and_graph.py',
    'tests/unit/test_stage_inventory_and_versions.py',
    'tests/ui/test_result_and_progress_types.py',
    'tests/integration/test_snapshot_import_identity.py',
    'tests/integration/test_recovery_prefix_and_reconciliation.py',
    'tests/security/test_signed_code_architecture.py',
    'tests/packaging/test_rust_dependency_evidence.py',
    'tests/packaging/test_rust_source_context.py',
    'tests/packaging/test_rust_packaging_adapter.py',
    'tests/packaging/test_rust_extended_adapters.py',
)


def targets(suite):
    """Return vetted paths or fail closed if a test module was renamed."""
    key = suite.lower()
    if key == 'full':
        return ['tests']
    if key not in ('quick', 'standard'):
        raise ValueError('Unknown test suite: ' + suite)
    entries = QUICK if key == 'quick' else QUICK + STANDARD_EXTRA
    missing = [p for p in entries if not (ROOT / p).is_file()]
    if missing:
        raise FileNotFoundError('Test profile has missing modules: ' + ', '.join(missing))
    return list(dict.fromkeys(entries))


# packpilot_package.TEST_FILES is a production API with pre-migration paths.
PACKAGE_TARGETS = {
    'tests/test_approved_setup.py': 'tests/ui/test_approved_setup.py',
    'tests/test_automatic_mode.py': 'tests/ui/test_automatic_mode.py',
    'tests/test_dialog_language.py': 'tests/ui/test_dialog_language.py',
    'tests/test_local_github_pr_automation.py': 'tests/ui/test_local_github_pr_automation.py',
    'tests/test_first_release_r86.py': 'tests/integration/test_first_release.py',
    'tests/test_universal_release_r76.py': 'tests/integration/test_universal_release.py',
    'tests/test_source_windows_recipe.py': 'tests/windows/test_source_windows_recipe.py',
    'tests/test_r125_inno_customization_end_to_end.py': 'tests/ui/test_inno_customization_end_to_end.py',
    'tests/test_r141_cross_technology_metadata.py': 'tests/unit/test_cross_technology_metadata.py',
    'tests/test_r144_expert_navigation_gate.py': 'tests/ui/test_expert_navigation_gate.py',
    'tests/test_r147_expert_profile_confirmation.py': 'tests/unit/test_expert_profile_confirmation.py',
    'tests/test_github_repository_preview.py': 'tests/integration/test_github_repository_preview.py',
    'tests/test_expert_config_validation_r33.py': 'tests/ui/test_expert_config_validation.py',
    'tests/test_packpilot_package_identity_r95.py': 'tests/packaging/test_packpilot_package_identity.py',
    'tests/test_self_desktop_contract_1322.py': 'tests/unit/test_self_desktop_contract.py',
    'tests/test_frozen_runtime_124.py': 'tests/integration/test_frozen_runtime.py',
}
