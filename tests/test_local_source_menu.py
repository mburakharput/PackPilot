from pathlib import Path
import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from local_source_prepare import (copy_project, inspect_project, prepare_project,
                                  project_root_for_entry, verify_prepared_project)
from workflow import commands

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/main_navigation_workspace.py', 'src/ui/main_workflow_actions.py')
)


def test_sidebar_contains_independent_source_selection_and_footer():
    assert "self.source_label = QLabel('PROJE KAYNAĞI')" in SOURCE
    assert "self.github_source_button.clicked.connect(lambda: self._set_source_mode('github'))" in SOURCE
    assert "self.local_source_button.clicked.connect(lambda: self._set_source_mode('computer'))" in SOURCE
    assert "self.actions_mode_button = QPushButton('GitHub Actions')" in SOURCE
    assert "self.actions_mode_button.clicked.connect(lambda: self._set_execution_mode('actions'))" in SOURCE
    assert 'sidebar_footer.addWidget(self.recovery_button, 1)' in SOURCE
    assert 'project_access_row.addWidget(self.recovery_button)' not in SOURCE
    assert "labels[1] = 'Yerel kaynak ve sürüm'" in SOURCE


def test_local_source_uses_copy_not_github_sync(tmp_path):
    source = tmp_path / 'input'; source.mkdir()
    with pytest.raises(ValueError, match='eski iş akışında çalıştırılamaz'):
        commands('mizansen', tmp_path / 'output', package=False, local_source=source)
    # Source copying is instead performed by the generic owned-source staging
    # route; the legacy command must not invoke GitHub or a build.


def test_local_source_workflow_marks_special_preflight_as_copy(tmp_path):
    source = tmp_path / 'input'
    source.mkdir()
    with pytest.raises(ValueError, match='eski iş akışında çalıştırılamaz'):
        commands('ogretmen-asistani', tmp_path / 'output',
                 expected_version='1.0.1', package=True, local_source=source)


def test_local_copy_ignores_private_files_and_keeps_source(tmp_path):
    src = tmp_path / 'src'; src.mkdir()
    (src / 'main.py').write_text('print(42)')
    (src / '.env').write_text('SECRET=private')
    (src / 'private.pem').write_text('secret')
    (src / 'build').mkdir(); (src / 'build' / 'junk').write_text('binary')
    dest = tmp_path / 'dest'
    copy_project(src, dest)
    assert (dest / 'main.py').read_text() == 'print(42)'
    assert not (dest / '.env').exists()
    assert not (dest / 'private.pem').exists()
    assert not (dest / 'build').exists()
    assert (src / '.env').exists()
    with pytest.raises(ValueError):
        copy_project(src, dest)


def test_nested_local_source_rejected(tmp_path):
    src = tmp_path / 'src'; src.mkdir()
    with pytest.raises(ValueError):
        copy_project(src, src / 'out')


def test_entry_file_resolves_nearest_project_root(tmp_path):
    root = tmp_path / 'project'
    nested = root / 'src'
    nested.mkdir(parents=True)
    (root / 'pyproject.toml').write_text('[project]')
    entry = nested / 'main.py'
    entry.write_text('print(42)')
    assert project_root_for_entry(entry) == root.resolve()


def test_electron_entry_file_resolves_package_root(tmp_path):
    root = tmp_path / 'electron-app'
    nested = root / 'src'
    nested.mkdir(parents=True)
    (root / 'package.json').write_text('{"name":"sample"}')
    entry = nested / 'main.js'
    entry.write_text('')
    assert project_root_for_entry(entry) == root.resolve()


def test_dotnet_entry_file_resolves_solution_root(tmp_path):
    root = tmp_path / 'dotnet-app'
    nested = root / 'src'
    nested.mkdir(parents=True)
    (root / 'App.sln').write_text('')
    entry = nested / 'Program.cs'
    entry.write_text('')
    assert project_root_for_entry(entry) == root.resolve()


