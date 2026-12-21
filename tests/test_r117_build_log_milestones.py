from build_log_progress import BuildLogMilestones
from overall_progress import OverallProgress


def test_generic_compiler_milestones_move_overall_progress_without_timers():
    tracker = BuildLogMilestones()
    model = OverallProgress()
    model.enter(4)
    start = model.percent()
    messages = [
        '✓ built in 1.10s',
        '38123 INFO: Building Analysis Analysis-00.toc completed successfully.',
        '45000 INFO: Building PYZ (ZlibArchive) PYZ-00.pyz completed successfully.',
        '51000 INFO: Building PKG (CArchive) app.pkg completed successfully.',
        '66000 INFO: Building EXE from EXE-00.toc completed successfully.',
        '   Compressing Setup program executable',
        'Successful compile (36,141 sec). Resulting Setup program filename is:',
    ]
    values = []
    for message in messages:
        event = tracker.accept(message)
        assert event is not None
        fraction, _ = event
        model.observe({'phase': 'compiler-milestones', 'completed': round(fraction * 1000),
                       'total': 1000, 'unit': 'steps', 'work_offset': 0,
                       'work_share': 1})
        values.append(model.percent())
    assert values == sorted(values)
    assert values[0] > start
    assert values[-1] > values[0]
    assert values[-1] < 100
    assert tracker.accept(messages[-1]) is None


def test_unmeasured_lines_and_failures_do_not_advance():
    tracker = BuildLogMilestones()
    for line in ('100 WARNING: PyInstaller', '   Compressing: anyfile.py',
                 'Building EXE from EXE-00.toc', 'failed compile',
                 'test text containing successful compile is not reliable',
                 'PACKAGING_PROGRESS={"phase": "technology-build"}'):
        assert tracker.accept(line) is None


def test_multiple_executables_are_bounded_and_monotonic():
    tracker = BuildLogMilestones()
    values = [tracker.accept(f'{i} INFO: Building EXE from EXE-00.toc completed successfully.')[0]
              for i in range(3)]
    assert values == sorted(values)
    assert values[-1] <= .63


def test_colored_vite_output_counts_when_build_finishes():
    tracker = BuildLogMilestones()
    assert tracker.accept('\x1b[32m✓ built in 1.09s\x1b[39m')[0] == .10


def test_ui_wires_build_milestones_in_actual_progress_handler():
    from pathlib import Path
    main = "\n".join(
        (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/ui/main_workflow_actions.py', 'src/ui/operation_journal_setup.py')
    )
    assert 'tracker.accept(message)' in main
    assert 'model.observe({' in main
    assert 'Derleyici adımlarına dayalı' not in main or 'Tahmini ilerleme' in main
