"""r54 source-level regression checks for tool grouping and handler retention."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/expert_stage_controls.py', 'src/ui/source_tool_controls.py')
)


def test_groups_and_legacy_rows_use_two_columns():
    assert 'def arrange_advanced_button_rows(host, parent_layout):' in STAGE
    assert 'grid.addWidget(button, index // 2, index % 2)' in STAGE
    assert 'grid.addWidget(button, position // 2, position % 2)' in STAGE
    assert "grid.setProperty('expertAdvancedActionGrid', True)" in STAGE
    assert 'arrange_advanced_button_rows(host, legacy_layout)' in STAGE


def test_source_drawer_is_included_and_primary_actions_not_moved():
    assert "section['route'] == 'expert-source'" in STAGE
    assert "arrange_advanced_button_rows(host, source_section['advanced'])" in STAGE
    assert "not widget.property('navigationOnly')" in STAGE
    assert "not widget.property('supersededAction')" in STAGE
    assert "not widget.isCheckable()" in STAGE


def test_responsive_grid_never_uses_more_than_two_columns():
    assert "max_columns = 2 if grid.property('expertAdvancedActionGrid') else 4" in MAIN
    assert 'columns = max(1, min(max_columns,' in MAIN


def test_existing_handlers_and_approval_remain():
    assert 'self.release_publish_button.clicked.connect(self._publish_release_job)' in MAIN
    assert 'self.sign_register_button = register' in MAIN
    assert "final_layout.addWidget(final)" in STAGE
    assert 'host._responsive_grids.append((grid, buttons))' in STAGE
