import tempfile
from pathlib import Path
from common_job_workspace import create, record
from common_evidence_next import next_actions


def test_unreviewed_job_requires_review_and_never_authorizes_release(registered_test_apps):
    with tempfile.TemporaryDirectory() as folder:
        for app in ('mizansen', 'rundows'):
            job = create(Path(folder) / app / 'Jobs', app, '1.2.3')
            result = next_actions(job)
            assert result['next_action']['stage'] == 'signed_package'
            assert 'review' in [item['stage'] for item in result['missing_actions']]
            assert 'source' in [item['stage'] for item in result['missing_actions']]
            assert result['release_eligible'] is False


def test_source_recorded_does_not_create_tests_or_signature(registered_test_apps):
    with tempfile.TemporaryDirectory() as folder:
        job = create(Path(folder) / 'Jobs', 'mizansen', '1.2.3')
        record(job, 'source', {'status': 'recorded'})
        result = next_actions(job)
        assert 'source' not in [x['stage'] for x in result['missing_actions']]
        assert 'test' in [x['stage'] for x in result['missing_actions']]
        assert 'sign' in [x['stage'] for x in result['missing_actions']]
        assert result['release_eligible'] is False


def test_missing_signed_package_import_is_suggested_without_release_authority(registered_test_apps):
    with tempfile.TemporaryDirectory() as folder:
        job = create(Path(folder) / 'Jobs', 'rundows', '1.2.3')
        result = next_actions(job)
        assert result['signed_package']['status'] == 'missing'
        assert result['missing_actions'][0]['stage'] == 'signed_package'
        assert result['release_eligible'] is False


def test_cli_and_ui_are_wired_for_read_only_next_actions():
    root = Path(__file__).resolve().parents[1]
    ui = (root / 'src/ui/source_tool_controls.py').read_text(encoding='utf-8')
    cli = (root / 'src/publishing/release_job_cli.py').read_text(encoding='utf-8')
    assert "QPushButton('Eksik Kanıtlar ve Sonraki Adım…')" in ui
    assert 'self.evidence_next_button.clicked.connect(self._inspect_evidence_next)' in ui
    assert "'evidence-next'" in cli
