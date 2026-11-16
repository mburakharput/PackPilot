import json
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from common_setup_template import generate_setup
from generic_exe import workspace
from generic_windows_setup import resolve_version
from owned_workspace import cleanup, register
from packaging_contract import identity, measured_sha256, validate_progress


def test_github_owner_cannot_be_replaced_by_publisher(tmp_path):
    result = identity(tmp_path, 'App', '1.3.3', 'Other', 'owner/Repo')
    assert result['publisher'] == 'owner'
    assert result['url'] == 'https://github.com/owner/Repo'


def test_explicit_identity_survives_rename_and_version(tmp_path):
    (tmp_path / 'pilotage-package.json').write_text(json.dumps(
        {'app_id': 'permanent-id', 'owner': 'Local Owner', 'url': 'https://example.org'}))
    a = identity(tmp_path, 'Old', '1.0')
    b = identity(tmp_path, 'New', '2.0')
    assert a['app_id'] == b['app_id'] == 'permanent-id'


def test_legacy_app_id_is_preserved(tmp_path):
    (tmp_path / 'pilotage-package.json').write_text(json.dumps(
        {'app_id': 'Legacy App', 'url': 'https://example.org/legacy'}))
    assert identity(tmp_path, 'Legacy App', '2.0', 'Owner')['app_id'] == 'Legacy App'


def test_missing_local_owner_blocks(tmp_path):
    with pytest.raises(ValueError):
        identity(tmp_path, 'App', '1.0')


@pytest.mark.parametrize('value', ['bad\nSetup=yes', 'x{app}', '"bad'])
def test_identity_rejects_script_injection(tmp_path, value):
    with pytest.raises(ValueError):
        identity(tmp_path, 'App', '1.0', value)


def test_missing_version_blocks_instead_of_fabrication(tmp_path):
    with pytest.raises(ValueError):
        resolve_version(tmp_path, '')
    assert resolve_version(tmp_path, '1.3.3') == '1.3.3'


@pytest.mark.parametrize('name,contents', [('VERSION', '2.6.1\n'), ('RELEASE-INFO.json', '{"version":"2.6.1"}')])
def test_common_version_resolution_reads_release_metadata(tmp_path, name, contents):
    path = tmp_path / name
    path.write_text(contents, encoding='utf-8')
    assert resolve_version(tmp_path, '') == '2.6.1'
    path.write_text(contents.replace('2.6.1', '2.6.2'), encoding='utf-8')
    assert resolve_version(tmp_path, '') == '2.6.2'


@pytest.mark.parametrize('arch', ['x64', 'x86', 'arm64'])
def test_setup_contract(arch):
    text = generate_setup('App', '1.3.3', 'App.exe', publisher='Owner', per_user=True,
                          app_id='permanent-id', url='https://example.org', architecture=arch)
    for setting in ['AppId=permanent-id', 'PrivilegesRequired=lowest',
                    'PrivilegesRequiredOverridesAllowed=dialog', 'Tasks: startmenuicon',
                    'Tasks: desktopicon', 'UsePreviousTasks=yes', 'Uninstallable=yes']:
        assert setting in text
    assert '[UninstallDelete]' not in text
    assert 'Setup-' + arch in text


def test_readonly_git_pack_is_removed_without_touching_neighbors(tmp_path):
    neighbor = tmp_path / 'personal.txt'
    neighbor.write_text('keep')
    with workspace(tmp_path) as root:
        pack = root / 'checkout' / '.git' / 'objects' / 'pack'
        pack.mkdir(parents=True)
        file = pack / 'test.pack'
        file.write_bytes(b'git evidence')
        file.chmod(stat.S_IREAD)
    assert not root.exists()
    assert neighbor.read_text() == 'keep'


def test_owner_tampering_retains_workspace(tmp_path):
    root = tmp_path / 'owned'
    root.mkdir()
    owner = register(root)
    (root / '.pilotage-workspace-owner.json').write_text('{}')
    with pytest.raises(ValueError, match='OWNER_MISMATCH'):
        cleanup(root, tmp_path, owner)
    assert root.exists()


def test_private_key_is_retained(tmp_path):
    root = tmp_path / 'owned'
    root.mkdir()
    owner = register(root)
    (root / 'personal.pem').write_text('keep')
    with pytest.raises(ValueError, match='PRIVATE_KEY'):
        cleanup(root, tmp_path, owner)
    assert (root / 'personal.pem').exists()


