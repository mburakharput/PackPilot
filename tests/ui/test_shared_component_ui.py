"""Shared component chooser contract; widget behavior tested on Windows with PySide6."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_automatic_component_selector_uses_same_controller_as_expert_and_release():
    builder = (ROOT / 'src/ui/main_page_builders.py').read_text(encoding='utf-8')
    actions = (ROOT / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    release = read_release_sources(contract_anchor(__file__))
    assert "self.automatic_component_choice.currentIndexChanged.connect(self._select_source_component)" in builder
    assert "self.expert_component_choice.currentIndexChanged.connect(self._select_source_component)" in builder
    assert "self.component_choice.currentIndexChanged.connect(self.host._select_source_component)" in release
    assert "getattr(self, 'automatic_component_choice', None)" in actions


def test_shared_component_selection_is_not_written_to_package_preferences():
    actions = (ROOT / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    assert 'self._source_component_selection = (context, component)' in actions
    assert 'self._source_component_selection = None' in actions
    assert 'self._source_component_choices = (context, [])' in actions
