"""Regression: package Save and verify must not silently erase project approval."""
import sys
import types
from unittest.mock import patch
from expert_profile_confirmation import synchronize_package_identity
from expert_stage_gate import evidence, may_advance

CONTEXT = ('app', 'github', 'https://example.org/repo')


class Field:
    def __init__(self, value): self.value = value
    def text(self): return self.value
    def setText(self, value): self.value = value


class Host:
    thread = None
    _expert_source_pending = False
    _expert_source_error = False
    _expert_source_commit = 'commit'
    _expert_source_checked_commit = 'commit'
    _expert_last_test = None
    _expert_package_customization_verified = None

    def __init__(self):
        self.expert_profile_inputs = {'name': Field('App'), 'publisher': Field('Publisher')}
        self._expert_source_checked_context = CONTEXT
        self._expert_configuration_checked_context = CONTEXT
        self._expert_configuration_checked_values = {'name': 'App', 'publisher': 'Publisher'}
        self.edits = 0

    def _expert_profile_context(self): return CONTEXT
    def _edit_expert_profile(self, key, value):
        self.edits += 1
        self._expert_configuration_checked_context = None
        self._expert_configuration_checked_values = None


def test_unchanged_package_identity_keeps_previous_approval_and_next_button_evidence():
    host = Host()
    assert synchronize_package_identity(host, {'name': 'App', 'publisher': 'Publisher'})
    assert host.edits == 0
    assert evidence(host)['expert-config']
    assert may_advance(host, 'expert-config', 'expert-customize')


def test_actual_change_revalidates_once_and_preserves_new_snapshot():
    host = Host()
    module = types.SimpleNamespace(validation_problems=lambda *args, **kwargs: [])
    with patch.dict(sys.modules, {'expert_project_profile': module}):
        assert synchronize_package_identity(host, {'name': 'New App', 'publisher': 'Publisher'})
    assert host.edits == 1
    assert host._expert_configuration_checked_values == {'name': 'New App', 'publisher': 'Publisher'}
    assert evidence(host)['expert-config']


def test_invalid_change_never_creates_fresh_approval():
    host = Host()
    module = types.SimpleNamespace(validation_problems=lambda *args, **kwargs: ['bad field'])
    with patch.dict(sys.modules, {'expert_project_profile': module}):
        assert not synchronize_package_identity(host, {'name': 'New App', 'publisher': 'Publisher'})
    assert not evidence(host)['expert-config']


def test_changed_source_context_never_reapproves():
    host = Host()
    host._expert_source_checked_context = ('old', 'github', 'https://example.org/repo')
    assert not synchronize_package_identity(host, {'name': 'New App', 'publisher': 'Publisher'})
    assert not evidence(host)['expert-config']
