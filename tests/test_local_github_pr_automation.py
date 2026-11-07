from pathlib import Path
import pytest
from local_github_pr import changes, prepare_local_pr


def test_changed_and_added_no_deletions(tmp_path):
    a, b = tmp_path / 'local', tmp_path / 'repo'
    a.mkdir(); b.mkdir()
    (a / 'x.py').write_text('new')
    (a / 'same.py').write_text('same')
    (b / 'same.py').write_text('same')
    (b / 'remote_only.py').write_text('keep')
    assert [p.as_posix() for p in changes(a, b)] == ['x.py']


def test_no_invalid_app(tmp_path):
    with pytest.raises(ValueError, match='Kayıtlı olmayan'):
        prepare_local_pr('unknown_app', tmp_path)


def test_subdirectory_changes(tmp_path):
    a, b = tmp_path / 'local', tmp_path / 'repo'
    (a / 'src').mkdir(parents=True); b.mkdir()
    (a / 'src' / 'main.py').write_text('print(1)')
    assert [p.as_posix() for p in changes(a, b)] == ['src/main.py']


def test_ui_has_local_draft_pr_controls():
    src = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    assert 'GitHub’da değişiklik taslağı aç' in src
    assert "if self.source_mode != 'computer':" in src
    assert "command.append('--upload')" in src


def test_sensitive_filename_blocked(tmp_path):
    from local_github_pr import check_upload_safety
    p = tmp_path / '.npmrc'
    p.write_text('registry=example')
    with pytest.raises(ValueError, match='Hassas dosya'):
        check_upload_safety([p])


def test_private_key_content_blocked(tmp_path):
    from local_github_pr import check_upload_safety
    p = tmp_path / 'notes.txt'
    p.write_text('-----BEGIN PRIVATE KEY-----\nexample')
    with pytest.raises(ValueError, match='gizli anahtar'):
        check_upload_safety([p])
