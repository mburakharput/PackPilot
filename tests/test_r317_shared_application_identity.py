"""Do not confuse the registry slug, durable app_id, and release repo ID."""
import pytest
from common_application_identity import find_identity, contract_for, declared_app_id
from project_registry import save_project, load
from common_updater_compatibility import required_assets, check_updater


def record(id, repo, app_id=None):
    data = {'id': id, 'name': id, 'repository': repo, 'kind': 'windows',
            'source_type': 'github', 'enabled': True}
    if app_id:
        data['app_id'] = app_id
    return data


def test_legacy_packpilot_identity_preserves_registry_id_but_resolves_contract():
    rows = [record('gh-mburakharput-packpilot', 'mburakharput/PackPilot',
                   'gh-mburakharput-packpilot')]
    identity = find_identity('https://github.com/mburakharput/PackPilot',
                             'gh-mburakharput-packpilot', records=rows)
    assert identity.registry_id == 'gh-mburakharput-packpilot'
    assert identity.app_id == 'gh-mburakharput-packpilot'
    assert identity.updater_contract == 'packpilot'
    assert contract_for(identity.registry_id, identity.app_id, records=rows) == 'packpilot'


def test_unrecognized_id_cannot_claim_a_known_updater_profile():
    rows = [record('gh-example-other', 'example/other', 'org.example.other')]
    assert find_identity('https://github.com/example/other',
                         'org.example.other', records=rows).updater_contract is None
    with pytest.raises(ValueError, match='app_id'):
        contract_for('gh-example-other', 'packpilot', records=rows)


def test_mismatched_source_app_id_fails_closed():
    rows = [record('sample', 'example/sample', 'com.example.sample')]
    with pytest.raises(ValueError, match='app_id'):
        find_identity('https://github.com/example/sample', 'com.evil.sample', records=rows)


def test_duplicate_app_id_is_rejected_on_save(tmp_path):
    registry = tmp_path / 'projects.json'
    save_project(registry, record('one', 'example/one', 'com.example.app'))
    with pytest.raises(ValueError, match='app_id'):
        save_project(registry, record('two', 'example/two', 'com.example.app'))
    assert len(load(registry)) == 1


def test_saved_app_id_is_immutable(tmp_path):
    registry = tmp_path / 'projects.json'
    first = record('one', 'example/one', 'com.example.first')
    save_project(registry, first)
    with pytest.raises(ValueError, match='değiştirilemez'):
        save_project(registry, {**first, 'app_id': 'com.example.second'}, replace=True)


def test_an_explicit_app_id_resolves_without_repository_name_inference():
    rows = [record('gh-current-name', 'owner/renamed', 'com.stable.app')]
    found = find_identity('', 'com.stable.app', records=rows)
    assert found.registry_id == 'gh-current-name'
    assert found.app_id == 'com.stable.app'
    assert found.updater_contract is None


def test_conflicting_source_and_app_id_stop_publication():
    rows = [record('first', 'example/one', 'com.example.one'),
            record('second', 'example/two', 'com.example.two')]
    with pytest.raises(ValueError, match='farklı uygulamalara'):
        find_identity('https://github.com/example/one', 'com.example.two', records=rows)


def test_unclaimed_legacy_registry_does_not_authorize_any_unknown_contract():
    rows = [record('gh-unknown', 'example/unknown')]
    assert contract_for('gh-unknown', records=rows) is None


