from pathlib import Path
from unittest.mock import patch
import json
import subprocess
import pytest
import github_sync
from github_sync import REPOSITORIES, sync


@pytest.fixture(autouse=True)
def github_projects_are_user_registered(tmp_path, monkeypatch):
    """Only explicit, enabled catalog records enable repository sync."""
    import project_registry
    from recovery_storage import write
    registry = tmp_path / "projects.json"
    records = [dict(id=slug, name=slug, repository=f"mburakharput/{repo}",
                    source_type="github", kind="windows", enabled=True)
               for slug, repo in (("izrota", "izrota"), ("rundows", "RunDows"),
                                  ("packpilot", "PackPilot"))]
    write(registry, {"schema": 1, "projects": records})
    monkeypatch.setattr(project_registry, "registry_path", lambda: registry)
    monkeypatch.setattr(github_sync, "registry_path", lambda: registry)
    # Older tests inspect the mutable compatibility map; populate only the
    # exact isolated registry, never permanent built-in application names.
    REPOSITORIES.clear()
    REPOSITORIES.update({record["id"]: record["repository"] for record in records})
    yield
    REPOSITORIES.clear()


def test_registered_repositories_are_user_owned_not_builtin():
    from catalog import APPLICATIONS
    assert APPLICATIONS == {}  # no hardcoded project inventory
    assert REPOSITORIES == github_sync.repositories()
    assert len(set(REPOSITORIES.values())) == len(REPOSITORIES)
    assert REPOSITORIES['packpilot'] == 'mburakharput/PackPilot'


def test_unknown_app_is_rejected(tmp_path):
    with pytest.raises(ValueError, match='Bilinmeyen'):
        sync('other', tmp_path / 'other')


def test_unrelated_folder_is_not_overwritten(tmp_path):
    folder = tmp_path / 'src'
    folder.mkdir()
    (folder / 'private.txt').write_text('keep')
    with pytest.raises(ValueError, match='Git deposu değil'):
        sync('izrota', folder)
    assert (folder / 'private.txt').read_text() == 'keep'


def test_dirty_worktree_prevents_fetch(tmp_path):
    folder = tmp_path / 'src'
    (folder / '.git').mkdir(parents=True)
    calls = []
    def fake_run(*args, **kw):
        calls.append(args)
        if args[:4] == ('git','remote','get-url','origin'):
            return 'https://github.com/mburakharput/RunDows.git'
        if args[:3] == ('git','status','--porcelain'):
            return ' M main.py'
        raise AssertionError(f'Unexpected command: {args}')
    with patch('github_sync.run', side_effect=fake_run):
        with pytest.raises(ValueError, match='Yerel değişiklikler'):
            sync('rundows', folder)
    assert not any('fetch' in a for a in calls)


def test_wrong_origin_is_rejected(tmp_path):
    folder = tmp_path / 'src'
    (folder / '.git').mkdir(parents=True)
    with patch('github_sync.run', return_value='https://github.com/other/repo.git'):
        with pytest.raises(ValueError, match='Origin'):
            sync('rundows', folder)


def _fake_clone_run(*, missing_profile=False):
    commit = 'a' * 40

    def fake_run(*args, cwd=None):
        if args[:3] == ('gh', 'auth', 'status'):
            return ''
        if args[:3] == ('gh', 'repo', 'clone'):
            checkout = Path(args[4])
            checkout.mkdir(parents=True)
            (checkout / '.git').mkdir()
            if missing_profile:
                (checkout / 'README.md').write_text('wrong project')
            else:
                (checkout / 'manifest.json').write_text(
                    json.dumps({'manifest_version': 3, 'version': '1.2.3'}))
                (checkout / 'popup.html').write_text('<html></html>')
            return ''
        if args[:4] == ('git', 'remote', 'get-url', 'origin'):
            return 'https://github.com/' + REPOSITORIES['izrota'] + '.git'
        if args[:4] == ('git', 'branch', '--show-current'):
            return 'main'
        if args[:3] == ('git', 'rev-parse', 'HEAD'):
            return commit
        if args[:3] == ('git', 'status', '--porcelain'):
            return ''
        raise AssertionError(f'Unexpected command: {args}')

    return fake_run, commit


def test_fresh_clone_is_staged_and_records_full_commit_receipt(tmp_path):
    destination = tmp_path / 'workspace' / 'izrota'
    destination.parent.mkdir()
    fake_run, commit = _fake_clone_run()
    with patch('github_sync.run', side_effect=fake_run):
        message = sync('izrota', destination)
    receipt = json.loads(github_sync.receipt_path(destination).read_text(encoding='utf-8'))
    assert destination.is_dir()
    assert receipt['app'] == 'izrota'
    assert receipt['repository'] == REPOSITORIES['izrota']
    assert receipt['branch'] == 'main'
    assert receipt['commit_sha'] == commit
    assert 'Commit: ' + commit in message
    assert receipt['profile_files'] == ['manifest.json']
    assert not list(destination.parent.glob('.pm-source-*'))


