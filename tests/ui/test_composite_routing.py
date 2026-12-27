from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_builder_sources, read_window_sources
from pathlib import Path


def test_composites_require_source_owned_recipe():
    source = read_builder_sources(contract_anchor(__file__))
    assert "if profile.get('composite') and not (test_only or custom_recipe or payload_recipe):" in source
    assert 'kapcatch_windows_build' not in source
    assert 'legacy_suite_compatibility' not in source
    assert source.index('custom_recipe =') < source.index("if profile.get('composite')")


def test_expert_preview_no_longer_names_one_app():
    source = Path(__file__).resolve().parents[2].joinpath('src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    assert 'Kapcatch Windows tarifi çalıştırılır' not in source
    assert 'Çok bileşenli Windows derleme tarifi' in source


def test_registered_source_actions_use_expert_shared_inspection():
    source = read_window_sources(contract_anchor(__file__))
    check = source.split('    def _check_registered_source(self):', 1)[1].split('    def ', 1)[0]
    start = source.split('    def _start(self):', 1)[1].split('    def ', 1)[0]
    assert 'workflow.py' not in check
    assert 'return self._check_expert_source()' in check
    assert 'workflow.py' not in start
    assert 'self._open_generic_package(automatic=False)' in start
    assert 'return self._check_expert_source()' in start
