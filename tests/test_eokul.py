import json
import subprocess
from pathlib import Path
import pytest
from paketleyici import eokul


@pytest.fixture(autouse=True)
def trust_only_synthetic_repository(tmp_path, monkeypatch):
    # Managed Windows environments can give newly created fixtures a different
    # owner. Scope Git's exception to this test's disposable directory only.
    monkeypatch.setenv('GIT_CONFIG_COUNT', '1')
    monkeypatch.setenv('GIT_CONFIG_KEY_0', 'safe.directory')
    monkeypatch.setenv('GIT_CONFIG_VALUE_0', str(tmp_path))


def fixture(tmp_path):
    (tmp_path / 'manifest.json').write_text(json.dumps({
        'manifest_version': 3, 'version': '2.12.6',
        'background': {'service_worker': 'background.js'},
        'action': {'default_popup': 'popup.html'},
        'content_scripts': [{'js': ['content.js']}]
    }), encoding='utf-8')
    for name in ('background.js', 'popup.html', 'content.js'):
        (tmp_path / name).write_text('test', encoding='utf-8')
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    subprocess.run(['git', '-C', str(tmp_path), 'add', '.'], check=True)
    return tmp_path


def test_package_and_checksum(tmp_path):
    source = fixture(tmp_path)
    result = eokul(source, package=True, expected_version='2.12.6')
    import hashlib, zipfile
    with zipfile.ZipFile(result) as archive:
        assert set(archive.namelist()) == {'manifest.json', 'background.js', 'popup.html', 'content.js'}
    assert hashlib.sha256(result.read_bytes()).hexdigest() in (source/'dist'/'E-Okul-SHA256SUMS-TEST.txt').read_text()


def test_version_mismatch(tmp_path):
    source = fixture(tmp_path)
    with pytest.raises(ValueError, match='Sürüm uyuşmuyor'):
        eokul(source, expected_version='9.9.9')


def test_missing_files_rejected(tmp_path):
    source = fixture(tmp_path)
    (source/'content.js').unlink()
    with pytest.raises(ValueError):
        eokul(source, package=True)


def test_no_wildcard(tmp_path):
    source = fixture(tmp_path)
    path = source/'manifest.json'
    data = json.loads(path.read_text())
    data['web_accessible_resources'] = [{'resources': ['vendor/*.js'], 'matches': ['https://example.org/*']}]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='Wildcard'):
        eokul(source)
