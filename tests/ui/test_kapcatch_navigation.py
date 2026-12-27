"""r361: Kapcatch-like GitHub source scan unlocks navigation without extra click."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import ast
from pathlib import Path

from source_inspection_gate import fresh_inspection_verified

ROOT = Path(__file__).resolve().parents[2]


def test_fresh_github_inspection_is_source_stage_evidence():
    assert fresh_inspection_verified(error='', component_required=False,
                                     source_mode='github', commit='a' * 40)
    assert fresh_inspection_verified(error='', component_required=False,
                                     source_mode='computer', commit='')


def test_cached_or_ambiguous_github_scan_does_not_unlock_next():
    for error, ambiguous, commit in [('GH_TIMEOUT', False, 'a' * 40),
                                     ('', True, 'a' * 40), ('', False, '')]:
        assert not fresh_inspection_verified(error=error, component_required=ambiguous,
                                             source_mode='github', commit=commit)


def test_source_inspection_completion_not_tied_to_manual_check_marker():
    tree = ast.parse((ROOT / 'src/packaging/expert_profile_actions.py').read_text('utf-8'))
    owner = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                 and n.name == 'ExpertProfileActionsMixin')
    method = next(n for n in owner.body if isinstance(n, ast.FunctionDef)
                  and n.name == '_on_profile_inspected')
    source = ast.get_source_segment((ROOT / 'src/packaging/expert_profile_actions.py').read_text('utf-8'), method)
    assert 'fresh_inspection_verified(' in source
    assert 'self._expert_source_checked_context = context' in source
    assert 'self._expert_source_checked_commit = self._expert_source_commit' in source
    # Explicit inspect request is cleared independently, not required for ready.
    assert source.index('self._expert_source_check_requested = None') < source.index('fresh_inspection_verified(')


def test_automatic_mode_retains_plan_if_source_or_configuration_not_ready():
    text = read_window_sources(contract_anchor(__file__))
    first = text.index('    def _automatic_source_ready(')
    last = text.index('    def _continue_automatic_build(', first)
    method = text[first:last]
    assert method.index('if not self._expert_execution_ready():') < method.index('if not self._validate_expert_configuration():')
    assert method.index('self._automatic_stages = None') > method.index('if not self._validate_expert_configuration():')
    assert 'self._automatic_stages = None\n        if not self._expert_execution_ready()' not in method
