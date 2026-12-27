"""Generic app-independent source-version binding and failed artifact retention."""
import json
from pathlib import Path

import pytest

from artifact_recovery import recover
from source_windows_recipe import discover, retarget_release


def create_recipe(tmp_path, *, script):
    folder = tmp_path / 'installer'
    folder.mkdir()
    (folder / 'build-windows.ps1').write_text(script, encoding='utf-8')
    (folder / 'Generic.iss').write_text(
        '[Setup]\nAppName=ExampleProduct\nAppPublisher=ExampleOrg\n'
        'AppVersion=2.5.0\nAppId={{01234567-89AB-CDEF-0123-456789ABCDEF}\n'
        'OutputDir=..\\release\nOutputBaseFilename=Example-Setup-2.5.0\n', encoding='utf-8')
    return folder


def test_generic_powershell_literal_filename_retargeted(tmp_path):
    folder = create_recipe(tmp_path, script=(
        "$output = 'Example-Setup-2.5.0.exe'\n"
        "Write-Output '2.5.0 is source version and should not change'\n"))
    plan = discover(tmp_path, environment={})
    updated, _ = retarget_release(tmp_path, plan, '4.1.0', {})
    assert updated['artifact'] == 'release/Example-Setup-4.1.0.exe'
    assert "'Example-Setup-4.1.0.exe'" in (folder/'build-windows.ps1').read_text()
    assert "'2.5.0 is source version" in (folder/'build-windows.ps1').read_text()
    import hashlib
    assert updated['recipe_sha256'][updated['script']] == hashlib.sha256((folder/'build-windows.ps1').read_bytes()).hexdigest()


def test_dynamic_script_is_not_modified(tmp_path):
    folder = create_recipe(tmp_path, script='$output = "Example-Setup-$version.exe"\n')
    original = (folder/'build-windows.ps1').read_bytes()
    plan, _ = retarget_release(tmp_path, discover(tmp_path, environment={}), '4.1.0', {})
    assert (folder/'build-windows.ps1').read_bytes() == original
    assert plan['artifact'] == 'release/Example-Setup-4.1.0.exe'


def test_common_recovery_keeps_verified_zip_untrusted(tmp_path):
    import zipfile
    job = tmp_path/'job'
    job.mkdir()
    artifact = tmp_path/'candidate.zip'
    with zipfile.ZipFile(artifact, 'w') as archive:
        archive.writestr('hello.txt', 'world')
    target = recover(artifact, job, stage='post-build-validation')
    assert target.read_bytes() == artifact.read_bytes()
    metadata = json.loads((target.parent/'recovery.json').read_text(encoding='utf-8'))
    assert metadata['status'] == 'failed-untrusted'
    assert metadata['signed'] is False and metadata['release_eligible'] is False
    with pytest.raises(ValueError):
        recover(artifact, job)
    assert target.exists()


def test_common_recovery_rejects_unknown_or_bad_files(tmp_path):
    job = tmp_path/'job'
    job.mkdir()
    invalid = tmp_path/'fake.exe'
    invalid.write_bytes(b'not a windows executable')
    with pytest.raises((ValueError, OSError)):
        recover(invalid, job)
    assert not (job/'failed-build-evidence').exists()


def test_workspace_retains_registered_candidate_after_late_failure(tmp_path, monkeypatch):
    from generic_exe import workspace, _RECOVERY_JOB, _RECOVERY_ARTIFACT
    import zipfile
    job = tmp_path/'job'
    job.mkdir()
    with pytest.raises(RuntimeError, match='late failure'):
        with workspace(tmp_path) as work:
            candidate = work/'validated.zip'
            with zipfile.ZipFile(candidate,'w') as archive:
                archive.writestr('payload','bytes')
            _RECOVERY_JOB.set(job)
            _RECOVERY_ARTIFACT.set(candidate)
            raise RuntimeError('late failure')
    assert (job/'failed-build-evidence'/'validated.zip').exists()


def test_custom_setup_name_updates_generic_literal_script(tmp_path):
    from inno_package_customization import apply
    folder = create_recipe(tmp_path, script="$expected = 'Example-Setup-2.5.0.exe'\n")
    plan, env = retarget_release(tmp_path, discover(tmp_path, environment={}), '4.1.0', {})
    assert 'Example-Setup-4.1.0.exe' in (folder/'build-windows.ps1').read_text()
    custom, _ = apply(tmp_path, plan, {'setup_name': 'Custom-{version}.exe'}, env)
    assert custom['artifact'] == 'release/Custom-4.1.0.exe'
    assert 'Custom-4.1.0.exe' in (folder/'build-windows.ps1').read_text()
