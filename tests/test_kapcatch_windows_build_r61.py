"""Kapcatch installer routing and adapter acceptance gates."""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import kapcatch_windows_build as adapter


def write(root, relative, data):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_recipe_requires_reviewed_files_and_new_outputs(tmp_path, monkeypatch):
    from path_safety import resolve_existing
    root = resolve_existing(tmp_path)
    paths = {name: write(root, name, name.encode()) for name in adapter.REVIEWED_FILES}
    monkeypatch.setattr(adapter, 'REVIEWED_FILES',
                        {name: sha256(path.read_bytes()).hexdigest() for name, path in paths.items()})
    args = SimpleNamespace(package_format='setup', name=adapter.NAME, version=adapter.VERSION,
                           publisher=adapter.NAME, app_id='{' + adapter.APP_ID + '}')
    profile = {'name': adapter.NAME, 'version': adapter.VERSION, 'recipe': adapter.RECIPE}
    assert adapter.validate_recipe(root, profile, args) == adapter.APP_ID
    args.package_format = 'portable'
    with pytest.raises(ValueError, match='Windows Setup'):
        adapter.validate_recipe(root, profile, args)
    args.package_format = 'setup'
    write(root, adapter.OUTPUT, b'pre-existing')
    with pytest.raises(ValueError, match='hazır çıktı'):
        adapter.validate_recipe(root, profile, args)
    paths[adapter.RECIPE].write_bytes(b'changed')
    with pytest.raises(ValueError, match='yeniden incelenmeli'):
        adapter.validate_recipe(root, profile, args)


def test_review_tracks_commands_instead_of_release_number(tmp_path, monkeypatch):
    from path_safety import resolve_existing

    root = resolve_existing(tmp_path)
    for version in ('0.4.0-rc1', '0.4.1', '0.5.0-rc2'):
        _, label, display = adapter.release_versions(version)
        files = {
            adapter.RECIPE: f"$manifest = [ordered]@{{ version='{version}'; files=$payloadHashes }}\n"
                            f'Write-Host "Windows installer: $root\\release\\Kapcatch-Setup-{label}.exe"\n',
            adapter.SETUP: f'#define MyAppVersion "{display}"\nOutputBaseFilename=Kapcatch-Setup-{label}\n',
            adapter.VERIFY: 'python -m unittest\n',
        }
        paths = {name: write(root, name, text.encode()) for name, text in files.items()}
        if version == '0.4.0-rc1':
            monkeypatch.setattr(adapter, 'REVIEWED_TEMPLATES', (
                {name: adapter.recipe_digest(path, name, version) for name, path in paths.items()},
            ))
        profile = {'name': adapter.NAME, 'version': version, 'recipe': adapter.RECIPE}
        assert adapter.reviewed_recipe(root, profile) is True
    paths[adapter.VERIFY].write_bytes(b'python -m unittest\nexit 0\n')
    with pytest.raises(ValueError, match='yeniden incelenmeli'):
        adapter.reviewed_recipe(root, profile)


def test_reviewed_source_replaces_stale_form_identity(tmp_path, monkeypatch):
    monkeypatch.setattr(adapter, 'reviewed_recipe', lambda source, profile: True)
    profile = {'name': 'Kapcatch', 'publisher': 'Kapcatch', 'version': '0.4.0-rc1',
               'app_id': adapter.APP_ID}
    args = SimpleNamespace(package_format='setup', name='PreviousApp', publisher='RepoOwner',
                           version='1.0.17', app_id='')
    with pytest.raises(ValueError, match='kaynak sürümünü kullanır'):
        adapter.validate_recipe(tmp_path, profile, args)
    assert adapter.validate_recipe(tmp_path, profile, args, use_source_identity=True) == adapter.APP_ID
    assert (args.name, args.publisher, args.version) == ('Kapcatch', 'Kapcatch', '0.4.0-rc1')


def test_generated_specs_preserve_original_source_even_after_failure(tmp_path):
    existing = write(tmp_path, 'desktop/Kapcatch.spec', b'original')
    generated = tmp_path / 'native-messaging/prism-native-host.spec'
    with pytest.raises(RuntimeError, match='compile failed'):
        with adapter.generated_specs(tmp_path):
            assert not existing.exists()
            existing.write_bytes(b'generated desktop')
            write(tmp_path, 'native-messaging/prism-native-host.spec', b'generated native')
            raise RuntimeError('compile failed')
    assert existing.read_bytes() == b'original'
    assert not generated.exists()


