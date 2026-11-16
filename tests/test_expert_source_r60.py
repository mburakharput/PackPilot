"""Source-first Expert Mode and metadata transport regression tests."""
import base64
import json
import struct
import time
import zlib
from zipfile import ZipFile, ZipInfo

import pytest

from expert_project_profile import inspect_profile, validation_problems

def png_chunk(kind, contents):
    return struct.pack('>I', len(contents)) + kind + contents + struct.pack('>I', zlib.crc32(kind + contents))


ICON = (b'\x89PNG\r\n\x1a\n'
        + png_chunk(b'IHDR', struct.pack('>IIBBBBB', 16, 16, 8, 2, 0, 0, 0))
        + png_chunk(b'IDAT', zlib.compress((b'\x00' + b'\x40\x80\xff' * 16) * 16))
        + png_chunk(b'IEND', b''))
PYPROJECT = '[project]\nname="Example"\nversion="2.4.1"\nauthors=[{name="Maker"}]\n'
FILES = {'pyproject.toml': PYPROJECT, 'main.py': 'raise RuntimeError("Do not execute preview")',
         'tests/test_example.py': 'def test_example(): assert True',
         'example.spec': '', 'assets/app.png': ICON}


def populate(root, files):
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode() if isinstance(data, str) else data)


def archive(path, files):
    with ZipFile(path, 'w') as out:
        for name, data in files.items():
            out.writestr(name, data)


def test_no_application_required_for_profile_validation():
    values = {'name': 'Demo', 'version': '1.0', 'entry': 'main.py'}
    assert not validation_problems(('', 'computer', 'project.zip'), values)
    assert validation_problems(('', 'computer', 'project.zip'), values, local_exists=False)
    assert validation_problems(('registered', 'computer', ''), values)


def test_windows_suite_folder_zip_and_release_wrapper(tmp_path):
    files = {
        'RELEASE-INFO.json': json.dumps({'product': 'Example', 'version': '1.2.3',
            'components': {'desktop': '1.2.3', 'extension': '1.2.3'},
            'installer': {'filename': 'Example.exe'}}),
        'desktop/Example.spec': 'raise RuntimeError("metadata only")\nAnalysis(["desktop.py"])',
        'desktop/desktop.py': '', 'host/helper.spec': '',
        'installer/build-windows.ps1': 'throw "metadata only"',
        'installer/Example.iss': '[Setup]\nAppPublisher=Example Studio',
        'branding/example.ico': ICON, 'extension/package.json': '{"name":"example-extension"}',
        'tests/test_example.py': 'def test_example(): assert True',
    }
    root = tmp_path / 'release' / 'source'
    populate(root, files)
    (root.parent / 'Example.exe').write_bytes(b'ignored')
    bundle = tmp_path / 'release.zip'
    archive(bundle, {'wrapper/Example.exe': 'ignored',
                     **{'wrapper/source/' + name: data for name, data in files.items()}})
    for source in (root, root.parent, bundle):
        result = inspect_profile(str(source), include_icon=True)
        assert result['name'] == 'Example' and result['version'] == '1.2.3'
        assert result['publisher'] == 'Example Studio'
        assert result['entry'] == 'desktop/desktop.py'
        assert result['recipe'] == 'installer/build-windows.ps1'
        assert result['test_recipe'] == 'python -m pytest -q tests'
        assert result['_icon_bytes'] == ICON


@pytest.mark.parametrize('invalid', ['../escape.py', 'Main.py', 'link.png'])
def test_zip_preview_rejects_unsafe_inventory(tmp_path, invalid):
    path = tmp_path / 'unsafe.zip'
    with ZipFile(path, 'w') as out:
        for name, data in FILES.items():
            out.writestr(name, data)
        item = ZipInfo(invalid)
        if invalid == 'link.png':
            item.create_system = 3
            item.external_attr = 0o120777 << 16
        out.writestr(item, b'main.py')
    with pytest.raises(ValueError):
        inspect_profile(str(path), include_icon=True)


