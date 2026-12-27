"""Central GitHub publication target is stable by repository ID, not mutable name."""
import json
from types import SimpleNamespace

import pytest

from release_center_profiles import save_mapping, target_for, configured_mapping
from release_repository_identity import resolve_id
from secure_update import effective_repository


def mock_gh(repository, repo_id=1432141709, *, private=False):
    def run(cmd, **_kwargs):
        assert cmd[-1] == f'repositories/{repo_id}'
        return SimpleNamespace(returncode=0, stdout=json.dumps({
            'id': repo_id, 'full_name': repository, 'private': private,
            'archived': False, 'disabled': False, 'owner': {'id': 33}}))
    return run


def test_repository_rename_preserves_target_without_rewriting_config(tmp_path, monkeypatch):
    path = tmp_path / 'release-center.json'
    save_mapping(path, default='owner/Original', default_repository_id=1432141709)
    import release_repository_identity
    monkeypatch.setattr(release_repository_identity, 'resolve_id',
                        lambda repo_id: resolve_id(repo_id, run=mock_gh('owner/Renamed'), which=lambda _: 'gh'))
    assert target_for(path, 'rundows', 'owner/RunDows') == 'owner/Renamed'
    assert target_for(path, 'gh-owner-packpilot', 'owner/PackPilot') == 'owner/Renamed'
    assert configured_mapping(path)['default_repository_id'] == 1432141709


def test_central_pinned_id_overrides_stale_app_specific_name(tmp_path, monkeypatch):
    path = tmp_path / 'release-center.json'
    save_mapping(path, default='owner/Original', default_repository_id=1432141709)
    save_mapping(path, app='rundows', repository='owner/Stale')
    import release_repository_identity
    monkeypatch.setattr(release_repository_identity, 'resolve_id',
                        lambda repo_id: resolve_id(repo_id, run=mock_gh('owner/Current'), which=lambda _: 'gh'))
    assert target_for(path, 'rundows') == 'owner/Current'


def test_private_target_fails_closed(tmp_path, monkeypatch):
    path = tmp_path / 'release-center.json'
    save_mapping(path, default='owner/Original', default_repository_id=1432141709)
    import release_repository_identity
    monkeypatch.setattr(release_repository_identity, 'resolve_id',
                        lambda repo_id: resolve_id(repo_id, run=mock_gh('owner/Private', private=True), which=lambda _: 'gh'))
    with pytest.raises(ValueError, match='Özel'):
        target_for(path, 'rundows')


def test_updater_policy_uses_same_immutable_id_after_rename():
    policy = {'repository': 'owner/Former', 'repository_id': 1432141709}
    fetch = lambda url: json.dumps({'id':1432141709,'full_name':'owner/NewName',
                                      'private':False,'archived':False,'disabled':False}).encode()
    assert effective_repository(policy, fetch=fetch) == 'owner/NewName'


def test_updater_wrong_id_private_or_unavailable_cannot_switch():
    policy = {'repository':'owner/Former', 'repository_id':1432141709}
    for payload in ({'id':42,'full_name':'owner/New','private':False},
                    {'id':1432141709,'full_name':'owner/New','private':True},
                    {'id':1432141709,'full_name':'owner/New','private':False, 'archived':True}):
        with pytest.raises(ValueError):
            effective_repository(policy, fetch=lambda _url, p=payload:json.dumps(p).encode())
    with pytest.raises(ValueError):
        effective_repository(policy, fetch=lambda _: 'not-json')


def test_legacy_policy_remains_pinned_without_id():
    assert effective_repository({'repository': 'owner/Old'}) == 'owner/Old'
