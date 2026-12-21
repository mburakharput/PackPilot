"""No Qt required: protect the progress event contract and the shared form sizing."""
import json
from pathlib import Path
from overall_progress import OverallProgress
import packaging_test_progress as pytest_progress

ROOT = Path(__file__).resolve().parents[1]


def test_pytest_emits_genuine_live_counter_with_reserved_work_segment(capsys):
    class Session:
        items = list(range(100))
    class Report:
        when = 'teardown'
        nodeid = 'tests/test_a.py::test_one'
        # Pytest's TestReport exposes both properties; include them in this
        # lightweight stand-in so the plugin is exercised against its contract.
        failed = False
        skipped = False
    pytest_progress.pytest_collection_finish(Session())
    pytest_progress.pytest_runtest_logreport(Report())
    lines = [line for line in capsys.readouterr().out.splitlines()
             if line.startswith('PACKAGING_PROGRESS=')]
    first, second = (json.loads(line.split('=', 1)[1]) for line in lines)
    assert first['completed'] == 0 and second['completed'] == 1
    assert first['total'] == second['total'] == 100
    assert first['work_offset'] == second['work_offset'] == .15
    assert first['work_share'] == second['work_share'] == .70
    model = OverallProgress(weights=[5, 5, 80, 5, 5])
    model.enter(3)
    model.observe({'phase': 'python-startup-verified', 'completed': 1, 'total': 1,
                   'unit': 'steps', 'work_offset': .05, 'work_share': .10})
    before = model.percent()
    model.observe({**second, "completed": 10})
    assert model.percent() > before
    model.observe({**second, 'completed': 99})
    assert model.stage_percent() >= 84
    assert model.percent() < 90  # Next stage is NOT complete yet.


def test_form_uses_single_size_contract_without_clipping_notes():
    source = (ROOT / 'src/ui/package_form_layout.py').read_text(encoding='utf-8')
    assert 'FORM_CONTROL_HEIGHT = 40' in source
    assert 'FORM_ROW_SPACING = 8' in source
    assert 'FORM_LABEL_WIDTH = 174' in source
    assert 'standardize_form_controls(fields)' in source
    assert 'standardize_form_controls(form)' in source
    assert 'QSizePolicy.Expanding, QSizePolicy.Preferred' in source
    main = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/packaging/generic_package_page.py', 'src/ui/main_window_chrome.py')
    )
    assert 'standardize_form_controls(form)' in main
