import json
import threading
import time
import pytest
from test_center_runner import RegressionRunner, RunRequest, parse_junit, history_reports


def execute(request):
    completed = threading.Event()
    results = []
    runner = RegressionRunner(on_result=lambda report: (results.append(report), completed.set()))
    runner.start(request)
    assert completed.wait(25), 'Regression subprocess did not finish'
    return results[0]


def test_real_pytest_counts_and_exports(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'test_actual.py').write_text('import pytest\n'
        'def test_ok(): assert True\n'
        'def test_fail(): assert False\n'
        '@pytest.mark.skip(reason="explicit skip")\ndef test_skip(): pass\n'
        '@pytest.mark.xfail(reason="expected")\ndef test_expected(): assert False\n'
        '@pytest.mark.xfail(reason="unexpected pass")\ndef test_xpass(): pass\n', encoding='utf-8')
    report = execute(RunRequest(source, tmp_path / 'history', scope='full', authorized=True, continue_on_failure=True))
    assert report['status'] == 'failed'
    assert {key: report['counts'][key] for key in ('passed','failed','skipped','xfail','xpass')} == dict(passed=1,failed=1,skipped=1,xfail=1,xpass=1)
    folder = tmp_path / 'history' / report['run_id']
    assert all((folder / name).is_file() for name in ('report.json','report.md','junit.xml','journal.log'))
    assert history_reports(tmp_path / 'history')[0]['run_id'] == report['run_id']
    assert json.loads((folder/'report.json').read_text(encoding='utf-8'))['counts']['failed'] == 1


def test_no_test_or_bad_selection_is_blocked_without_success(tmp_path):
    source = tmp_path / 'empty'
    source.mkdir()
    result = execute(RunRequest(source, tmp_path / 'history', scope='full', selected=('../escape.py',), authorized=True))
    assert result['status'] == 'blocked' and result['counts'] is None
    with pytest.raises(ValueError):
        RegressionRunner().start(RunRequest(source, tmp_path / 'history'))


def test_stop_cancels_owned_test_process(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'test_wait.py').write_text('import time\ndef test_wait(): time.sleep(30)\n')
    done, reports = threading.Event(), []
    runner = RegressionRunner(on_result=lambda report: (reports.append(report), done.set()))
    runner.start(RunRequest(source, tmp_path / 'history', scope='full', authorized=True))
    deadline = time.monotonic()+10
    while runner.process is None and time.monotonic() < deadline:
        done.wait(.05)
    runner.stop()
    assert done.wait(15)
    assert reports[0]['status'] == 'cancelled'


def test_unsafe_junit_rejected(tmp_path):
    path = tmp_path / 'report.xml'
    path.write_text('<!DOCTYPE x [<!ENTITY e SYSTEM "file:///private">]><testsuite/>')
    with pytest.raises(ValueError):
        parse_junit(path)


def test_declared_qt_plugin_is_available_to_real_child(tmp_path):
    import importlib.util
    if importlib.util.find_spec('pytestqt') is None:
        pytest.skip('Declared pytest-qt dependency is unavailable')
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'test_qt_child.py').write_text(
        'from PySide6.QtWidgets import QLabel\n'
        'def test_qt(qtbot):\n'
        ' label = QLabel("Product")\n'
        ' qtbot.addWidget(label)\n'
        ' assert label.text() == "Product"\n', encoding='utf-8')
    report = execute(RunRequest(source, tmp_path / 'history', scope='full', authorized=True))
    assert report['status'] == 'completed'
    assert report['counts']['passed'] == 1
    assert 'pytestqt.plugin' in report['command']

@pytest.mark.parametrize('continue_on_failure,expected_count', [(False, 1), (True, 3)])
def test_operator_chooses_whether_test_center_continues_after_failure(tmp_path, continue_on_failure, expected_count):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'test_policy.py').write_text(
        'def test_first():\n    assert False\n'
        'def test_second():\n    assert True\n'
        'def test_third():\n    assert True\n', encoding='utf-8')
    report = execute(RunRequest(source, tmp_path / 'history', scope='full',
                                authorized=True, continue_on_failure=continue_on_failure))
    assert report['status'] == 'failed'
    assert len(report['cases']) == expected_count
    assert ('--maxfail=1' in report['command']) is not continue_on_failure
