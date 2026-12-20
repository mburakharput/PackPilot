import json
from types import SimpleNamespace

import pytest

from common_release_final import _publish_verified_plan, first_release_approval
from release_version_guard import require_first_release
from universal_release import publish


@pytest.mark.parametrize('tag,assets,draft,blocked', [
    ('Demo-v1.0.0', [], False, True),
    ('Demo-v1.0.0-rc1', [], False, True),
    ('Demo-v1.0.0', [], True, False),
    ('Other-v1.0.0', [], False, False),
    ('v0.3.0', [{'name': 'Demo-Setup-0.3.0.exe'}], False, True),
    ('v0.3.0', [{'name': 'Other-Setup-0.3.0.exe'}], False, False),
])
def test_first_release_checks_application_history(monkeypatch, tag, assets, draft, blocked):
    monkeypatch.setattr('release_version_guard.layout',
                        lambda *_: SimpleNamespace(tag='Demo-v0.0.0', release_repository='owner/releases'))
    api = lambda *_: json.dumps([[{'tag_name': tag, 'draft': draft, 'assets': assets}]])
    options = dict(api=api, repository='owner/releases', manifest_app='Demo')
    if blocked:
        with pytest.raises(ValueError, match='yayın geçmişi var'):
            require_first_release('demo', **options)
    else:
        require_first_release('demo', **options)


def test_first_release_approval_is_bound_to_selected_mode(monkeypatch):
    monkeypatch.setattr('common_release_final.approval_text', lambda _: 'PUBLISH owner/releases Demo-v1.0.0 digest')
    with pytest.raises(ValueError, match='onayı'):
        publish({}, first_release=True, approval='PUBLISH owner/releases Demo-v1.0.0 digest')
    with pytest.raises(ValueError, match='onayı'):
        publish({}, approval=first_release_approval('PUBLISH owner/releases Demo-v1.0.0 digest'))


def test_first_publication_checks_history_before_remote_edit(monkeypatch):
    data = {'app': 'demo', 'repository': 'owner/releases', 'tag': 'Demo-v1.0.0', 'version': '1.0.0'}
    calls = []
    monkeypatch.setattr('common_release_final.verify', lambda _, *, draft, api: {'draft': draft})
    monkeypatch.setattr('common_release_final.recheck', lambda _: None)
    monkeypatch.setattr('common_release_final.require_plan_newer', lambda *_, **__: None)
    monkeypatch.setattr('common_release_final.require_public_target', lambda *_, **__: None)

    def require_first(*_, **__):
        raise ValueError('Önceki yayın var')

    monkeypatch.setattr('release_version_guard.require_first_release', require_first)
    with pytest.raises(ValueError, match='Önceki yayın var'):
        _publish_verified_plan(data, api=lambda *args: calls.append(args), first_release=True, manifest_app='Demo')
    assert not calls
    monkeypatch.setattr('release_version_guard.require_first_release', lambda *_, **__: calls.append('history'))
    result = _publish_verified_plan(data, api=lambda *args: calls.append(args), first_release=True,
                                    manifest_app='Demo', progress=calls.append)
    assert calls == ['history', 4, ('release', 'edit', 'Demo-v1.0.0', '--repo', 'owner/releases', '--draft=false'), 5]
    assert result == {'draft': False, 'first_release': True}


def test_windows_test_gate_binds_override_and_rechecks_evidence(monkeypatch):
    from common_release_final import require_windows_test, windows_test_override_text

    data = {'receipt': {'sha256': 'a' * 64}, 'files': [{'path': 'Setup.exe'}]}
    approval = 'PUBLISH owner/releases Demo-v1.0.0 digest'
    with pytest.raises(ValueError, match='kanıtı'):
        require_windows_test(data, approval)
    with pytest.raises(ValueError, match='eşleşmiyor'):
        require_windows_test(data, approval, windows_test_override=windows_test_override_text('another'))
    result = require_windows_test(data, approval, windows_test_override=windows_test_override_text(approval))
    assert result == {'status': 'skipped-with-approval', 'artifact_sha256': 'a' * 64}

    def review(artifact, receipt, evidence, signature, key):
        assert (artifact, receipt['sha256'], evidence, signature, key) == (
            'Setup.exe', 'a' * 64, 'test.json', 'test.sig', 'runner.pem')
        return {'verified': True, 'artifact_sha256': 'a' * 64}

    monkeypatch.setattr('windows_install_test_gate.review', review)
    assert require_windows_test(data, approval, test_evidence='test.json', test_signature='test.sig',
                                trusted_test_key='runner.pem')['status'] == 'verified'


def test_publication_retry_reconciles_verified_remote_bytes_without_second_edit(monkeypatch):
    from release_remote_integrity import RemoteReleaseStateError
    calls = []

    def verify(plan, *, draft, api):
        if draft:
            raise RemoteReleaseStateError(False)
        return {'verified': True, 'draft': False}

    monkeypatch.setattr('common_release_final.verify', verify)
    monkeypatch.setattr('common_release_final.require_public_target', lambda *a, **k: None)
    assert _publish_verified_plan({}, api=lambda *args: calls.append(args))['reconciled']
    assert calls == []
