import hashlib
import json
from pathlib import Path

import pytest

from common_setup_template import generate_setup
from packaging_contract import identity


def test_local_project_requires_real_url(tmp_path):
    with pytest.raises(ValueError, match='HTTPS'):
        identity(tmp_path, 'App', '1.3.3', 'Owner')


def test_generated_app_id_survives_display_name_and_version_change(tmp_path):
    first = identity(tmp_path, 'Old Name', '1.0', 'Owner', project_url='https://example.org/product')
    second = identity(tmp_path, 'New Name', '2.0', 'Owner', project_url='https://example.org/product/')
    assert first['app_id'] == second['app_id']
    assert first['app_id_policy'] == 'canonical-url-uuid'


def test_github_and_local_project_share_canonical_identity(tmp_path):
    remote = identity(tmp_path, 'Remote', '1.3.3', github='Owner/Repo')
    local = identity(tmp_path, 'Local', '1.3.3', 'Owner', project_url='https://github.com/owner/repo.git')
    assert remote['app_id'] == local['app_id']


def test_explicit_legacy_id_has_priority(tmp_path):
    result = identity(tmp_path, 'Renamed', '2.0', 'Owner',
                      project_url='https://example.org/app', app_id='Old-Installed-App')
    assert result['app_id'] == 'Old-Installed-App'


@pytest.mark.parametrize('url', ['https://', 'http://example.org', 'https://user:secret@example.org'])
def test_invalid_or_credential_urls_are_rejected(tmp_path, url):
    with pytest.raises(ValueError):
        identity(tmp_path, 'App', '1.3.3', 'Owner', project_url=url)


def test_package_json_homepage_is_used(tmp_path):
    (tmp_path / 'package.json').write_text('{"homepage":"https://example.org/app"}')
    assert identity(tmp_path, 'App', '1.3.3', 'Owner')['url'] == 'https://example.org/app'


def test_license_is_fingerprinted_and_included_in_template(tmp_path):
    text = b'Example license terms'
    (tmp_path / 'LICENSE.txt').write_bytes(text)
    (tmp_path / 'pilotage-package.json').write_text(json.dumps({
        'owner': 'Owner', 'url': 'https://example.org/app', 'license_file': 'LICENSE.txt'}))
    metadata = identity(tmp_path, 'App', '1.3.3')
    assert Path(metadata['license_file']).name == 'LICENSE.txt'
    assert metadata['license_sha256'] == hashlib.sha256(text).hexdigest()
    script = generate_setup('App', '1.3.3', 'App.exe', license_file='license.txt')
    assert 'LicenseFile=license.txt' in script


def test_project_license_cannot_escape_source(tmp_path):
    (tmp_path / 'pilotage-package.json').write_text(json.dumps({
        'owner': 'Owner', 'url': 'https://example.org/app', 'license_file': '../personal.txt'}))
    with pytest.raises(ValueError, match='göreli'):
        identity(tmp_path, 'App', '1.3.3')


def test_empty_license_is_rejected(tmp_path):
    license_path = tmp_path / 'LICENSE.txt'
    license_path.write_bytes(b'')
    with pytest.raises(ValueError, match='boş olmayan'):
        identity(tmp_path, 'App', '1.3.3', 'Owner', project_url='https://example.org/app',
                 license_file=license_path)


def test_cli_preserves_metadata_options(monkeypatch):
    import generic_exe
    captured = []
    monkeypatch.setattr('sys.argv', ['generic_exe.py', '--source', '.', '--output', '.',
                                  '--name', 'App', '--project-url', 'https://example.org/app',
                                  '--app-id', 'Legacy', '--license-file', 'LICENSE.txt'])
    monkeypatch.setattr(generic_exe, 'build', lambda args: captured.append(args))
    assert generic_exe.main() == 0
    assert captured[0].project_url == 'https://example.org/app'
    assert captured[0].app_id == 'Legacy'
    assert captured[0].license_file == Path('LICENSE.txt')


def test_version_uses_an_exact_tag_from_verified_checkout(tmp_path):
    import shutil
    import subprocess
    from generic_windows_setup import resolve_version
    if not shutil.which('git'):
        pytest.skip('Git unavailable')
    repository = tmp_path / 'checkout'
    repository.mkdir()
    def git(*arguments):
        subprocess.run(['git', '-c', 'safe.directory=' + str(repository),
                        '-c', 'user.name=Pilotage Test', '-c', 'user.email=test@example.invalid',
                        '-c', 'commit.gpgsign=false', *arguments], cwd=repository,
                       capture_output=True, check=True)
    git('init', '-q')
    git('commit', '--allow-empty', '-qm', 'version test')
    git('tag', 'v3.4.5')
    assert resolve_version(tmp_path, '', git_root=repository) == '3.4.5'
    assert resolve_version(tmp_path, '2.0', git_root=repository) == '2.0'
