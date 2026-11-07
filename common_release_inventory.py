"""Exact local receipt discovery and release file revalidation."""
from receipt_store import discover
from common_release import plan


def inventory(directory, app, version, additional=()):
    artifact, receipt, _ = discover(directory, app, version)
    return plan(artifact, receipt, additional)
