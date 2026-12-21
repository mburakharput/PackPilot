"""Protect the shared stage disclosure without requiring a Windows Qt display."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')


def test_advanced_actions_start_collapsed_for_every_stage():
    assert "toggle = QPushButton('Gelişmiş araçlar  ▾')" in STAGE
    assert 'toggle.setCheckable(True)' in STAGE
    assert 'advanced_widget.hide()' in STAGE


def test_duplicate_action_search_is_not_part_of_the_stage_surface():
    assert 'search.textChanged.connect' not in STAGE
    assert 'Gelişmiş araçlar  ▾' in STAGE


def test_disclosure_only_changes_visibility_and_keeps_real_action_grid():
    assert 'advanced_widget.setVisible(checked)' in STAGE
    assert 'toggle.toggled.connect(disclose)' in STAGE
    assert 'advanced.addLayout(button_grid(host, advanced_widget, controls))' in STAGE
