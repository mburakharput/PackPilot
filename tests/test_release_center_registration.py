"""Registration is opt-in, idempotent, and separate from executing or publishing."""
import pytest
import release_center_registration as reg

SHA = 'a' * 40


def preview(repo='someone/new-app', **kw):
    return {'repository': repo, 'name': 'New App', 'commit_sha': SHA,
            'technology': 'Python', 'version': '1.2.3', **kw}


def test_candidate_keeps_source_identity():
    result = reg.registration_candidate(preview(), 'someone/new-app')
    assert result['source_preview']['commit_sha'] == SHA
    assert result['source_type'] == 'github'
    assert result['recipe_verified'] is not True if 'recipe_verified' in result else True


@pytest.mark.parametrize('bad', [None, {}, {'repository': 'other/repo', 'name': 'App', 'commit_sha': SHA},
    {'repository': 'someone/new-app', 'name': 'App', 'commit_sha': 'bad'}])
def test_reject_invalid_or_stale(bad):
    with pytest.raises(ValueError):
        reg.registration_candidate(bad, 'someone/new-app')


def test_register_then_idempotent(tmp_path, monkeypatch):
    from project_registry import load
    path = tmp_path / 'projects.json'
    monkeypatch.setattr(reg, 'repositories', lambda: {})
    first = reg.register_preview(path, preview(), 'someone/new-app')
    assert first['created']
    assert load(path)[0]['repository'] == 'someone/new-app'
    monkeypatch.setattr(reg, 'repositories', lambda: {first['app']: 'someone/new-app'})
    second = reg.register_preview(path, preview(), 'someone/new-app')
    assert not second['created']
    assert len(load(path)) == 1


def test_existing_known_repo_no_writes(tmp_path, monkeypatch):
    path = tmp_path / 'projects.json'
    monkeypatch.setattr(reg, 'repositories', lambda: {'app': 'someone/new-app'})
    result = reg.register_preview(path, preview(), 'someone/new-app')
    assert not result['created'] and not path.exists()


def test_panel_contract():
    from pathlib import Path
    from ui_contract_sources import read_release_center_contract
    source = read_release_center_contract(Path(__file__).resolve().parents[1])
    assert 'self.register_source_button.clicked.connect(self._register_preview)' in source
    assert 'self.package_registered_button.clicked.connect(self._package_registered_source)' in source
    assert 'self.host._project_package_source_pending = repo' in source
    assert 'self._registered_source = None' in source
