"""Stage disclosures replace the obsolete always-visible action search."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
SOURCE = read_window_sources(contract_anchor(__file__))
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')


def test_stage_sources_parse():
    ast.parse(SOURCE)
    ast.parse(STAGE)


def test_stage_search_is_not_shown_for_small_tool_sets():
    assert 'stageActionSearch' not in SOURCE + STAGE
    assert 'advanced_widget.hide()' in STAGE


def test_disclosures_preserve_original_operation_callbacks():
    assert 'button.clicked.disconnect' not in STAGE
    assert 'button.deleteLater()' not in STAGE
    assert 'self.recovery_panel.run(key)' in SOURCE
