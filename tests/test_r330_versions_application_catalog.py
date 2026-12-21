"""r330: Versions selector must mirror registered applications, not source mappings."""
from pathlib import Path


def test_versions_selector_does_not_filter_by_source_repository():
    source = (Path(__file__).resolve().parents[1] / 'src/ui/release_center_panel.py').read_text(encoding='utf-8')
    method = source.split('    def _refresh_release_app_choices(', 1)[1].split('    def _refresh_github_repositories(', 1)[0]
    assert 'for identity, meta in projects.items()' in method
    assert "(self._version_app_choices" in method
    assert '                   entries)' in method
    assert "registered_repository(entry[1], projects, registered)" in method
    assert 'pr_entries' in method
    assert 'local_releases' not in method


def test_central_repository_id_allows_local_version_layout(monkeypatch, tmp_path):
    import common_release_layout as mod
    import project_registry
    import release_center_profiles
    import github_sync
    import common_application_identity
    monkeypatch.setattr(project_registry, 'registry_path', lambda: tmp_path / 'projects.json')
    monkeypatch.setattr(project_registry, 'load', lambda _: [dict(id='my-local', enabled=True, source_type='local')])
    monkeypatch.setattr(github_sync, 'repositories', lambda: {})
    monkeypatch.setattr(release_center_profiles, 'configured_mapping', lambda _: {
        'applications': {}, 'default_public_repository': 'owner/releases', 'default_repository_id': 15})
    import release_repository_identity
    monkeypatch.setattr(release_repository_identity, 'resolve_id', lambda _: {'repository': 'owner/releases', 'private': False})
    monkeypatch.setattr(common_application_identity, 'contract_for', lambda _: None)
    result = mod.layout('my-local', '1.2.3')
    assert result.release_repository == 'owner/releases'
    assert result.tag == 'my-local-v1.2.3'


def test_local_version_layout_without_mapping_still_rejected(monkeypatch, tmp_path):
    import pytest
    import common_release_layout as mod
    import project_registry
    import release_center_profiles
    import github_sync
    monkeypatch.setattr(project_registry, 'registry_path', lambda: tmp_path / 'projects.json')
    monkeypatch.setattr(project_registry, 'load', lambda _: [dict(id='my-local', enabled=True, source_type='local')])
    monkeypatch.setattr(github_sync, 'repositories', lambda: {})
    monkeypatch.setattr(release_center_profiles, 'configured_mapping', lambda _: {
        'applications': {}, 'default_public_repository': 'owner/releases'})
    with pytest.raises(ValueError, match='yayın deposunu seçin'):
        mod.layout('my-local', '1.2.3')
