import json
import zipfile
import pytest
from special_preflight import inspect, PreflightError
from paketleyici import source_check


def test_nextjs_metadata(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'dependencies': {'next': '16'}, 'scripts': {'build': 'next build'}}))
    assert 'Next.js' in ' '.join(inspect(tmp_path, 'ogretmen-asistani'))


def test_nextjs_missing_script(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'dependencies': {'next': '16'}, 'scripts': {}}))
    with pytest.raises(PreflightError):
        inspect(tmp_path, 'ogretmen-asistani')


def test_isolated_local_teacher_copy_preflight_without_git_metadata(tmp_path, capsys):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'ogretmen-asistani', 'version': '0.1.0',
        'dependencies': {'next': '16'}, 'scripts': {'build': 'next build'},
    }))
    desktop = tmp_path / 'desktop'
    desktop.mkdir()
    (desktop / 'build-windows.ps1').write_text('$version = "1.0.1"')
    (desktop / 'setup.iss').write_text('#define AppVersion "1.0.1"')
    source_check(tmp_path, 'ogretmen-asistani', expected_version='1.0.1', local_copy=True)
    output = capsys.readouterr().out
    assert 'yalıtılmış yerel kaynak kopyası' in output
    assert 'yayın kaynağı kanıtı değildir' in output


def test_local_copy_does_not_bypass_teacher_version_guard(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'dependencies': {'next': '16'}, 'scripts': {'build': 'next build'},
    }))
    desktop = tmp_path / 'desktop'
    desktop.mkdir()
    (desktop / 'build-windows.ps1').write_text('$version = "1.0.1"')
    (desktop / 'setup.iss').write_text('#define AppVersion "1.0.1"')
    with pytest.raises(ValueError, match='yerel kaynak sürümleri uyuşmuyor'):
        source_check(tmp_path, 'ogretmen-asistani', expected_version='1.0.2', local_copy=True)


def test_verified_teacher_github_checkout_uses_same_profile_version_guard(tmp_path, monkeypatch, capsys):
    import subprocess
    import paketleyici
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'ogretmen-asistani', 'version': '0.1.0',
        'dependencies': {'next': '16'}, 'scripts': {'build': 'next build'},
    }))
    (tmp_path / '.git').mkdir()
    desktop = tmp_path / 'desktop'
    desktop.mkdir()
    (desktop / 'build-windows.ps1').write_text('$version = "1.0.1"')
    (desktop / 'setup.iss').write_text('#define AppVersion "1.0.1"')
    monkeypatch.setattr(paketleyici.subprocess, 'run',
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout='', stderr=''))
    source_check(tmp_path, 'ogretmen-asistani', expected_version='1.0.1', local_copy=False)
    assert 'Builder ve Inno Setup sürümü eşleşti: 1.0.1' in capsys.readouterr().out


def test_video_rip_valid_archive(tmp_path):
    name = 'VideoRipStudio_v0.3.1_Merkezi_Guncelleme_Kaynak.zip'
    (tmp_path / 'YAYIN_HAZIRLIK.md').write_text(name)
    with zipfile.ZipFile(tmp_path / name, 'w') as z:
        z.writestr('project/tools/build.ps1', 'test')
    assert 'Kaynak arşivi' in inspect(tmp_path, 'video-rip-studio')[0]


def test_video_rip_rejects_traversal(tmp_path):
    name = 'VideoRipStudio_v0.3.1_Merkezi_Guncelleme_Kaynak.zip'
    (tmp_path / 'YAYIN_HAZIRLIK.md').write_text(name)
    with zipfile.ZipFile(tmp_path / name, 'w') as z:
        z.writestr('../tools/build.ps1', 'test')
    with pytest.raises(PreflightError):
        inspect(tmp_path, 'video-rip-studio')


def test_video_rip_missing_archive(tmp_path):
    (tmp_path / 'YAYIN_HAZIRLIK.md').write_text('VideoRipStudio_v0.3.1_Kaynak.zip')
    with pytest.raises(PreflightError):
        inspect(tmp_path, 'video-rip-studio')
