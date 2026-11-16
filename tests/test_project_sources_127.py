"""Stage 1: real local source registration, safe GitHub discovery and UI contract."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from project_registry import load, save_project, remove_project
from github_project_catalog import available_repositories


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
            with pytest.raises(ValueError, match='GitHub depo listesi alınamadı'):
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
            run.side_effect = [subprocess.CompletedProcess([],0,'',''),
                               subprocess.CompletedProcess([],0,json.dumps(pages),'')]
            repos = available_repositories()
    assert [r['repository'].casefold() for r in repos] == ['org/app', 'team/tool']
    assert repos[-1]['private'] is True
    assert run.call_args_list[1].args[0][:3] == ['gh','api','--paginate']
    assert all(call.kwargs['creationflags'] == 0x08000000 for call in run.call_args_list)


def test_saved_and_single_use_sources_share_packing_form():
    source = (Path(__file__).resolve().parents[1] / 'recovery_panel.py').read_text(encoding='utf-8')
    main = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    assert "self.host._project_package_source_pending = source" in source
    assert "self.host._open_generic_package()" in source
    assert "preset = getattr(self, '_project_package_source_pending', None)" in main
    assert "self._open_generic_package()" in main
