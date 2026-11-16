"""The source return control uses the same height as footer navigation."""
from ui_contract_sources import read_ui_contract

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]

def test_source_return_height_matches_shared_navigation_height():
    source = (ROOT / "expert_stage_layout.py").read_text(encoding="utf-8")
    layout = (ROOT / "action_layout.py").read_text(encoding="utf-8")
    assert re.search(r"ACTION_HEIGHT\s*=\s*44", layout)
    assert "return_to_stages.setFixedSize(208, ACTION_HEIGHT)" in source
    assert "return_to_stages.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)" in source
    assert "_standardize_action_button(button)" in source

def test_return_button_has_no_extra_vertical_padding():
    main = read_ui_contract(Path(__file__).resolve().parents[1])
    rule = re.search(r"QPushButton#expertSourceReturn \{\{([^}]+)", main)
    assert rule is not None
    assert "padding: 0px 14px;" in rule[1]
    assert "min-height:" not in rule[1] and "max-height:" not in rule[1]
