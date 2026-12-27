"""Expert navigation is fail closed and tied to the exact source/inputs."""
from types import SimpleNamespace
from expert_stage_gate import ORDER, evidence, may_advance


class Field:
    def __init__(self, text): self.value = text
    def text(self): return self.value


class Fake:
    thread = None
    _expert_source_pending = False
    _expert_source_error = False
    _expert_source_commit = 'abc'
    _expert_source_checked_context = ('app', 'computer', '/src')
    _expert_configuration_checked_context = ('app', 'computer', '/src')
    _expert_configuration_checked_values = {'name': 'App'}
    _expert_package_customization_verified = (('app', 'computer', '/src'), {'version': '1.0.0'})
    _expert_last_test = (('app', 'computer', '/src'), 'abc', 0)
    _expert_build_verified_context = ('app', 'computer', '/src')
    _expert_build_verified_version = '1.0.0'
    _expert_sign_verified_context = None
    expert_profile_inputs = {'name': Field('App')}
    version = Field('1.0.0')
    def _expert_profile_context(self): return ('app', 'computer', '/src')
    def package_customization_read(self): return {'version': '1.0.0'}


def test_each_step_needs_real_evidence():
    host = Fake()
    state = evidence(host)
    assert all(state[route] for route in ORDER[:6])
    assert not state['expert-sign']
    assert may_advance(host, 'expert-source', 'expert-package')
    assert not may_advance(host, 'expert-sign', 'expert-release')


def test_running_or_unconfirmed_blocks_forward():
    host = Fake()
    host.thread = object()
    assert not may_advance(host, 'expert-source', 'expert-config')
    host.thread = None
    host._expert_configuration_checked_context = None
    assert not may_advance(host, 'expert-config', 'expert-customize')
    assert may_advance(host, 'expert-config', 'expert-source')


def test_edit_and_failed_test_invalidate_result():
    host = Fake()
    host.expert_profile_inputs = {'name': Field('Changed')}
    assert not may_advance(host, 'expert-config', 'expert-customize')
    host.expert_profile_inputs = {'name': Field('App')}
    host._expert_last_test = (host._expert_profile_context(), 'abc', 1)
    assert not may_advance(host, 'expert-test', 'expert-build')


def test_stale_context_and_changed_package_fail_closed():
    host = Fake()
    host._expert_source_checked_context = ('other', 'computer', '/src')
    assert not may_advance(host, 'expert-source', 'expert-config')
    host._expert_source_checked_context = host._expert_profile_context()
    host.package_customization_read = lambda: {'version': '2.0.0'}
    assert not may_advance(host, 'expert-customize', 'expert-test')


def test_disabled_requires_actual_signing_and_matching_version():
    host = Fake()
    host._expert_sign_verified_context = host._expert_profile_context()
    assert may_advance(host, 'expert-sign', 'expert-release')
    host._expert_build_verified_version = '0.1.0'
    assert not may_advance(host, 'expert-build', 'expert-package')


def test_github_forward_buttons_follow_checked_commit_through_signing():
    host = Fake()
    context = ('app', 'github', 'owner/repo')
    host._expert_profile_context = lambda: context
    host._expert_source_commit = 'a' * 40
    assert not may_advance(host, 'expert-source', 'expert-config')
    host._expert_source_checked_context = context
    host._expert_source_checked_commit = host._expert_source_commit
    assert may_advance(host, 'expert-source', 'expert-config')
    host._expert_configuration_checked_context = context
    assert may_advance(host, 'expert-config', 'expert-customize')
    host._expert_package_customization_verified = (context, {'version': '1.0.0'})
    assert not may_advance(host, 'expert-customize', 'expert-test')
    host._expert_package_approval_commit = host._expert_source_commit
    assert may_advance(host, 'expert-customize', 'expert-test')
    host._expert_last_test = (context, host._expert_source_commit, 0)
    assert may_advance(host, 'expert-test', 'expert-build')
    host._expert_build_verified_context = context
    host._expert_build_verified_commit = 'b' * 40
    assert not may_advance(host, 'expert-build', 'expert-package')
    host._expert_build_verified_commit = host._expert_source_commit
    assert may_advance(host, 'expert-build', 'expert-package')
    assert may_advance(host, 'expert-package', 'expert-sign')
    host._expert_sign_verified_context = context
    assert may_advance(host, 'expert-sign', 'expert-release')
    host._expert_source_commit = 'b' * 40
    assert not may_advance(host, 'expert-source', 'expert-config')