@pytest.mark.parametrize('version,missing_component', [('0.3.0', False), ('0.4.0-rc1', False), ('0.4.1', True)])
def test_adapter_runs_reviewed_recipe_and_checks_outputs(tmp_path, monkeypatch, version, missing_component):
    import build_receipt
    import packaging_contract
    from path_safety import resolve_existing

    root = resolve_existing(tmp_path)
    source = root / 'source'
    work = root / 'work'
    work.mkdir()
    write(source, adapter.RECIPE, b'reviewed')
    calls = []
    verified = []
    core, label, _ = adapter.release_versions(version)
    output = f'release/Kapcatch-Setup-{label}.exe'

    def run(command, cwd, *, env, timeout):
        calls.append((command, cwd))
        if cwd == work:
            write(Path(command[-1]), 'Scripts/python.exe', b'venv')
            return
        for name in adapter.PAYLOAD[:-1] if missing_component else adapter.PAYLOAD:
            write(source, name, b'fresh')
        write(source, output, b'setup')
        write(source, 'build-windows/motor/_internal/runtime.dll', b'runtime')
        write(source, 'build-windows/extension/src/popup/index.html', b'popup')
        write(source, 'build-windows/extension/manifest.json',
              json.dumps({'manifest_version': 3, 'name': adapter.NAME, 'version': core}).encode())
        assert env['PIP_REQUIRE_VIRTUALENV'] == 'true'
        assert str(work) in env['npm_config_cache']

    monkeypatch.setattr(build_receipt, 'verify_windows_pe', lambda path: verified.append(path))
    monkeypatch.setattr(packaging_contract, 'pe_architecture', lambda path: 'x64')
    monkeypatch.setattr(packaging_contract, 'verify_pe_metadata', lambda path, metadata: {'name': metadata['name']})
    metadata = {'name': adapter.NAME, 'version': version}
    options = dict(run=run, python_cmd=['python'],
                   tools={'powershell.exe': 'C:/Windows/powershell.exe', 'ISCC.exe': 'C:/Tools/ISCC.exe'})
    if missing_component:
        with pytest.raises(ValueError, match='deno.exe'):
            adapter.build_setup(source, work, {}, metadata, **options)
        return
    artifact, compiled = adapter.build_setup(source, work, {}, metadata, **options)
    assert artifact == source / output
    assert calls[-1][0][-2:] == ['-File', str(source / adapter.RECIPE)]
    assert calls[-1][1] == source
    assert artifact in verified
    assert metadata['format'] == 'setup' and metadata['architecture'] == 'x64'
    assert compiled == {'name': adapter.NAME}


def test_source_url_exception_requires_explicit_identity(tmp_path):
    from packaging_contract import identity
    with pytest.raises(ValueError, match='HTTPS'):
        identity(tmp_path, adapter.NAME, adapter.VERSION, adapter.NAME, app_id=adapter.APP_ID)
    with pytest.raises(ValueError, match='HTTPS'):
        identity(tmp_path, adapter.NAME, adapter.VERSION, adapter.NAME, allow_missing_url=True)
    result = identity(tmp_path, adapter.NAME, adapter.VERSION, adapter.NAME,
                      app_id=adapter.APP_ID, allow_missing_url=True)
    assert result['url'] == '' and result['app_id'] == adapter.APP_ID

def test_local_ico_uses_native_frame_for_display_scale():
    import struct
    import zlib
    from PySide6.QtWidgets import QApplication
    from expert_source_identity import source_icon_pixmap
    from test_expert_source_r60 import png_chunk

    app = QApplication.instance() or QApplication([])
    frames = []
    for edge, rgb in ((16, b'\xff\x00\x00'), (48, b'\x00\xff\x00'), (128, b'\x00\x00\xff')):
        png = (b'\x89PNG\r\n\x1a\n'
               + png_chunk(b'IHDR', struct.pack('>IIBBBBB', edge, edge, 8, 2, 0, 0, 0))
               + png_chunk(b'IDAT', zlib.compress((b'\0' + rgb * edge) * edge))
               + png_chunk(b'IEND', b''))
        frames.append((edge, png))
    header = struct.pack('<HHH', 0, 1, len(frames))
    offset = len(header) + 16 * len(frames)
    for edge, png in frames:
        header += struct.pack('<BBBBHHII', edge, edge, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    ico = header + b''.join(png for _, png in frames)

    regular = source_icon_pixmap(ico, 44)
    retina = source_icon_pixmap(ico, 44, 2)
    assert regular.width() == 44 and retina.width() == 88
    assert retina.devicePixelRatio() == 2
    assert regular.toImage().pixelColor(0, 0).name() == '#00ff00'
    assert retina.toImage().pixelColor(0, 0).name() == '#0000ff'
    assert source_icon_pixmap(b'invalid', 44).isNull()


def test_expert_build_button_launches_kapcatch_setup(tmp_path, monkeypatch):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton
    import time
    import main

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {'usage_mode': 'manual'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda self: None)
    project = tmp_path / 'src'
    write(project, 'RELEASE-INFO.json', json.dumps({'product': adapter.NAME, 'version': adapter.VERSION,
          'components': {'desktop': '0.3.0', 'extension': '0.3.0'},
          'installer': {'filename': 'Kapcatch-Setup-0.3.0.exe'}}).encode())
    write(project, adapter.RECIPE, b'sample')
    write(project, adapter.SETUP, b'AppPublisher=Kapcatch')
    write(project, 'desktop/Kapcatch.spec', b'Analysis(["desktop.py"])')
    write(project, 'desktop/desktop.py', b'')
    w = main.MainWindow()
    launches = []
    try:
        monkeypatch.setattr(w, '_launch', lambda command, *a, **kw: launches.append(command))
        monkeypatch.setattr(QMessageBox, 'question', lambda *a, **kw: QMessageBox.Yes)
        assert w._accept_expert_local_source(str(project))
        deadline = time.monotonic() + 6
        while w._expert_source_pending and time.monotonic() < deadline:
            QTest.qWait(20)
        assert w._expert_source_composite
        assert not w.selected_application_id()
        w.package_customization_prepare_automatic('0.3.0', str(tmp_path))
        assert w._expert_package_customization_verified
        w._open_expert_section('expert-build')
        button = next(b for b in w.stage_panels[3][1].findChildren(QPushButton)
                      if b.property('expertAction') == 'build')
        button.click()
        assert len(launches) == 1
        command = launches[0]
        assert command[command.index('--package-format') + 1] == 'setup'
        assert '--authorized' in command and '--entry' not in command and '--icon' not in command
    finally:
        w.close()
        app.processEvents()
