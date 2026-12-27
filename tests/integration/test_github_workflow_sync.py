"""GitHub Actions changes require a distinct explicit consent in sync PRs."""
import subprocess
import shutil
from pathlib import Path
import pytest
import github_source_sync as sync
import local_github_pr as pr


def test_workflows_can_be_changed_only_when_opted_in(tmp_path):
    selected, remote = tmp_path / 'selected', tmp_path / 'repo'
    selected.mkdir(); remote.mkdir()
    (selected / 'main.py').write_text('x')
    for root in (selected, remote):
        (root / '.github' / 'workflows').mkdir(parents=True)
        (root / '.github').joinpath('CODEOWNERS').write_text('owners')
    (selected / '.github/workflows/ci.yml').write_text('new')
    (selected / '.github/workflows/new.yaml').write_text('new')
    (remote / '.github/workflows/ci.yml').write_text('old')
    (remote / '.github/workflows/legacy.yml').write_text('legacy')
    tracked = ['.github/workflows/ci.yml', '.github/workflows/legacy.yml', '.github/CODEOWNERS']
    old = sync.plan(selected, remote, tracked, reject_link=pr._reject_linked_path)
    assert sorted(old['protected']) == sorted(tracked + ['.github/workflows/new.yaml'])
    current = sync.plan(selected, remote, tracked, reject_link=pr._reject_linked_path, allow_workflows=True)
    assert current['workflow_changes'] == ['.github/workflows/ci.yml', '.github/workflows/legacy.yml', '.github/workflows/new.yaml']
    assert '.github/workflows/ci.yml' in current['modified']
    assert '.github/workflows/new.yaml' in current['added']
    assert '.github/workflows/legacy.yml' in current['deleted']
    assert '.github/CODEOWNERS' in current['protected']
    assert (remote / '.github/workflows/legacy.yml').exists()


def test_sync_mode_required_for_workflows(tmp_path, monkeypatch):
    source = tmp_path / 'src'; source.mkdir()
    monkeypatch.setattr(pr, 'repositories', lambda: {'app': 'owner/source'})
    with pytest.raises(ValueError, match='eşitleme modu'):
        pr.prepare_local_pr('app', source, sync=False, allow_workflows=True)


def test_workflow_change_count_is_bound_to_preview(tmp_path, monkeypatch, capsys):
    upstream = tmp_path / 'upstream'; upstream.mkdir()
    def git(*args, cwd=upstream):
        return subprocess.run(['git', *args], cwd=cwd, check=True,
                              capture_output=True, text=True, encoding='utf-8').stdout.strip()
    git('init', '-b', 'main')
    git('config', 'user.email', 'test@example.invalid'); git('config', 'user.name', 'Test')
    (upstream / 'main.py').write_text('old')
    (upstream / '.github/workflows').mkdir(parents=True)
    (upstream / '.github/workflows/ci.yml').write_text('old')
    git('add', '.'); git('commit', '-m', 'baseline')
    source = tmp_path / 'src'; source.mkdir()
    (source / 'main.py').write_text('new')
    (source / '.github/workflows').mkdir(parents=True)
    (source / '.github/workflows/ci.yml').write_text('new')
    original = pr.run
    def fake(*args, **kwargs):
        if args[:3] == ('gh', 'repo', 'clone'):
            shutil.copytree(upstream, args[4])
            return ''
        if args[:4] == ('git', 'remote', 'get-url', 'origin'):
            return 'https://github.com/owner/source.git'
        if args == ('gh', 'api', 'user'):
            return '{"id": 17, "login": "test-owner", "name": "Test Owner"}'
        if args[:2] == ('git', 'ls-remote'):
            return ''
        return original(*args, **kwargs)
    monkeypatch.setattr(pr, 'run', fake)
    monkeypatch.setattr(pr, 'repositories', lambda: {'app': 'owner/source'})
    monkeypatch.setattr(pr, 'verify_private_source_repository', lambda *a, **k: {'default_branch': 'main'})
    pr.prepare_local_pr('app', source, sync=True, allow_workflows=True)
    out = capsys.readouterr().out
    assert '"workflow_changes":[".github/workflows/ci.yml"]' in out
    preview = out.split('SOURCE_PR_PREVIEW=')[1].splitlines()[0]
    with pytest.raises(ValueError, match='Workflow değişiklik adedi'):
        pr.prepare_local_pr('app', source, sync=True, upload=True, allow_workflows=True,
                            expected_preview=preview, expected_deletions=0,
                            expected_workflow_changes=0)
    assert git('status', '--porcelain') == ''


def test_workflow_update_is_staged_in_isolated_branch(tmp_path, monkeypatch, capsys):
    upstream = tmp_path / 'upstream'; upstream.mkdir()
    def git(*args, cwd=upstream):
        return subprocess.run(['git', *args], cwd=cwd, check=True,
                              capture_output=True, text=True, encoding='utf-8').stdout.strip()
    git('init', '-b', 'main')
    git('config', 'user.email', 'test@example.invalid'); git('config', 'user.name', 'Test')
    (upstream / 'main.py').write_text('old')
    (upstream / '.github/workflows').mkdir(parents=True)
    (upstream / '.github/workflows/ci.yml').write_text('old')
    git('add', '.'); git('commit', '-m', 'baseline')
    source = tmp_path / 'src'; source.mkdir()
    (source / 'main.py').write_text('new')
    (source / '.github/workflows').mkdir(parents=True)
    (source / '.github/workflows/ci.yml').write_text('new')
    recorded = {}
    original = pr.run
    def fake(*args, **kwargs):
        if args[:3] == ('gh', 'repo', 'clone'):
            shutil.copytree(upstream, args[4])
            return ''
        if args[:4] == ('git', 'remote', 'get-url', 'origin'):
            return 'https://github.com/owner/source.git'
        if args == ('gh', 'api', 'user'):
            return '{"id": 17, "login": "test-owner", "name": "Test Owner"}'
        if args[:2] == ('git', 'ls-remote'):
            return ''
        if args[:2] == ('git', 'push'):
            recorded['diff'] = git('show', '--format=', '--name-status', 'HEAD', cwd=kwargs['cwd'])
            recorded['workflow_content'] = (kwargs['cwd'] / '.github/workflows/ci.yml').read_text()
            return ''
        if args[:3] == ('gh', 'pr', 'create'):
            return 'https://github.com/owner/source/pull/42'
        return original(*args, **kwargs)
    monkeypatch.setattr(pr, 'run', fake)
    monkeypatch.setattr(pr, 'repositories', lambda: {'app': 'owner/source'})
    monkeypatch.setattr(pr, 'verify_private_source_repository', lambda *a, **k: {'default_branch': 'main'})
    monkeypatch.setattr(pr, 'save_pr', lambda *a, **k: 42)
    pr.prepare_local_pr('app', source, sync=True, allow_workflows=True)
    digest = capsys.readouterr().out.split('SOURCE_PR_PREVIEW=')[1].splitlines()[0]
    pr.prepare_local_pr('app', source, upload=True, sync=True, allow_workflows=True,
                        expected_preview=digest, expected_deletions=0,
                        expected_workflow_changes=1)
    assert 'M\t.github/workflows/ci.yml' in recorded['diff']
    assert recorded['workflow_content'] == 'new'
    assert (upstream / '.github/workflows/ci.yml').read_text() == 'old'
