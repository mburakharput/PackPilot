"""Windows/Turkish locale regression for authenticated GitHub metadata reads."""
import json
import subprocess
from types import SimpleNamespace

import pytest

import github_repository_preview as preview
import github_project_catalog as catalog
import github_sync


def test_preview_gh_commit_unicode_is_utf8_independent_of_locale(monkeypatch):
    monkeypatch.setattr(preview.shutil, 'which', lambda name: 'gh.exe')
    seen = []
    def runner(command, **kwargs):
        seen.append((command, kwargs))
        assert kwargs['encoding'] == 'utf-8'
        assert kwargs['errors'] == 'strict'
        assert kwargs['text'] is True
        return SimpleNamespace(stdout=json.dumps({'sha': 'a' * 40, 'message': 'İstanbul — öğrenim 🎓'}, ensure_ascii=False), returncode=0)
    monkeypatch.setattr(preview.subprocess, 'run', runner)
    result = preview._api('repos/mburakharput/Kapcatch/commits/main')
    assert result['message'] == 'İstanbul — öğrenim 🎓'
    assert len(seen) == 1


@pytest.mark.parametrize('stdout', [None, '', '  '])
def test_preview_blank_gh_json_fails_closed_without_typeerror(monkeypatch, stdout):
    monkeypatch.setattr(preview.shutil, 'which', lambda name: 'gh.exe')
    monkeypatch.setattr(preview.subprocess, 'run', lambda *a, **kw: SimpleNamespace(stdout=stdout, returncode=0))
    # gh output is invalid: never treat it as authenticated source evidence;
    # public fallback has no authenticated access to a private repository.
    class DenyNetwork:
        def __call__(self, *args, **kwargs):
            from urllib.error import HTTPError
            raise HTTPError('https://api.github.com/', 404, 'Not Found', {}, None)
    import urllib.request
    monkeypatch.setattr(urllib.request, 'urlopen', DenyNetwork())
    with pytest.raises(ValueError, match='GitHub bilgileri okunamadı'):
        preview._api('repos/mburakharput/Kapcatch')


def test_preview_malformed_gh_json_rejected_without_typeerror(monkeypatch):
    monkeypatch.setattr(preview.shutil, 'which', lambda name: 'gh.exe')
    monkeypatch.setattr(preview.subprocess, 'run', lambda *a, **kw: SimpleNamespace(stdout='{', returncode=0))
    import urllib.request
    from urllib.error import HTTPError
    monkeypatch.setattr(urllib.request, 'urlopen', lambda *a, **k: (_ for _ in ()).throw(HTTPError('x', 404, 'Not Found', {}, None)))
    with pytest.raises(ValueError, match='GitHub bilgileri okunamadı'):
        preview._api('repos/mburakharput/Kapcatch')


def test_preview_failed_gh_exit_cannot_be_treated_as_success(monkeypatch):
    monkeypatch.setattr(preview.shutil, 'which', lambda name: 'gh.exe')
    def fail(*args, **kwargs):
        assert kwargs['check'] is True
        raise subprocess.CalledProcessError(1, args[0])
    monkeypatch.setattr(preview.subprocess, 'run', fail)
    import urllib.request
    from urllib.error import HTTPError
    monkeypatch.setattr(urllib.request, 'urlopen', lambda *a, **k: (_ for _ in ()).throw(HTTPError('x', 404, 'Not Found', {}, None)))
    with pytest.raises(ValueError):
        preview._api('repos/mburakharput/Kapcatch')


def test_repository_catalog_uses_explicit_utf8(monkeypatch):
    monkeypatch.setattr(catalog.shutil, 'which', lambda name: 'gh.exe')
    def runner(*args, **kwargs):
        assert kwargs['encoding'] == 'utf-8'
        assert kwargs['errors'] == 'strict'
        if 'status' in args[0]:
            return SimpleNamespace(stdout='')
        if args[0][1:4] == ['api', 'user', '--jq']:
            return SimpleNamespace(stdout='mburakharput\n')
        return SimpleNamespace(stdout=json.dumps([[{'full_name':'mburakharput/Kapcatch','name':'Kapcatch','private':True}]]))
    monkeypatch.setattr(catalog.subprocess, 'run', runner)
    assert catalog.available_repositories()[0]['repository'] == 'mburakharput/Kapcatch'


def test_source_sync_uses_explicit_utf8(monkeypatch):
    def runner(*args, **kwargs):
        assert kwargs['encoding'] == 'utf-8'
        assert kwargs['errors'] == 'strict'
        return SimpleNamespace(stdout='İstanbul — Türkçe')
    monkeypatch.setattr(github_sync.subprocess, 'run', runner)
    assert github_sync.run('gh','api','repos/mburakharput/Kapcatch') == 'İstanbul — Türkçe'
