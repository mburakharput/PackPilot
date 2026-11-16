"""Regression checks for the user-approved bounded source form geometry."""
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def test_source_fields_share_a_bounded_column():
    form = SOURCE.split('expert_source_layout = QGridLayout(expert_source)', 1)[1].split('self.expert_source_panel = expert_source', 1)[0]
    assert 'expert_source_layout.setColumnMinimumWidth(0, 240)' in form
    assert 'expert_source_layout.setColumnStretch(1, 0)' in form
    assert 'expert_source_layout.setColumnStretch(2, 1)' in form
    assert 'self.expert_app_selection.setFixedWidth(source_control_width)' in form
    assert 'self.expert_source_repository.setFixedWidth(source_control_width)' in form
    assert 'source_area.setFixedWidth(source_control_width)' in form
    assert 'source_control_width = 520' in form


def test_source_buttons_match_reference_sizes_without_stretch():
    form = SOURCE.split('expert_source_layout = QGridLayout(expert_source)', 1)[1].split('self.expert_source_panel = expert_source', 1)[0]
    assert 'source_mode_width = 480' in form
    assert 'self.expert_github_source_button.setFixedSize((source_mode_width - 8) // 2, 44)' in form
    assert 'self.expert_local_source_button.setFixedSize((source_mode_width - 8) // 2, 44)' in form
    assert 'choice_row.addStretch(1)' in form
    assert 'expert_source_layout.setVerticalSpacing(12)' in form
