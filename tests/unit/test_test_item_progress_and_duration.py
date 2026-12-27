"""r423: real pytest item count, not per-file percentage, and test-only elapsed duration."""
import json
import pytest
from profile_test_cli import execute
from tests.integration.test_injected_managed_pytest_collection import _project, _managed_runner


def _events(rows, prefix):
    return [json.loads(line.split('=', 1)[1]) for line in rows if line.startswith(prefix + '=')]


def test_item_count_is_global_and_duration_recorded(tmp_path):
    _project(tmp_path)
    rows = []
    result = execute('generic-project', tmp_path, '', source_analysis=False,
                     runner=_managed_runner, windows=False, emit=rows.append)
    items = [value for value in _events(rows, 'PACKAGING_PROGRESS')
             if value['phase'] == 'project-tests' and value['unit'] == 'tests']
    assert [(item['completed'], item['total']) for item in items] == [(1, 2), (2, 2)]
    assert items[0]['files_completed'] == 0 and items[-1]['files_completed'] == 1
    assert result['collected_test_count'] == 2
    duration = _events(rows, 'PROJECT_TEST_DURATION')
    assert len(duration) == 1 and duration[0]['status'] == 'passed'
    assert duration[0]['seconds'] >= 0 and ' dk ' in duration[0]['formatted']


def test_failure_keeps_duration_and_progress_cannot_complete(tmp_path):
    _project(tmp_path)
    (tmp_path / 'tests' / 'test_a.py').write_text('def test_a(): assert False\n', encoding='utf-8')
    rows = []
    with pytest.raises(RuntimeError):
        execute('generic-project', tmp_path, '', source_analysis=False,
                runner=_managed_runner, windows=False, emit=rows.append)
    duration = _events(rows, 'PROJECT_TEST_DURATION')
    assert duration[-1]['status'] == 'failed'
    items = [item for item in _events(rows, 'PACKAGING_PROGRESS')
             if item['phase'] == 'project-tests' and item['unit'] == 'tests']
    assert items and max(item['completed'] for item in items) < items[0]['total']
