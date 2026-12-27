"""r126: source summary, uniform stage cards and aligned stage timeline."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
MAIN = read_window_sources(contract_anchor(__file__))
STAGES = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')


def _method(name):
    for filename, owner in [('packpilot_core/ui/automatic_mode_mixin.py', 'AutomaticModeMixin'),
                 ('packpilot_core/ui/expert_source_mixin.py', 'ExpertSourceMixin'),
                 ('main.py', 'MainWindow'), ('src/ui/main_page_builders.py', 'MainPageBuildersMixin'),
                            ('src/packaging/generic_package_page.py', 'GenericPackagePageMixin')]:
        source = (ROOT / filename).read_text(encoding='utf-8')
        tree = ast.parse(source)
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == owner)
        node = next((node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name), None)
        if node is not None:
            return ast.get_source_segment(source, node)
    raise AssertionError(f'Method not found: {name}')


def test_auto_local_profile_is_two_column_with_collapsed_details():
    build = _method('_build_automatic_home')
    assert 'summary_grid.addWidget(fact, index // 2, index % 2)' in build
    assert 'details_grid.addWidget(self.automatic_local_source_location, 0, 0, 1, 2)' in build
    assert 'details_grid.addWidget(fact, 1 + index // 2, index % 2)' in build
    assert "self.automatic_local_details_panel.hide()" in build
    assert "self.automatic_local_details_toggle.toggled.connect(" in build
    for key in ('name','technology','version','publisher','entry','recipe','test_recipe','app_id','url','icon'):
        assert f"('{key}'," in build
    refresh = _method('_refresh_automatic_local_profile')
    assert "'_expert_source_detected_profile'" in refresh
    assert 'label.setToolTip(value)' in refresh


def test_all_expert_cards_use_equal_size_grid_cells():
    reflow = _method('_reflow_expert_stage_cards')
    assert 'for index, card in enumerate(cards):' in reflow
    assert 'grid.addWidget(card, index // columns, index % columns)' in reflow
    assert 'grid.addWidget(cards[0], 0, 0, 1, columns)' not in reflow


def test_stage_dots_precede_connectors_and_labels_align_on_same_anchor():
    assert 'step.setFixedWidth(82)' in STAGES
    assert 'caption.setFixedWidth(82)' in STAGES
    assert 'step_layout.addWidget(dot, 0, Qt.AlignHCenter)' in STAGES
    assert 'step_layout.addWidget(caption, 0, Qt.AlignHCenter)' in STAGES
    assert 'dots.addWidget(line_slot, 1)' in STAGES
    assert 'step._right_line = line' in STAGES
    assert 'dots.setSpacing(0)' in STAGES
