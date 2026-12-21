import json
from types import SimpleNamespace
from pathlib import Path
import pytest
from github_logo_cache import choose_icon, valid_image, github_logo, cache_path


def test_selects_actual_asset_instead_of_docs():
    assert choose_icon(['docs/logo.png', 'assets/app.ico', 'src/screenshot.png']) == 'assets/app.ico'


def test_blocks_path_escape_and_unsupported_formats():
    assert choose_icon(['../logo.ico', '/secret.png', 'assets/mark.svg', 'README.md']) == 'assets/mark.svg'
    assert choose_icon(['../logo.ico', '/secret.png', 'README.md']) is None
    assert not valid_image(b'<svg onload="alert(1)"></svg>', '.svg')
    with pytest.raises(ValueError):
        cache_path('../escape', '.ico')


def test_signature_validation():
    assert valid_image(b'\x89PNG\r\n\x1a\n12345', '.png')
    assert not valid_image(b'<html>bad data</html>', '.png')
    assert not valid_image(b'\x89PNG\r\n\x1a\n' + b'A'*2_100_000, '.png')


def test_fetches_private_repo_via_gh_cli_and_caches(tmp_path):
    calls = []
    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if 'trees/HEAD' in cmd[-1]:
            return SimpleNamespace(stdout=json.dumps({'tree': [{'type':'blob', 'path':'assets/icon.ico'}]}).encode())
        return SimpleNamespace(stdout=b'\x00\x00\x01\x00' + b'12345678')
    path = github_logo('owner/private-repo', 'my-app', runner=fake_run, cache_root=tmp_path)
    assert Path(path).read_bytes().startswith(b'\x00\x00\x01\x00')
    assert calls[0][:2] == ['gh', 'api']
    assert 'Accept: application/vnd.github.raw+json' in calls[1]


def test_missing_icon_or_truncated_tree_does_not_write(tmp_path):
    def fake_run(cmd, **kwargs):
        return SimpleNamespace(stdout=b'{"truncated": true, "tree": []}')
    assert github_logo('owner/project', 'my-app', runner=fake_run, cache_root=tmp_path) is None
    assert not list(tmp_path.iterdir())


def test_ui_fetches_logo_after_registration():
    source = (Path(__file__).resolve().parents[1] / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert 'self._fetch_logo(data)' in source
    assert 'class LogoFetchWorker(QThread)' in source
    assert 'self.refresh()' in source


def test_failed_first_icon_falls_back_to_another_verified_image(tmp_path):
    def fake_run(cmd, **kwargs):
        if 'trees/HEAD' in cmd[-1]:
            return SimpleNamespace(stdout=json.dumps({'tree': [
                {'type': 'blob', 'path': 'assets/app.ico'},
                {'type': 'blob', 'path': 'assets/icon.png'}]}).encode())
        if cmd[-1].endswith('app.ico'):
            return SimpleNamespace(stdout=b'not an icon')
        return SimpleNamespace(stdout=b'\x89PNG\r\n\x1a\n12345')
    path = github_logo('owner/repo', 'my-app', runner=fake_run, cache_root=tmp_path)
    assert path.endswith('.png')
    assert Path(path).read_bytes().startswith(b'\x89PNG')
