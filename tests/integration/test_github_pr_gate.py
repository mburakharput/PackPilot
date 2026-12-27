from types import SimpleNamespace

from github_pr_gate import assess_pr, read_pr


def sample(**kwargs):
    data = {'state': 'OPEN', 'isDraft': False, 'mergeable': 'MERGEABLE',
            'statusCheckRollup': [{'name': 'Windows candidate', 'conclusion': 'SUCCESS'}]}
    data.update(kwargs)
    return data


def test_successful_pr_is_ready():
    assert assess_pr(sample()) == (True, [])


def test_draft_blocks_merge():
    ready, reasons = assess_pr(sample(isDraft=True))
    assert not ready and any('taslak' in item for item in reasons)


def test_optional_ci_does_not_block_packpilot_merge():
    assert assess_pr(sample(statusCheckRollup=[])) == (True, [])
    assert assess_pr(sample(statusCheckRollup=[{'name': 'build', 'status': 'IN_PROGRESS'}])) == (True, [])
    assert assess_pr(sample(statusCheckRollup=[{'name': 'build', 'conclusion': 'FAILURE'}])) == (True, [])


def test_unknown_mergeability_blocks_merge():
    assert not assess_pr(sample(mergeable='UNKNOWN'))[0]


def test_read_is_non_mutating(monkeypatch):
    import github_pr_gate
    monkeypatch.setattr(github_pr_gate, "repositories", lambda: {"mizansen": "mburakharput/Mizansen"})
    import json
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout=json.dumps({'number': 5, **sample()}), stderr='')

    repo, pr, ready, reasons = read_pr('mizansen', 5, run=fake_run)
    assert repo == 'mburakharput/Mizansen' and ready
    assert calls[0][:3] == ['gh', 'pr', 'view']
    assert 'merge' not in calls[0]
