"""Regression checks for PackPilot self-packaging identity gates."""
import json
from pathlib import Path
import zipfile
import pytest

from packpilot_package import check_identity, package, verify_archive, archive_name


def test_current_metadata_matches_self_packaging_identity():
    source = Path(__file__).resolve().parents[1]
    version = (source / "VERSION.txt").read_text(encoding="utf-8").strip()
    metadata = json.loads((source / "PACKAGE_INFO.json").read_text(encoding="utf-8"))
    assert metadata["name"] == "PackPilot"
    assert check_identity(version, metadata, version) is None


@pytest.mark.parametrize("bad_metadata,bad_version", [
    ({"name": "Package Pilotage", "version": "1.3.24"}, "1.3.24"),
    ({"name": "OtherApp", "version": "1.3.24"}, "1.3.24"),
    ({"name": "PackPilot", "version": "1.3.23"}, "1.3.24"),
    ({"name": "PackPilot", "version": "1.3.24"}, "1.3.23"),
])
def test_identity_gate_rejects_wrong_name_or_version(bad_metadata, bad_version):
    with pytest.raises(ValueError, match="kimliği veya sürümü"):
        check_identity("1.3.24", bad_metadata, bad_version)


def test_self_package_and_archive_identity_remain_verified(tmp_path):
    source = Path(__file__).resolve().parents[1]
    version = (source / "VERSION.txt").read_text(encoding="utf-8").strip()
    package(source, tmp_path, version)
    built = tmp_path / archive_name(version)
    verify_archive(built, version)
    with zipfile.ZipFile(built) as archive:
        metadata = json.loads(archive.read("PACKAGE_INFO.json"))
        assert metadata["name"] == "PackPilot"
        assert metadata["version"] == version
        assert {name for name in archive.namelist() if name.lower().endswith('.md')} == {'README.md'}
        assert {'build-windows.ps1', 'windows-build.json', 'tools/build_packpilot_payload.py'}.issubset(archive.namelist())
        assert not any(name.startswith(('docs/', 'SHA256-MANIFEST-R')) for name in archive.namelist())


def test_self_windows_recipe_uses_common_installer_and_preserves_identity():
    from project_windows_payload import discover
    from packaging_contract import identity
    from test_recipes import describe

    source = Path(__file__).resolve().parents[1]
    plan = discover(source)
    assert plan['executable'] == 'PackPilot.exe'
    assert plan['version_parameter'] == 'Version'
    assert describe(source, 'generic-project', '9.0.0')['mode'] == 'pilotage-smoke'
    assert identity(source, 'PackPilot', '9.0.0', fallback_app_id='unused')['app_id'] == 'gh-mburakharput-packpilot'


def test_self_source_test_recipe_is_identical_in_two_workspaces(tmp_path):
    from packpilot_package import TEST_FILES
    from test_recipes import describe

    def build_recipe(root):
        for name in (*TEST_FILES, 'packpilot_package.py', 'frozen_cli.py',
                     'tools/run_audit_tests.py', 'tools/build_packpilot_payload.py'):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('# example')
        (root / 'VERSION.txt').write_text('1.3.24')
        return describe(root, 'generic-project', '')

    assert build_recipe(tmp_path / 'test') == build_recipe(tmp_path / 'build')


def test_self_source_test_runs_with_absolute_source_and_script_paths():
    from subprocess import CompletedProcess
    from profile_test_cli import execute

    source = Path(__file__).resolve().parents[1]
    version = (source / 'VERSION.txt').read_text(encoding='utf-8').strip()

    def run(command, **options):
        assert command[1:] == [str(source / 'packpilot_package.py'), str(source), version, '--test']
        assert options['cwd'] == str(source)
        return CompletedProcess(command, 0, '', '')

    result = execute('generic-project', source, '', runner=run, source_analysis=False)
    assert result['mode'] == 'pilotage-smoke'
