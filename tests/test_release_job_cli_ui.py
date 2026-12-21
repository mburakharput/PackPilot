"""Never authorize a live GitHub mutation from unchecked release inputs."""
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
import pytest
import release_job_cli

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / 'main.py').read_text(encoding='utf-8')
CONTROLS = (ROOT / 'src/ui/expert_stage_controls.py').read_text(encoding='utf-8')
RELEASE_ACTIONS = (ROOT / 'src/publishing/release_workflow_actions.py').read_text(encoding='utf-8')


def args(action='publish', **overrides):
    values = dict(action=action, job='invalid', app='mizansen', trusted_key=None,
                  approve_draft=False, approval=None, test_evidence=None,
                  test_signature=None, trusted_test_key=None)
    values.update(overrides)
    return Namespace(**values)


def test_rejects_job_not_owned_by_manager():
    with pytest.raises(ValueError):
        release_job_cli.execute(args('inspect'))


def test_missing_key_and_approval_block_before_remote_calls():
    with patch.object(release_job_cli, 'validate', return_value=(Path('/fake'), {'app':'mizansen'})), \
         patch.object(release_job_cli, 'finalize') as finalize:
        with pytest.raises(ValueError, match='açık anahtarı ve son onay gerekli'):
            release_job_cli.execute(args())
        finalize.assert_not_called()


def test_draft_requires_key_and_operator_approval():
    with patch.object(release_job_cli, 'validate', return_value=(Path('/fake'), {'app':'mizansen'})), \
         patch.object(release_job_cli, 'draft') as draft:
        with pytest.raises(ValueError, match='açık onay'):
            release_job_cli.execute(args('draft'))
        draft.assert_not_called()


def test_release_ui_has_explicit_draft_and_publish_gates():
    assert "self.release_draft_button.clicked.connect(self._create_release_draft)" in CONTROLS
    assert "self.release_publish_button.clicked.connect(self._publish_release_job)" in CONTROLS
    assert 'exact_approval = approval_text(saved[\'plan\'])' in RELEASE_ACTIONS
    assert "'--approve-draft'" in RELEASE_ACTIONS
