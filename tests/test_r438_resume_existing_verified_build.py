"""Recovered Expert Mode signatures never rely on a stale GUI cache."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import pytest

from expert_verified_signing import verified_recovery_build, verify_local_sign_result


class Field:
    def __init__(self, value):
        self.value = value

    def text(self):
        return self.value


def host(mode='computer', *, version='1.3.24', name='PackPilot', app_id='tr.packpilot'):
    context = ('packpilot', mode, 'C:/source/PackPilot' if mode == 'computer' else 'owner/repo')
    return SimpleNamespace(
        version=Field(version),
        expert_profile_inputs={'name': Field(name), 'app_id': Field(app_id)},
        _expert_profile_context=lambda: context,
        _expert_source_commit='a' * 40,
    )


@pytest.fixture
def existing(tmp_path, monkeypatch):
    import generic_exe
    artifact = tmp_path / 'PackPilot-1.3.24-Setup.exe'
    artifact.write_bytes(b'PE test fixture not an actual executable')
    receipt = {
        'sha256': hashlib.sha256(artifact.read_bytes()).hexdigest(),
        'source_sha256': 'b' * 64, 'version': '1.3.24',
        'delivery': {'name': 'PackPilot', 'app_id': 'tr.packpilot', 'version': '1.3.24'},
        'source_git': {'commit_verified': True, 'commit_sha': 'a' * 40},
    }

    def checked(result):
        assert Path(result['artifact']) == artifact
        assert result['sha256'] == hashlib.sha256(artifact.read_bytes()).hexdigest()
        return artifact, receipt

    monkeypatch.setattr(generic_exe, 'verified_result_receipt', checked)
    return artifact, receipt


def test_existing_build_is_recovered_without_recompiling(existing):
    artifact, receipt = existing
    selected, validated, context, result = verified_recovery_build(host(), artifact)
    assert selected == artifact
    assert validated is receipt
    assert context == ('packpilot', 'computer', 'C:/source/PackPilot')
    assert result['sha256'] == receipt['sha256']


@pytest.mark.parametrize('changes,error', [
    ({'version': '2.0'}, 'sürümü'),
    ({'name': 'Another Application'}, 'başka uygulamaya'),
    ({'app_id': 'tr.other'}, 'başka uygulamaya'),
])
def test_recovery_refuses_changed_identity(existing, changes, error):
    artifact, _ = existing
    with pytest.raises(ValueError, match=error):
        verified_recovery_build(host(**changes), artifact)


def test_recovery_refuses_changed_github_commit(existing):
    artifact, receipt = existing
    receipt['source_git']['commit_sha'] = 'f' * 40
    with pytest.raises(ValueError, match='commit'):
        verified_recovery_build(host('github'), artifact)


def test_recovery_refuses_missing_source_digest(existing):
    artifact, receipt = existing
    receipt['source_sha256'] = ''
    with pytest.raises(ValueError, match='parmak izi'):
        verified_recovery_build(host(), artifact)


def test_recovery_refuses_modified_artifact(existing, monkeypatch):
    artifact, _ = existing
    # The receipt verifier checks the receipt digest, not just file existence.
    import generic_exe
    monkeypatch.setattr(generic_exe, 'verified_result_receipt',
                        lambda result: (_ for _ in ()).throw(ValueError('Paket SHA-256 eşleşmiyor')))
    artifact.write_bytes(b'tampered')
    with pytest.raises(ValueError, match='SHA-256'):
        verified_recovery_build(host(), artifact)


def test_recovery_does_not_sign_without_confirmed_abi(existing, monkeypatch):
    artifact, _ = existing
    with pytest.raises(ValueError, match='AppId'):
        verified_recovery_build(host(app_id=''), artifact)


def test_source_has_explicit_resume_action_and_does_not_promote_release():
    root = Path(__file__).resolve().parents[1]
    from ui_contract_sources import read_ui_contract
    main = read_ui_contract(root)
    events = (root / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert "allow_unselected=True" in main
    assert "QFileDialog.getOpenFileName(" in main
    assert "'recovered': recovered" in main
    assert "if pending_sign.get('recovered'):" in events
    assert "else:\n                    self._expert_sign_verified_context = pending_sign['context']" in events


def test_successfully_recovered_signature_opens_review_without_faking_tests():
    from expert_stage_gate import evidence, may_advance
    current = host()
    current._expert_source_pending = True
    current._expert_source_error = False
    current._source_component_required = False
    current._expert_last_test = None
    current._expert_recovered_signed = (
        current._expert_profile_context(), '1.3.24',
        'C:/output/verified.exe', 'c' * 64)
    stages = evidence(current)
    assert stages['expert-sign'] is True
    assert stages['expert-test'] is False
    assert stages['expert-build'] is False
    assert stages['expert-package'] is False
    assert stages['expert-release'] is False
    current.thread = None
    assert may_advance(current, 'expert-sign', 'expert-release') is True
    current.version = Field('1.3.25')
    assert evidence(current)['expert-sign'] is False

# Regression: opening Expert signing after restarting the app can leave all
# source, application and version fields empty even while the artifact/receipt
# and the managed build job still exist on disk.
def test_detached_recovery_from_blank_expert_page(existing, monkeypatch):
    artifact, receipt = existing
    import generic_exe
    verified_calls = []

    def checked(result, *, require_managed=False):
        verified_calls.append(require_managed)
        return artifact, receipt

    monkeypatch.setattr(generic_exe, 'verified_result_receipt', checked)
    blank = host(version='', name='', app_id='')
    blank._expert_profile_context = lambda: ('', 'computer', '')
    blank.registered_projects = {
        'packpilot': {'id': 'packpilot', 'app_id': 'tr.packpilot', 'enabled': True},
    }
    blank.selected_application_id = lambda: None
    selected, selected_receipt, _, result = verified_recovery_build(
        blank, artifact, allow_unselected=True)
    assert selected == artifact
    assert selected_receipt is receipt
    assert result['recovery_app'] == 'packpilot'
    assert verified_calls == [True]  # Require actual managed build evidence.


def test_detached_recovery_rejects_unregistered_or_ambiguous_identity(existing, monkeypatch):
    artifact, receipt = existing
    import generic_exe
    monkeypatch.setattr(generic_exe, 'verified_result_receipt',
                        lambda result, *, require_managed: (artifact, receipt))
    blank = host(version='', name='', app_id='')
    blank._expert_profile_context = lambda: ('', 'computer', '')
    blank.selected_application_id = lambda: None
    blank.registered_projects = {'other': {'id': 'other', 'app_id': 'wrong', 'enabled': True}}
    with pytest.raises(ValueError, match='AppId'):
        verified_recovery_build(blank, artifact, allow_unselected=True)
    blank.registered_projects = {
        'one': {'id': 'one', 'app_id': 'tr.packpilot', 'enabled': True},
        'two': {'id': 'two', 'app_id': 'tr.packpilot', 'enabled': True},
    }
    with pytest.raises(ValueError, match='AppId'):
        verified_recovery_build(blank, artifact, allow_unselected=True)


def test_detached_recovery_refuses_mismatched_explicit_selection(existing, monkeypatch):
    artifact, receipt = existing
    import generic_exe
    monkeypatch.setattr(generic_exe, 'verified_result_receipt',
                        lambda result, *, require_managed: (artifact, receipt))
    current = host(version='', name='', app_id='')
    current.registered_projects = {
        'packpilot': {'id': 'packpilot', 'app_id': 'tr.packpilot', 'enabled': True},
    }
    current.selected_application_id = lambda: 'another-app'
    with pytest.raises(ValueError, match='Seçili uygulama'):
        verified_recovery_build(current, artifact, allow_unselected=True)


def test_primary_sign_action_still_enabled_without_selected_application():
    root = Path(__file__).resolve().parents[1]
    layout = (root / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    from ui_contract_sources import read_ui_contract
    entry = read_ui_contract(root)
    assert 'button.setEnabled(host.thread is None)' in layout
    assert "if not selected_app:" in layout
    assert 'allow_unselected=True' in entry
    assert 'recovered_result[\'recovery_app\']' in entry
    assert "self.version.setText(receipt['version'])" in entry
