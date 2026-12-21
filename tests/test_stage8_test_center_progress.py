"""Stage 8: real Test Center progress, failed-only rerun and interruption resume."""
import time
from pathlib import Path

from test_center_runner import ProgressTracker, completed_nodeids, failed_nodeids


def test_progress_tracker_uses_real_totals_only():
    tracker = ProgressTracker()
    first = tracker.feed('tests/test_a.py::test_one PASSED   [ 50%]')
    assert first['total'] is None and first['percent'] is None
    assert tracker.feed('collected 4 items')['total'] == 4
    tracker.feed('tests/test_a.py::test_two FAILED  [ 75%]')
    snap = tracker.feed('tests/test_a.py::test_three SKIPPED  [100%]')
    assert (snap['passed'], snap['failed'], snap['skipped'], snap['done']) == (1, 1, 1, 3)
    assert snap['percent'] == 75
    assert snap['current'] == 'tests/test_a.py::test_three'
    assert snap['remaining'] == 1


def test_progress_tracker_separates_collection_errors_from_failures():
    tracker = ProgressTracker()
    tracker.feed('collected 3 items')
    tracker.feed('tests/test_a.py::test_bad FAILED [ 33%]')
    tracker.feed('tests/test_a.py::test_setup ERROR [ 66%]')
    snapshot = tracker.feed('tests/test_a.py::test_skip SKIPPED [100%]')
    assert (snapshot['passed'], snapshot['failed'], snapshot['errors'],
            snapshot['skipped'], snapshot['remaining']) == (0, 1, 1, 1, 0)


def test_node_ids_from_junit_and_journal(tmp_path):
    cases = [{'name': 'test_x', 'class': 'tests.test_a', 'status': 'failed'},
             {'name': 'test_y', 'class': 'tests.test_a.TestK', 'status': 'passed'},
             {'name': 'test_z', 'class': 'tests.test_a.TestK', 'status': 'failed'},
             {'name': 'test_q', 'class': 'other.test_b', 'status': 'failed'}]
    assert failed_nodeids(cases, ['tests/test_a.py']) == [
        'tests/test_a.py::test_x', 'tests/test_a.py::TestK::test_z']
    journal = tmp_path / 'journal.log'
    journal.write_text('collected 2 items\ntests/test_a.py::test_x PASSED [ 50%]\n'
                       'tests/test_a.py::test_y', encoding='utf-8')
    assert completed_nodeids(journal) == ['tests/test_a.py::test_x']
    assert completed_nodeids(tmp_path / 'missing.log') == []


def _runner(tmp_path, project, **kw):
    import threading
    from test_center_runner import RegressionRunner, RunRequest
    done = threading.Event()
    box = {}
    progress = []
    runner = RegressionRunner(on_result=lambda r: (box.update(r), done.set()),
                              on_progress=progress.append)
    request = RunRequest(project, tmp_path / 'hist', scope='full', selected=kw.pop('selected'),
                         authorized=True, source_information={}, **kw)
    return runner, request, done, box, progress


def _project(tmp_path):
    project = tmp_path / 'proj'
    (project / 'tests').mkdir(parents=True)
    (project / 'tests' / 'test_t.py').write_text(
        'def test_ok():\n    pass\n\ndef test_bad():\n    assert False\n', encoding='utf-8')
    return project


def test_runner_reports_progress_and_nodeid_rerun(tmp_path, monkeypatch):
    import test_center_runner as tcr
    project = _project(tmp_path)
    runner, request, done, box, progress = _runner(
        tmp_path, project, selected=('tests/test_t.py',), continue_on_failure=True)
    runner.start(request)
    assert done.wait(120)
    assert box['status'] != 'blocked', box.get('reason')
    assert box['counts']['failed'] == 1
    assert progress and progress[-1]['total'] == 2 and progress[-1]['percent'] == 100
    failed = failed_nodeids(box['cases'], box['selected_files'])
    assert failed == ['tests/test_t.py::test_bad']
    runner2, request2, done2, box2, _ = _runner(
        tmp_path, project, selected=('tests/test_t.py',), nodeids=tuple(failed),
        continue_on_failure=True)
    runner2.start(request2)
    assert done2.wait(120)
    assert len(box2['cases']) == 1 and box2['cases'][0]['name'] == 'test_bad'
    runner3, request3, done3, box3, _ = _runner(
        tmp_path, project, selected=('tests/test_t.py',),
        deselect=('tests/test_t.py::test_ok',), continue_on_failure=True)
    runner3.start(request3)
    assert done3.wait(120)
    assert [c['name'] for c in box3['cases']] == ['test_bad']


