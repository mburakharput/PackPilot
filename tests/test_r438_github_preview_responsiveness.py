"""GUI-neutral regression coverage for the PR preview event-loop budget."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def _dispatch_class():
    module = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))
    main_window = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == 'MainWindow')
    names = {'_receive_worker_lines', '_drain_pr_preview_lines', '_complete_deferred_pr_preview',
             '_receive_worker_result', '_prepare_worker_result_finish', '_finish_worker_result'}
    methods = [copy.deepcopy(n) for n in main_window.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(methods) == len(names)
    for method in methods:
        method.decorator_list = []
    cls = ast.ClassDef(name='Dispatch', bases=[], keywords=[], body=methods, decorator_list=[])
    namespace = {'__name__': __name__}
    tasks = []
    namespace['QTimer'] = SimpleNamespace(singleShot=lambda ms, callback: tasks.append(callback))
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(ROOT / 'main.py'), 'exec'), namespace)
    return namespace['Dispatch'], tasks


def test_pr_preview_lines_are_chunked_preserving_order_and_completion():
    cls, tasks = _dispatch_class()
    obj = cls()
    obj.operation_kind = 'github_source_pr'
    seen = []
    obj._worker_line = lambda line: seen.append(('line', line))
    obj._finished = lambda code: seen.append(('result', code))
    obj._receive_worker_lines(list(range(27)))
    obj._receive_worker_result(0)
    assert seen == []
    assert len(tasks) == 1
    tasks.pop(0)()
    assert 1 <= len(seen) <= 12
    assert seen[0] == ('line', 0)
    assert not any(kind == 'result' for kind, _ in seen)
    while tasks:
        tasks.pop(0)()
    assert seen == [('line', i) for i in range(27)] + [('result', 0)]


def test_pr_preview_multiple_batches_keep_fifo_order():
    cls, tasks = _dispatch_class()
    obj = cls()
    obj.operation_kind = 'github_source_pr'
    seen = []
    obj._worker_line = seen.append
    obj._finished = lambda code: seen.append(('exit', code))
    obj._receive_worker_lines(['a', 'b'])
    obj._receive_worker_lines(['c', 'd'])
    assert len(tasks) == 1
    obj._receive_worker_result(1)
    while tasks:
        tasks.pop(0)()
    assert seen == ['a', 'b', 'c', 'd', ('exit', 1)]


def test_all_workflows_use_bounded_asynchronous_delivery():
    cls, tasks = _dispatch_class()
    obj = cls()
    obj.operation_kind = 'source_test'
    seen = []
    obj._worker_line = seen.append
    obj._finished = lambda code: seen.append(('exit', code))
    obj._receive_worker_lines(['a', 'b'])
    obj._receive_worker_result(0)
    assert seen == []
    while tasks:
        tasks.pop(0)()
    assert seen == ['a', 'b', ('exit', 0)]


def test_comparison_progress_reports_completion(tmp_path):
    from github_source_sync import plan
    from local_github_pr import changes, _reject_linked_path
    snapshot, clone = tmp_path / 'snapshot', tmp_path / 'repo'
    snapshot.mkdir(); clone.mkdir()
    for index in range(30):
        (snapshot / f'{index}.txt').write_text(f'{index}')
        (clone / f'{index}.txt').write_text(f'{index}')
    events = []
    assert changes(snapshot, clone, progress=lambda done, total: events.append((done, total))) == []
    assert events[-1] == (30, 30)
    events.clear()
    result = plan(snapshot, clone, [f'{index}.txt' for index in range(30)],
                  reject_link=_reject_linked_path,
                  progress=lambda done, total: events.append((done, total)))
    assert result['modified'] == []
    assert events[-1] == (30, 30)
