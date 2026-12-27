"""Source-Windows-Setup build roots require an immutable recognized recipe."""
from pathlib import Path
import pytest
from local_source_prepare import _file_manifest
from generic_job_evidence import recheck_inputs
from build_write_policy import declared_output_roots


def _setup(tmp_path, script=True, iss=True):
    root = tmp_path / 'project'
    (root / 'installer').mkdir(parents=True)
    (root / 'src').mkdir()
    (root / 'src' / 'main.py').write_text('original', encoding='utf8')
    if script:
        (root / 'installer' / 'build-windows.ps1').write_text('original build script', encoding='utf8')
    if iss:
        (root / 'installer' / 'Demo.iss').write_text('[Setup]\nAppName=Demo', encoding='utf8')
    files, _ = _file_manifest(root)
    return root, files


def test_setup_recipe_allows_generated_windows_stage(tmp_path):
    root, files = _setup(tmp_path)
    assert 'build-windows' in declared_output_roots(files, 'source-windows-setup')
    output = root / 'build-windows' / 'desktop' / 'Kapcatch.exe'
    output.parent.mkdir(parents=True)
    output.write_bytes(b'MZ' + b'0' * 64)
    recheck_inputs({'source': root, 'files': files, 'technology': 'source-windows-setup'})


@pytest.mark.parametrize('script,iss', [(False, True), (True, False)])
def test_missing_recipe_evidence_cannot_authorize_output(tmp_path, script, iss):
    root, files = _setup(tmp_path, script, iss)
    assert 'build-windows' not in declared_output_roots(files, 'source-windows-setup')
    output = root / 'build-windows' / 'desktop' / 'unexpected.exe'
    output.parent.mkdir(parents=True)
    output.write_bytes(b'mock')
    with pytest.raises(ValueError, match='beklenmeyen|Tanımsız'):
        recheck_inputs({'source': root, 'files': files, 'technology': 'source-windows-setup'})


def test_not_authorized_for_another_technology(tmp_path):
    root, files = _setup(tmp_path)
    assert 'build-windows' not in declared_output_roots(files, 'python')


def test_source_changes_still_rejected(tmp_path):
    root, files = _setup(tmp_path)
    (root / 'build-windows' / 'desktop').mkdir(parents=True)
    (root / 'build-windows' / 'desktop' / 'Kapcatch.exe').write_bytes(b'MZ')
    (root / 'src' / 'main.py').write_text('tampered', encoding='utf8')
    with pytest.raises(ValueError, match='src/main.py'):
        recheck_inputs({'source': root, 'files': files, 'technology': 'source-windows-setup'})


def test_nested_unreviewed_output_root_denied(tmp_path):
    root, files = _setup(tmp_path)
    (root / 'src' / 'build-windows').mkdir()
    (root / 'src' / 'build-windows' / 'evil.py').write_text('unexpected')
    with pytest.raises(ValueError, match='Tanımsız'):
        recheck_inputs({'source': root, 'files': files, 'technology': 'source-windows-setup'})


def test_symlink_inside_allowed_generated_tree_denied(tmp_path):
    root, files = _setup(tmp_path)
    (root / 'build-windows').mkdir()
    try:
        (root / 'build-windows' / 'linked').symlink_to(root / 'src', target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('Symlinks are not available')
    with pytest.raises(ValueError, match='bağlantı'):
        recheck_inputs({'source': root, 'files': files, 'technology': 'source-windows-setup'})
