from tests.helpers.paths import contract_anchor
from pathlib import Path
from ui_contract_sources import read_contract_module
ROOT = Path(__file__).resolve().parents[2]


def test_recovery_is_embedded_not_dialog():
    panel = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    main = read_contract_module(contract_anchor(__file__), 'main.py')
    assert 'class RecoveryPanel(QWidget)' in panel
    assert 'self.stage_stack.addWidget(self.recovery_panel)' in main
    assert 'self.recovery_panel.show()' not in main
    assert 'target = self.stage_stack.indexOf(self.recovery_panel)' in main
    assert 'self._select_stage(target)' in main


def test_managed_actions_are_embedded_in_expert_stages_not_legacy_tabs():
    panel = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    main = read_contract_module(contract_anchor(__file__), 'main.py')
    assert "tabs.addTab(actions_tab, 'İşlem adımları')" not in panel
    assert "tabs.addTab(scrollable_content(job_tab), 'İş klasörü')" not in panel
    assert 'self.expert_action_pages[route] = page' in main
    assert 'grid.addWidget(button, index // 2, index % 2)' in main
    assert 'self._responsive_grids.append((grid, action_buttons))' in main


def test_management_page_remains_visible_for_extensions():
    source = (ROOT / 'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    assert 'visible_indexes.update(range(7, len(self.stage_panels)))' in source