def test_hash_reports_real_bytes(tmp_path, capsys):
    import hashlib
    file = tmp_path / 'sample'
    file.write_bytes(b'actual bytes')
    assert measured_sha256(file) == hashlib.sha256(b'actual bytes').hexdigest()
    events = [json.loads(line.split('=', 1)[1]) for line in capsys.readouterr().out.splitlines()]
    assert events[-1]['completed'] == events[-1]['total'] == 12


def test_unknown_work_has_no_percentage():
    assert validate_progress({'phase': 'build'})['percent'] is None
    with pytest.raises(ValueError):
        validate_progress({'completed': 11, 'total': 10})


def test_cancel_owned_command_stops_before_child_finishes(tmp_path):
    from process_tree import run_owned_command
    started = time.monotonic()
    with pytest.raises(InterruptedError):
        run_owned_command([sys.executable, '-c', 'import time; time.sleep(30)'],
                          timeout=10, cancelled=lambda: time.monotonic() - started > .5)
    assert time.monotonic() - started < 8


@pytest.mark.parametrize('filename,content', [
    ('pyproject.toml', '[project]\nversion="1.3.3"'),
    ('App.csproj', '<Project><PropertyGroup><Version>1.3.3</Version></PropertyGroup></Project>'),
    ('pom.xml', '<project><version>1.3.3</version></project>'),
    ('CMakeLists.txt', 'project(App VERSION 1.3.3)'),
    ('build.gradle.kts', 'version = "1.3.3"'),
])
def test_native_project_versions(tmp_path, filename, content):
    (tmp_path / filename).write_text(content, encoding='utf-8')
    assert resolve_version(tmp_path, '') == '1.3.3'


def test_java_requires_real_jpackage_and_explicit_main_jar(tmp_path):
    from java_windows_adapter import recipe
    with pytest.raises(ValueError, match='main_jar'):
        recipe(tmp_path, 'setup', locator=lambda _: None)
    (tmp_path / 'pilotage-package.json').write_text('{"java":{"main_jar":"App.jar"}}')
    with pytest.raises(ValueError, match='jpackage'):
        recipe(tmp_path, 'setup', locator=lambda _: None)
    assert recipe(tmp_path, 'setup', locator=lambda _: 'jpackage.exe')['main_jar'] == 'App.jar'


def test_upgrade_preserves_declared_settings_and_history():
    text = generate_setup('App', '1.3.3', 'App.exe', include_tree=True,
                          preserve_files=['settings.json', 'history.json'])
    assert 'Excludes: "settings.json,history.json"' in text
    assert text.count('onlyifdoesntexist uninsneveruninstall') == 2
    with pytest.raises(ValueError):
        generate_setup('App', '1.3.3', 'App.exe', include_tree=True, preserve_files=['App.exe'])


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows exclusive file handle')
def test_real_windows_lock_reports_code_and_keeps_retry_owner(tmp_path):
    import ctypes
    from ctypes import wintypes
    from owned_workspace import failure, MARKER
    root = tmp_path / 'locked-work'
    root.mkdir()
    owner = register(root)
    file = root / 'locked.txt'
    file.write_text('owned test file')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                   ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateFileW(str(file), 0x80000000, 0, None, 3, 0, None)
    assert handle != ctypes.c_void_p(-1).value
    try:
        with pytest.raises(OSError) as captured:
            cleanup(root, tmp_path, owner)
        detail = failure(captured.value, root)
        assert detail['code'] in (5, 32, 33)
        assert 'locked.txt' in detail['failed_path']
        assert (root / MARKER).exists()
        assert isinstance(detail['lock_owner']['processes'], list)
    finally:
        kernel.CloseHandle(handle)
    cleanup(root, tmp_path, owner)
    assert not root.exists()


def test_electron_requires_complete_unpacked_runtime(tmp_path):
    from electron_windows_adapter import unpacked_payloads
    app = tmp_path / 'dist' / 'win-unpacked'
    app.mkdir(parents=True)
    (app / 'App.exe').write_bytes(b'candidate')
    with pytest.raises(ValueError, match='app.asar'):
        unpacked_payloads(tmp_path)
    (app / 'resources').mkdir()
    (app / 'resources' / 'app.asar').write_bytes(b'application resources')
    assert unpacked_payloads(tmp_path) == [(app, app / 'App.exe')]


def test_cleanup_status_is_separate_from_delivered_file(tmp_path):
    status = {}
    with workspace(tmp_path, status=status) as root:
        (root / 'source.txt').write_text('temporary')
    assert status['status'] == 'completed'
    assert not root.exists()
