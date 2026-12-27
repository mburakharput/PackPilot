"""No real GitHub calls: exact consent, state and identity gates."""
from tests.helpers.paths import contract_anchor
import json
from types import SimpleNamespace
import pytest
import github_pr_management as manage

SHA = 'a' * 40
REPO = 'owner/PackPilot'


def runner_for_list(args, **kwargs):
    assert args[:3] == ['gh', 'pr', 'list']
    return SimpleNamespace(returncode=0, stdout=json.dumps([
        {'number': 2, 'state': 'OPEN', 'isDraft': True, 'baseRefName': 'main', 'title': 'Draft'},
        {'number': 3, 'state': 'MERGED', 'baseRefName': 'main', 'title': 'Merged'},
        {'number': 4, 'state': 'OPEN', 'baseRefName': 'develop', 'title': 'Other'},
    ]), stderr='')


def reader_for(state='OPEN', draft=True, branch='paketleme/yerel-kaynak-abc', sha=SHA):
    return lambda a, n: (REPO, {'number':n, 'state':state, 'isDraft':draft,
        'baseRefName':'main', 'headRefName':branch, 'headRefOid':sha},
        state == 'OPEN' and not draft, [])


def test_listing_read_only_filters_wrong_target(monkeypatch):
    monkeypatch.setattr(manage, 'repositories', lambda: {'app': REPO})
    assert [x['number'] for x in manage.list_source_prs('app', runner=runner_for_list)] == [2,3]


def test_ready_draft_requires_matching_commit_and_state(monkeypatch):
    monkeypatch.setattr(manage, 'repositories', lambda: {'app': REPO})
    sent=[]
    runner=lambda args, **k: (sent.append(args) or SimpleNamespace(returncode=0,stdout='',stderr=''))
    assert manage.manage_pr('app',2,REPO,SHA,'ready',reader=reader_for(),runner=runner)
    assert sent[-1][:3] == ['gh', 'pr', 'ready']
    with pytest.raises(RuntimeError, match='değişti'):
        manage.manage_pr('app',2,REPO,'b'*40,'ready',reader=reader_for(),runner=runner)
    with pytest.raises(RuntimeError, match='taslak'):
        manage.manage_pr('app',2,REPO,SHA,'ready',reader=reader_for(draft=False),runner=runner)
    assert len(sent)==1


def test_close_requires_open_and_no_merge(monkeypatch):
    monkeypatch.setattr(manage, 'repositories', lambda: {'app': REPO})
    sent=[]
    runner=lambda args, **k: (sent.append(args) or SimpleNamespace(returncode=0,stdout='',stderr=''))
    with pytest.raises(RuntimeError, match='açık'):
        manage.manage_pr('app',2,REPO,SHA,'close',reader=reader_for(state='MERGED'),runner=runner)
    assert not sent
    manage.manage_pr('app',2,REPO,SHA,'close',reader=reader_for(),runner=runner)
    assert sent[0][:3] == ['gh','pr','close']


def test_branch_deletion_only_own_closed_packpilot_branch(monkeypatch):
    monkeypatch.setattr(manage, 'repositories', lambda: {'app': REPO})
    sent=[]
    def runner(args, **kwargs):
        sent.append(args)
        if args[:3] == ['gh','pr','view']:
            return SimpleNamespace(returncode=0,stdout=json.dumps({
                'headRepositoryOwner': {'login': 'owner'},
                'headRepository': {'name': REPO.split('/')[1]},
            }),stderr='')
        return SimpleNamespace(returncode=0,stdout='',stderr='')
    branch='paketleme/yerel-kaynak-abc'
    with pytest.raises(RuntimeError, match='kapatılmış'):
        manage.manage_pr('app',2,REPO,SHA,'delete-branch',reader=reader_for(),runner=runner,expected_branch=branch)
    with pytest.raises(RuntimeError, match='güvenli'):
        manage.manage_pr('app',2,REPO,SHA,'delete-branch',reader=reader_for(state='MERGED',branch='main'),runner=runner,expected_branch='main')
    assert not sent
    monkeypatch.setattr(manage, 'owns_pr_head', lambda *args: False)
    with pytest.raises(RuntimeError, match='yerel kayıt'):
        manage.manage_pr('app',2,REPO,SHA,'delete-branch',reader=reader_for(state='MERGED'),runner=runner,expected_branch=branch)
    assert not sent
    monkeypatch.setattr(manage, 'owns_pr_head', lambda *args: args == ('app',REPO,2,branch,SHA))
    manage.manage_pr('app',2,REPO,SHA,'delete-branch',reader=reader_for(state='MERGED'),runner=runner,expected_branch=branch)
    assert sent[-1] == ['git','push',f'--force-with-lease=refs/heads/{branch}:{SHA}',
                       f'https://github.com/{REPO}.git',f':refs/heads/{branch}']


def test_wrong_repo_never_calls_github(monkeypatch):
    monkeypatch.setattr(manage, 'repositories', lambda: {'app': REPO})
    with pytest.raises(ValueError,match='değişti'):
        manage.manage_pr('app',1,'other/PackPilot',SHA,'ready',reader=lambda *a: pytest.fail('network'))


def test_ui_has_explicit_pr_page_and_uses_existing_merge_gate():
    from pathlib import Path
    root=Path(__file__).resolve().parents[2]
    from ui_contract_sources import read_contract_module
    panel=read_contract_module(contract_anchor(__file__), 'release_center_panel.py')
    assert "'PR Yönetimi'" in panel
    assert 'source_pr_management_index' in panel
    assert "'github_pr_merge.py'" in panel
    assert "QMessageBox.question(self, 'GitHub PR işlem onayı'" in panel
    assert "'delete-branch'" in panel
