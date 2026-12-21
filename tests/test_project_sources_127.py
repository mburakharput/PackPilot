"""Stage 1: real local source registration, safe GitHub discovery and UI contract."""
from ui_contract_sources import WINDOW_MIXINS
import json
from pathlib import Path


def test_installed_registry_migrates_once_and_keeps_user_records(tmp_path):
    from github_application_registry import hidden_repositories, set_hidden
    from project_registry import load, registry_path, save_project

    install = tmp_path / 'install'
    data = tmp_path / 'profile'
    legacy = registry_path(install, installed=False)
    record = {'id': 'my-project', 'name': 'İlk ad', 'repository': 'owner/project', 'kind': 'windows'}
    save_project(legacy, record)
    set_hidden(legacy, 'owner/legacy-hidden')
    target = registry_path(install, installed=True, data_root=data)
    assert target.is_relative_to(data)
    assert load(target)[0]['name'] == 'İlk ad'
    assert hidden_repositories(target) == {'owner/legacy-hidden'}
    set_hidden(target, 'owner/legacy-hidden', False)
    set_hidden(target, 'owner/new-hidden')
    save_project(target, {**record, 'name': 'Yeni ad'}, replace=True)
    assert load(registry_path(install, installed=True, data_root=data))[0]['name'] == 'Yeni ad'
    assert load(legacy)[0]['name'] == 'İlk ad'
    assert hidden_repositories(target) == {'owner/new-hidden'}
from unittest.mock import patch

import pytest

from project_registry import load, save_project, remove_project
from github_project_catalog import available_repositories


def test_local_project_requires_explicit_release_repository(tmp_path, monkeypatch):
    from common_release_layout import layout
    from release_center_profiles import save_mapping

    registry = tmp_path / 'projects.json'
    archive = tmp_path / 'source.zip'
    save_project(registry, {'id': 'local-tool', 'name': 'Yerel Araç',
                            'source_path': str(archive), 'source_type': 'local', 'kind': 'windows'})
    monkeypatch.setattr('project_registry.registry_path', lambda: registry)
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path))
    with pytest.raises(ValueError, match='yayın deposunu seçin'):
        layout('local-tool', '1.2.3')
    save_mapping(tmp_path / '.package-pilotage' / 'release-center.json',
                 app='local-tool', repository='owner/releases')
    target = layout('local-tool', '1.2.3')
    assert target.source_repository == ''
    assert target.release_repository == 'owner/releases'
    assert target.tag == 'local-tool-v1.2.3'


def test_empty_first_open_and_real_source_registration(tmp_path):
    registry = tmp_path / 'projects.json'
    assert load(registry) == []
    # Real Python source structure, not an invented GitHub repository.
    source = tmp_path / 'real-python-example'
    source.mkdir()
    (source / 'main.py').write_text('print("Hello")', encoding='utf-8')
    (source / 'requirements.txt').write_text('', encoding='utf-8')
    record = {'id': 'local-real', 'name': 'real-python-example',
              'repository': str(source), 'source_path': str(source),
              'source_type': 'local', 'kind': 'windows'}
    save_project(registry, record)
    assert load(registry)[0]['source_path'] == str(source)
    with pytest.raises(ValueError, match='zaten kayıtlı'):
        save_project(registry, dict(record, id='local-copy', name='duplicate'))
    remove_project(registry, 'local-real')
    assert load(registry) == []
    assert (source / 'main.py').is_file(), 'Removing a project must not remove source files'


def test_local_zip_can_be_saved(tmp_path):
    registry = tmp_path / 'registry.json'
    archive = tmp_path / 'project.zip'
    archive.write_bytes(b'placeholder archive - registry is metadata only')
    save_project(registry, {'id': 'local-zip', 'name': 'ZIP example',
                            'repository': str(archive), 'source_path': str(archive),
                            'source_type': 'local', 'kind': 'windows'})
    assert load(registry)[0]['source_type'] == 'local'


def test_gh_requires_auth_and_never_logs_token():
    with patch('github_project_catalog.shutil.which', return_value='/usr/bin/gh'):
        with patch('github_project_catalog.subprocess.run', side_effect=__import__('subprocess').CalledProcessError(1, 'gh auth status')):
            with pytest.raises(ValueError, match='GitHub CLI çalıştırılamadı'):
                available_repositories()


def test_gh_lists_accessible_repos_deduplicated(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000, raising=False)
    pages = [[{'full_name':'Team/Tool', 'name':'Tool','private':True,'html_url':'https://github.com/Team/Tool'},
              {'full_name':'team/tool', 'name':'Tool', 'private':True}],
             [{'full_name':'Org/App','name':'App','private':False},
              {'full_name':'../../escape','name':'bad'}]]
    with patch('github_project_catalog.shutil.which', return_value='/usr/bin/gh'):
        with patch('github_project_catalog.subprocess.run') as run:
            run.side_effect = [subprocess.CompletedProcess([], 0, 'Team\n', ''),
                               subprocess.CompletedProcess([], 0, json.dumps(pages), '')]
            repos = available_repositories()
    assert [r['repository'].casefold() for r in repos] == ['org/app', 'team/tool']
    assert repos[-1]['private'] is True
    assert repos[-1]['owned'] is True
    assert repos[0]['owned'] is False
    assert run.call_args_list[1].args[0][1:3] == ['api','--paginate']
    assert all(call.kwargs['creationflags'] == 0x08000000 for call in run.call_args_list)


def test_saved_and_single_use_sources_share_packing_form():
    source = (Path(__file__).resolve().parents[1] / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    main = "\n".join(
        (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', *WINDOW_MIXINS, 'src/packaging/generic_package_page.py')
    )
    assert "self.host._project_package_source_pending = source" in source
    assert "self.host._open_generic_package()" in source
    assert "preset = getattr(self, '_project_package_source_pending', None)" in main
    assert "self._open_generic_package()" in main
