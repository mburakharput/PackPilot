"""Registered projects use the same source inspection controls regardless of name."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

SOURCE = read_window_sources(contract_anchor(__file__))

def test_registered_source_check_is_not_disabled_by_builtin_catalog():
    assert 'self.source_check_button.setEnabled(not custom)' not in SOURCE
    assert SOURCE.count('self.source_check_button.setEnabled(True)') >= 2

def test_installer_hint_is_driven_by_registered_kind_not_hardcoded_app_ids():
    assert "self.registered_projects.get(APPLICATIONS[name], {}).get('kind') == 'windows'" in SOURCE

def test_registered_sources_use_shared_expert_inspection():
    part = SOURCE.split('    def _check_registered_source(self):',1)[1].split('    def ',1)[0]
    # Registration is checked through the shared expert source path; the
    # old local-only gate would block the same inspection for GitHub sources.
    assert 'self.selected_application_id() in self.registered_projects' not in part
    assert 'return self._check_expert_source()' in part
