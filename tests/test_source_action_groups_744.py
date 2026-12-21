"""Source actions remain grouped logically and status does not consume a header row."""
from pathlib import Path
SRC=("\n".join((
    (Path(__file__).resolve().parents[1]/'main.py').read_text(encoding='utf-8'),
    (Path(__file__).resolve().parents[1]/'src/ui/expert_stage_controls.py').read_text(encoding='utf-8'),
    (Path(__file__).resolve().parents[1]/'src/ui/operation_journal_setup.py').read_text(encoding='utf-8'),
)))


def test_source_actions_precede_pr_actions_and_are_two_columns():
    start=SRC.index("source_form.addWidget(self._source_section_title('KAYNAK İŞLEMLERİ'))")
    pr=SRC.index("source_form.addWidget(self._source_section_title('PULL REQUEST · İNCELEME VE BİRLEŞTİRME'))")
    assert start < pr
    assert 'source_actions.addWidget(action, 0, index)' in SRC
    assert 'review_grid.addWidget(button, 0, index)' in SRC
    assert 'review_grid.addWidget(self.pr_merge_candidate_button, 1, 0, 1, 2)' in SRC


def test_status_texts_appear_with_heading_not_on_separate_row():
    assert 'progress_heading.addWidget(self.operation_progress)' in SRC
    assert 'progress_title_row.addWidget(self.progress_stage_count' in SRC
    assert 'layout.addLayout(status_row)' not in SRC
