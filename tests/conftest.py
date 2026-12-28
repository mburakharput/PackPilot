"""Test-only isolated state; no application records or credentials in production."""
from functools import lru_cache
from pathlib import Path
import os
# Windows asyncio subclasses Popen at import time, before the per-test Git wrapper.
import asyncio
import subprocess
import sys
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('PACKPILOT_OFFLINE_TESTS', '1')

_QT_APP = None
_QT_FONTS_LOADED = False
ROOT = Path(__file__).resolve().parent.parent
import sys as _pp_boot_sys
from pathlib import Path as _pp_boot_Path
_pp_boot_root = str(_pp_boot_Path(__file__).resolve().parents[1])
if _pp_boot_root not in _pp_boot_sys.path:
    _pp_boot_sys.path.insert(0, _pp_boot_root)
from src._paths import ensure_paths as _ensure_pp_paths
_ensure_pp_paths()

_CORE_MODULES_DIR = str(ROOT / 'packpilot_core' / 'modules')
if _CORE_MODULES_DIR not in sys.path:
    sys.path.insert(0, _CORE_MODULES_DIR)
# Test-harness only: child processes spawned by tests inherit the same import
# roots, so a plain `python -m pytest` behaves like the official launcher.
# Production children get their paths from their own scripts (see *_cli.py).
os.environ['PYTHONPATH'] = os.pathsep.join(dict.fromkeys(
    [str(ROOT), _CORE_MODULES_DIR, *[p for p in os.environ.get('PYTHONPATH', '').split(os.pathsep) if p]]))


@pytest.fixture(autouse=True)
def _no_live_github_repository_listing(request, monkeypatch):
    """Opening Settings must not start a live GitHub request (and QThread) in tests."""
    if request.node.get_closest_marker('live_github_listing'):
        return
    try:
        from packpilot_core.ui.settings_github_mixin import SettingsGithubMixin
    except Exception:
        return
    monkeypatch.setattr(SettingsGithubMixin, '_refresh_settings_release_repositories', lambda self: None)
    # GUI tests must not leak background live `gh api` calls into later tests.
    if 'MainWindow(' in _test_source(str(getattr(request.module, '__file__', ''))):
        try:
            import github_project_catalog
        except Exception:
            return
        monkeypatch.setattr(github_project_catalog, 'available_repositories',
                            lambda *args, **kwargs: [])

@lru_cache(maxsize=1024)
def _test_source(filename):
    try:
        return Path(filename).read_text(encoding='utf-8-sig')
    except OSError:
        return ''


@pytest.fixture
def registered_sample_projects(tmp_path, monkeypatch):
    """Historical test names are explicit fixture records, never a built-in catalog."""
    import project_registry
    import github_sync
    import catalog
    original = project_registry.registry_path
    target = tmp_path / 'fixture-projects.json'
    examples = (
        ('packpilot','PackPilot','Package-Pilotage','windows'),
        ('rundows','RunDows','RunDows','windows'),
        ('mizansen','Mizansen','Mizansen','windows'),
        ('kapcatch','Kapcatch','Kapcatch','windows'),
        ('paranoya','ParaNoya','ParaNoya','windows'),
        ('mediasist','MediAsist','MediAsist','windows'),
        ('video-rip-studio','Video Rip Studio','Video-Rip-Studio','windows'),
        ('playlist-studio','Playlist Studio','Playlist-Studio','windows'),
        ('ogretmen-asistani','Öğretmen Asistanı','Ogretmen-Asistani','windows'),
        ('izrota','İzRota','IzRota','extension'),
        ('e-okul-yardimcisi','e-Okul Yardımcısı','E-Okul-Yardimcisi','extension'),
    )
    for slug, name, repo, kind in examples:
        project_registry.save_project(target, {'id':slug,'name':name,
            'repository':'mburakharput/'+repo,'kind':kind,'enabled':True})
    def fixture_path(*args, **kwargs):
        return target
    # Source modules deliberately retain imported function references. Patch
    # those references in the test process, without changing production APIs.
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename and str(filename).startswith(str(ROOT)) and getattr(module, 'registry_path', None) is original:
            monkeypatch.setattr(module, 'registry_path', fixture_path)
    monkeypatch.setattr(project_registry, 'registry_path', fixture_path)
    applications = dict(catalog.APPLICATIONS)
    categories = {key:dict(value) for key,value in catalog.CATEGORIES.items()}
    repositories = dict(github_sync.REPOSITORIES)
    github_sync.REPOSITORIES.update({slug:'mburakharput/'+repo for slug,_,repo,_ in examples})
    yield target
    catalog.APPLICATIONS.clear()
    catalog.APPLICATIONS.update(applications)
    for key, value in categories.items():
        catalog.CATEGORIES[key].clear()
        catalog.CATEGORIES[key].update(value)
    github_sync.REPOSITORIES.clear()
    github_sync.REPOSITORIES.update(repositories)