@pytest.mark.parametrize('stored_app_id', ['gh-mburakharput-packpilot', None])
def test_registered_packpilot_setup_resolves_app_id_and_manifest_contract(
        tmp_path, monkeypatch, stored_app_id):
    import json
    from hashlib import sha256
    import project_registry
    import github_sync
    from release_from_result import inspect_setup
    from update_manifest import manifest_bytes
    from common_release_layout import layout

    registry = tmp_path / 'projects.json'
    save_project(registry, record('gh-mburakharput-packpilot',
                                  'mburakharput/PackPilot', stored_app_id))
    monkeypatch.setattr(project_registry, 'registry_path', lambda: registry)
    monkeypatch.setattr(github_sync, 'registry_path', lambda: registry)
    monkeypatch.setattr('common_release_layout.target_for', lambda *_: 'example/releases')
    folder = tmp_path / 'job'
    folder.mkdir()
    artifact = folder / 'PackPilot-1.3.26-64bit.exe'
    artifact.write_bytes(b'fake test-only executable')
    (folder / 'paket-kaydi.json').write_text(json.dumps({
        'schema': 2, 'artifact': artifact.name,
        'sha256': sha256(artifact.read_bytes()).hexdigest(),
        'source_sha256': 'a' * 64, 'version': '1.3.26',
        'delivery': {'format': 'setup', 'name': 'PackPilot',
                     'url': 'https://github.com/mburakharput/PackPilot',
                     'app_id': 'gh-mburakharput-packpilot'},
    }), encoding='utf-8')
    checked = inspect_setup(artifact)
    assert checked['app'] == 'gh-mburakharput-packpilot'
    assert checked['app_id'] == 'gh-mburakharput-packpilot'
    assert checked['updater_contract'] == 'packpilot'
    assert checked['problem'] == ''
    assert checked['universal_available'] is True
    assert checked['destination'].tag == 'PackPilot-v1.3.26'
    if stored_app_id is None:
        return  # The older manifest helper has no receipt identity input.
    assert layout('gh-mburakharput-packpilot', '1.3.26').tag == 'PackPilot-v1.3.26'
    manifest = json.loads(manifest_bytes(artifact, checked['app'], checked['version']))
    assert manifest['app'] == 'PackPilot'
    assert manifest['name'] == artifact.name
    assert manifest['tag'] == 'PackPilot-v1.3.26'


def test_source_preview_app_id_is_persisted_on_explicit_registration(tmp_path):
    from release_center_registration import registration_candidate
    preview = {'repository': 'owner/new-app', 'commit_sha': 'a' * 40,
               'name': 'New App', 'app_id': 'org.example.new', 'version': '1.0.0'}
    candidate = registration_candidate(preview, 'owner/new-app')
    assert candidate['app_id'] == 'org.example.new'
    registry = tmp_path / 'projects.json'
    save_project(registry, candidate)
    stored = load(registry)[0]
    assert declared_app_id(stored) == 'org.example.new'
def test_mediasist_local_setup_requires_registered_repository_and_pinned_identity():
    from common_application_identity import find_identity
    app_id = '56a9ea1b-5e25-4c9b-acf3-b576dda217d8'
    project = dict(id='gh-mburakharput-mediasist', enabled=True, source_type='github',
                   repository='mburakharput/MediAsist', app_id=app_id)
    assert find_identity('', app_id, records=[project]).updater_contract == 'mediasist'
    assert find_identity('', app_id, records=[dict(project, repository='other/MediAsist')]).updater_contract is None
    assert find_identity('', app_id, records=[dict(project, app_id='')]) is None
def test_clean_source_workspace_finds_user_registry_and_prefers_local_record(tmp_path, monkeypatch):
    import project_registry
    workspace = tmp_path / 'source'
    user = tmp_path / 'user'
    shared = user / 'PackPilot' / 'local-state' / 'projects.json'
    shared.parent.mkdir(parents=True)
    shared.write_text('{}', encoding='utf-8')
    monkeypatch.setenv('LOCALAPPDATA', str(user))
    monkeypatch.setattr(project_registry, '__file__', str(workspace / 'src' / 'packaging' / 'project_registry.py'))
    monkeypatch.setattr(project_registry.sys, 'frozen', False, raising=False)
    assert project_registry.registry_path() == shared
    local = workspace / 'local-state' / 'projects.json'
    local.parent.mkdir(parents=True)
    local.write_text('{}', encoding='utf-8')
    assert project_registry.registry_path() == local
