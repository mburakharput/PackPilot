from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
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


@pytest.mark.parametrize('mode, expected', [
    ('zip-files', 'src/main.py'), ('zip-archive', 'archives/Current.zip'),
])
def test_zip_source_preview_uses_the_selected_repository_representation(
        tmp_path, monkeypatch, capsys, mode, expected):
    from zipfile import ZipFile
    import local_github_pr as pr

    source = tmp_path / 'Current.zip'
    with ZipFile(source, 'w') as archive:
        archive.writestr('wrapper/pyproject.toml', '[project]\nname = "demo"')
        archive.writestr('wrapper/src/main.py', 'print("demo")')
    original = source.read_bytes()
    monkeypatch.setattr(pr, 'repositories', lambda: {'app': 'owner/source'})
    monkeypatch.setattr(pr, 'verify_private_source_repository', lambda *a, **k: {'default_branch': 'main'})

    def run(*args, **kwargs):
        if args[:3] == ('gh', 'repo', 'clone'):
            Path(args[4]).mkdir()
            return ''
        if args[:3] == ('git', 'remote', 'get-url'):
            return 'https://github.com/owner/source.git'
        if args == ('git', 'rev-parse', 'HEAD'):
            return 'a' * 40
        pytest.fail('Preview attempted a remote write.')

    monkeypatch.setattr(pr, 'run', run)
    pr.prepare_local_pr('app', source, source_mode=mode)
    output = capsys.readouterr().out
    assert expected in output
    assert ('src/main.py' in output) == (mode == 'zip-files')
    assert source.read_bytes() == original
    with pytest.raises(ValueError, match='ön incelemeden sonra değişti'):
        pr.prepare_local_pr('app', source, upload=True, source_mode=mode, expected_preview='0' * 64)


def test_zip_archive_cannot_hide_a_private_key_in_compressed_member(tmp_path):
    from zipfile import ZIP_DEFLATED, ZipFile
    from local_github_pr import prepare_source_snapshot

    source = tmp_path / 'secret.zip'
    with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
        archive.writestr('source/settings.txt', '-----BEGIN ' + 'PRIVATE KEY-----\nexample')
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(ValueError, match='güvenlik kontrolünden'):
        prepare_source_snapshot(source, work, 'zip-archive')
    assert not (work / 'snapshot').exists()


def test_ui_has_local_draft_pr_controls():
    src = read_window_sources(contract_anchor(__file__))
    expert_controls = (Path(__file__).resolve().parents[2] / 'src/ui/expert_stage_controls.py').read_text(encoding='utf-8')
    assert 'GitHub’da değişiklik taslağı aç' in expert_controls
    assert 'self.local_pr_upload_button.clicked.connect(lambda: self._local_to_github_pr(True))' in expert_controls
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
    p.write_text('-----BEGIN ' + 'PRIVATE KEY-----\nexample')
    with pytest.raises(ValueError, match='gizli anahtar'):
        check_upload_safety([p])



def test_security_fixtures_do_not_block_source_upload():
    from local_github_pr import check_upload_safety
    root = Path(__file__).resolve().parents[2]
    check_upload_safety([root / 'tests/ui/test_local_github_pr_automation.py',
                         root / 'tests/unit/test_support_report.py'])


def test_source_diagnostics_redaction_fixture_can_be_uploaded():
    # The source-inspection test uses a placeholder, not a GitHub credential.
    # Keep the production scanner strict for genuine-looking token signatures.
    from local_github_pr import check_upload_safety
    root = Path(__file__).resolve().parents[2]
    check_upload_safety([root / 'tests/ui/test_github_source_diagnostics.py'])


@pytest.mark.parametrize('payload', [
    '-----BEGIN ' + 'PRIVATE KEY-----' + '\nexample',
    'ghp_' + 'a' * 30,
    'github_pat_' + 'b' * 30,
])
def test_test_named_python_file_with_secret_is_still_blocked(tmp_path, payload):
    from local_github_pr import check_upload_safety
    path = tmp_path / 'test_security.py'
    path.write_text(payload, encoding='utf-8')
    with pytest.raises(ValueError, match='gizli anahtar'):
        check_upload_safety([path])


@pytest.mark.parametrize('metadata', [
 {'full_name':'owner/source','private':False},
 {'full_name':'other/source','private':True},
 {'full_name':'owner/source','private':'true'},
])
def test_private_source_gate_blocks_before_copy_or_clone(tmp_path,monkeypatch,metadata):
 import json
 import local_github_pr as module
 calls=[]
 monkeypatch.setattr(module,'repositories',lambda:{'app':'owner/source'})
 def run(*args,**kwargs):
  calls.append(args)
  return json.dumps(metadata) if args[:2]==('gh','api') else ''
 monkeypatch.setattr(module,'run',run)
 monkeypatch.setattr(module,'copy_project',lambda *a:pytest.fail('unsafe target copied'))
 with pytest.raises(ValueError,match='ÖZEL'):
  module.prepare_local_pr('app',tmp_path,upload=True,require_private=True)
 assert len(calls)==2


