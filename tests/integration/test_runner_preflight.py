from types import SimpleNamespace
import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from runner_preflight import check_runner_prerequisites, main


def test_ready_without_registration_side_effects(registered_test_apps):
    calls = []
    def exec_fake(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0)
    result = check_runner_prerequisites('mizansen', which=lambda _: '/mock/tool',
                  execute=exec_fake, system=lambda: 'Windows', machine=lambda: 'AMD64')
    assert result['ready_for_manual_registration']
    assert calls == [['gh', 'auth', 'status']]
    assert result['repository'] == registered_test_apps['mizansen']


def test_missing_gh_never_calls_subprocess():
    result = check_runner_prerequisites('rundows', which=lambda _: None,
                execute=lambda *a, **k: pytest.fail('No subprocess'),
                system=lambda: 'Windows', machine=lambda: 'AMD64')
    assert not result['ready_for_manual_registration']
    assert not result['checks']['github_authenticated']


def test_untrusted_app_rejected():
    with pytest.raises(ValueError):
        check_runner_prerequisites('outside-repo')


def test_non_windows_not_ready():
    result = check_runner_prerequisites('izrota', which=lambda _: '/mock/tool',
            execute=lambda *a, **k: SimpleNamespace(returncode=0),
            system=lambda: 'Linux', machine=lambda: 'x86_64')
    assert not result['ready_for_manual_registration']


def test_auth_failure_is_redacted():
    def fail(args, **kwargs):
        raise OSError('secret value')
    result = check_runner_prerequisites('izrota', which=lambda _: '/mock/tool',
                  execute=fail, system=lambda: 'Windows', machine=lambda: 'AMD64')
    assert not result['checks']['github_authenticated']
    assert 'secret' not in str(result)
