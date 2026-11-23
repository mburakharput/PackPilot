"""Real pytest collection/results counters; no time-derived completion."""
import json
from collections import Counter

_total = 0
_finished = set()
_outcomes = {}
_files = {}
_file_done = Counter()
_last_test = ""


def _emit():
    counts = {key: sum(value == key for value in _outcomes.values())
              for key in ('passed', 'failed', 'error', 'skipped')}
    event = dict(phase='project-tests', completed=len(_finished), total=_total,
                 unit='tests', work_offset=0.15, work_share=0.70, **counts)
    # A file completes only when every collected case in that file has ended.
    # This is separate from test-case progress and does not replace it.
    if _files:
        event.update(files_completed=sum(_file_done[name] == count for name, count in _files.items()),
                     files_total=len(_files), last_test=_last_test)
    print('\nPACKAGING_PROGRESS=' + json.dumps(event), flush=True)


def pytest_collection_finish(session):
    global _total
    _finished.clear()
    _outcomes.clear()
    _files.clear()
    _file_done.clear()
    global _last_test
    _last_test = ''
    _total = len(session.items)
    for item in session.items:
        nodeid = getattr(item, 'nodeid', None)
        if isinstance(nodeid, str):
            filename = nodeid.split('::', 1)[0]
            _files[filename] = _files.get(filename, 0) + 1
    _emit()


def pytest_runtest_logreport(report):
    global _last_test
    nodeid = report.nodeid
    if report.when == 'setup' and getattr(report, 'failed', False):
        _outcomes[nodeid] = 'error'
    elif report.when == 'call':
        _outcomes[nodeid] = ('failed' if report.failed else
                             'skipped' if report.skipped else 'passed')
    elif report.when == 'setup' and report.skipped:
        _outcomes[nodeid] = 'skipped'
    elif report.when == 'teardown' and getattr(report, 'failed', False):
        _outcomes[nodeid] = 'error'
    if report.when == 'teardown' and nodeid not in _finished:
        filename = nodeid.split('::', 1)[0]
        _file_done[filename] += 1
        _last_test = nodeid
        _finished.add(nodeid)
        _outcomes.setdefault(nodeid, 'error')
        _emit()
