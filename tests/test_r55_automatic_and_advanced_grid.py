"""Source-level checks for r55; real geometry also needs Windows Qt acceptance."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/expert_stage_controls.py', 'src/ui/main_page_builders.py')
)
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')


def test_automatic_selectors_match_source_geometry():
    # r88 approved compact design: fields sit in two equal columns and stack on small screens.
    assert 'automatic_selection.setColumnStretch(0, 1)' in MAIN
    assert 'automatic_selection.setColumnStretch(1, 1)' in MAIN
    assert 'self._reflow_automatic_selectors(width)' in MAIN
    assert 'self.automatic_category_choice.setFixedSize(520, 44)' in MAIN
    assert 'self.automatic_app_selection.setFixedSize(520, 44)' in MAIN
    assert 'self.expert_app_selection.setFixedWidth(source_control_width)' in MAIN
    assert 'self.automatic_app_selection.setModel(self.app_choice.model())' in MAIN


def test_auto_identity_uses_same_app_icon_and_live_version():
    assert "automatic_identity_card.setObjectName('expertSourceIdentityCard')" in MAIN
    assert 'self.automatic_app_icon.setPixmap(icon.pixmap(32, 32) if app else QPixmap())' in MAIN
    assert "self.automatic_app_name.setText(name if app" in MAIN
    assert "'  ·  Sürüm: '" in MAIN
    assert 'self.version.textChanged.connect(lambda _value: self._refresh_automatic_home())' in MAIN


def test_all_stage_groups_are_single_column_and_remain_responsive():
    assert 'def _install_advanced_group_grid(host, advanced, *, single_column=False):' in STAGE
    assert 'advanced.insertLayout(0, grid)' in STAGE
    assert 'grid.addWidget(frame, index // columns, index % columns)' in STAGE
    assert 'columns = 1 if single_column or expanded or available < 740 else 2' in STAGE
    assert "single_column=True" in STAGE
    assert 'reflow_advanced_group_grids(self)' in MAIN


def test_existing_actions_not_copied_or_reconnected():
    assert 'advanced.removeWidget(frame)' in STAGE
    assert 'host._advanced_group_grids.append((grid, frames, single_column))' in STAGE
    assert 'self.release_publish_button.clicked.connect(self._publish_release_job)' in MAIN
