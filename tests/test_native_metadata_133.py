from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='Windows PE resource APIs')


@pytest.fixture
def launcher(tmp_path):
    import PyInstaller
    source = Path(PyInstaller.__file__).parent / 'bootloader/Windows-64bit-intel/run.exe'
    if not source.is_file():
        pytest.skip('Unsigned x64 bootloader unavailable')
    target = tmp_path / 'Demo.exe'
    shutil.copy2(source, target)
    return target


def test_normalizes_all_existing_version_languages_without_execution(launcher):
    import stat
    from PyInstaller.utils.win32 import versioninfo
    from generic_windows_setup import write_version_info
    from native_metadata import normalize_generated_launcher
    import pefile
    old = write_version_info(launcher.parent / 'old.txt', 'Old', '9.0', 'Old vendor')
    info = versioninfo.load_version_info_from_text_file(str(old))
    handle = versioninfo.win32api.BeginUpdateResource(str(launcher), 0)
    versioninfo.win32api.UpdateResource(handle, 16, 1, info.toRaw(), 1033)
    versioninfo.win32api.EndUpdateResource(handle, 0)
    metadata = {'name': 'Demo', 'publisher': 'mburakharput', 'version': '1.3.3'}
    icon = Path(__file__).parents[1] / 'assets/packpilot.ico'
    launcher.chmod(stat.S_IREAD)
    result = normalize_generated_launcher(launcher, metadata, icon)
    assert result['version'] == '1.3.3' and result['embedded_icon']
    pe = pefile.PE(str(launcher))
    try:
        tables = [table for block in pe.FileInfo for entry in block
                  for table in getattr(entry, 'StringTable', [])]
        assert tables and all(table.entries[b'CompanyName'] == b'mburakharput' for table in tables)
    finally:
        pe.close()


def test_signed_launcher_is_never_rewritten(launcher, monkeypatch):
    from native_metadata import normalize_generated_launcher
    fake = SimpleNamespace(OPTIONAL_HEADER=SimpleNamespace(DATA_DIRECTORY=[SimpleNamespace(Size=1)] * 16), close=lambda: None)
    monkeypatch.setattr('pefile.PE', lambda *a, **k: fake)
    before = launcher.read_bytes()
    with pytest.raises(ValueError, match='İmza içeren'):
        normalize_generated_launcher(launcher, {'name': 'Demo', 'publisher': 'Owner', 'version': '1.0'}, 'app.ico')
    assert launcher.read_bytes() == before


def test_hardlinked_launcher_cannot_change_another_file(launcher):
    import os
    from native_metadata import normalize_generated_launcher
    alias = launcher.with_name('Shared.exe')
    try:
        os.link(launcher, alias)
    except PermissionError:
        pytest.skip('Environment denies hard-link creation')
    before = launcher.read_bytes()
    with pytest.raises(ValueError, match='bağlı'):
        normalize_generated_launcher(alias, {'name': 'Demo', 'publisher': 'Owner', 'version': '1.0'}, 'app.ico')
    assert launcher.read_bytes() == before


def test_multiple_link_guard_runs_before_resource_writes(launcher, monkeypatch):
    from native_metadata import normalize_generated_launcher
    original = Path.stat
    def stat(path, *args, **kwargs):
        if path == launcher and kwargs.get('follow_symlinks', True):
            return SimpleNamespace(st_nlink=2)
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'stat', stat)
    with pytest.raises(ValueError, match='bağlı'):
        normalize_generated_launcher(launcher, {'name': 'Demo', 'publisher': 'Owner', 'version': '1.0'}, 'app.ico')


def test_launcher_outside_owned_build_root_is_rejected(launcher):
    from native_metadata import normalize_generated_launcher
    other = launcher.parent / 'different-work'
    other.mkdir()
    with pytest.raises(ValueError, match='geçici çalışma'):
        normalize_generated_launcher(launcher, {'name': 'Demo', 'publisher': 'Owner', 'version': '1.0'},
                                     'app.ico', work_root=other)


def test_selected_icon_is_verified_not_just_presence(launcher):
    from native_metadata import ensure_generated_identity, icon_matches
    from project_brand_icon import prepare_automatic_icon
    metadata={'name':'Demo','publisher':'Owner','version':'1.3.3'}
    selected=Path(__file__).parents[1]/'assets/packpilot.ico'
    result=ensure_generated_identity(launcher,metadata,selected,work_root=launcher.parent)
    assert result['selected_icon_verified'] is True
    assert icon_matches(launcher,selected)
    work=launcher.parent/'neutral'
    work.mkdir()
    source=launcher.parent/'empty-source'
    source.mkdir()
    other=prepare_automatic_icon(source,work)
    assert not icon_matches(launcher,other)
    ensure_generated_identity(launcher,metadata,other,work_root=launcher.parent)
    assert icon_matches(launcher,other)
