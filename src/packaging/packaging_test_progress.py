"""Real pytest collection/results counters; no time-derived completion."""
import json
from collections import Counter

_total = 0
_finished = set()
_outcomes = {}
_attempt_outcomes = {}
_files = {}
_file_done = Counter()
_completed_files = 0
_last_test = ""
_counts = Counter({"passed": 0, "failed": 0, "error": 0, "skipped": 0})


def _emit():
    event = dict(phase='project-tests', completed=len(_finished), total=_total,
                 unit='tests', work_offset=0.15, work_share=0.70, **_counts)
    if _files:
        event.update(files_completed=_completed_files,
                     files_total=len(_files), last_test=_last_test)
    print('\nPACKAGING_PROGRESS=' + json.dumps(event), flush=True)


def pytest_collection_finish(session):
    global _total, _completed_files, _last_test
    _finished.clear()
    _outcomes.clear()
    _attempt_outcomes.clear()
    _files.clear()
    _file_done.clear()
    _completed_files = 0
    _last_test = ''
    _counts.clear()
    _counts.update(passed=0, failed=0, error=0, skipped=0)
    _total = len(session.items)
    for item in session.items:
        nodeid = getattr(item, 'nodeid', None)
        if isinstance(nodeid, str):
            filename = nodeid.split('::', 1)[0]
            _files[filename] = _files.get(filename, 0) + 1
    _emit()


def pytest_runtest_logstart(nodeid, location):
    # A rerun owns a fresh attempt; its final result replaces the prior attempt.
    _attempt_outcomes[nodeid] = None


def _finish(nodeid, state):
    global _completed_files, _last_test
    previous = _outcomes.get(nodeid)
    if previous != state:
        if previous is not None:
            _counts[previous] -= 1
        _counts[state] += 1
        _outcomes[nodeid] = state
    if nodeid not in _finished:
        _finished.add(nodeid)
        filename = nodeid.split('::', 1)[0]
        _file_done[filename] += 1
        if filename in _files and _file_done[filename] == _files[filename]:
            _completed_files += 1
    _last_test = nodeid


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    state = _attempt_outcomes.get(nodeid)
    if report.when == 'setup':
        if report.failed:
            state = 'error'
        elif report.skipped and state is None:
            state = 'skipped'
    elif report.when == 'call':
        if state not in ('error', 'skipped'):
            state = 'failed' if report.failed else 'passed' if not report.skipped else 'skipped'
    elif report.when == 'teardown':
        if report.failed:
            state = 'error'
        _finish(nodeid, state or 'error')
        _attempt_outcomes.pop(nodeid, None)
        _emit()
    _attempt_outcomes[nodeid] = state
