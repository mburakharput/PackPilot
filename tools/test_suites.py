"""Curated test profiles for daily work; the full suite is never pruned.

Lists are explicit to prevent an old version-named module from silently
entering a quick check, and to preserve security coverage during refactors.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUICK = (
    'tests/test_r288_source_hygiene.py',
    'tests/test_github_pr_gate.py',
    'tests/test_github_pr_merge.py',
    'tests/test_optional_ci_user_choice.py',
    'tests/test_artifact_guard.py',
    'tests/test_signature_verify.py',
    'tests/test_r285_clear_selection.py',
    'tests/test_r287_layout_and_optional_ci.py',
    'tests/test_r290_manual_suite_and_receipt.py',
    'tests/test_r293_suite_profiles.py',
)
STANDARD_EXTRA = (
    'tests/test_application_context_sync_r153.py',
    'tests/test_app_badges.py',
    'tests/test_attestation_issuer.py',
    'tests/test_approved_setup.py',
    'tests/test_auto_release_readiness.py',
    'tests/test_automatic_signing.py',
    'tests/test_build_recipes.py',
    'tests/test_candidate_validation.py',
    'tests/test_ci_test_discovery.py',
    'tests/test_draft_cli_adapter.py',
    'tests/test_generic_test_receipt.py',
    'tests/test_github_pr_management.py',
    'tests/test_github_source_sync.py',
    'tests/test_installer_policy.py',
    'tests/test_local_github_pr_automation.py',
    'tests/test_managed_draft_pipeline.py',
    'tests/test_r271_registered_app_screen.py',
    'tests/test_r277_card_and_test_center.py',
    'tests/test_r279_compact_card_source_pr.py',
    'tests/test_r280_brand_icons_and_version_badge.py',
    'tests/test_release_candidate.py',
    'tests/test_release_version_guard.py',
    'tests/test_signed_package_import.py',
    'tests/test_signing_attestation.py',
    'tests/test_signing_manager.py',
    'tests/test_source_archive_formats.py',
    'tests/test_r224_test_center_checks.py',
    'tests/test_ui_regressions.py',
    'tests/test_r438_general_hardening.py',
    'tests/test_r438_engineering_02.py',
    'tests/test_r438_engineering_02_additional.py',
    'tests/test_r438_engineering_03.py',
    'tests/test_r438_engineering_04.py',
    'tests/test_r438_engineering_05.py',
    'tests/test_r343_signed_code_architecture.py',
    'tests/test_r438_engineering_review.py',
    'tests/test_r438_rust_source_context.py',
    'tests/test_r438_rust_packaging_adapter.py',
    'tests/test_r438_rust_extended_adapters.py',
)


def targets(suite):
    """Return vetted paths or fail closed if a test module was renamed."""
    key = suite.lower()
    if key == 'full':
        return ['.']
    if key not in ('quick', 'standard'):
        raise ValueError('Unknown test suite: ' + suite)
    entries = QUICK if key == 'quick' else QUICK + STANDARD_EXTRA
    missing = [p for p in entries if not (ROOT / p).is_file()]
    if missing:
        raise FileNotFoundError('Test profile has missing modules: ' + ', '.join(missing))
    return list(dict.fromkeys(entries))
