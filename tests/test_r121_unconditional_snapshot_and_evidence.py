"""General regression for unknown/indirect Git use and verified partial builds."""
import hashlib
import shutil
import subprocess
from pathlib import Path
import pytest
from source_windows_recipe import build, discover


def project(tmp_path, script='Write-Output "Building"'):
    installer = tmp_path / 'installer'
    installer.mkdir()
    (installer / 'build-windows.ps1').write_text(script, encoding='utf-8')
    (installer / 'Demo.iss').write_text(
        '[Setup]\nAppName=Demo\nAppPublisher=Publisher\nAppVersion=0.4.0-rc1\n'
        'OutputDir=..\\release\nOutputBaseFilename=Demo-Setup\n', encoding='utf-8')
    (tmp_path / 'readme.md').write_text('original verified source', encoding='utf-8')
    return discover(tmp_path)


def tools():
    return {'PowerShell':'powershell.exe', 'Inno Setup':'/inno/ISCC.exe'}


def test_indirect_script_uses_git_archive_even_without_detectable_syntax(tmp_path, monkeypatch, capsys):
    if not shutil.which('git'):
        pytest.skip('Git is not installed')
    plan = project(tmp_path, '$command = "g" + "it"\n# archive issued in helper')
    from source_windows_recipe import _needs_snapshot_git
    assert not _needs_snapshot_git(tmp_path/'installer/build-windows.ps1')
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda p: None)
    def run(command, cwd, **kwargs):
        assert (cwd/'.git').is_dir()
        result = subprocess.run(['git','archive','--format=tar','HEAD'], cwd=cwd,
                                capture_output=True, check=True)
        assert result.stdout.startswith(b'readme.md') or len(result.stdout)>1024
        artifact = cwd/plan['artifact']
        artifact.parent.mkdir()
        artifact.write_bytes(b'EXE')
    build(tmp_path, plan, {}, run=run, tools=tools(), package_version='0.4.0')
    log = capsys.readouterr().out
    assert 'SOURCE_GIT_SNAPSHOT=' in log
    assert 'SOURCE_RECIPE_VERSION_VARIANT=' in log
    assert not (tmp_path/'readme.md').read_text() != 'original verified source'


def test_different_major_source_and_delivery_versions_fail_before_build(tmp_path):
    plan = project(tmp_path)
    def fail_run(*args, **kwargs):
        raise AssertionError('Should fail before starting expensive compiler')
    with pytest.raises(ValueError, match='ana sürümü uyuşmuyor'):
        build(tmp_path, plan, {}, run=fail_run, tools=tools(), package_version='0.5.0')
    assert not (tmp_path/'.git').exists()


def test_postbuild_failed_setup_saved_only_as_failure_evidence(tmp_path, monkeypatch, capsys):
    plan = project(tmp_path)
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda p: None)
    job = tmp_path.parent/'job'
    job.mkdir()
    def failing_run(command, cwd, **kwargs):
        exe = cwd/plan['artifact']
        exe.parent.mkdir(exist_ok=True)
        exe.write_bytes(b'VALIDATED-PE')
        raise subprocess.CalledProcessError(1, command)
    with pytest.raises(subprocess.CalledProcessError):
        build(tmp_path, plan, {}, run=failing_run, tools=tools(), recovery_dir=job)
    saved = job/'failed-build-evidence'/'Demo-Setup.exe'
    assert saved.read_bytes() == b'VALIDATED-PE'
    assert hashlib.sha256(saved.read_bytes()).hexdigest() in (saved.parent/'NOT-A-RELEASE.txt').read_text()
    assert 'SOURCE_RECIPE_SETUP_PRESERVED=' in capsys.readouterr().out
    assert not list(job.glob('*.json'))


def test_existing_recovery_evidence_not_overwritten(tmp_path):
    from source_windows_recipe import _preserve_failed_setup
    job = tmp_path/'job'
    job.mkdir()
    evidence = job/'failed-build-evidence'
    evidence.mkdir()
    (evidence/'keep.txt').write_text('keep')
    exe = tmp_path/'demo.exe'
    exe.write_bytes(b'EXE')
    with pytest.raises(ValueError, match='zaten bulunuyor'):
        _preserve_failed_setup(exe, job)
    assert (evidence/'keep.txt').read_text() == 'keep'