def test_selected_nested_entry_uses_nearest_project_profile(tmp_path):
    root = tmp_path / 'monorepo'
    nested = root / 'apps' / 'desktop'
    nested.mkdir(parents=True)
    (root / 'package.json').write_text('{"name":"workspace"}', encoding='utf-8')
    (nested / 'package.json').write_text('{"name":"desktop"}', encoding='utf-8')
    assert project_root_for_entry(nested / 'package.json') == nested.resolve()


def test_entry_file_without_project_marker_uses_its_parent(tmp_path):
    folder = tmp_path / 'loose'
    folder.mkdir()
    entry = folder / 'main.py'
    entry.write_text('print(42)')
    assert project_root_for_entry(entry) == folder.resolve()


def test_entry_directory_is_rejected(tmp_path):
    with pytest.raises(ValueError, match='dosya olmalıdır'):
        project_root_for_entry(tmp_path)


def test_local_profile_recognizes_python_extension_and_keeps_build_claim_separate(tmp_path):
    root = tmp_path / 'izrota'
    root.mkdir()
    manifest = root / 'manifest.json'
    manifest.write_text('{"manifest_version":3,"name":"İzrota","version":"1.2.3"}', encoding='utf-8')
    (root / 'popup.html').write_text('<html></html>')
    result = inspect_project(manifest, 'izrota')
    assert result['project_root'] == str(root.resolve())
    assert result['entrypoint'] == 'manifest.json'
    assert result['technology']['primary'] == 'browser-extension'
    assert result['technology']['build_verified'] is False
    assert result['application_identity']['status'] == 'profile-validated'
    assert result['version'] == '1.2.3'


def test_local_python_profile_reads_requirements_without_installing_them(tmp_path):
    root = tmp_path / 'rundows'
    (root / 'installer').mkdir(parents=True)
    (root / 'release-config.json').write_text(
        '{"app_name":"RunDows","version":"1.0.0"}', encoding='utf-8')
    entry = root / 'main.py'
    entry.write_text("APP_VERSION = '1.0.0'\n", encoding='utf-8')
    (root / 'requirements.txt').write_text('PySide6>=6.8\npytest\n', encoding='utf-8')
    (root / 'Windows_Kurulum_Olustur.ps1').write_text('build', encoding='utf-8')
    (root / 'installer' / 'rundows.iss').write_text(
        '#define AppName "RunDows"\n[Setup]\nAppName={#AppName}', encoding='utf-8')
    result = inspect_project(entry, 'rundows')
    assert result['technology']['primary'] == 'python'
    assert result['dependencies'] == ['PySide6', 'pytest']
    assert result['profile_build_supported'] is False  # Legacy profile permission is retired; generic builder is separate.
    assert result['technology']['build_verified'] is False


def test_local_profile_rejects_explicit_wrong_application_identity(tmp_path):
    root = tmp_path / 'wrong-project'
    root.mkdir()
    manifest = root / 'manifest.json'
    manifest.write_text('{"manifest_version":3,"name":"Different Product","version":"1.0.0"}', encoding='utf-8')
    (root / 'popup.html').write_text('<html></html>')
    with pytest.raises(ValueError, match='kimliği'):
        inspect_project(manifest, 'izrota')


def test_local_profile_rejects_identity_that_only_shares_app_prefix(tmp_path):
    root = tmp_path / 'lookalike'
    root.mkdir()
    manifest = root / 'manifest.json'
    manifest.write_text('{"manifest_version":3,"name":"Izrota Malware","version":"1.0.0"}', encoding='utf-8')
    (root / 'popup.html').write_text('<html></html>')
    with pytest.raises(ValueError, match='kimliği'):
        inspect_project(manifest, 'izrota')


