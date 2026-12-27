"""Live PyInstaller milestones must be confirmed, deduplicated and safe."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_builder_sources
import subprocess
import sys

import pytest

from generic_exe import PyInstallerMilestones
from overall_progress import OverallProgress
from packaging_contract import validate_progress
from process_tree import run_owned_command_streaming


def test_compiler_log_milestones_are_success_only_and_unique(capsys):
    tracker = PyInstallerMilestones()
    assert tracker.accept('INFO: Building Analysis because Analysis-00.toc is non existent') is None
    assert tracker.accept('INFO: Analyzing main.py') is None
    assert tracker.accept('ERROR: Building Analysis failed') is None
    assert tracker.accept('INFO: Building Analysis because Analysis-00.toc completed successfully.') == 'analysis'
    assert tracker.accept('INFO: Building Analysis completed successfully.') is None
    assert tracker.accept('INFO: Building PYZ (ZlibArchive) PYZ-00.pyz completed successfully.') == 'pyz'
    assert tracker.accept('INFO: Building PKG (CArchive) app.pkg completed successfully.') == 'pkg'
    assert tracker.accept('INFO: Building EXE from EXE-00.toc') is None
    assert capsys.readouterr().out.count('BUILD_WORK_STEP=') == 3


def test_real_compiler_milestones_increase_bounded_overall_progress(monkeypatch):
    from generic_exe import verified_build_work
    import generic_exe
    emitted = []
    monkeypatch.setattr(generic_exe, 'verified_build_work', lambda *values: emitted.append(values))
    tracker = PyInstallerMilestones()
    progress = OverallProgress(weights=[5, 5, 15, 70, 5])
    progress.enter(4)
    baseline = progress.percent()
    for line in ('Building Analysis completed successfully.',
                 'Building PYZ completed successfully.',
                 'Building PKG completed successfully.'):
        tracker.accept(line)
        _, offset, share, _ = emitted[-1]
        progress.observe(validate_progress(dict(phase=emitted[-1][0], completed=1,
              total=1, unit='steps', work_offset=offset, work_share=share)))
    assert baseline < progress.percent() < 85
    assert len(emitted) == 3
    assert (emitted[0][1], emitted[0][2]) == (.15, .20)
    assert (emitted[-1][1], emitted[-1][2]) == (.45, .12)


def test_owned_command_streams_before_exit(capsys):
    seen = []
    code = "import time; print('Building Analysis completed successfully.', flush=True); time.sleep(.15); print('done', flush=True)"
    run_owned_command_streaming([sys.executable, '-u', '-c', code],
         timeout=5, on_line=seen.append)
    # The host Python launcher can emit its own startup diagnostic. It must
    # still be streamed, while the child's actual messages keep their order.
    actual = [line for line in seen if not line.startswith('Failed to find real location of ')]
    assert actual == ['Building Analysis completed successfully.', 'done']
    assert 'done' in capsys.readouterr().out


def test_owned_command_stream_fails_on_bad_exit():
    with pytest.raises(subprocess.CalledProcessError):
        run_owned_command_streaming([sys.executable, '-c', 'raise SystemExit(3)'],
             timeout=5, on_line=lambda line: None)


def test_owned_command_stream_timeout():
    with pytest.raises(subprocess.TimeoutExpired):
        run_owned_command_streaming([sys.executable, '-c', 'import time;time.sleep(30)'],
             timeout=.2, on_line=lambda line: None)


def test_live_hook_is_wired_before_exe_verification():
    from pathlib import Path
    source = read_builder_sources(contract_anchor(__file__))
    assert source.index('run_owned_command_streaming([*command') < source.index('verify_windows_pe(result)')
    assert source.index('verify_windows_pe(result)') < source.index("verified_build_work('python-exe-created'")
    assert "verified_build_work('python-exe-created', .57, .13" in source