@pytest.fixture(autouse=True)
def isolated_legacy_application_maps():
    """Do not let a mock project's old in-memory catalog leak into later tests.

    User projects live in the validated registry; these maps are only temporary
    legacy UI adapters, never persistent membership or execution authority.
    """
    import catalog
    import github_sync
    applications = dict(catalog.APPLICATIONS)
    categories = {name: dict(rows) for name, rows in catalog.CATEGORIES.items()}
    repositories = dict(github_sync.REPOSITORIES)
    yield
    catalog.APPLICATIONS.clear()
    catalog.APPLICATIONS.update(applications)
    for name, rows in categories.items():
        if name in catalog.CATEGORIES:
            catalog.CATEGORIES[name].clear()
            catalog.CATEGORIES[name].update(rows)
    github_sync.REPOSITORIES.clear()
    github_sync.REPOSITORIES.update(repositories)


@pytest.fixture(autouse=True)
def isolated_qt_state(request, tmp_path, monkeypatch):
    """UI geometry tests must not migrate or read the user's real settings."""
    # Output preferences are user-scoped too. Tests must never read a real
    # Desktop/OneDrive destination or be affected by its ACLs.
    import output_paths
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', tmp_path / 'build-output.json')
    global _QT_APP, _QT_FONTS_LOADED
    source = _test_source(str(getattr(request.module, '__file__', '')))
    if 'MainWindow(' not in source:
        yield
        return
    # Keep headless source-level cases executable on machines without Qt.
    # Genuine GUI cases still require PySide6 and remain Windows acceptance tests.
    import importlib.util
    if importlib.util.find_spec('PySide6') is None:
        yield
        return
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFontDatabase
    _QT_APP = QApplication.instance() or QApplication([])
    if not _QT_FONTS_LOADED:
        for font in ('segoeui.ttf', 'seguisb.ttf', 'seguisym.ttf'):
            QFontDatabase.addApplicationFont(str(Path('C:/Windows/Fonts')/font))
        _QT_FONTS_LOADED = True
    import main
    import operation_queue_dialog
    profile = tmp_path / 'ui-profile'
    profile.mkdir()
    monkeypatch.setenv('USERPROFILE', str(profile))
    monkeypatch.setenv('APPDATA', str(profile/'AppData'))
    monkeypatch.setenv('LOCALAPPDATA', str(profile/'LocalAppData'))
    monkeypatch.setenv('GH_CONFIG_DIR', str(profile/'gh'))
    monkeypatch.delenv('GH_TOKEN', raising=False)
    monkeypatch.delenv('GITHUB_TOKEN', raising=False)
    monkeypatch.setattr(main, 'CONFIG_PATH', profile/'settings.json')
    monkeypatch.setattr(operation_queue_dialog, 'QUEUE_FILE', profile/'queue.json')
    if not getattr(request.module, 'OWNS_PROJECT_SETUP', False):
        from recovery_panel import RecoveryPanel
        from app_update_panel import AppUpdatePanel
        monkeypatch.setattr(RecoveryPanel, 'sync_github_repositories', lambda *args: None)
        monkeypatch.setattr(RecoveryPanel, '_queue_metadata_warmup', lambda *args: None)
        monkeypatch.setattr(AppUpdatePanel, 'automatic_check', lambda *args: None)
        if 'registry_path' not in source and any(name in source for name in ('RunDows','PackPilot','Kapcatch','APPLICATIONS')):
            request.getfixturevalue('registered_sample_projects')
    yield
    # Drain queued Qt events and stop any stray QThread children before teardown
    # so Python GC never aborts with "QThread: Destroyed while thread is still running".
    try:
        from PySide6.QtCore import QThread
        app = QApplication.instance()
        if app is not None:
            app.processEvents()
            for widget in app.topLevelWidgets():
                for thread in widget.findChildren(QThread):
                    if thread.isRunning():
                        thread.requestInterruption()
                        thread.quit()
                        thread.wait(2000)
            app.processEvents()
    except Exception:
        pass


