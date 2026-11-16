from ui_contract_sources import read_ui_contract
from pathlib import Path
root = Path(__file__).resolve().parents[1]
main = read_ui_contract(Path(__file__).resolve().parents[1])
stage = (root/'expert_stage_layout.py').read_text(encoding='utf-8')
identity = (root/'visual_identity.py').read_text(encoding='utf-8')

def test_numeric_dots_survive_visual_identity_refresh():
    assert "if button.objectName() in ('expertStageProgressDot'," in identity
    assert 'button.setIcon(QIcon())' in identity
    assert 'dot.setIcon(QIcon())' in stage
    assert 'dot.setFixedSize(42, 42)' in stage
    assert "progress_divider.setObjectName('expertSourceProgressDivider')" in stage

def test_stage_header_replaces_duplicate_shared_header():
    assert 'self.section_navigation.hide()  # expert page has its own complete heading' in main
    assert 'self.section_navigation.show()  # restore overview' in main
    assert "heading.show()" in main
    assert "return_to_stages = QPushButton('Aşama seçimine dön')" in stage
    assert "ExpertStageMark(route, 44," in stage

def test_44px_columns_and_compact_actions():
    for token in ('self.expert_app_selection.setFixedHeight(44)',
                  'choice_group.setFixedHeight(44)', 'source_area.setFixedHeight(44)',
                  'self.expert_source_repository.setFixedHeight(44)',
                  'self.expert_github_source_button.setFixedSize((source_mode_width - 8) // 2, 44)',
                  'self.expert_local_source_button.setFixedSize((source_mode_width - 8) // 2, 44)',
                  'expert_source_layout.setVerticalSpacing(12)'):
        assert token in main
    assert "toggle.setFixedSize(320, 44)" in stage

def test_status_and_next_navigation():
    assert "source_title.setObjectName('expertSourceStatusTitle')" in stage
    assert "status.setObjectName('expertSourceStatusDetail')" in stage
    assert "button.setObjectName('expertSourceNext')" in stage
    assert 'QPushButton#expertSourceNext' in main
