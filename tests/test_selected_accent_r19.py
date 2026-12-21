"""The selected state uses one consistent darker blue throughout the application."""
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')

def test_theme_accents_share_dark_reference_blue():
    # Theme values are now centralized; assert both palettes preserve the
    # original selection blue instead of relying on source-text occurrences.
    from theme_tokens import colors_for_theme
    assert colors_for_theme(True).accent == '#245FA8'
    assert colors_for_theme(False).accent == '#245FA8'
    assert '#347edf' not in SRC.lower()

def test_navigation_selected_states_use_accent_not_hover():
    for selector in ('QPushButton#primaryNavigationButton:checked',
                     'QPushButton#sectionTabButton:checked',
                     'QPushButton#nestedNavigationButton[activeNested="true"]',
                     'QTabBar::tab:selected', 'QPushButton#stageHeader:checked'):
        rule = SRC.split(selector+' {{',1)[1].split('}}',1)[0]
        assert 'background: {accent}' in rule, selector

def test_source_and_workflow_selected_accent():
    for selector in ('QPushButton#expertStageProgressDot[currentStageDot="true"]',
                     'QPushButton#expertSourcePrimaryAction',
                     'QPushButton#workflowModeButton:checked:enabled'):
        rule = SRC.split(selector+' {{',1)[1].split('}}',1)[0]
        assert 'background: {accent}' in rule, selector
    assert 'QPushButton#workflowModeButton:!checked {{ background: {surface}' in SRC


def test_next_step_is_distinct_amber_instead_of_selection_blue():
    rule = SRC.split('QPushButton#expertSourceNext {{', 1)[1].split('}}', 1)[0]
    assert 'background: #E6AD36' in rule
