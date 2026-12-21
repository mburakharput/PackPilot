import json
from pathlib import Path
import pytest
from release_center_profiles import (configured_mapping, target_for,
                                     save_mapping, DEFAULT_PUBLIC_REPOSITORY)


def test_defaults_are_backward_compatible(tmp_path):
    path = tmp_path / 'profiles.json'
    assert target_for(path, 'rundows', 'mburakharput/RunDows') == DEFAULT_PUBLIC_REPOSITORY
    assert not path.exists()


def test_app_specific_repo_and_default(tmp_path):
    path = tmp_path / 'profiles.json'
    save_mapping(path, default='mburakharput/Software-Releases')
    save_mapping(path, app='rundows', repository='other-owner/RunDows-Releases',
                 source_repository='mburakharput/RunDows')
    assert target_for(path, 'rundows') == 'other-owner/RunDows-Releases'
    assert target_for(path, 'ogretmen-asistani') == 'mburakharput/Software-Releases'
    save_mapping(path, app='rundows', repository=None)
    assert target_for(path, 'rundows') == 'mburakharput/Software-Releases'


def test_source_repo_must_differ(tmp_path):
    path = tmp_path / 'profiles.json'
    with pytest.raises(ValueError, match='aynı olamaz'):
        save_mapping(path, app='rundows', repository='mburakharput/RunDows',
                     source_repository='mburakharput/RunDows')
    assert not path.exists()


@pytest.mark.parametrize('value', ['', '../repo', 'abc', 'owner/repo/extra', 'foo;rm -rf /'])
def test_invalid_repo_rejected(tmp_path, value):
    with pytest.raises(ValueError):
        save_mapping(tmp_path / 'profiles.json', default=value)


def test_corrupt_config_fails_closed(tmp_path):
    path = tmp_path / 'profiles.json'
    path.write_text('{broken', encoding='utf8')
    with pytest.raises(ValueError, match='okunamadı'):
        target_for(path, 'rundows')


def test_no_tokens_or_publication_fields(tmp_path):
    path = tmp_path / 'profiles.json'
    save_mapping(path, default='mburakharput/Software-Releases')
    data = json.loads(path.read_text('utf8'))
    assert set(data) == {'schema', 'default_public_repository', 'applications'}
    assert 'token' not in path.read_text('utf8')


def test_layout_uses_profile_without_changing_default(tmp_path, monkeypatch):
    import release_center_profiles
    import pathlib
    import common_release_layout
    monkeypatch.setattr(pathlib.Path, 'home', lambda: tmp_path)
    import project_registry
    from recovery_storage import write
    registry = tmp_path / 'projects.json'
    write(registry, {'schema': 1, 'projects': [dict(id='rundows', name='RunDows',
        repository='mburakharput/RunDows', source_type='github', kind='windows', enabled=True)]})
    monkeypatch.setattr(project_registry, 'registry_path', lambda: registry)
    import github_sync
    monkeypatch.setattr(github_sync, 'registry_path', lambda: registry)
    chosen = common_release_layout.layout('rundows', '1.2.3')
    assert chosen.release_repository == DEFAULT_PUBLIC_REPOSITORY
    save_mapping(tmp_path / '.package-pilotage' / 'release-center.json',
                 default='mburakharput/Software-Releases')
    chosen = common_release_layout.layout('rundows', '1.2.3')
    assert chosen.release_repository == 'mburakharput/Software-Releases'
    assert chosen.tag == 'RunDows-v1.2.3'


def test_new_sidebar_and_release_center_are_connected():
    root = Path(__file__).resolve().parents[1]
    main = "\n".join(
        (root / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/ui/main_navigation_workspace.py')
    )
    panel = (root / 'src/ui/release_center_panel.py').read_text('utf-8')
    assert "'release-center': self._open_release_center" in main
    assert "('release-center', 'Yayın Merkezi'" in (root / 'src/packaging/navigation_structure.py').read_text('utf-8')
    assert 'self.release_center_panel = ReleaseCenterPanel(' in main
    assert 'self.host._create_release_draft' in panel
    assert 'self.host._publish_release_job' in panel
