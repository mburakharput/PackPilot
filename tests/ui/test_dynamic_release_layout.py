"""The release layout must not require hardcoded application identities."""
import pytest
import github_sync
from common_release_layout import layout


def test_github_project_release_layout_without_built_in_catalog(monkeypatch):
    monkeypatch.setattr(github_sync, 'repositories', lambda: {'sample-github-project': 'demo/sample-project'})
    candidate = layout('sample-github-project', '2.3.4')
    assert candidate.source_repository == 'demo/sample-project'
    assert candidate.metadata_directory == 'uygulamalar/sample-github-project'
    assert candidate.tag == 'sample-github-project-v2.3.4'
    assert candidate.release_repository != candidate.source_repository


def test_unknown_project_is_not_auto_registered(monkeypatch):
    monkeypatch.setattr(github_sync, 'repositories', lambda: {})
    with pytest.raises(ValueError, match='Bilinmeyen uygulama'):
        layout('rundows', '0.9.31')


def test_invalid_version_rejected(monkeypatch):
    monkeypatch.setattr(github_sync, 'repositories', lambda: {'sample-project':'demo/sample-project'})
    with pytest.raises(ValueError, match='Geçersiz sürüm'):
        layout('sample-project', '../2.3.4')
