from types import SimpleNamespace
import pytest
from github_pr_merge import merge_approved_pr

SHA = 'a' * 40

def factory(**updates):
    data = dict(headRefOid=SHA, baseRefName='main', isDraft=False)
    data.update(updates)
    def read(app, number, *, run):
        return 'mburakharput/Mizansen', data, not data.get('isDraft'), ['PR henüz taslak'] if data.get('isDraft') else []
    return read

def test_merge_requires_correct_sha():
    with pytest.raises(ValueError):
        merge_approved_pr('mizansen', 5, 'bad')

def test_merge_refuses_changed_head():
    with pytest.raises(RuntimeError, match='değişti'):
        merge_approved_pr('mizansen', 5, SHA, reader=factory(headRefOid='b'*40))

def test_merge_refuses_draft():
    with pytest.raises(RuntimeError, match='engellendi'):
        merge_approved_pr('mizansen', 5, SHA, reader=factory(isDraft=True))

def test_merge_refuses_wrong_base():
    with pytest.raises(RuntimeError, match='main'):
        merge_approved_pr('mizansen', 5, SHA, reader=factory(baseRefName='dev'))


def test_merge_refuses_repository_changed_after_approval():
    with pytest.raises(RuntimeError, match='deposu değişti'):
        merge_approved_pr('mizansen', 5, SHA, expected_repo='owner/another',
                          reader=factory(), run=lambda *args, **kwargs: pytest.fail('merge sent'))

def test_merge_sends_match_head_only_when_green():
    seen = []
    def run(cmd, **kwargs):
        seen.append(cmd)
        return SimpleNamespace(returncode=0, stdout='merged', stderr='')
    repo, result = merge_approved_pr('mizansen', 5, SHA, reader=factory(), run=run)
    assert repo == 'mburakharput/Mizansen' and result == 'merged'
    assert seen == [['gh','pr','merge','5','--repo',repo,'--squash','--match-head-commit',SHA]]
