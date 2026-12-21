"""Regression: the source identity must not inherit a managed-job placeholder."""
from pathlib import Path
from source_identity_version import display_version

ROOT = Path(__file__).resolve().parents[1]


def test_declared_version_is_preferred_to_latest_published_tag():
    assert display_version({'version': '0.9.33', '_release_version': 'v0.9.32'}) == '0.9.33'


def test_published_release_is_labeled_as_a_hint_not_source_version():
    assert display_version({'version': '', '_release_version': 'v0.9.32'}) == 'v0.9.32 (son GitHub yayını)'
    assert display_version({}) == 'Sürüm kaynakta belirtilmemiş'
    assert display_version({}, pending=True) == 'Kaynak inceleniyor…'
    assert display_version({}, error=True) == 'Sürüm doğrulanamadı'


def test_source_card_does_not_display_unrelated_managed_job_state():
    layout = (ROOT / 'src/ui/expert_stage_layout.py').read_text('utf-8')
    assert "details.append(job)" not in layout
    assert 'host.recovery_panel.job_status.text()' not in layout
    assert 'display_version(source_discovered, pending=pending, error=error)' in layout


def test_release_hint_is_never_copied_to_packaging_version_fields():
    profile = (ROOT / 'src/packaging/expert_project_profile.py').read_text('utf-8')
    main = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/packaging/expert_profile_actions.py')
    )
    assert "data['_release_version'] = preview.get('_release_version', '')" in profile
    assert "self._expert_detected_profile['_release_version'] = detected.get('_release_version', '')" in main
    assert 'for field in FIELD_NAMES:' in profile
    assert '_release_version' not in __import__('expert_project_profile').FIELD_NAMES


def test_release_lookup_is_read_only_and_bounded(monkeypatch):
    import github_repository_preview as reader
    metadata = {'full_name': 'owner/repo', 'default_branch': 'main', 'private': True}
    commit = {'sha': 'a'*40}
    tree = {'truncated': False, 'tree': []}
    endpoints = []
    def fake_api(endpoint, **kwargs):
        endpoints.append(endpoint)
        if endpoint == 'repos/owner/repo': return metadata
        if endpoint == 'repos/owner/repo/commits/main': return commit
        if endpoint.startswith('repos/owner/repo/git/trees/'): return tree
        if endpoint == 'repos/owner/repo/releases/latest': return {'tag_name': 'v2.0.1'}
        raise AssertionError(endpoint)
    monkeypatch.setattr(reader, '_api', fake_api)
    result = reader.preview_repository('owner/repo')
    assert result['version'] == ''
    # The source-only card deliberately does not request or trust a published
    # release as the current commit's version.
    assert not result.get('_release_version')
    assert not any('/releases/' in endpoint for endpoint in endpoints)
