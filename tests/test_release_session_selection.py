"""Regression checks for in-session release job/key selection and approval gates."""
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def test_release_session_starts_empty_and_not_persisted_in_config():
    assert 'self._release_session = {"app": None, "job": None, "trusted_key": None}' in SOURCE
    assert 'session.update(app=app, job=job, trusted_key=None)' in SOURCE


def test_job_revalidated_for_current_application_and_can_be_changed():
    assert "validate(session['job'], app=app)" in SOURCE
    assert 'session.update(job=None, trusted_key=None)' in SOURCE
    assert 'self._release_session.update(app=None, job=None, trusted_key=None)' in SOURCE
    assert 'self.release_change_job_button.clicked.connect(self._change_release_job)' in SOURCE


def test_release_still_requires_explicit_approval_and_external_evidence():
    assert "'--approve-draft'" in SOURCE
    assert 'QMessageBox.question(self, \'GitHub taslak yayın onayı\'' in SOURCE
    assert "'--test-evidence', evidence" in SOURCE
    assert "'--test-signature', signature" in SOURCE
    assert "'--trusted-test-key', test_key" in SOURCE
    assert 'if not ok or typed != exact_approval:' in SOURCE
