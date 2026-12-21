from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/expert_stage_controls.py', 'src/ui/main_workflow_actions.py', 'src/ui/source_tool_controls.py')
)


def test_general_review_link_button_is_wired():
    assert "QPushButton('Kanıtları Yayın Adayına Bağla…')" in SOURCE
    assert 'self.review_link_button.clicked.connect(self._link_review_evidence)' in SOURCE
    assert 'self.review_link_button' in SOURCE.split("self._add_stage(self.sidebar_layout, '5  ·  Artifact", 1)[1].split('])', 1)[0]


def test_link_action_uses_validated_current_app_and_nonpublishing_cli():
    method = SOURCE.split('    def _link_review_evidence(self):', 1)[1].split('    def _download_artifact_candidate(self):', 1)[0]
    assert 'self._select_release_job()' in method
    assert 'validate(job, app=self.current_app())' in method
    assert "'link-review'" in method
    assert "'--review-directory', folder" in method
    assert 'self._launch(' in method
    assert 'draft' not in method.lower()


def test_link_button_exposed_only_with_actions_buttons():
    block = SOURCE.split('    def _update_category_workflow(self):', 1)[1].split('    def ', 1)[0]
    assert 'self.review_link_button' in block
    assert 'button.setVisible(not extension and self.execution_mode == \'actions\')' in block
