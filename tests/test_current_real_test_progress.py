"""Evidence-based counters for shared Expert / Automatic test phase."""
import json
from pathlib import Path
from types import SimpleNamespace

import packaging_test_progress as tracker

ROOT = Path(__file__).resolve().parents[1]


def test_real_outcomes_and_completed_count_are_not_pass_count(capsys):
    tracker.pytest_collection_finish(SimpleNamespace(items=range(4)))
    def report(name, when, outcome):
        return SimpleNamespace(nodeid=name, when=when,
                               failed=outcome == 'failed',
                               skipped=outcome == 'skipped')
    for name, outcome in [('a', 'passed'), ('b', 'failed'), ('c', 'skipped')]:
        tracker.pytest_runtest_logreport(report(name, 'call', outcome))
        tracker.pytest_runtest_logreport(report(name, 'teardown', 'passed'))
    tracker.pytest_runtest_logreport(report('d', 'setup', 'failed'))
    tracker.pytest_runtest_logreport(report('d', 'teardown', 'passed'))
    events = [json.loads(line.partition('=')[2]) for line in capsys.readouterr().out.splitlines()
              if line.startswith('PACKAGING_PROGRESS=')]
    assert len(events) == 5
    assert events[-1]['completed'] == events[-1]['total'] == 4
    assert {name: events[-1][name] for name in ('passed', 'failed', 'error', 'skipped')} == {
        'passed': 1, 'failed': 1, 'error': 1, 'skipped': 1}
    assert events[2]['completed'] == 2
    assert events[2]['failed'] == 1


def test_project_build_pytest_stops_on_first_failure_and_keeps_raw_details():
    source = '\n'.join((ROOT / name).read_text(encoding='utf-8') for name in
                       ('src/packaging/generic_exe.py','packpilot_core/adapters/python_builder.py','packpilot_core/adapters/planned_builder.py'))
    assert "'--maxfail=1', 'tests'" in source
    assert "pytest_args.append('--maxfail=1')" in source
    assert "command = [*command, '--maxfail=1']" in source
    assert "on_line=lambda line: None" in source  # streaming relay prints all raw child lines
    assert 'print(line, end=' in (ROOT / 'src/runner/process_tree.py').read_text(encoding='utf-8')


def test_gui_consumes_real_pytest_progress_without_changing_compact_journal():
    worker = (ROOT / 'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    main = (ROOT / 'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf-8') + (ROOT / 'main.py').read_text(encoding='utf-8')
    assert "self._test_progress_snapshot = measured.copy()" in worker
    assert "Testler: {snapshot[" in main or "Testler: {measured[" in worker
    assert "if model.stage == 2" in main
    assert "self._test_progress_snapshot = None" in main
    assert "self._test_progress_snapshot = None" in (ROOT / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    assert "self.journal_stage_panel.setVisible(compact_stages)" in main


def test_test_center_policy_is_independent_of_build_failure_policy():
    center = (ROOT / 'src/packaging/test_center_runner.py').read_text(encoding='utf-8')
    panel = (ROOT / 'src/ui/test_center_panel.py').read_text(encoding='utf-8')
    assert 'continue_on_failure: bool = False' in center
    assert 'if not request.continue_on_failure:' in center
    assert "command.append('--maxfail=1')" in center
    assert 'self.continue_on_failure.setChecked(False)' in panel
    assert 'continue_on_failure=self.continue_on_failure.isChecked()' in panel


def test_project_tests_do_not_contaminate_compact_log_with_case_rows():
    main = (ROOT / 'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf-8') + (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'self.journal_stage_panel.setVisible(compact_stages)' in main
    assert 'Testler: {snapshot[' in main
