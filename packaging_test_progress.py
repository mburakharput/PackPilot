"""Pytest counters from collection and completed reports, never elapsed time."""
import json

_total = 0
_finished = set()


def _emit():
    print('\nPACKAGING_PROGRESS=' + json.dumps(dict(
        phase='project-tests', completed=len(_finished), total=_total, unit='tests',
        work_offset=0.15, work_share=0.70)), flush=True)


def pytest_collection_finish(session):
    global _total
    _finished.clear()
    _total = len(session.items)
    _emit()


def pytest_runtest_logreport(report):
    if report.when == 'teardown':
        _finished.add(report.nodeid)
        _emit()