def _discover(root):
    return [Path('tests/test_t.py').as_posix()]


def test_foreign_nodeid_is_rejected(tmp_path):
    import pytest
    project = _project(tmp_path)
    runner, request, done, box, _ = _runner(
        tmp_path, project, selected=('tests/test_t.py',), nodeids=('tests/other.py::test_x',))
    with pytest.raises((ValueError, OSError)):
        runner.start(request)
        assert done.wait(60)
        raise ValueError(box.get('status'))


def test_resume_rejects_changed_selected_test_sources(tmp_path):
    project = _project(tmp_path)
    runner, request, done, box, _ = _runner(
        tmp_path, project, selected=('tests/test_t.py',),
        expected_test_sources_sha256='0' * 64)
    runner.start(request)
    assert done.wait(120)
    assert box['status'] == 'blocked'
    assert 'test içeriği değişmiş' in box['reason']
    assert 'returncode' not in box


def test_prepared_runner_preserves_stop_before_worker_start(tmp_path, monkeypatch):
    import test_center_runner as tcr

    project = _project(tmp_path)
    report_box = {}
    runner = tcr.RegressionRunner(on_result=report_box.update)
    request = tcr.RunRequest(project, tmp_path / 'history', scope='full',
                             selected=('tests/test_t.py',), authorized=True)
    runner.prepare(request)
    runner.stop()
    monkeypatch.setattr(tcr.subprocess, 'Popen', lambda *a, **k: (_ for _ in ()).throw(
        AssertionError('stopped run must not launch pytest')))
    runner.run_prepared(request)
    assert report_box['status'] == 'cancelled'



def test_live_panel_progress_label_and_empty_rerun(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    import main
    from app_update_panel import AppUpdatePanel
    from release_center_panel import ReleaseCenterPanel
    from test_center_panel import TestCenterPanel
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda self: None)
    monkeypatch.setattr(AppUpdatePanel, 'automatic_check', lambda self: None)
    monkeypatch.setattr(main, 'CONFIG_PATH', tmp_path / 'config.json')
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {})
    shown = []
    monkeypatch.setattr(QMessageBox, 'information', lambda *a, **k: shown.append(a[2]))
    app = QApplication.instance() or QApplication([])
    window = main.MainWindow()
    try:
        panel = TestCenterPanel(window, source_root=Path(__file__).resolve().parents[1],
                                history_root=tmp_path / 'h')
        window.regression_test_panel = panel
        panel.signals.progress.emit({'total': None, 'done': 3, 'percent': None, 'current': 'a::b',
                                     'passed': 2, 'failed': 1, 'skipped': 0})
        app.processEvents()
        assert '%' not in panel.progress_label.text() and 'bilinmiyor' in panel.progress_label.text()
        panel.signals.progress.emit({'total': 4, 'done': 2, 'percent': 50, 'current': 'a::c',
                                     'passed': 2, 'failed': 0, 'skipped': 0})
        app.processEvents()
        assert '2/4' in panel.progress_label.text() and '%50' in panel.progress_label.text()
        panel._last_report = None
        assert panel.rerun_failed_tests() == [] and shown
        assert panel.resume_interrupted() is None
        panel.close()
    finally:
        panel.close()
        deadline = time.monotonic() + 10.0
        while not window.close():
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    'Test Merkezi worker işlemleri kapanış süresinde tamamlanmadı.'
                )
            app.processEvents()
            time.sleep(0.025)
        app.processEvents()