def test_wrong_profile_is_rejected_before_clone_is_promoted(tmp_path):
    destination = tmp_path / 'workspace' / 'izrota'
    destination.parent.mkdir()
    fake_run, _ = _fake_clone_run(missing_profile=True)
    with patch('github_sync.run', side_effect=fake_run):
        with pytest.raises(ValueError, match='proje/teknoloji yapılandırması'):
            sync('izrota', destination)
    assert not destination.exists()
    assert not github_sync.receipt_path(destination).exists()
    assert not list(destination.parent.glob('.pm-source-*'))


def test_failed_clone_leaves_no_partial_destination_or_staging_files(tmp_path):
    destination = tmp_path / 'workspace' / 'izrota'
    destination.parent.mkdir()

    def fail_after_partial_clone(*args, cwd=None):
        if args[:3] == ('gh', 'auth', 'status'):
            return ''
        if args[:3] == ('gh', 'repo', 'clone'):
            checkout = Path(args[4])
            checkout.mkdir(parents=True)
            (checkout / 'partial').write_text('incomplete')
            raise subprocess.CalledProcessError(1, args, stderr='network failure')
        raise AssertionError(f'Unexpected command: {args}')

    with patch('github_sync.run', side_effect=fail_after_partial_clone):
        with pytest.raises(ValueError, match='GitHub kaynak işlemi'):
            sync('izrota', destination)
    assert not destination.exists()
    assert not github_sync.receipt_path(destination).exists()
    assert not list(destination.parent.glob('.pm-source-*'))


def test_source_receipt_rejects_another_application(tmp_path):
    destination = tmp_path / 'izrota'
    destination.mkdir()
    receipt = {'schema': 1, 'app': 'rundows', 'repository': REPOSITORIES['rundows']}
    github_sync.receipt_path(destination).write_text(json.dumps(receipt), encoding='utf-8')
    with pytest.raises(ValueError, match='kimliği'):
        github_sync.verify_source_receipt('izrota', destination)


def _write_valid_source_receipt(destination, commit='a' * 40):
    destination.mkdir()
    (destination / '.git').mkdir()
    (destination / 'manifest.json').write_text(
        json.dumps({'manifest_version': 3, 'version': '1.2.3'}))
    (destination / 'popup.html').write_text('<html></html>')
    github_sync.receipt_path(destination).write_text(json.dumps({
        'schema': 1, 'app': 'izrota', 'repository': REPOSITORIES['izrota'],
        'branch': 'main', 'commit_sha': commit,
        'profile_files': ['manifest.json'],
    }), encoding='utf-8')


def test_source_receipt_requires_exact_origin_branch_and_full_commit(tmp_path):
    destination = tmp_path / 'izrota'
    _write_valid_source_receipt(destination)

    def fake_run(*args, cwd=None):
        if args[:4] == ('git', 'remote', 'get-url', 'origin'):
            return 'git@github.com:' + REPOSITORIES['izrota'] + '.git'
        if args[:3] == ('git', 'rev-parse', 'HEAD'):
            return 'a' * 40
        if args[:3] == ('git', 'branch', '--show-current'):
            return 'main'
        raise AssertionError(f'Unexpected command: {args}')

    with patch('github_sync.run', side_effect=fake_run):
        receipt = github_sync.verify_source_receipt('izrota', destination)
    assert receipt['commit_sha'] == 'a' * 40

    with patch('github_sync.run', side_effect=lambda *a, **k: {
            ('git', 'remote', 'get-url', 'origin'): 'https://github.com/wrong/repo.git',
    }.get(a, '')):
        with pytest.raises(ValueError, match='deposuyla uyuşmuyor'):
            github_sync.verify_source_receipt('izrota', destination)


def test_source_receipt_rejects_changed_commit(tmp_path):
    destination = tmp_path / 'izrota'
    _write_valid_source_receipt(destination, commit='a' * 40)

    def fake_run(*args, cwd=None):
        if args[:4] == ('git', 'remote', 'get-url', 'origin'):
            return 'https://github.com/' + REPOSITORIES['izrota'] + '.git'
        if args[:3] == ('git', 'rev-parse', 'HEAD'):
            return 'b' * 40
        raise AssertionError(f'Unexpected command: {args}')

    with patch('github_sync.run', side_effect=fake_run):
        with pytest.raises(ValueError, match='commit değişmiş'):
            github_sync.verify_source_receipt('izrota', destination)


def test_authentication_error_is_friendly_and_does_not_echo_details(tmp_path):
    destination = tmp_path / 'workspace' / 'izrota'
    destination.parent.mkdir()

    def fail_auth(*args, cwd=None):
        raise subprocess.CalledProcessError(1, args, stderr='Authentication failed token=secret')

    with patch('github_sync.run', side_effect=fail_auth):
        with pytest.raises(ValueError, match='GitHub erişimi doğrulanamadı') as error:
            sync('izrota', destination)
    assert 'secret' not in str(error.value)
    assert not destination.exists()
