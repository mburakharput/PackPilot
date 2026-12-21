"""Regression: stage-2 actions moved to Advanced must remain findable."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')


def test_config_tool_lookup_checks_moved_advanced_widget():
    assert "section['advanced'].addWidget(legacy)" in LAYOUT
    assert "for owner in (config_actions, config_section['advanced_widget']):" in LAYOUT
    assert "for candidate in owner.findChildren(QPushButton):" in LAYOUT


def test_all_four_expert_config_tools_are_retained():
    for label in ('Test ve Derleme Tariflerini Denetle',
                  'Derleme Tarifini Aç', 'Uygulama Kaydını Aç'):
        assert f"config_action('{label}')" in LAYOUT
    assert 'host.source_advanced_toggle' in LAYOUT


def test_no_unconditional_early_exit_in_config_lookup():
    search = LAYOUT.split('    def config_action(label):', 1)[1].split('    config_tools = (', 1)[0]
    assert search.index("config_section['advanced_widget']") < search.index('raise RuntimeError')
