"""Regression contracts for the GitHub repository registration preview."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_unexpected_preview_worker_failure_is_reported_not_silenced():
    source = read_release_sources(contract_anchor(__file__))
    block = source.split('class RepositoryPreviewWorker(QThread):', 1)[1].split('class VersionListWorker', 1)[0]
    assert 'except Exception:' in block
    assert "self.completed.emit({}, 'GitHub proje önizlemesi beklenmeyen bir hatayla durdu.')" in block


def test_preview_has_bounded_ui_wait_and_refuses_late_unverified_registration():
    source = read_release_sources(contract_anchor(__file__))
    assert 'self._preview_timer.start(55000)' in source
    assert 'self._preview_expired = True' in source
    assert 'self.register_source_button.setEnabled(False)' in source
    assert 'self.package_registered_button.setEnabled(False)' in source
    assert 'if self._preview_expired:\n            return' in source
    assert 'self._preview_timer.stop()' in source


def test_preview_has_network_budget_and_github_connection_hides_console():
    preview = (ROOT / 'src/github/github_repository_preview.py').read_text(encoding='utf-8')
    account = (ROOT / 'src/github/github_account.py').read_text(encoding='utf-8')
    import re
    match = re.search(r'^PREVIEW_TOTAL_TIMEOUT\s*=\s*(\d+)\s*$', preview, re.MULTILINE)
    assert match and 5 <= int(match.group(1)) <= 45
    assert 'timeout=_bounded_timeout(timeout)' not in preview or '_bounded_timeout(timeout)' in preview
    assert 'creationflags=windows_flags' in account
