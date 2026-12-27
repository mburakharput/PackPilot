from pathlib import Path
from types import SimpleNamespace
import pytest
import path_safety


def denied(*args, **kwargs):
    error = PermissionError('final-handle query denied')
    error.winerror = 5
    raise error


def test_fallback_checks_every_existing_component(tmp_path, monkeypatch):
    target = tmp_path / 'candidate'; target.write_text('data')
    original = Path.lstat
    visited = []
    def lstat(path):
        original(path)
        visited.append(path)
        return SimpleNamespace(st_file_attributes=0)
    monkeypatch.setattr(path_safety, 'WINDOWS', True)
    monkeypatch.setattr(Path, 'resolve', denied)
    monkeypatch.setattr(Path, 'lstat', lstat)
    result = path_safety.resolve_existing(target)
    assert result == target.absolute() and target in visited and target.parent in visited


def test_fallback_cannot_accept_missing_path(tmp_path, monkeypatch):
    monkeypatch.setattr(path_safety, 'WINDOWS', True)
    monkeypatch.setattr(Path, 'resolve', denied)
    original = Path.lstat
    def lstat(path):
        original(path)
        return SimpleNamespace(st_file_attributes=0)
    monkeypatch.setattr(Path, 'lstat', lstat)
    with pytest.raises(FileNotFoundError):
        path_safety.resolve_existing(tmp_path / 'missing')


def test_fallback_rejects_any_reparse_point(tmp_path, monkeypatch):
    import stat
    monkeypatch.setattr(path_safety, 'WINDOWS', True)
    monkeypatch.setattr(Path, 'resolve', denied)
    monkeypatch.setattr(Path, 'lstat', lambda p: SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT))
    with pytest.raises(ValueError, match='reddedildi'):
        path_safety.resolve_existing(tmp_path)


def test_unreadable_attributes_still_fail_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(path_safety, 'WINDOWS', True)
    monkeypatch.setattr(Path, 'resolve', denied)
    monkeypatch.setattr(Path, 'lstat', lambda p: SimpleNamespace())
    with pytest.raises(PermissionError):
        path_safety.resolve_existing(tmp_path)
