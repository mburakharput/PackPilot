"""Regression checks for in-session release job/key selection and approval gates."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import WINDOW_MIXINS, read_release_sources
from pathlib import Path

SOURCE = "\n".join(
    (Path(__file__).resolve().parents[2] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/release/release_workflow_actions.py')
)


def test_release_session_starts_empty_and_not_persisted_in_config():
    assert 'self._release_session = {"app": None, "job": None, "trusted_key": None}' in SOURCE
    assert 'session.update(app=app, job=job, trusted_key=None)' in SOURCE
    expert = (Path(__file__).resolve().parents[2] / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert 'host.version.textChanged.connect(lambda _: restore_job(host))' in expert
    assert 'host._release_session.update(app=None, job=None, trusted_key=None)' in expert


def test_job_revalidated_for_current_application_and_can_be_changed():
    assert "validate(session['job'], app=app, version=self.version.text().strip() or None)" in SOURCE
    assert 'session.update(job=None, trusted_key=None)' in SOURCE
    assert 'self._release_session.update(app=None, job=None, trusted_key=None)' in SOURCE
    assert 'self.release_change_job_button.clicked.connect(self._change_release_job)' in SOURCE


def test_release_requires_explicit_approval_and_signature_continuity():
    assert "'--approve-draft'" in SOURCE
    assert 'QMessageBox.question(self, \'GitHub taslak yayın onayı\'' in SOURCE
    assert 'ask_publication_approval(self, exact_approval)' in SOURCE
    assert "'--approval', typed" in SOURCE
    assert "['--first-release'] if first_release else []" in SOURCE
    final = (Path(__file__).resolve().parents[2] / 'src/release/common_release_final.py').read_text(encoding='utf-8')
    assert 'review(data, trusted_public_key)' in final
    assert 'verify_previous(data, trusted_public_key' in final
    assert 'require_first_release(' in final


def test_release_center_validates_selected_job_version_before_adoption():
    panel = read_release_sources(contract_anchor(__file__))
    method = panel.split('    def _adopt_previous_job(self):', 1)[1].split('    def _run_existing_release_action', 1)[0]
    assert 'require_reviewed_candidate(candidate, app=app, version=self.host.version.text().strip() or None)' in method


def test_invalid_selected_job_clears_cached_release_trust(tmp_path, monkeypatch):
    monkeypatch.setattr("common_job_workspace.layout", lambda app, version: object())
    from types import SimpleNamespace
    from common_job_workspace import create
    import expert_stage_layout

    class Field:
        def __init__(self, value=''):
            self.value = value

        def text(self):
            return self.value

    valid_job = create(tmp_path / 'Jobs', 'generic-project', '1.2.3')
    host = SimpleNamespace(
        current_app=lambda: 'generic-project',
        app_choice=Field('Mizansen'),
        version=Field('1.2.3'),
        config={},
        recovery_panel=SimpleNamespace(job=Field(str(valid_job)), job_status=Field()),
        _release_session={'app': 'generic-project', 'job': str(valid_job), 'trusted_key': 'old.pem'},
        _save_config=lambda: None,
    )
    monkeypatch.setattr(expert_stage_layout, 'refresh_context', lambda _: None)
    host.recovery_panel.job.value = str(tmp_path / 'not-a-managed-job')

    expert_stage_layout.remember_job(host)

    assert host._release_session == {'app': None, 'job': None, 'trusted_key': None}


def test_version_change_does_not_restore_mismatched_recent_job(tmp_path, monkeypatch):
    monkeypatch.setattr("common_job_workspace.layout", lambda app, version: object())
    from types import SimpleNamespace
    from common_job_workspace import create
    import expert_stage_layout

    class Field:
        def __init__(self, value=''):
            self.value = value

        def text(self):
            return self.value

        def setText(self, value):
            self.value = value

        def clear(self):
            self.value = ''

    job = create(tmp_path / 'Jobs', 'generic-project', '1.2.3')
    host = SimpleNamespace(
        current_app=lambda: 'generic-project',
        app_choice=Field('Mizansen'),
        version=Field('1.2.4'),
        config={'recent_managed_jobs': {'generic-project': str(job)}},
        recovery_panel=SimpleNamespace(job=Field(str(job)), job_status=Field()),
        _release_session={'app': 'generic-project', 'job': str(job), 'trusted_key': 'old.pem'},
        _save_config=lambda: None,
    )
    monkeypatch.setattr(expert_stage_layout, 'refresh_context', lambda _: None)

    expert_stage_layout.restore_job(host)

    assert host.recovery_panel.job.text() == ''
    assert host._release_session == {'app': None, 'job': None, 'trusted_key': None}
