"""The common stage surface keeps execution-mode tools in the build stage."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

SOURCE = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/expert_stage_controls.py', 'src/ui/main_workflow_actions.py')
)
STAGE = (Path(__file__).resolve().parents[1] / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')


def test_runner_tools_are_grouped_with_build_not_test():
    assert "'3  ·  GitHub Runner kurulumu', []" in SOURCE
    assert '[self.automate, *runner_buttons, *github_buttons[:3]]' in SOURCE


def test_mode_visibility_cannot_be_overridden_by_action_search():
    assert "button.setVisible(not extension and self.execution_mode == 'actions')" in SOURCE
    assert 'stageActionSearch' not in SOURCE + STAGE
    assert 'def _filter_stage_actions' not in SOURCE


def test_package_review_remains_available_for_local_mode():
    assert 'self.local_package_review.setVisible(True)' in SOURCE
    assert "buttons = [review, open_folder_btn, go_sign_btn]" in STAGE
