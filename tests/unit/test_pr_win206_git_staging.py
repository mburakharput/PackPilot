from pathlib import Path
import pytest
import local_github_pr as pr
from operation_result_summary import friendly_failure


def test_large_staging_uses_small_windows_safe_commands(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(pr, 'run', lambda *args, **kwargs: calls.append((args, kwargs)))
    paths = [Path('folder') / (f'long_name_{i:04d}_' + 'x'*70 + '.py') for i in range(1330)]
    pr.stage_git_paths(tmp_path, paths)
    assert len(calls) > 20
    staged = []
    for args, kwargs in calls:
        assert args[:4] == ('git', 'add', '--', args[3])
        assert kwargs['cwd'] == tmp_path
        assert len(args) <= 67
        assert sum(len(str(a).encode('utf-16-le')) // 2 + 3 for a in args) <= 6000
        staged.extend(args[3:])
    assert staged == [p.as_posix() for p in paths]


def test_deletions_and_force_are_kept_separate(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(pr, 'run', lambda *args, **kwargs: calls.append(args))
    pr.stage_git_paths(tmp_path, ['removed.py'], update_only=True)
    pr.stage_git_paths(tmp_path, ['archives/name.zip'], force=True)
    assert calls == [('git', 'add', '-u', '--', 'removed.py'),
                     ('git', 'add', '--force', '--', 'archives/name.zip')]


def test_no_git_stage_for_empty_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(pr, 'run', lambda *args, **kwargs: pytest.fail('unexpected git call'))
    pr.stage_git_paths(tmp_path, [])


def test_reject_path_traversal(monkeypatch, tmp_path):
    monkeypatch.setattr(pr, 'run', lambda *args, **kwargs: pytest.fail('unexpected git call'))
    with pytest.raises(ValueError, match='güvenli'):
        pr.stage_git_paths(tmp_path, ['../secrets'])


def test_win206_is_not_misreported_as_manifest_failure():
    detail, next_step = friendly_failure([
        'SOURCE_PR_PLAN={"modified":["manifest.py"]}',
        'Yerel kaynak PR işlemi başarısız: [WinError 206] Dosya adı veya uzantısı çok uzun'])
    assert 'komut satırı' in detail
    assert 'Git' in next_step
