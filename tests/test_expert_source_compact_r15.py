"""Source-stage compact geometry contract; full Qt desktop acceptance remains separate."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_source_form_uses_bounded_aligned_columns():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'expert_source_layout.setColumnMinimumWidth(0, 240)' in source
    assert 'expert_source_layout.setColumnStretch(1, 0)' in source
    assert 'self.expert_app_selection.setFixedWidth(source_control_width)' in source
    assert 'self.expert_source_repository.setFixedWidth(source_control_width)' in source
    assert 'self.expert_source_panel = expert_source' in source


def test_source_type_buttons_remain_equal_and_narrow():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert source.count('setFixedSize((source_mode_width - 8) // 2, 44)') >= 2
    assert 'self.expert_github_source_button.setCheckable(True)' in source
    assert 'self.expert_local_source_button.setCheckable(True)' in source


def test_stage_only_compact_layout_keeps_callbacks():
    source = (ROOT / 'expert_stage_layout.py').read_text(encoding='utf-8')
    assert "content.setSpacing(12)" in source
    assert 'dot.setFixedSize(42, 42)' in source
    assert 'toggle.setFixedSize(320, 44)' in source
    assert 'host._navigation_activate_route(r)' in source
    assert 'source_title.setObjectName(\'expertSourceStatusTitle\')' in source
