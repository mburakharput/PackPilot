"""GitHub manifest failure diagnostics and safe partial-source behavior."""
import base64
import pytest
import github_repository_preview as github
from source_inspection_worker import inspection_diagnostic


def test_manifest_fetch_error_has_safe_path_and_category(monkeypatch):
    def fail(_endpoint, **_kwargs):
        raise ValueError('ghp_SECRET_API_OUTPUT')
    monkeypatch.setattr(github, '_api', fail)
    with pytest.raises(github.ManifestReadError) as caught:
        github._read_manifest('owner/repo', 'a'*40, 'desktop/package.json')
    error = caught.value
    assert error.kind == 'fetch'
    assert error.path == 'desktop/package.json'
    assert 'SECRET' not in str(error)
    code, stage, message = inspection_diagnostic('github', error)
    assert code == 'GH_MANIFEST_FETCH'
    assert 'desktop/package.json' in message and 'SECRET' not in message


@pytest.mark.parametrize('kind,expected', [
    ('fetch', 'GH_MANIFEST_FETCH'), ('parse', 'GH_MANIFEST_PARSE'),
    ('decode', 'GH_MANIFEST_DECODE'), ('size', 'GH_MANIFEST_SIZE'),
    ('format', 'GH_MANIFEST_FORMAT'), ('path', 'GH_MANIFEST_PATH')])
def test_manifest_failure_codes(kind, expected):
    assert inspection_diagnostic('github', github.ManifestReadError('desktop/app.json', kind))[0] == expected


def test_invalid_manifest_does_not_leak_body(monkeypatch):
    monkeypatch.setattr(github, '_api', lambda *_a, **_kw: {
        'type': 'file', 'encoding': 'base64',
        'content': base64.b64encode(b'{bad:ghp_PRIVATE}').decode()})
    with pytest.raises(github.ManifestReadError) as caught:
        github._read_manifest('owner/repo', 'a'*40, 'package.json')
    assert caught.value.kind == 'parse'
    assert 'PRIVATE' not in str(caught.value)


def test_missing_content_is_format_failure(monkeypatch):
    monkeypatch.setattr(github, '_api', lambda *_a, **_kw: {
        'type': 'file', 'encoding': 'base64'})
    with pytest.raises(github.ManifestReadError) as caught:
        github._read_manifest('owner/repo', 'a'*40, 'package.json')
    assert caught.value.kind == 'format'


def test_github_line_wrapped_base64_is_supported(monkeypatch):
    raw = b'{"name":"demo","version":"1.2.3"}'
    encoded = base64.b64encode(raw).decode()
    wrapped = encoded[:12] + '\n' + encoded[12:24] + '\n' + encoded[24:]
    monkeypatch.setattr(github, '_api', lambda *_a, **_kw: {
        'type': 'file', 'encoding': 'base64', 'content': wrapped})
    data = github._read_manifest('owner/repo', 'a'*40, 'package.json')
    assert data['version'] == '1.2.3'

def test_bad_manifest_yields_partial_card_not_total_failure(monkeypatch):
    from tests.test_r257_identity_backfill import emulate
    files = {'package.json': '{broken}',
             'pyproject.toml': '[project]\nname="desktop"\nversion="2.1.0"\n'}
    emulate(monkeypatch, files)
    result = github.preview_repository('fixture/product')
    assert result['version'] == '2.1.0'
    assert result['_metadata_partial'] is True
    assert result['_manifest_read_failures'].get('package.json') == 'parse'
