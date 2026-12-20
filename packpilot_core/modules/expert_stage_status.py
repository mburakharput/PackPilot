"""Translate independently verified Expert Mode evidence to the eight progress dots."""

from core_workflow_evidence import ROUTES, stage_progress


def progress_status(evidence):
    """A stage is green only if its own verified, context-bound evidence exists."""
    return stage_progress(evidence)
