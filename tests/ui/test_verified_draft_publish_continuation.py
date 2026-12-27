"""A verified draft can resume publication selection without a new build."""
from tests.helpers.paths import contract_anchor
from pathlib import Path

from release_publish_continuation import can_offer_verified_publish

ARTIFACT = r'C:\Built\MediAsist-10.29.0-64bit.exe'
DIGEST = 'a' * 64
INSPECTED = {'name': 'MediAsist-10.29.0-64bit.exe', 'sha256': DIGEST}
CONTEXT = {
    'artifact': ARTIFACT,
    'artifact_sha256': DIGEST,
    'universal_approval': 'PUBLISH owner/releases MediAsist-v10.29.0 digest',
}


def test_verified_draft_offers_continuation():
    assert can_offer_verified_publish(CONTEXT, INSPECTED, ARTIFACT)


def test_other_file_or_changed_checksum_is_rejected():
    assert not can_offer_verified_publish(CONTEXT, INSPECTED, ARTIFACT + '.old')
    assert not can_offer_verified_publish({**CONTEXT, 'artifact': 'other.exe'}, INSPECTED, ARTIFACT)
    assert not can_offer_verified_publish(CONTEXT, {**INSPECTED, 'sha256': 'b'*64}, ARTIFACT)
    assert not can_offer_verified_publish(CONTEXT, {**INSPECTED, 'name': 'other.exe'}, ARTIFACT)


def test_no_verified_draft_or_published_draft_cannot_continue():
    assert not can_offer_verified_publish({**CONTEXT, 'universal_approval': None}, INSPECTED, ARTIFACT)
    assert not can_offer_verified_publish({**CONTEXT, 'published': True}, INSPECTED, ARTIFACT)


def test_managed_draft_requires_verified_job():
    d = {**CONTEXT, 'universal_approval': None, 'draft_verified': True, 'job': 'Jobs/job-1'}
    assert can_offer_verified_publish(d, INSPECTED, ARTIFACT)
    assert not can_offer_verified_publish({**d, 'job': None}, INSPECTED, ARTIFACT)


def test_invalid_artifact_shape_is_rejected():
    assert not can_offer_verified_publish(CONTEXT, INSPECTED, ARTIFACT[:-3] + 'zip')
    assert not can_offer_verified_publish(CONTEXT, {**INSPECTED, 'sha256': 'a'*63}, ARTIFACT)
    assert not can_offer_verified_publish({}, INSPECTED, ARTIFACT)


def test_ui_has_visible_explicit_action_and_revalidation():
    from ui_contract_sources import read_release_sources
    s = read_release_sources(contract_anchor(__file__))
    assert "QPushButton('Son yayın onayına geç…')" in s
    assert 'self._continue_verified_artifact_publish' in s
    assert 'self._open_existing_release_preparation()' in s
    assert 'self._update_artifact_publish_continuation()' in s
    assert 'button.setEnabled(eligible)' in s
    assert 'self.host._open_release_preparation()' in s


def test_publish_not_triggered_directly_by_continuation():
    s = (Path(__file__).resolve().parents[2] / 'src/ui/release_center_panel.py').read_text(encoding='utf-8')
    start = s.index('    def _continue_verified_artifact_publish(self):')
    end = s.index('    def _reflow_artifact_actions(self):', start)
    body = s[start:end]
    assert '_open_existing_release_preparation()' in body
    for token in ('start_universal(', '_launch(', 'publish_release_job(', 'release_job_cli.py'):
        assert token not in body
