"""Fresh workflows must not touch dirty cached source checkouts."""
import sys
import stat
from pathlib import Path
from unittest.mock import patch

import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
import workflow


def test_fresh_workspace_is_unique_and_deleted(tmp_path, monkeypatch, capsys):
    old = tmp_path / 'cached-sources' / 'izrota'
    old.mkdir(parents=True)
    (old / 'personal-change.txt').write_text('do not touch', encoding='utf-8')
    seen = []

    def fake_execute(app, destination, *args, **kwargs):
        path = Path(destination)
        assert path != old
        assert not path.exists()
        path.mkdir()
        (path / 'transient.txt').write_text('build data', encoding='utf-8')
        seen.append(path)
        return 0

    monkeypatch.setattr(workflow, 'execute', fake_execute)
    with patch.object(sys, 'argv', ['workflow.py', '--app', 'izrota', '--destination', str(old),
                                    '--fresh-workspace', '--check-only']):
        assert workflow.main() == 0
    assert (old / 'personal-change.txt').read_text(encoding='utf-8') == 'do not touch'
    assert not seen[0].exists()
    assert 'WORKSPACE_CLEANUP=completed' in capsys.readouterr().out


def test_fresh_workspace_is_retained_when_execution_fails(tmp_path, monkeypatch, capsys):
    seen = []
    def fake_execute(app, destination, *args, **kwargs):
        path = Path(destination)
        path.mkdir()
        (path / 'retry-data.txt').write_text('keep for retry', encoding='utf-8')
        seen.append(path)
        return 7
    monkeypatch.setattr(workflow, 'execute', fake_execute)
    with patch.object(sys, 'argv', ['workflow.py', '--app', 'izrota', '--destination',
                                    str(tmp_path / 'cached'), '--fresh-workspace']):
        assert workflow.main(workspace_parent=tmp_path) == 7
    output = capsys.readouterr().out
    assert 'WORKSPACE_CLEANUP=retained' in output
    retained = Path(output.split('korundu: ', 1)[1].splitlines()[0].strip())
    assert retained.is_dir()
    assert (retained / 'izrota' / 'retry-data.txt').read_text(encoding='utf-8') == 'keep for retry'
    assert not seen[0].exists()


def test_fresh_workspace_is_retained_when_execution_raises(tmp_path, monkeypatch, capsys):
    seen = []
    def fake_execute(app, destination, *args, **kwargs):
        path = Path(destination)
        path.mkdir()
        (path / 'retry-data.txt').write_text('keep after exception', encoding='utf-8')
        seen.append(path)
        raise RuntimeError('test failure')
    monkeypatch.setattr(workflow, 'execute', fake_execute)
    with patch.object(sys, 'argv', ['workflow.py', '--app', 'izrota', '--destination',
                                    str(tmp_path / 'cached'), '--fresh-workspace']):
        with pytest.raises(RuntimeError, match='test failure'):
            workflow.main(workspace_parent=tmp_path)
    output = capsys.readouterr().out
    assert 'WORKSPACE_CLEANUP=retained' in output
    retained = Path(output.split('korundu: ', 1)[1].splitlines()[0].strip())
    assert retained.is_dir()
    assert (retained / 'izrota' / 'retry-data.txt').read_text(encoding='utf-8') == 'keep after exception'
    assert not seen[0].exists()


def test_fresh_workspace_owner_mismatch_prevents_cleanup(tmp_path, monkeypatch, capsys):
    def fake_execute(app, destination, *args, **kwargs):
        path = Path(destination)
        path.mkdir()
        owner_file = path.parent / workflow.WORKSPACE_OWNER_FILE
        owner_file.write_text('{"wrong":"owner"}', encoding='utf-8')
        return 0

    monkeypatch.setattr(workflow, 'execute', fake_execute)
    with patch.object(sys, 'argv', ['workflow.py', '--app', 'izrota', '--destination',
                                    str(tmp_path / 'cached'), '--fresh-workspace']):
        assert workflow.main(workspace_parent=tmp_path) == 1
    output = capsys.readouterr().out
    assert 'WORKSPACE_CLEANUP=failed' in output
    workspace = Path(output.split('workspace path: ', 1)[1].split(';', 1)[0])
    assert workspace.is_dir()
    assert (workspace / workflow.WORKSPACE_OWNER_FILE).read_text(encoding='utf-8') == '{"wrong":"owner"}'


