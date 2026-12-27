from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from worker_output_batch import LineBatcher


def test_all_lines_exactly_once_and_in_order():
    groups = []
    batch = LineBatcher(groups.append, max_lines=3, max_delay=10)
    data = [f'tests/test_a.py::test_{i} PASSED [{i}%]' for i in range(10)]
    for item in data:
        batch.add(item)
    batch.flush()
    assert [row for group in groups for row in group] == data
    assert [len(g) for g in groups] == [3, 3, 3, 1]


def test_time_limited_flush_and_final_drain():
    now = [0.0]
    groups = []
    batch = LineBatcher(groups.append, max_lines=1000, max_delay=.075, clock=lambda: now[0])
    batch.add('first')
    now[0] = .076
    batch.add('second')
    assert groups == [['first', 'second']]
    batch.add('third')
    batch.flush()
    assert groups[-1] == ['third']


def test_invalid_limits():
    import pytest
    with pytest.raises(ValueError):
        LineBatcher(lambda x: None, max_lines=0)


def test_worker_uses_batch_only_for_real_gui_operation():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    main = read_window_sources(contract_anchor(__file__))
    start = (root / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    assert 'self.batch_output = False' in main
    assert 'self.worker.batch_output = True' in start
    assert 'self.worker.lines.connect(self._receive_worker_lines' in start
    assert 'self.output_queue.put(message.rstrip' in main
    assert 'BoundedLineQueue(self.lines.emit, capacity=2048)' in main
