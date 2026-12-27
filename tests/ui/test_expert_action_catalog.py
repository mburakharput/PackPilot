"""Every former managed action has one canonical stage and safe shared handler."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import ast
from expert_action_catalog import EXPERT_ACTIONS

ROOT = Path(__file__).resolve().parents[2]


def test_expert_actions_are_unique_and_classified():
    assert list(EXPERT_ACTIONS) == [
        'expert-source', 'expert-config', 'expert-test', 'expert-build',
        'expert-package', 'expert-sign', 'expert-release',
    ]
    actions = [action for entries in EXPERT_ACTIONS.values()
               for _, action in entries if isinstance(action, str)]
    assert len(actions) == len(set(actions))
    assert {'draft', 'verify-draft', 'publish'} <= set(actions)
    assert {'source', 'test', 'build', 'sign', 'import-package'} <= set(actions)


def test_all_managed_actions_use_existing_cli_adapter():
    source = read_window_sources(contract_anchor(__file__))
    assert 'self.recovery_panel.run(key)' in source
    assert 'def _install_expert_actions(self):' in source
    assert 'def _show_expert_actions(self, route):' in source
    assert 'self.recovery_panel.job.setText' in source
    assert 'self.expert_job_path.textChanged.connect(self.recovery_panel.job.setText)' in source


def test_old_utility_views_are_not_constructed():
    source = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "tabs.addTab(actions_tab, 'İşlem adımları')" not in source
    assert "tabs.addTab(scrollable_content(job_tab), 'İş klasörü')" not in source
    assert 'def run(self, action):' in source
    assert 'def choose(self):' in source
    assert 'def discover_job(self):' in source