@pytest.fixture(autouse=True)
def isolated_queue_state( tmp_path, monkeypatch):
    import tempfile
    import stat
    # Resolve every home-scoped preference below a test-owned directory;
    # no test may inspect or mutate the operator's real release settings.
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    temporary = tmp_path.parent / ('_system-temp-' + tmp_path.name)
    temporary.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
    # Only unlink links this test actually created; never follow their targets.
    original_symlink = os.symlink
    created_links = []
    base = tmp_path.parent.absolute()
    def symlink(source, destination, *args, **kwargs):
        target = Path(os.path.abspath(destination))
        if not target.is_relative_to(base) or kwargs.get('dir_fd') is not None:
            raise ValueError('Test bağlantısı ayrılmış test alanında olmalı')
        result = original_symlink(source, destination, *args, **kwargs)
        info = target.lstat()
        created_links.append((target, info.st_dev, info.st_ino, os.readlink(target)))
        return result
    monkeypatch.setattr(os, 'symlink', symlink)
    # UI creation must not rewrite the user's real persistent queue.
    try:
        import operation_queue_dialog
    except ImportError:
        # A generator fixture MUST yield once, even if optional Qt is
        # unavailable; otherwise unrelated pure-Python tests error.
        yield
        return
    monkeypatch.setattr(operation_queue_dialog, 'QUEUE_FILE', tmp_path / 'ui-queue.json')
    # A real bundled trust policy must not start live network checks in UI tests.
    import app_update_panel
    monkeypatch.setattr(app_update_panel.AppUpdatePanel, 'automatic_check', lambda self: None)
    # Headless tests must explicitly mock expected prompts, not wait forever.
    if os.environ.get('QT_QPA_PLATFORM') == 'offscreen':
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        def unexpected_dialog(parent, title, *args, **kwargs):
            pytest.fail('Beklenmeyen arayüz iletişim kutusu: ' + str(title))
        for name in ('warning', 'information', 'critical', 'question'):
            monkeypatch.setattr(QMessageBox, name, unexpected_dialog)
        def unexpected_file_dialog(*args, **kwargs):
            pytest.fail('Beklenmeyen dosya seçici: test seçimi taklit etmeli')
        for name in ('exec', 'getOpenFileName', 'getExistingDirectory', 'getSaveFileName'):
            monkeypatch.setattr(QFileDialog, name, unexpected_file_dialog)

    original_popen = subprocess.Popen
    def popen(command, *args, **kwargs):
        if isinstance(command, (list, tuple)) and command and Path(str(command[0])).name.lower() in {'git', 'git.exe'}:
            directory = kwargs.get('cwd')
            if '-C' in command:
                directory = command[command.index('-C') + 1]
            if directory is not None:
                candidate = Path(os.path.abspath(directory))
                if candidate.is_relative_to(tmp_path.absolute()) or candidate.is_relative_to(temporary.absolute()):
                    # Only this generated repository, only this child process.
                    command = [command[0], '-c', 'core.longpaths=true',
                               '-c', 'safe.directory=' + str(candidate), *command[1:]]
        return original_popen(command, *args, **kwargs)
    monkeypatch.setattr(subprocess, 'Popen', popen)
    yield
    from local_source_prepare import _path_has_link_component
    for link, device, inode, destination in reversed(created_links):
        try:
            info = link.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode) and (info.st_dev, info.st_ino) == (device, inode)
                and os.readlink(link) == destination
                and not _path_has_link_component(link.parent)):
            link.unlink()


def pytest_collection_modifyitems(items):
    for item in items:
        if item.path.is_relative_to(ROOT / "tests"):
            category = item.path.parent.name
            if category in ("unit", "integration", "ui", "windows", "sandbox", "security", "packaging"):
                item.add_marker(getattr(pytest.mark, category))


