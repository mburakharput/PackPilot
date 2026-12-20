"""Voluntary CI and unchanged merge safety checks."""
from pathlib import Path
from types import SimpleNamespace

import pytest
from github_pr_gate import assess_pr
from github_pr_merge import merge_approved_pr

SHA = "a" * 40

def test_pr_without_ci_does_not_require_test_center():
    data = {"state": "OPEN", "isDraft": False, "mergeable": "MERGEABLE", "statusCheckRollup": []}
    assert assess_pr(data) == (True, [])

def test_pr_pending_actions_does_not_create_packpilot_gate():
    data = {"state": "OPEN", "isDraft": False, "mergeable": "MERGEABLE",
            "statusCheckRollup": [{"name": "build", "status": "IN_PROGRESS"}]}
    assert assess_pr(data) == (True, [])

def test_merge_still_checks_sha_and_remote_repo():
    def reader(app, number, *, run):
        return "owner/project", {"state": "OPEN", "isDraft": False, "baseRefName": "main",
            "headRefOid": SHA}, True, []
    with pytest.raises(RuntimeError, match="deposu değişti"):
        merge_approved_pr("app", 3, SHA, reader=reader, expected_repo="other/project",
                          run=lambda *a, **k: pytest.fail("must not merge"))

def test_actions_and_test_center_are_explicit_user_navigation():
    from ui_contract_sources import read_release_center_contract
    ui = read_release_center_contract(Path(__file__).resolve().parents[1])
    assert "GitHub Actions’ı aç (isteğe bağlı)" in ui
    assert "Test Merkezi’ni aç (isteğe bağlı)" in ui
    assert "self._open_source_pr_actions" in ui
    assert "_navigation_activate_route('tests-home')" in ui
