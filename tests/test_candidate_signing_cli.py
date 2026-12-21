import ast
from pathlib import Path
from candidate_signing_cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_cli_requires_operator_approval(tmp_path):
    candidate = tmp_path / 'candidate.json'
    candidate.write_text('{}', encoding='utf-8')
    result = main(['--config', str(tmp_path/'config.json'), '--app', 'rundows',
        '--artifact', str(tmp_path/'build.exe'), '--candidate', str(candidate),
        '--trusted-public-key', str(tmp_path/'public.pem')])
    assert result != 0


def test_cli_invalid_candidate_is_safe_failure(tmp_path):
    candidate = tmp_path / 'candidate.json'
    candidate.write_text('{bad json', encoding='utf-8')
    assert main(['--config', str(tmp_path/'config.json'), '--app', 'rundows',
        '--artifact', str(tmp_path/'build.exe'), '--candidate', str(candidate),
        '--trusted-public-key', str(tmp_path/'public.pem'), '--operator-approved']) != 0


def test_gui_has_separate_confirmed_reviewed_candidate_action():
    source = '\n'.join((ROOT / name).read_text(encoding='utf-8') for name in
                       ('main.py', 'packpilot_core/ui/signing_actions_mixin.py', 'src/ui/source_tool_controls.py', 'src/runner/worker_event_handlers.py',
                        'src/runner/worker_operation_start.py', 'src/publishing/release_workflow_actions.py'))
    ast.parse(source)
    assert 'self.candidate_sign_button.clicked.connect(self._sign_reviewed_candidate)' in source
    assert "'--operator-approved'" in source
    assert "'candidate_sign_button'" in source
    assert 'self._set_operation_controls(False)' in source
    assert 'self._set_operation_controls(True)' in source
