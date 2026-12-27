"""Prevent Windows page geometry, control reparenting and encoding regressions."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

SOURCE = read_window_sources(contract_anchor(__file__))


def test_each_page_owns_scroll_area():
    stage = Path(__file__).resolve().parents[2].joinpath('src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    stage += (Path(__file__).resolve().parents[2] / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf8')
    assert 'host.stage_stack.addWidget(page)' in stage
    assert 'page._scroll = scroll' in stage
    assert 'scroll.setWidget(panel)' in stage
    assert 'self.stage_scroll.setWidget(self.stage_stack)' not in SOURCE

def test_signing_actions_have_single_parent_layout():
    # Signing stage construction moved from main.py to expert_stage_controls.py.
    # Ensure each signing action is owned by the stage, not inserted into its extra row.
    stage = Path(__file__).resolve().parents[2].joinpath('src/ui/expert_stage_controls.py').read_text(encoding='utf-8')
    for expression in ('signing_row.addWidget(register', 'signing_row.addWidget(generate',
                       'signing_row.addWidget(self.sign_button'):
        assert expression not in stage
    assert '[register, generate, self.sign_button,' in stage
    assert 'self.candidate_sign_button], extra=signing_row)' in stage


def test_windows_python_output_is_utf8(monkeypatch, tmp_path):
    # Exercise the extracted launch contract instead of searching obsolete main.py locals.
    import worker_launch_plan

    monkeypatch.setattr(worker_launch_plan, 'popen_group_options', lambda: {})
    monkeypatch.setattr(worker_launch_plan, 'adapt_child_command',
                        lambda command, **kwargs: list(command))
    command, environment, options = worker_launch_plan.prepare_worker_launch(
        ['python', '--version'], {}, root=tmp_path, frozen=False, executable='python')
    assert command == ['python', '--version']
    assert environment['PYTHONIOENCODING'] == 'utf-8'
    assert environment['PYTHONUTF8'] == '1'
    assert environment['PYTHONUNBUFFERED'] == '1'
    assert "encoding='utf-8', errors='replace'" in SOURCE

def test_sidebar_labels_short_and_full_titles_preserved():
    stage = Path(__file__).resolve().parents[2].joinpath('src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    stage += (Path(__file__).resolve().parents[2] / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf8')
    assert "'expert-package', 'Paketleme Merkezi'" in stage
    assert 'self.current_stage_title.setText(self.stage_titles[index])' in SOURCE
