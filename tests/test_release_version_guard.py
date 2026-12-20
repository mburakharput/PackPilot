import json

import pytest

pytestmark = pytest.mark.usefixtures("registered_test_apps")
from unittest.mock import patch

import common_release_final
from release_version_guard import latest_stable_version, require_newer


def test_latest_stable_version_uses_only_this_app_stable_tags():
    releases = [
        {'tag_name': 'RunDows-v1.2.9', 'draft': False, 'prerelease': False},
        {'tag_name': 'RunDows-v8.0.0', 'draft': True, 'prerelease': False},
        {'tag_name': 'RunDows-v7.0.0', 'draft': False, 'prerelease': True},
        {'tag_name': 'Mizansen-v99.0.0', 'draft': False, 'prerelease': False},
    ]
    version = latest_stable_version('rundows', api=lambda *args: json.dumps(releases))
    assert version == (1, 2, 9, 0)


def test_old_or_equal_release_version_is_rejected():
    releases = [{'tag_name': 'RunDows-v1.2.9', 'draft': False, 'prerelease': False}]
    api = lambda *args: json.dumps(releases)
    with pytest.raises(ValueError, match='ileri olmalı'):
        require_newer('rundows', '1.2.8', api=api)
    with pytest.raises(ValueError, match='ileri olmalı'):
        require_newer('rundows', '1.2.9', api=api)


def test_greater_patch_or_fourth_component_is_allowed():
    releases = [{'tag_name': 'RunDows-v1.2.9', 'draft': False, 'prerelease': False}]
    api = lambda *args: json.dumps(releases)
    assert require_newer('rundows', '1.2.10', api=api)['allowed']
    assert require_newer('rundows', '1.2.9.1', api=api)['allowed']


def test_unavailable_release_history_fails_closed():
    def api(*args):
        raise OSError('network unavailable')
    with pytest.raises(ValueError, match='yayın kilitlendi'):
        require_newer('rundows', '1.2.3', api=api)


@pytest.mark.parametrize('previous_prefix', ['PackPilot-v', 'registered-source-v'])
def test_history_checks_both_receipt_and_registry_prefixes(monkeypatch, previous_prefix):
    from types import SimpleNamespace
    from release_version_guard import require_first_release, require_plan_newer

    monkeypatch.setattr('release_version_guard.layout', lambda *_: SimpleNamespace(
        tag='registered-source-v0.0.0', release_repository='owner/releases'))
    data = dict(app='registered-source', version='1.3.28', tag='PackPilot-v1.3.28',
                repository='owner/releases')
    history = [dict(tag_name=previous_prefix + '1.3.28.1', draft=False, prerelease=False)]
    api = lambda *_: json.dumps(history)
    with pytest.raises(ValueError, match='ileri olmalı'):
        require_plan_newer(data, api=api)
    with pytest.raises(ValueError, match='yayın geçmişi var'):
        require_first_release(data['app'], repository=data['repository'], api=api,
                              target_prefix='PackPilot-v')

    history[0]['tag_name'] = 'OtherPackPilot-v9.9.9'
    assert require_plan_newer(data, api=api)['latest_stable'] is None
    data['tag'] = 'PackPilot-v1.3.27'
    with pytest.raises(ValueError, match='paket sürümüyle'):
        require_plan_newer(data, api=lambda *_: pytest.fail('Unexpected remote call'))


def test_final_publication_rechecks_version_before_github_mutation():
    plan = {'app': 'rundows', 'repository': 'mburakharput/uygulama-guncellemeleri',
            'tag': 'RunDows-v1.2.3', 'files': [{'path': 'candidate.exe'}],
            'receipt': {'kind': 'windows', 'sha256': 'b' * 64}}
    api_calls = []

    def api(*args):
        api_calls.append(args)

    with patch.object(common_release_final, 'approval_text', return_value='approved'), \
            patch.object(common_release_final, 'recheck'), \
            patch.object(common_release_final, 'review'), \
            patch.object(common_release_final, 'verify', return_value={'verified': True}), \
            patch.object(common_release_final, 'require_plan_newer',
                         side_effect=ValueError('Yeni sürüm mevcut kararlı sürümden ileri olmalı')), \
            patch('release_signing_continuity.verify_previous', return_value='RunDows-v1.2.2'):
        with pytest.raises(ValueError, match='ileri olmalı'):
            common_release_final.publish(
                plan, 'publisher-key', approval='approved', api=api,
                windows_test_override=common_release_final.windows_test_override_text('approved'))
    assert not api_calls


def test_release_version_lookup_rejects_repository_switch_before_remote_access():
    from release_version_guard import release_history
    with pytest.raises(ValueError, match='Yayın deposu'):
        release_history('rundows', repository='attacker/forged',
                        api=lambda *a: pytest.fail('remote access should not occur'))