def test_local_profile_requires_identity_evidence(tmp_path):
    root = tmp_path / 'unnamed-project'
    root.mkdir()
    manifest = root / 'manifest.json'
    manifest.write_text('{"manifest_version":3,"version":"1.0.0"}', encoding='utf-8')
    (root / 'popup.html').write_text('<html></html>', encoding='utf-8')
    with pytest.raises(ValueError, match='kimlik bilgisi bulunamadı'):
        inspect_project(manifest, 'izrota')


def test_local_profile_reports_all_detected_technologies(tmp_path):
    root = tmp_path / 'mixed-project'
    root.mkdir()
    manifest = root / 'manifest.json'
    manifest.write_text('{"manifest_version":3,"name":"Izrota","version":"1.0.0"}', encoding='utf-8')
    (root / 'popup.html').write_text('<html></html>')
    (root / 'package.json').write_text(
        '{"name":"izrota","dependencies":{"electron":"^38"},'
        '"devDependencies":{"electron-builder":"^26"}}')
    result = inspect_project(manifest, 'izrota')
    assert result['technology']['primary'] == 'multiple'
    assert result['technology']['all'] == ['browser-extension', 'electron', 'node']
    assert result['technology']['build_verified'] is False


def test_local_profile_stops_when_required_files_are_missing(tmp_path):
    root = tmp_path / 'incomplete'
    root.mkdir()
    entry = root / 'manifest.json'
    entry.write_text('{"manifest_version":3,"name":"Izrota"}')
    with pytest.raises(ValueError, match='uyuşmuyor veya dosyaları eksik'):
        inspect_project(entry, 'izrota')


