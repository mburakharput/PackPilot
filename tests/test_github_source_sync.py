"""Offline checks for opt-in, non-destructive GitHub sync drafts."""
import hashlib
import json
from pathlib import Path
import subprocess
import shutil
import pytest
import github_source_sync as sync
import local_github_pr as pr


def safe(root, relative):
    return pr._reject_linked_path(root, relative)


def test_sync_plan_deletes_only_unmatched_tracked_files_and_keeps_protected(tmp_path):
    selected, remote = tmp_path / 'selected', tmp_path / 'repo'
    selected.mkdir(); remote.mkdir()
    (selected / 'new.py').write_text('new')
    (selected / 'keep.py').write_text('next')
    (remote / 'keep.py').write_text('old')
    (remote / 'gone.py').write_text('old')
    (remote / 'untracked.log').write_text('never delete')
    (remote / '.gitignore').write_text('*.log')
    (remote / '.github' / 'workflows').mkdir(parents=True)
    (remote / '.github' / 'workflows' / 'ci.yml').write_text('ci')
    paths = ['keep.py', 'gone.py', '.gitignore', '.github/workflows/ci.yml']
    actual = sync.plan(selected, remote, paths, reject_link=safe)
    assert actual['added'] == ['new.py']
    assert actual['modified'] == ['keep.py']
    assert actual['deleted'] == ['gone.py']
    assert actual['protected'] == ['.github/workflows/ci.yml', '.gitignore']
    assert (remote / 'gone.py').exists(), 'Preview must not delete anything'
    assert (remote / 'untracked.log').exists()


def test_sync_empty_source_and_invalid_git_paths_are_refused(tmp_path):
    source, remote = tmp_path / 'source', tmp_path / 'repo'
    source.mkdir(); remote.mkdir()
    with pytest.raises(ValueError, match='Boş kaynak'):
        sync.plan(source, remote, [], reject_link=safe)
    (source / 'a.txt').write_text('a')
    for bad in ('../escape', '/absolute', 'x\\evil', 'x\x00y'):
        with pytest.raises(ValueError, match='yolu güvenli'):
            sync.plan(source, remote, [bad], reject_link=safe)


def test_sync_symlink_in_tracked_clone_refused(tmp_path):
    source, remote = tmp_path / 'source', tmp_path / 'repo'
    source.mkdir(); remote.mkdir()
    (source / 'a.txt').write_text('a')
    outside = tmp_path / 'outside'
    outside.write_text('secret')
    try:
        (remote / 'linked').symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable')
    with pytest.raises(ValueError, match='Bağlantılı'):
        sync.plan(source, remote, ['linked'], reject_link=safe)


def test_sync_upload_requires_preview_and_deletion_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(pr, 'repositories', lambda: {'app': 'owner/source'})
    monkeypatch.setattr(pr, 'verify_private_source_repository', lambda *a, **k: pytest.fail('should stop before remote'))
    source = tmp_path / 'source'
    source.mkdir()
    with pytest.raises(ValueError, match='zorunlu'):
        pr.prepare_local_pr('app', source, upload=True, sync=True)
    with pytest.raises(ValueError, match='tek arşiv'):
        pr.prepare_local_pr('app', source, sync=True, source_mode='zip-archive')


def test_sync_draft_requires_exact_preview_and_stages_deletions(tmp_path, monkeypatch, capsys):
    upstream = tmp_path / 'upstream'
    upstream.mkdir()
    def git(*args, cwd=upstream):
        return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True,
                              text=True, encoding='utf-8').stdout.strip()
    git('init', '-b', 'main')
    git('config', 'user.email', 'test@example.invalid')
    git('config', 'user.name', 'Test')
    (upstream / 'legacy.py').write_text('old')
    (upstream / 'keep.py').write_text('old')
    (upstream / '.gitignore').write_text('*.pyc')
    (upstream / '.github' / 'workflows').mkdir(parents=True)
    (upstream / '.github' / 'workflows' / 'ci.yml').write_text('ci')
    git('add', '.')
    git('commit', '-m', 'baseline')
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'keep.py').write_text('new')
    (source / 'added.py').write_text('new')
    (source / '.gitignore').write_text('*.pyc')
    recorded = {'push': 0, 'staged': None, 'calls': []}
    original = pr.run

    def fake_run(*args, **kwargs):
        recorded['calls'].append(args)
        if args == ('gh', 'api', 'user'):
            return '{\"login\":\"test-user\",\"id\":12345,\"name\":\"Test User\"}'
        if args[:3] == ('gh', 'repo', 'clone'):
            # The Windows sandbox cannot create an MSYS named object for a real
            # local `git clone`; preserve the real repository and its history
            # without invoking the blocked clone subprocess.
            shutil.copytree(upstream, args[4])
            return ''
        if args[:4] == ('git', 'remote', 'get-url', 'origin'):
            return 'https://github.com/owner/source.git'
        if args[:2] == ('git', 'ls-remote'):
            return ''
        if args[:2] == ('git', 'push'):
            recorded['push'] += 1
            recorded['staged'] = git('show', '--format=', '--name-status', 'HEAD', cwd=kwargs['cwd'])
            return ''
        if args[:3] == ('gh', 'pr', 'create'):
            return 'https://github.com/owner/source/pull/42'
        return original(*args, **kwargs)

    monkeypatch.setattr(pr, 'run', fake_run)
    monkeypatch.setattr(pr, 'repositories', lambda: {'app': 'owner/source'})
    monkeypatch.setattr(pr, 'verify_private_source_repository', lambda *a, **k: {'default_branch': 'main'})
    monkeypatch.setattr(pr, 'save_pr', lambda *a, **kwargs: 42)
    pr.prepare_local_pr('app', source, sync=True)
    output = capsys.readouterr().out
    assert 'SİLİNECEK legacy.py' in output
    assert 'SOURCE_PR_PLAN=' in output
    digest = output.split('SOURCE_PR_PREVIEW=')[1].splitlines()[0]
    assert recorded['push'] == 0
    with pytest.raises(ValueError, match='Silme adedi'):
        pr.prepare_local_pr('app', source, sync=True, upload=True,
                            expected_preview=digest, expected_deletions=0)
    assert recorded['push'] == 0
    with pytest.raises(ValueError, match='ön incelemeden sonra değişti'):
        pr.prepare_local_pr('app', source, sync=True, upload=True,
                            expected_preview='0'*64, expected_deletions=1)
    assert recorded['push'] == 0
    pr.prepare_local_pr('app', source, sync=True, upload=True,
                        expected_preview=digest, expected_deletions=1)
    assert recorded['push'] == 1
    assert 'D\tlegacy.py' in recorded['staged']
    assert 'M\tkeep.py' in recorded['staged']
    assert 'A\tadded.py' in recorded['staged']
    assert '.gitignore' not in recorded['staged']
    assert (upstream / 'legacy.py').exists(), 'The actual main branch must remain unchanged'
