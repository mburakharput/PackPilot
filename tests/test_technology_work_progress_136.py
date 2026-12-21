"""Technology-specific verified work budgets and no invented compiler progress."""
from pathlib import Path
from overall_progress import OverallProgress


def test_next_electron_stage_segments_accumulate_and_do_not_double_count():
    model = OverallProgress(weights=[5, 5, 15, 70, 5])
    model.enter(4)
    assert model.percent() == 25
    segments = [
        ('nextjs-build-complete', 0, .42),
        ('nextjs-runtime-restored', .42, .14),
        ('electron-inputs-prepared', .56, .10),
        ('electron-runtime-packaged', .66, .24),
        ('electron-payload-verified', .90, .07),
        ('windows-installer-built', .97, .03),
    ]
    observed = []
    for phase, offset, share in segments:
        model.observe(dict(phase=phase, completed=1, total=1, unit='steps',
                           work_offset=offset, work_share=share))
        observed.append(model.percent())
    assert observed == sorted(observed)
    assert observed[0] > 25
    assert observed[-1] < 100
    assert len(set(observed)) == len(observed)
    # A second event about an earlier segment cannot move the bar backwards.
    previous = model.percent()
    model.observe(dict(phase='nextjs-build-complete', completed=1, total=1,
                       unit='steps', work_offset=0, work_share=.42))
    assert model.percent() == previous


def test_stage_three_node_dependencies_tests_have_separate_budgets():
    model = OverallProgress(weights=[5, 5, 15, 70, 5])
    model.enter(3)
    for phase, offset, share in [('node-runtime-checked', 0., .05),
                                 ('locked-dependencies-installed', .05, .55),
                                 ('desktop-build-tools-ready', .60, .15),
                                 ('project-tests-passed', .75, .25)]:
        model.observe(dict(phase=phase, completed=1, total=1, unit='steps',
                           work_offset=offset, work_share=share))
    assert model.percent() == 25


def test_invalid_offset_and_incomplete_phases_do_not_claim_completion():
    model = OverallProgress(weights=[5, 5, 15, 70, 5])
    model.enter(4)
    initial = model.percent()
    model.observe(dict(phase='bad', completed=1, total=1, unit='steps',
                       work_offset=.8, work_share=.5))
    assert model.percent() == initial
    model.observe(dict(phase='running', completed=None, total=None, unit='steps'))
    assert model.percent() == initial


def test_next_electron_build_emits_only_verified_checkpoints():
    text = (Path(__file__).resolve().parents[1] / 'src/packaging/next_electron_adapter.py').read_text(encoding='utf-8')
    assert "verified_step('nextjs-build-complete'" in text
    assert "verified_step('electron-runtime-packaged'" in text
    assert "verified_step('windows-installer-built'" in text
    assert text.index("runner([npm,'run','build']") < text.index("verified_step('nextjs-build-complete'")
    assert text.index('installer = create_installer(') < text.index("verified_step('windows-installer-built'")