def test_local_source_prepare_receipt_fingerprints_copy_and_keeps_original(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    entry = source / 'manifest.json'
    entry.write_text('{"manifest_version":3,"name":"Izrota","version":"1.0.0"}', encoding='utf-8')
    (source / 'popup.html').write_text('<html>ok</html>', encoding='utf-8')
    (source / 'private.pem').write_text('private-key', encoding='utf-8')
    (source / '.env.production').write_text('TOKEN=secret', encoding='utf-8')
    (source / '.npmrc').write_text('//registry.npmjs.org/:_authToken=secret', encoding='utf-8')
    (source / 'build').mkdir()
    (source / 'build' / 'stale.bin').write_bytes(b'old')
    (source / '.GIT').mkdir()
    (source / '.aws').mkdir()
    (source / '.aws' / 'credentials').write_text('secret', encoding='utf-8')
    (source / 'tsconfig.tsbuildinfo').write_text('generated cache', encoding='utf-8')
    destination = tmp_path / 'managed' / 'izrota'
    destination.parent.mkdir()

    receipt = prepare_project(source, destination, 'izrota', entry)
    checked = verify_prepared_project(destination, 'izrota')

    assert receipt['source_type'] == 'local'
    assert receipt['project_root'] == str(destination.resolve())
    assert receipt['entrypoint'] == 'manifest.json'
    assert len(receipt['source_sha256']) == 64
    assert receipt['commit_sha'] is None
    assert receipt['commit_verified'] is False
    assert checked['source_sha256'] == receipt['source_sha256']
    assert not (destination / '.git').exists()
    assert not (destination / '.GIT').exists()
    assert not (destination / '.aws').exists()
    assert not (destination / 'tsconfig.tsbuildinfo').exists()
    assert not (destination / 'private.pem').exists()
    assert not (destination / '.env.production').exists()
    assert not (destination / '.npmrc').exists()
    assert not (destination / 'build').exists()
    assert entry.is_file() and (source / 'private.pem').read_text(encoding='utf-8') == 'private-key'


def test_modified_managed_copy_is_rejected_before_later_stage(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    entry = source / 'manifest.json'
    entry.write_text('{"manifest_version":3,"name":"Izrota","version":"1.0.0"}', encoding='utf-8')
    (source / 'popup.html').write_text('<html>ok</html>', encoding='utf-8')
    destination = tmp_path / 'managed'
    prepare_project(source, destination, 'izrota', entry)
    (destination / 'popup.html').write_text('<html>tampered</html>', encoding='utf-8')
    with pytest.raises(ValueError, match='değişti'):
        verify_prepared_project(destination, 'izrota')


def test_generated_typescript_build_info_does_not_invalidate_source_receipt(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    entry = source / 'manifest.json'
    entry.write_text('{"manifest_version":3,"name":"Izrota","version":"1.0.0"}', encoding='utf-8')
    (source / 'popup.html').write_text('<html>ok</html>', encoding='utf-8')
    destination = tmp_path / 'managed'
    receipt = prepare_project(source, destination, 'izrota', entry)
    (destination / 'tsconfig.tsbuildinfo').write_text('tsc generated cache', encoding='utf-8')
    assert verify_prepared_project(destination, 'izrota')['source_sha256'] == receipt['source_sha256']


def test_local_source_copy_refuses_symlink_escape(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    try:
        (source / 'linked').symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip('Windows symbolic-link privilege is unavailable')
    with pytest.raises(ValueError, match='sembolik bağlantı veya junction'):
        copy_project(source, tmp_path / 'copy')


def test_local_source_rejects_symlinked_ancestor_paths(tmp_path):
    source = tmp_path / 'actual-source'
    source.mkdir()
    entry = source / 'main.py'
    entry.write_text('print(1)', encoding='utf-8')
    source_alias = tmp_path / 'source-alias'
    target_parent = tmp_path / 'actual-targets'
    target_parent.mkdir()
    target_alias = tmp_path / 'target-alias'
    try:
        source_alias.symlink_to(source, target_is_directory=True)
        target_alias.symlink_to(target_parent, target_is_directory=True)
    except OSError:
        pytest.skip('Windows symbolic-link privilege is unavailable')
    with pytest.raises(ValueError, match='junction|sembolik bağlantı'):
        project_root_for_entry(source_alias / 'main.py')
    with pytest.raises(ValueError, match='junction|sembolik bağlantı'):
        copy_project(source, target_alias / 'copy')


def test_local_source_verifier_rejects_symlinked_workspace_path(tmp_path):
    from local_source_prepare import verify_prepared_project
    target = tmp_path / 'actual-workspace'
    target.mkdir()
    alias = tmp_path / 'workspace-link'
    try:
        alias.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip('Windows symbolic-link privilege is unavailable')
    with pytest.raises(ValueError, match='bağlantı olamaz'):
        verify_prepared_project(alias, 'izrota')


def test_electron_profile_recognizes_local_next_electron_project(tmp_path):
    root = tmp_path / 'teacher'
    desktop = root / 'desktop'
    workflow = root / '.github' / 'workflows'
    desktop.mkdir(parents=True)
    workflow.mkdir(parents=True)
    package = root / 'package.json'
    package.write_text('{"name":"ogretmen-asistani","version":"2.4.0",'
                       '"dependencies":{"next":"16","electron":"38"},'
                       '"devDependencies":{"electron-builder":"26"},'
                       '"scripts":{"test":"node --test"}}', encoding='utf-8')
    (root / 'package-lock.json').write_text('{}', encoding='utf-8')
    (desktop / 'build-windows.ps1').write_text('$version = "2.4.0"', encoding='utf-8')
    (desktop / 'setup.iss').write_text('#define AppVersion "2.4.0"\nAppName=Ogretmen Asistani', encoding='utf-8')
    (workflow / 'windows-candidate.yml').write_text('name: candidate', encoding='utf-8')
    result = inspect_project(package, 'ogretmen-asistani')
    assert result['technology']['primary'] == 'electron'
    assert set(result['technology']['all']) == {'electron', 'node', 'web'}
    assert result['technology']['build_verified'] is False
    assert result['version'] == '2.4.0'
    assert result['test_recipe']['mode'] == 'npm'
    assert result['dependencies'] == ['electron', 'electron-builder', 'next']