def test_dotnet_app_with_test_project_and_nested_icon(tmp_path):
    populate(tmp_path, {
        'Client/Client.csproj': '<Project><PropertyGroup><Product>Client</Product><Version>2.0.1</Version>'
                               '<ApplicationIcon>app.png</ApplicationIcon></PropertyGroup></Project>',
        'tests/Client.Tests/Client.Tests.csproj': '<Project/>',
        'Client/app.png': ICON,
    })
    profile = inspect_profile(str(tmp_path), include_icon=True)
    assert profile['name'] == 'Client'
    assert profile['recipe'] == 'Client/Client.csproj'
    assert profile['test_recipe'] == 'dotnet test tests/Client.Tests/Client.Tests.csproj'
    assert profile['_icon_bytes'] == ICON


def test_source_first_eight_expert_stages(tmp_path, monkeypatch):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox
    import github_repository_preview as github
    import main
    from expert_stage_layout import STAGES

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {'usage_mode': 'manual'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda self: None)
    window = main.MainWindow()
    sha = 'a' * 40
    repo = 'example/pilot'
    api_calls = []

    def github_api(endpoint):
        api_calls.append(endpoint)
        if endpoint == 'repos/' + repo:
            return {'full_name': repo, 'default_branch': 'main'}
        if endpoint.endswith('/commits/main'):
            return {'sha': sha}
        if endpoint.endswith('/git/trees/' + sha + '?recursive=1'):
            return {'tree': [{'type': 'blob', 'path': name, 'mode': '100644'} for name in FILES]}
        name, commit = endpoint.split('/contents/')[1].split('?ref=')
        assert commit == sha
        raw = FILES[name]
        raw = raw.encode() if isinstance(raw, str) else raw
        return {'type': 'file', 'encoding': 'base64', 'size': len(raw),
                'content': base64.b64encode(raw).decode()}

    monkeypatch.setattr(github, '_api', github_api)
    launches = []
    monkeypatch.setattr(window, '_launch', lambda command, *a, **kw: launches.append(command))
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **kw: QMessageBox.Yes)

    def wait_for_profile():
        deadline = time.monotonic() + 6
        while window._expert_source_pending and time.monotonic() < deadline:
            QTest.qWait(20)
        assert not window._expert_source_pending and not window._expert_source_error

    def check_stages():
        assert not window.selected_application_id()
        assert window.expert_profile_inputs['name'].text() == 'Example'
        for index, route, _, _ in STAGES:
            window._open_expert_section(route)
            section = window._expert_stage_sections[index]
            assert section['source_title'].text() == 'Example'
            # The approved compact card separates the source caption from
            # technical metadata; version is no longer in the status label.
            assert 'Kaynak:' in section['status'].text()
            assert '2.4.1' in section['technical_metadata'].text()
            assert not section['source_icon'].pixmap().isNull()
        # Publisher belongs to its dedicated signing-stage context field.
        assert 'Maker' in dict(window._expert_stage_sections[5]['context_rows'])['Yayıncı'].text()
        assert 'pytest' in dict(window._expert_stage_sections[2]['context_rows'])['Test yöntemi'].text()
        assert 'example.spec' in dict(window._expert_stage_sections[3]['context_rows'])['Derleme tarifi'].text()
        assert 'Anahtar doğrulanmadı' in dict(window._expert_stage_sections[5]['context_rows'])['İmza anahtarı'].text()

    try:
        project = tmp_path / 'local'
        populate(project, FILES)
        wrapped = tmp_path / 'wrapped.zip'
        archive(wrapped, {'project/' + name: data for name, data in FILES.items()})

        for source in (project, wrapped):
            assert window._accept_expert_local_source(str(source))
            wait_for_profile()
            check_stages()

        window._open_expert_section('expert-source')
        window._set_source_mode('github')
        window.expert_source_repository.setText('https://github.com/' + repo)
        window.expert_source_repository.editingFinished.emit()
        wait_for_profile()
        check_stages()
        assert window._expert_source_commit == sha and api_calls
        window._run_expert_action('test')
        assert launches[-1][-2:] == ['--test-only', '--authorized']
        assert launches[-1][2:6] == ['--github', repo, '--expected-commit', sha]
        window.package_customization_prepare_automatic('2.4.1', str(tmp_path))
        assert window._expert_package_customization_verified
        window._run_expert_action('build')
        assert '--expected-commit' in launches[-1] and '--test-only' not in launches[-1]
    finally:
        window.close()
        app.processEvents()
