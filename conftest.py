"""Test-only isolated state; no application records or credentials in production."""
from functools import lru_cache
from pathlib import Path
import os
import re
import sys
import pytest

_QT_APP = None
_QT_FONTS_LOADED = False
ROOT = Path(__file__).parent
import sys as _pp_boot_sys
from pathlib import Path as _pp_boot_Path
_pp_boot_root = str(_pp_boot_Path(__file__).resolve().parent)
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
        return
    # Keep headless source-level cases executable on machines without Qt.
    # Genuine GUI cases still require PySide6 and remain Windows acceptance tests.
    import importlib.util
    if importlib.util.find_spec('PySide6') is None:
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
    revisions = re.findall(r'_r([0-9]+)', request.module.__file__)
    legacy = not revisions or max(map(int,revisions)) < 175
    if legacy:
        from recovery_panel import RecoveryPanel
        from app_update_panel import AppUpdatePanel
        monkeypatch.setattr(RecoveryPanel, 'sync_github_repositories', lambda *args: None)
        monkeypatch.setattr(RecoveryPanel, '_queue_metadata_warmup', lambda *args: None)
        monkeypatch.setattr(AppUpdatePanel, 'automatic_check', lambda *args: None)
        if 'registry_path' not in source and any(name in source for name in ('RunDows','PackPilot','Kapcatch','APPLICATIONS')):
            request.getfixturevalue('registered_sample_projects')
