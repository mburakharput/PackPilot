"""Source sync / PR upload must never spawn a visible console in Windows GUI."""
from types import SimpleNamespace

import github_sync
import local_github_pr


def test_pr_upload_helper_passes_no_console_flag(monkeypatch):
    monkeypatch.setattr(local_github_pr.subprocess, 'CREATE_NO_WINDOW', 0x08000000, raising=False)
    captured = []

    def fake_run(*args, **kwargs):
        captured.append((args, kwargs))
        return SimpleNamespace(stdout='ok')

    monkeypatch.setattr(local_github_pr.subprocess, 'run', fake_run)
    assert local_github_pr.run('git', 'status') == 'ok'
    assert local_github_pr.run('gh', 'pr', 'create') == 'ok'
    assert all(options['creationflags'] == 0x08000000 for _, options in captured)
    assert all(options['capture_output'] is True for _, options in captured)


def test_github_source_sync_helper_passes_no_console_flag(monkeypatch):
    monkeypatch.setattr(github_sync.subprocess, 'CREATE_NO_WINDOW', 0x08000000, raising=False)
    captured = []

    def fake_run(*args, **kwargs):
        captured.append((args, kwargs))
        return SimpleNamespace(stdout='ok')

    monkeypatch.setattr(github_sync.subprocess, 'run', fake_run)
    assert github_sync.run('gh', 'repo', 'clone') == 'ok'
    assert github_sync.run('git', 'rev-parse', 'HEAD') == 'ok'
    assert all(options['creationflags'] == 0x08000000 for _, options in captured)
