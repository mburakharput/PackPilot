from pathlib import Path
from unittest.mock import patch
from common_evidence_dispatch import suggested_dispatch, ROUTES


def test_review_first():
    with patch('common_evidence_dispatch.next_actions', return_value={'missing_actions':[{'stage':'review','action':'review needed'}]}):
        result=suggested_dispatch(Path('/unused'))
    assert result['handler']=='_link_review_evidence'


def test_earliest_actionable_stage():
    with patch('common_evidence_dispatch.next_actions', return_value={'missing_actions':[{'stage':'test','action':'test needed'}, {'stage':'sign','action':'sign'}]}):
        result=suggested_dispatch('job')
    assert result['handler']=='_prepare_managed_candidate'


def test_publish_is_never_dispatched():
    with patch('common_evidence_dispatch.next_actions', return_value={'missing_actions':[{'stage':'publish','action':'publish'}]}):
        result=suggested_dispatch('job')
    assert result['available'] is False


def test_all_handlers_exist_on_gui():
    ui=(Path(__file__).resolve().parents[1]/'main.py').read_text(encoding='utf-8')
    actions = (Path(__file__).resolve().parents[1] / 'src/publishing/release_workflow_actions.py').read_text(encoding='utf-8')
    all_methods = ui + '\n' + actions
    for _, handler in ROUTES.values():
        assert 'def '+handler+'(self' in all_methods
    tools = (Path(__file__).resolve().parents[1] / 'src/ui/source_tool_controls.py').read_text(encoding='utf-8')
    assert 'self.evidence_go_button.clicked.connect(self._dispatch_evidence_next)' in tools
    assert 'getattr(self, handler)()' in ui


def test_unknown_stage_is_not_authorized():
    with patch('common_evidence_dispatch.next_actions', return_value={'missing_actions':[{'stage':'made_up','action':'bad'}]}):
        assert suggested_dispatch('job')['available'] is False


def test_unknown_first_stage_does_not_skip_to_later_known_action():
    with patch('common_evidence_dispatch.next_actions', return_value={'missing_actions': [
        {'stage': 'unrecognized', 'action': 'unknown'},
        {'stage': 'sign', 'action': 'sign'}]}):
        assert suggested_dispatch('job')['available'] is False


def test_malformed_report_fails_closed():
    for report in ({}, {'missing_actions': None}, {'missing_actions': [None]},
                   {'missing_actions': [{'action': 'no stage'}]}):
        with patch('common_evidence_dispatch.next_actions', return_value=report):
            assert suggested_dispatch('job')['available'] is False


def test_cancelled_dispatch_does_not_mutate_version():
    ui=(Path(__file__).resolve().parents[1]/'main.py').read_text(encoding='utf-8')
    method=ui.split('    def _dispatch_evidence_next(self):', 1)[1].split('    def _download_artifact_candidate(self):', 1)[0]
    assert method.index('QMessageBox.question(') < method.index("self.version.setText(owner['version'])")
