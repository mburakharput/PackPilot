"""Prevent missing globals when moving MainWindow builders to other files."""

import builtins
import symtable
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULES = (
    'src/ui/main_page_builders.py',
    'src/packaging/generic_package_page.py',
    'src/ui/main_window_chrome.py',
    'src/ui/main_navigation_workspace.py',
    'src/ui/expert_stage_controls.py',
    'src/ui/source_tool_controls.py',
    'src/ui/operation_journal_setup.py',
    'src/runner/worker_event_handlers.py',
    'src/ui/main_workflow_actions.py',
    'src/ui/precheck_panel_actions.py',
    'src/packaging/expert_profile_actions.py',
    'src/ui/integrated_tool_pages.py',
    'src/publishing/release_workflow_actions.py',
    'src/runner/worker_operation_start.py',
    'src/packaging/source_inspection_worker.py',
    'src/publishing/automatic_workflow_state.py',
    'src/packaging/expert_profile_state.py',
    'src/runner/worker_result_details.py',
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
