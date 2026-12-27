import os
from pathlib import Path

import pytest

from pytest_workspace_policy import disable_current_aliases


def test_numbered_test_directories_do_not_attempt_current_links(tmp_path, monkeypatch):
    import _pytest.pathlib as paths
    monkeypatch.setattr(paths, '_force_symlink', paths._force_symlink)
    disable_current_aliases()
    monkeypatch.setattr(os, 'symlink', lambda *args, **kwargs: pytest.fail('current alias attempted'))
    first = paths.make_numbered_dir(tmp_path, 'case-')
    second = paths.make_numbered_dir(tmp_path, 'case-')
    assert first.is_dir() and second.is_dir() and first != second
    assert not (tmp_path / 'case-current').exists()
    assert not (tmp_path / 'case-current').is_symlink()


def test_real_tmp_path_factory_does_not_attempt_current_links(tmp_path_factory, monkeypatch):
    calls = []
    disable_current_aliases()
    monkeypatch.setattr(os, 'symlink', lambda *args, **kwargs: calls.append((args, kwargs)))
    directory = tmp_path_factory.mktemp('real-factory-policy-')
    assert directory.is_dir()
    assert calls == []
    assert not (directory.parent / 'real-factory-policy-current').is_symlink()


@pytest.mark.parametrize('status,expected', [('completed', 0), ('failed', 2), ('retained', 2)])
def test_cleanup_failure_cannot_report_full_success(status, expected, capsys):
    from generic_exe import report_completion
    assert report_completion({'signature_status': 'unsigned'}, {'status': status}) == expected
    line = capsys.readouterr().out
    assert line.startswith('TAMAMLANDI:' if expected == 0 else 'KISMEN_TAMAMLANDI:')


def test_cli_preserves_partial_exit_code(monkeypatch):
    import generic_exe
    monkeypatch.setattr('sys.argv', ['generic_exe.py', '--source', '.', '--output', '.', '--name', 'Demo'])
    monkeypatch.setattr(generic_exe, 'build', lambda args: 2)
    assert generic_exe.main() == 2


def test_explicit_owned_test_session_can_remove_synthetic_key(tmp_path):
    from owned_workspace import register, cleanup
    root = tmp_path / 'synthetic-session'
    root.mkdir()
    owner = register(root)
    (root / 'test-only.pem').write_text('synthetic fixture')
    cleanup(root, tmp_path, owner, allow_generated_test_keys=True)
    assert not root.exists()
