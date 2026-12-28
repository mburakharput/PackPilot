"""Regression checks for PackPilot self-packaging identity gates."""
import json
from pathlib import Path
import zipfile
import pytest

from packpilot_package import check_identity, package, verify_archive, archive_name


def test_current_metadata_matches_self_packaging_identity():
    source = Path(__file__).resolve().parents[2]
    version = (source / "metadata" / "VERSION.txt").read_text(encoding="utf-8").strip()
    metadata = json.loads((source / "metadata" / "PACKAGE_INFO.json").read_text(encoding="utf-8"))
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
    source = Path(__file__).resolve().parents[2]
    version = (source / "metadata" / "VERSION.txt").read_text(encoding="utf-8").strip()
    package(source, tmp_path, version)
    built = tmp_path / archive_name(version)
    verify_archive(built, version)
    with zipfile.ZipFile(built) as archive:
        metadata = json.loads(archive.read("metadata/PACKAGE_INFO.json"))
        assert metadata["name"] == "PackPilot"
        assert metadata["version"] == version
        assert {name for name in archive.namelist() if name.lower().endswith('.md')} == {'README.md'}
        assert {'build-windows.ps1', 'windows-build.json', 'tools/build_packpilot_payload.py'}.issubset(archive.namelist())
        assert not any(name.startswith(('docs/', 'SHA256-MANIFEST-R')) for name in archive.namelist())


def test_self_windows_recipe_uses_common_installer_and_preserves_identity():
    from project_windows_payload import discover
    from packaging_contract import identity
    from test_recipes import describe

    source = Path(__file__).resolve().parents[2]
    plan = discover(source)
    assert plan['executable'] == 'PackPilot.exe'
    assert plan['version_parameter'] == 'Version'
    assert describe(source, 'gh-mburakharput-packpilot', '9.0.0')['mode'] == 'project-declared-tests'
    assert identity(source, 'PackPilot', '9.0.0', fallback_app_id='unused')['app_id'] == 'gh-mburakharput-packpilot'


def _declared_project(root, app='PackPilot'):
    """An ordinary project with an explicit test contract and ambiguous wrappers."""
    root.mkdir(parents=True, exist_ok=True)
    (root / 'tests').mkdir(exist_ok=True)
    (root / 'tests' / 'test_example.py').write_text('def test_ok(): assert True\n')
    (root / 'Tam-Testi-Baslat.bat').write_text('call something.bat\n')
    (root / 'Test-Tam-Regresyon.ps1').write_text('Write-Output ready\n')
    (root / 'packpilot-tests.json').write_text(json.dumps({
        'schema': 1, 'app': app, 'commands': [['python', '-m', 'pytest', 'tests']],
        'inputs': ['tests/test_example.py'],
    }), encoding='utf-8')
    return root


def test_declared_recipe_is_identical_in_two_workspaces(tmp_path):
    from test_recipes import describe
    first = describe(_declared_project(tmp_path / 'test'), 'PackPilot', '')
    second = describe(_declared_project(tmp_path / 'build'), 'PackPilot', '')
    assert first == second
    assert first['mode'] == 'project-declared-tests'


def test_declared_self_source_test_runs_with_project_owned_runner():
    from subprocess import CompletedProcess
    from profile_test_cli import execute
    source = Path(__file__).resolve().parents[2]

    def run(command, **options):
        assert command[1:] == ['tools/run_audit_tests.py', '-v', 'tests']
        assert options['cwd'] == str(source)
        return CompletedProcess(command, 0, '', '')

    result = execute('gh-mburakharput-packpilot', source, '', runner=run, source_analysis=False)
    assert result['mode'] == 'project-declared-tests'


def test_all_projects_with_explicit_contract_bypass_launcher_ambiguity(tmp_path):
    from test_recipes import describe
    for app in ('PackPilot', 'AnotherDesktopProject'):
        root = _declared_project(tmp_path / app, app)
        recipe = describe(root, app, '1.0')
        assert recipe['mode'] == 'project-declared-tests'
        assert len(recipe['commands']) == 1
        assert 'packpilot-tests.json' in recipe['fingerprints']


def test_source_layout_is_not_an_exemption_without_contract(tmp_path):
    from test_recipes import describe
    source = _declared_project(tmp_path / 'layout')
    (source / 'packpilot-tests.json').unlink()
    for name in ('packpilot_package.py', 'frozen_cli.py', 'tools/build_packpilot_payload.py'):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('# dummy')
    with pytest.raises(ValueError, match='Birden fazla Windows test başlatıcısı'):
        describe(source, 'PackPilot', '1.0')


def test_declared_contract_must_match_selected_application(tmp_path):
    from test_recipes import describe
    source = _declared_project(tmp_path / 'mismatch')
    with pytest.raises(ValueError, match='uyuşmuyor'):
        describe(source, 'SomeOtherApp', '1.0')


def test_non_packpilot_multiple_windows_test_launchers_still_fail_closed(tmp_path):
    import pytest
    from test_recipes import describe

    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_one.py').write_text('def test_ok(): assert True\n')
    (tmp_path / 'Tam-Testi-Baslat.bat').write_text('@echo off\npython -m pytest tests\n')
    (tmp_path / 'run-tests.cmd').write_text('@echo off\npython -m pytest tests\n')
    with pytest.raises(ValueError, match='Birden fazla Windows test başlatıcısı'):
        describe(tmp_path, 'generic-project', '1.0')


def test_cleaned_self_source_preserves_unique_verified_recipe():
    """Obsolete Windows helper removal must never narrow PackPilot's test gate."""
    from test_recipes import describe, _test_entry_inventory
    source = Path(__file__).resolve().parents[2]
    actual = describe(source, 'gh-mburakharput-packpilot', '0.0.0')
    assert actual['mode'] == 'project-declared-tests'
    assert actual['commands'][0][-1] == 'tests'
    assert len(actual['commands']) == 1
    assert (source / 'tools' / 'tests' / 'Test-Windows.ps1').is_file()
    assert (source / 'Testi-Baslat.bat').is_file()
    assert (source / 'README.md').is_file()
    generated_dirs = {'.git', '.venv', 'venv', 'env', '.tox', '.nox', 'node_modules',
                      '.pytest_cache', '__pycache__', '.mypy_cache', '.ruff_cache', '.cache'}
    markdown_files = [path.relative_to(source).as_posix() for path in source.rglob('*.md')
                      if not any(part.casefold() in generated_dirs for part in path.relative_to(source).parts)]
    assert sorted(markdown_files) == ['README.md', 'docs/README.en.md', 'docs/TEKNOLOJI.md']
    assert not list(source.glob('R[0-9]*.md'))
    assert all(not file.name.startswith(('Test-r', 'Test-Kalan-'))
               for file in _test_entry_inventory(source))


def test_self_test_contract_uses_optional_visible_name():
    """The contract label is human-readable; selected identity stays canonical."""
    from test_recipes import describe
    source = Path(__file__).resolve().parents[2]
    identity = json.loads((source / 'packpilot-package.json').read_text(encoding='utf-8'))
    contract = json.loads((source / 'packpilot-tests.json').read_text(encoding='utf-8'))
    assert contract['schema'] == 1
    assert contract['app'] == identity['name']
    assert describe(source, identity['app_id'], '1.3.24')['mode'] == 'project-declared-tests'
    with pytest.raises(ValueError, match='seçilen uygulama kimliğiyle'):
        describe(source, identity['name'], '1.3.24')
