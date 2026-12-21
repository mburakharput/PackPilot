from pathlib import Path
from unittest.mock import patch
import pytest
from managed_candidate_sign_cli import sign_candidate


def test_sign_requires_approval():
    with pytest.raises(ValueError, match='onay'):
        sign_candidate('anything', 'config', 'key')


def test_sign_requires_managed_receipts(tmp_path):
    public = tmp_path / 'key.pem'
    public.write_text('test')
    with patch('common_job_workspace.validate', return_value=(tmp_path, {'app': 'mizansen', 'version': '1.0'})), \
         patch('common_job_workspace.state', return_value={'steps': {'source': {}, 'build': {}}}):
        with pytest.raises(ValueError, match='kanıtları eksik'):
            sign_candidate(tmp_path, tmp_path / 'config', public, authorized=True)


def test_sign_invokes_existing_verified_signing(tmp_path):
    public = tmp_path / 'key.pem'
    public.write_text('test')
    with patch('common_job_workspace.validate', return_value=(tmp_path, {'app': 'mizansen', 'version': '1.0'})), \
         patch('common_job_workspace.state', return_value={'steps': {'source': {'x': 1}, 'test': {'x': 1}, 'build': {'x': 1}}}), \
         patch('common_job_sign.execute', return_value={'fingerprint': 'a'*64}) as signed:
        result = sign_candidate(tmp_path, tmp_path / 'config', public, authorized=True)
    assert result['signed'] is True
    signed.assert_called_once()


def test_ui_exposes_managed_signing():
    root = Path(__file__).parents[1]
    controls = (root / 'src/ui/expert_stage_controls.py').read_text(encoding='utf8')
    actions = (root / 'src/publishing/release_workflow_actions.py').read_text(encoding='utf8')
    source = (root / 'main.py').read_text(encoding='utf8')
    assert "managed_sign_button.clicked.connect(self._sign_managed_candidate)" in controls
    assert "'--trusted-public-key', trusted, '--authorized'" in actions
    assert 'ReleaseWorkflowActionsMixin' in source
