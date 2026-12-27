"""Compatibility entry point for the original flat workflow imports."""
from packpilot_core.workflow_evidence import (
    ROUTES, TITLES, TestState, classify_test, bound_test_state,
    normalize_exit_code, process_succeeded, stage_progress, navigation_allowed,
    matching_release_receipt, release_draft_approval,
)