@pytest.fixture
def hardlink_pair(monkeypatch, request):
    """Exercise real links when possible, otherwise model only NTFS link count."""
    def create(source, alias):
        try:
            os.link(source, alias)
        except PermissionError as exc:
            if getattr(exc, "winerror", None) != 5:
                raise
            import stat
            import warnings
            warnings.warn("WinError 5: simulated st_nlink=2, real hardlink unavailable",
                          pytest.PytestWarning, stacklevel=2)
            request.node.user_properties.append(("hardlink_mode", "simulated"))
            alias.write_bytes(source.read_bytes())
            original_stat = Path.stat

            def linked_stat(path, *args, **kwargs):
                info = original_stat(path, *args, **kwargs)
                if path not in (source, alias):
                    return info
                fields = list(info)
                fields[stat.ST_NLINK] = 2
                # Keep Windows attributes and high-resolution timestamps.
                return os.stat_result(fields, info.__reduce__()[1][1])

            monkeypatch.setattr(Path, "stat", linked_stat)
        else:
            request.node.user_properties.append(("hardlink_mode", "native"))
            assert source.samefile(alias)
        assert source.stat().st_nlink == alias.stat().st_nlink == 2
    return create


# --- Merged from original tests/conftest.py ---

@pytest.fixture(autouse=True)
def isolated_regression_network(monkeypatch):
    """Test Center defaults cannot use real remote services or publisher sessions."""
    if os.environ.get('PACKPILOT_OFFLINE_TESTS') != '1':
        return
    import socket
    original = socket.socket.connect
    def connect(sock, address):
        if isinstance(address, tuple) and address[0] not in ('127.0.0.1', '::1', 'localhost'):
            raise OSError('Test Merkezi: canlı ağ erişimi kapalı; sahte bağımlılık kullanın.')
        return original(sock, address)
    monkeypatch.setattr(socket.socket, 'connect', connect)


@pytest.fixture(autouse=True)
def windows_symlink_capability(request, tmp_path):
    needs_link = ('symlink' in request.node.name or request.node.name in {
        'test_package_scan_rejects_link', 'test_unsafe_source_link_denied',
        'test_empty_output_and_links_are_rejected', 'test_python_link_is_rejected'})
    if os.name != 'nt' or not needs_link:
        return
    target = tmp_path / '.symlink-capability-target'
    link = tmp_path / '.symlink-capability-link'
    target.write_bytes(b'probe')
    try:
        link.symlink_to(target)
    except OSError as exc:
        if getattr(exc, 'winerror', None) == 1314:
            pytest.skip('Windows symbolic-link privilege is unavailable; run this security test with link support')
        raise
    finally:
        link.unlink(missing_ok=True)
        target.unlink(missing_ok=True)


@pytest.fixture
def registered_test_apps(tmp_path_factory, monkeypatch):
    """Real isolated user registry for legacy multi-app security regression cases.

    Only opted-in tests see these projects; production catalog stays empty and
    authorization checks still require actual validated registration.
    """
    import project_registry
    import github_sync
    import release_flow
    registry = tmp_path_factory.mktemp('registered-test-apps') / 'projects.json'
    monkeypatch.setattr(project_registry, 'registry_path', lambda *args, **kwargs: registry)
    monkeypatch.setattr(github_sync, 'registry_path', lambda *args, **kwargs: registry)
    monkeypatch.setattr(release_flow, 'registry_path', lambda *args, **kwargs: registry)
    # Modules importing registry_path by value must see the same isolated
    # registry as modules resolving it dynamically. Keep this strictly opt-in.
    import sys
    for module_name in ('common_build_adapter', 'common_local_build', 'application_profiles',
                        'workflow', 'release_from_result', 'setup_integration'):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, 'registry_path'):
            monkeypatch.setattr(module, 'registry_path', lambda *args, **kwargs: registry)
    projects = {}
    for app in ('packpilot', 'mizansen', 'rundows', 'izrota', 'kanalizasyon', 'mediasist', 'ogretmen-asistani', 'playlist-studio', 'e-okul-yardimcisi'):
        repository = 'test-owner/' + app
        project_registry.save_project(registry, {
            'id': app, 'name': app, 'repository': repository,
            'kind': 'windows', 'source_type': 'github', 'enabled': True,
        })
        monkeypatch.setitem(github_sync.REPOSITORIES, app, repository)
        projects[app] = repository
    return projects