def test_fresh_workspace_cleanup_failure_is_nonzero(tmp_path, monkeypatch, capsys):
    seen = []

    def fake_execute(app, destination, *args, **kwargs):
        path = Path(destination)
        path.mkdir()
        (path / 'transient.txt').write_text('build data', encoding='utf-8')
        seen.append(path)
        return 0

    monkeypatch.setattr(workflow, 'execute', fake_execute)
    monkeypatch.setattr(workflow.shutil, 'rmtree', lambda path, **_kwargs: None)
    with patch.object(sys, 'argv', ['workflow.py', '--app', 'izrota', '--destination',
                                    str(tmp_path / 'cached'), '--fresh-workspace']):
        assert workflow.main(workspace_parent=tmp_path) == 1
    assert seen[0].parent.exists()
    assert 'WORKSPACE_CLEANUP=failed' in capsys.readouterr().out


def test_owner_verification_rejects_symlink_descendant(tmp_path):
    workspace = tmp_path / 'owned'
    workspace.mkdir()
    owner = workflow._create_workspace_owner(workspace, 'izrota')
    outside = tmp_path / 'outside.txt'
    outside.write_text('user data', encoding='utf-8')
    try:
        (workspace / 'linked.txt').symlink_to(outside)
    except OSError as exc:
        pytest.skip(f'File symlinks are unavailable: {exc}')
    with pytest.raises(ValueError, match='bağlantı'):
        workflow._cleanup_owned_workspace(workspace, owner)
    assert outside.read_text(encoding='utf-8') == 'user data'
    assert workspace.exists()


def test_owned_cleanup_removes_windows_readonly_checkout_files(tmp_path):
    workspace = tmp_path / 'owned-readonly'
    workspace.mkdir()
    owner = workflow._create_workspace_owner(workspace, 'rundows')
    pack_index = workspace / '.git' / 'objects' / 'pack' / 'pack-test.idx'
    pack_index.parent.mkdir(parents=True)
    pack_index.write_bytes(b'owned test pack index')
    pack_index.chmod(pack_index.stat().st_mode & ~stat.S_IWRITE)

    workflow._cleanup_owned_workspace(workspace, owner)

    assert not workspace.exists()


def test_delivered_windows_output_requires_fresh_receipt(tmp_path):
    from tests.schema2_fixture import store_windows_candidate

    source = tmp_path / 'source'
    source.mkdir()
    (source / 'release-config.json').write_text('{"version":"1.2.3"}', encoding='utf-8')
    output = tmp_path / 'managed-output'
    artifact_dir = output / 'tekrar-001'
    artifact_dir.mkdir(parents=True)
    artifact = artifact_dir / 'RunDows-1.2.3-Setup-x64.exe'
    payload = bytearray(128)
    payload[:2] = b'MZ'
    payload[0x3c:0x40] = (64).to_bytes(4, 'little')
    payload[64:68] = b'PE\0\0'
    artifact.write_bytes(payload)
    data = store_windows_candidate(artifact, 'rundows', '1.2.3')

    verified = workflow._verify_delivered_windows_output(
        'rundows', source, output, artifact.stat().st_mtime - 5)
    assert verified['artifact'] == str(artifact.resolve())
    assert verified['sha256'] == data['sha256']

    artifact.with_name(artifact.name + '.receipt.json').unlink()
    with pytest.raises(ValueError, match='Tek bir yeni'):
        workflow._verify_delivered_windows_output('rundows', source, output,
                                                  artifact.stat().st_mtime - 5)


def test_gui_generic_packaging_stages_source_in_managed_pipeline():
    root = Path(__file__).resolve().parents[1]
    source = (root / 'main_workflow_actions.py').read_text(encoding='utf-8')
    assert 'def _start_generic_package(' in source
    assert "source_args = ['--source', raw]" in source
    assert "source_args = ['--github', repository(raw)]" in source
    assert 'require_test_evidence=True' in source
