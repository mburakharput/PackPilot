"""Native media-suite line parsing never invents progress or changes test execution."""
import json
from types import SimpleNamespace
from native_test_progress import NativeFileTestProgress, progress_line
import packaging_test_progress as plugin


def test_native_file_counts_only_confirmed_results():
    tracker = NativeFileTestProgress()
    started = tracker.accept('[16/163] %9 test_compact_format_menu_3.py')
    assert started['completed'] == 0 and started['total'] == 163
    assert tracker.accept('random chatter') is None
    assert tracker.accept('GEÇTİ : wrong_file.py | test=2 | kod=0') is None
    completed = tracker.accept('GEÇTİ : test_compact_format_menu_3.py | test=2 | sure=2.8sn | kod=0 | son_test=test_navigation')
    assert completed['completed'] == 1
    assert completed['passed_files'] == 1
    assert completed['executed_tests'] == 2
    assert completed['last_test'] == 'test_navigation'
    assert tracker.accept('GEÇTİ : test_compact_format_menu_3.py | test=2') is None
    assert json.loads(progress_line(completed).split('=', 1)[1])['unit'] == 'files'


def test_native_failure_does_not_claim_success():
    tracker = NativeFileTestProgress()
    tracker.accept('[1/2] %0 test_alpha.py')
    outcome = tracker.accept('BAŞARISIZ : test_alpha.py | test=1 | kod=1')
    assert outcome['completed'] == 1 and outcome['failed_files'] == 1
    assert outcome['passed_files'] == 0
    tracker.accept('[2/2] %50 test_beta.py')
    outcome = tracker.accept('GEÇTİ : test_beta.py | test=3 | kod=0')
    assert outcome['completed'] == 2 and outcome['passed_files'] == 1


def test_pytest_files_count_real_completed_cases(capsys):
    items = [SimpleNamespace(nodeid=name) for name in ('tests/a.py::one', 'tests/a.py::two', 'tests/b.py::one')]
    plugin.pytest_collection_finish(SimpleNamespace(items=items))
    def complete(name):
        report = SimpleNamespace(nodeid=name, when='teardown', failed=False, skipped=False)
        plugin.pytest_runtest_logreport(report)
    complete('tests/a.py::one')
    complete('tests/b.py::one')
    complete('tests/a.py::two')
    events = [json.loads(line.split('=', 1)[1]) for line in capsys.readouterr().out.splitlines()
              if line.startswith('PACKAGING_PROGRESS=')]
    assert [v['files_completed'] for v in events] == [0, 0, 1, 2]
    assert events[-1]['files_total'] == 2
    assert events[-1]['completed'] == 3 and events[-1]['total'] == 3
    assert events[-1]['last_test'] == 'tests/a.py::two'
