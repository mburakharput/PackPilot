"""Remote source metadata is used as suggestions, never signed evidence."""
from ui_contract_sources import WINDOW_MIXINS
from tests.helpers.legacy_card_expectations import legacy_card

from pathlib import Path
import expert_project_profile as profile
import github_repository_preview as remote


def test_github_mode_uses_bounded_remote_inspector(monkeypatch):
    called = []
    def fake(repo):
        called.append(repo)
        return {'name':'MediAsist', 'technology':'Python', 'version':'1.4.2',
                'entry':'main.py', 'publisher':'Example', 'url':'https://github.com/org/MediAsist',
                'private':False, 'verified':False}
    monkeypatch.setattr(remote, 'preview_repository', fake)
    data = profile.inspect_profile('org/MediAsist', mode='github')
    assert called == ['org/MediAsist']
    assert data['name'] == 'MediAsist'
    assert data['technology'] == 'Python'
    assert data['entry'] == 'main.py'
    assert data['version'] == '1.4.2'
    assert data['url'] == 'https://github.com/org/MediAsist'
    assert set(data) == set(profile.FIELD_NAMES)


def test_local_mode_never_uses_remote_fetch(monkeypatch, tmp_path):
    monkeypatch.setattr(remote, 'preview_repository', lambda *_: (_ for _ in ()).throw(AssertionError('network')))
    (tmp_path / 'pyproject.toml').write_text('[project]\nname="my-app"\nversion="0.1.0"\n', encoding='utf-8')
    local = profile.inspect_profile(str(tmp_path), mode='computer')
    assert local['name'] == 'my-app'
    assert local['version'] == '0.1.0'


def test_remote_preview_suggests_declared_entry_without_running_it():
    paths = {'package.json', 'src/main.js'}
    result = legacy_card('u/demo', paths, lambda name: {'main': 'src/main.js'} if name == 'package.json' else {})
    assert result['entry'] == 'src/main.js'


def test_remotely_unknown_version_stays_unknown(monkeypatch):
    monkeypatch.setattr(remote, 'preview_repository', lambda _: {'name':'demo','technology':'Belirlenemedi'})
    data = profile.inspect_profile('u/demo', mode='github')
    assert data['version'] == ''
    assert data['entry'] == ''


def test_inspection_worker_uses_actual_source_mode_and_has_request_guard():
    main = "\n".join(
        (Path(__file__).resolve().parents[2] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', *WINDOW_MIXINS, 'src/packaging/expert_profile_actions.py')
    )
    worker = (Path(__file__).resolve().parents[2] / 'src/packaging/source_inspection_worker.py').read_text(encoding='utf-8')
    assert 'inspect_profile(context[2], mode=context[1], include_icon=True)' in worker
    assert 'start_source_inspection(' in main
    assert 'request_id != self._profile_inspection_id' in main
    assert "chosen_folder.append(str(folders[0]) if folders else dialog.directory().absolutePath())" in main
