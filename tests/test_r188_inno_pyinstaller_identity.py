"""A nested Inno descriptor supplies source identity, not build permission."""
from pathlib import Path
from zipfile import ZipFile

from archive_metadata import preview_archive
from package_form_metadata import preview_fields
from source_manifest_profile import declared_profile
from source_manifest_readers import decode_manifest


def _sample():
    return {
        'requirements.txt': 'PySide6>=6\n',
        'VideoRipStudio.spec': "a = Analysis(['run_studio.py'])\n",
        'run_studio.py': '',
        'windows-build.json': '{"executable":"VideoRipStudio.exe"}',
        'build-windows.ps1': 'param([string]$Version)',
        'assets/app.ico': 'icon',
        'installer/VideoRipStudio.iss': (
            '#define AppVersion "0.3.1"\n[Setup]\n'
            'AppName=Video Rip Studio\nAppVersion={#AppVersion}\n'
            'AppPublisher=mburakharput\n'
            'AppId={{753B27C6-173F-4B53-A6DB-9048685C2F8D}\n'
        ),
    }


def test_nested_inno_identity_local_zip_and_shared_reader(tmp_path):
    files = _sample()
    folder = tmp_path / 'source'
    folder.mkdir()
    for name, content in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf8')
    source_zip = tmp_path / 'source.zip'
    with ZipFile(source_zip, 'w') as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    hints = declared_profile(files, lambda n: decode_manifest(n, files[n].encode()))
    for profile in (hints, preview_archive(source_zip), preview_fields(str(folder))):
        assert profile['name'] == 'Video Rip Studio', profile
        assert profile['version'] == '0.3.1'
        assert profile['publisher'] == 'mburakharput'
        assert profile['entry'] == 'run_studio.py'
        assert profile['icon'] == 'assets/app.ico' or Path(profile['icon']) == folder / 'assets/app.ico'


def test_ambiguous_inno_descriptors_do_not_choose_an_arbitrary_identity():
    files = _sample()
    files['installer/Alternative.iss'] = '[Setup]\nAppName=Wrong App\n'
    hints = declared_profile(files, lambda n: decode_manifest(n, files[n].encode()))
    assert not hints.get('name')
    assert hints['entry'] == 'run_studio.py'
