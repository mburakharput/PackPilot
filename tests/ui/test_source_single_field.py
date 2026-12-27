"""Ensure stage-one local source is a single, 520x44 drop/click field."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
MAIN = ("\n".join((
    read_window_sources(contract_anchor(__file__)),
    (ROOT/'src/ui/main_page_builders.py').read_text(encoding='utf-8'),
    (ROOT/'src/ui/main_workflow_actions.py').read_text(encoding='utf-8'),
    (ROOT/'src/ui/source_drop_widgets.py').read_text(encoding='utf-8'),
)))
STAGE = (ROOT/'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')


def test_application_and_source_share_520x44_frame():
    assert 'source_control_width = 520' in MAIN
    assert 'self.expert_app_selection.setFixedHeight(44)' in MAIN
    assert 'self.expert_app_selection.setFixedWidth(source_control_width)' in MAIN
    assert 'self.expert_source_repository.setFixedWidth(source_control_width)' in MAIN
    assert 'self.expert_source_repository.setFixedHeight(44)' in MAIN
    assert 'local_source_widget.setFixedSize(source_control_width, 44)' in MAIN
    assert 'source_mode_width = 480' in MAIN
    assert 'choice_group.setFixedWidth(source_mode_width)' in MAIN
    assert 'self.expert_github_source_button.setFixedSize((source_mode_width - 8) // 2, 44)' in MAIN
    assert 'self.expert_local_source_button.setFixedSize((source_mode_width - 8) // 2, 44)' in MAIN
    assert 'choice_group.setFixedHeight(44)' in MAIN
    assert 'source_area.setFixedWidth(source_control_width)' in MAIN
    assert 'source_area.setFixedHeight(44)' in MAIN


def test_one_local_field_not_side_by_side_browse_and_path():
    source = MAIN.split("source_area_label = QLabel('Kaynak alanı')",1)[1].split('self.expert_source_panel = expert_source',1)[0]
    assert 'self.expert_source_browse' not in source
    assert 'local_row = QHBoxLayout' not in source
    assert 'self.expert_source_local_group = local_source_widget' in source
    assert 'source_area_layout.addWidget(local_source_widget)' in source
    assert 'local_source_row.addWidget(self.expert_source_path, 1)' in source
    assert 'self.expert_source_path.sourceDropped.connect(self._accept_expert_local_source)' in source
    assert 'lambda: self._choose_unified_local_source(independent=True)' in source


def test_click_to_choose_and_drag_drop_share_one_widget():
    field = MAIN.split('class AutomaticSourceDropField(',1)[1].split('class AutomaticSourceDropPage(',1)[0]
    assert 'self.sourcePickerRequested.emit()' in field
    assert 'self.sourceDropped.emit(selected)' in field
    assert 'self.expert_source_path.setText(format_source_selection(chosen_path))' in MAIN


def test_source_subtitle_stays_one_line():
    assert 'description.setWordWrap(False)' in STAGE
