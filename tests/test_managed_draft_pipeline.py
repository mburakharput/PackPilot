"""Safe orchestration contract for the sign -> draft -> remote verify action."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest
import managed_draft_pipeline as pipeline
# Import before test doubles patch common_job_workspace.validate/state.
# common_job_sign binds those functions at import time.
import common_job_sign


def test_unapproved_draft_never_accesses_job():
    with pytest.raises(ValueError, match='açık onay'):
        pipeline.prepare_draft('untrusted', 'config', 'key', app='mizansen')


def test_missing_build_evidence_never_signs(monkeypatch):
    import common_job_workspace as ws
    monkeypatch.setattr(ws, 'validate', lambda job, app=None: (Path('/tmp/job'), {'app': app, 'version': '1.0.0'}))
    monkeypatch.setattr(ws, 'state', lambda path: {'steps': {'source': {}, 'test': {'ok': True}}})
    with pytest.raises(ValueError, match='kanıtları'):
        pipeline.prepare_draft('/tmp/job', 'config', 'key', app='mizansen', authorized=True)


def test_bad_remote_verification_rejects_draft(monkeypatch, tmp_path):
    import common_job_workspace as ws
    import common_job_sign as signer
    import common_release_job as release
    import common_release_signature_review as review
    import signing_manager
    key = tmp_path / 'trusted.pem'
    key.write_text('stub')
    steps = {stage: {'ok': True} for stage in ('source', 'test', 'build')}
    monkeypatch.setattr(ws, 'validate', lambda job, app=None: (tmp_path, {'app': app, 'version': '1.0.0'}))
    monkeypatch.setattr(ws, 'state', lambda path: {'steps': steps})
    monkeypatch.setattr(signing_manager, 'key_status', lambda *args: True)
    monkeypatch.setattr(signer, 'execute', lambda *args: {'signed': True})
    monkeypatch.setattr(release, 'release_plan', lambda path: {'repository': 'updates', 'tag': 'v1', 'files': [1]})
    monkeypatch.setattr(review, 'review', lambda *args: {'verified': True})
    monkeypatch.setattr(release, 'draft', lambda *args, **kwargs: {'verified': True})
    monkeypatch.setattr(release, 'verify_draft', lambda *args: {'verified': False, 'draft': True})
    with pytest.raises(ValueError, match='uzak dosya'):
        pipeline.prepare_draft(tmp_path, 'config', key, app='mizansen', authorized=True)


def test_success_creates_draft_never_publishes(monkeypatch, tmp_path):
    import common_job_workspace as ws
    import common_job_sign as signer
    import common_release_job as release
    import common_release_signature_review as review
    import signing_manager
    key = tmp_path / 'trusted.pem'
    key.write_text('stub')
    calls = []
    monkeypatch.setattr(ws, 'validate', lambda job, app=None: (tmp_path, {'app': app, 'version': '2.0.0'}))
    monkeypatch.setattr(ws, 'state', lambda path: {'steps': {x: True for x in ('source','test','build')}})
    monkeypatch.setattr(signing_manager, 'key_status', lambda *args: True)
    monkeypatch.setattr(signer, 'execute', lambda *args: calls.append('sign'))
    monkeypatch.setattr(release, 'release_plan', lambda path: {'repository': 'updates', 'tag': 'v2', 'files': [1]})
    monkeypatch.setattr(review, 'review', lambda *args: calls.append('review'))
    monkeypatch.setattr(release, 'draft', lambda *args, **kwargs: calls.append('draft'))
    monkeypatch.setattr(release, 'verify_draft', lambda *args: calls.append('verify') or {'verified': True, 'draft': True})
    result = pipeline.prepare_draft(tmp_path, 'config', key, app='mizansen', authorized=True)
    assert calls == ['sign', 'review', 'draft', 'verify']
    assert result['draft'] is True and result['published'] is False


def test_gui_has_combined_button_and_confirmation():
    root = Path(__file__).parents[1]
    controls = (root / 'expert_stage_controls.py').read_text(encoding='utf8')
    actions = (root / 'release_workflow_actions.py').read_text(encoding='utf8')
    assert 'self.draft_pipeline_button.clicked.connect(self._sign_and_prepare_draft)' in controls
    assert "'--approve-draft'" in actions
    assert 'QMessageBox.question(self, \'İmzala ve GitHub taslağı oluştur\'' in actions
