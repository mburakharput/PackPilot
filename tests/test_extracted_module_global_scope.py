"""Prevent missing globals when moving MainWindow builders to other files."""

import builtins
import symtable
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULES = (
    'main_page_builders.py',
    'generic_package_page.py',
    'main_window_chrome.py',
    'main_navigation_workspace.py',
    'expert_stage_controls.py',
    'source_tool_controls.py',
    'operation_journal_setup.py',
    'worker_event_handlers.py',
    'main_workflow_actions.py',
    'precheck_panel_actions.py',
    'expert_profile_actions.py',
    'integrated_tool_pages.py',
    'release_workflow_actions.py',
    'worker_operation_start.py',
    'source_inspection_worker.py',
    'automatic_workflow_state.py',
    'expert_profile_state.py',
    'worker_result_details.py',
)


def test_extracted_module_global_references_are_defined():
    for name in MODULES:
        path = ROOT / name
        source = path.read_text(encoding='utf-8')
        module = symtable.symtable(source, str(path), 'exec')
        defined = set(module.get_identifiers()) | set(dir(builtins))
        referenced = set()

        def visit(table):
            for symbol in table.get_symbols():
                if symbol.is_referenced() and symbol.is_global():
                    referenced.add(symbol.get_name())
            for child in table.get_children():
                visit(child)

        visit(module)
        assert not (referenced - defined), f'{name}: missing globals: {sorted(referenced - defined)}'