def test_remote_symlink_file_cannot_be_followed(tmp_path):
    a, b = tmp_path / 'source', tmp_path / 'clone'
    a.mkdir(); b.mkdir()
    (a / 'app.txt').write_text('new', encoding='utf-8')
    outside = tmp_path / 'outside.txt'
    outside.write_text('sensitive', encoding='utf-8')
    try:
        (b / 'app.txt').symlink_to(outside)
    except (NotImplementedError, OSError):
        pytest.skip('Symlinks are not available on this filesystem')
    with pytest.raises(ValueError, match='Bağlantılı'):
        changes(a, b)


def test_remote_symlink_parent_cannot_receive_files(tmp_path):
    a, b, outside = tmp_path / 'source', tmp_path / 'clone', tmp_path / 'outside'
    (a / 'nested').mkdir(parents=True); b.mkdir(); outside.mkdir()
    (a / 'nested' / 'app.txt').write_text('new', encoding='utf-8')
    try:
        (b / 'nested').symlink_to(outside, target_is_directory=True)
    except (NotImplementedError, OSError):
        pytest.skip('Symlinks are not available on this filesystem')
    with pytest.raises(ValueError, match='Bağlantılı'):
        changes(a, b)
    assert not (outside / 'app.txt').exists()


def test_source_symlink_cannot_be_hashed(tmp_path):
    a, b = tmp_path / 'source', tmp_path / 'clone'
    a.mkdir(); b.mkdir()
    outside = tmp_path / 'outside.txt'
    outside.write_text('sensitive', encoding='utf-8')
    try:
        (a / 'app.txt').symlink_to(outside)
    except (NotImplementedError, OSError):
        pytest.skip('Symlinks are not available on this filesystem')
    with pytest.raises(ValueError, match='Bağlantılı'):
        changes(a, b)


@pytest.mark.parametrize('upload', [False, True])
def test_private_source_gate_cannot_be_bypassed_by_direct_caller(tmp_path, monkeypatch, upload):
    import json
    import local_github_pr as module
    calls = []
    monkeypatch.setattr(module, 'repositories', lambda: {'app': 'owner/source'})
    def fake_run(*args, **kwargs):
        calls.append(args)
        if args[:2] == ('gh', 'api'):
            return json.dumps({'full_name': 'owner/source', 'private': False})
        return ''
    monkeypatch.setattr(module, 'run', fake_run)
    monkeypatch.setattr(module, 'copy_project', lambda *a: pytest.fail('unsafe source copied'))
    with pytest.raises(ValueError, match='ÖZEL'):
        module.prepare_local_pr('app', tmp_path, upload=upload)
    assert len(calls) == 2


def test_private_source_gate_rejects_wrong_identity_even_in_preview(tmp_path, monkeypatch):
    import json
    import local_github_pr as module
    monkeypatch.setattr(module, 'repositories', lambda: {'app': 'owner/source'})
    def fake_run(*args, **kwargs):
        return json.dumps({'full_name': 'owner/another', 'private': True}) if args[:2] == ('gh', 'api') else ''
    monkeypatch.setattr(module, 'run', fake_run)
    monkeypatch.setattr(module, 'copy_project', lambda *a: pytest.fail('unsafe source copied'))
    with pytest.raises(ValueError, match='ÖZEL'):
        module.prepare_local_pr('app', tmp_path)


def test_github_commit_identity_uses_authenticated_account_noreply(monkeypatch):
    import local_github_pr as module
    monkeypatch.setattr(module, 'run', lambda *a, **k: '{"login":"mburakharput","id":336268245,"name":"Mehmet Burak Harput"}')
    assert module.github_commit_identity() == (
        'Mehmet Burak Harput', '336268245+mburakharput@users.noreply.github.com')


def test_github_commit_identity_falls_back_to_login(monkeypatch):
    import local_github_pr as module
    monkeypatch.setattr(module, 'run', lambda *a, **k: '{"login":"mburakharput","id":336268245,"name":null}')
    assert module.github_commit_identity() == (
        'mburakharput', '336268245+mburakharput@users.noreply.github.com')


def test_github_commit_identity_rejects_multiline_display_name(monkeypatch):
    import local_github_pr as module
    monkeypatch.setattr(module, 'run', lambda *a, **k: '{"login":"mburakharput","id":336268245,"name":"Burak\\nInjected"}')
    assert module.github_commit_identity() == (
        'mburakharput', '336268245+mburakharput@users.noreply.github.com')


def test_github_commit_identity_fails_closed_on_invalid_account(monkeypatch):
    import local_github_pr as module
    monkeypatch.setattr(module, 'run', lambda *a, **k: '{"login":"bad login","id":0}')
    with pytest.raises(ValueError, match='geçersiz'):
        module.github_commit_identity()
