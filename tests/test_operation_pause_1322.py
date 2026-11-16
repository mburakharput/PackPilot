import json
import os
from pathlib import Path
import subprocess
import sys
import time
import pytest

from operation_control import Control


@pytest.fixture
def control(tmp_path):
    return Control.create(tmp_path / 'controls', 'generic-project')


def test_pause_waits_at_boundary_and_resume_rechecks_source(control, tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'main.py').write_text('pass')
    control.bind(source=source)
    control.request('pause')
    def resume(_):
        assert control.status()['phase'] == 'paused'
        assert control.status()['snapshot']['sources'][0]['sha256']
        control.request('running')
    control.checkpoint('Test öncesi', sleep=resume)
    assert control.status()['phase'] == 'running'


def test_source_change_blocks_resume_and_never_grants_stage(control, tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    entry = source / 'main.py'
    entry.write_text('pass')
    control.bind(source=source)
    control.request('pause')
    def mutate(_):
        entry.write_text('changed')
        control.request('running')
    with pytest.raises(ValueError, match='değişti'):
        control.checkpoint('Derleme öncesi', sleep=mutate)
    assert control.status()['phase'] == 'blocked'


def test_cancel_wins_over_resume(control):
    control.request('pause')
    with pytest.raises(InterruptedError):
        control.checkpoint('Test', sleep=lambda _: control.request('cancel'))
    with pytest.raises(ValueError, match='sürdürülemez'):
        control.request('running')
    assert control.status()['phase'] == 'cancelled'


def test_cancel_file_is_observed_while_paused(control):
    control.request('pause')
    checks = iter((False, False, True))
    with pytest.raises(InterruptedError):
        control.checkpoint('Test', cancelled=lambda: next(checks), sleep=lambda _: None)


def test_broken_request_or_owner_fails_closed(control):
    control.path.with_suffix('.request.json').write_text('{}')
    with pytest.raises(ValueError, match='bozuk'):
        control.checkpoint('Test')
    control.path.write_text('{}')
    with pytest.raises(ValueError, match='sahipliği'):
        control.request('running')


def test_managed_source_mutation_prevents_resume(control, tmp_path):
    from generic_job_evidence import begin
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'main.py').write_text('pass')
    context = begin(tmp_path / 'Jobs', source, '1.0.0', 'python',
                    {'app_id': 'test.example', 'name': 'Example'}, emit=lambda _: None)
    control.bind(source=source, job=context['job'])
    control.request('pause')
    def mutate(_):
        (context['job'] / 'source' / 'main.py').write_text('changed')
        control.request('running')
    with pytest.raises(ValueError, match='doğrulanamayan'):
        control.checkpoint('Test', sleep=mutate)
    assert control.status()['phase'] == 'blocked'


def test_real_child_waits_until_explicit_resume(control, tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'main.py').write_text('pass')
    marker = tmp_path / 'continued.txt'
    code = ('from operation_control import current; from pathlib import Path; import sys; '
            'c=current(); c.bind(source=sys.argv[1]); c.checkpoint("next-stage"); '
            'Path(sys.argv[2]).write_text("continued")')
    control.request('pause')
    process = subprocess.Popen([sys.executable, '-c', code, str(source), str(marker)],
                               env={**os.environ, **control.environment()},
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 10
        while control.status()['phase'] != 'paused' and time.monotonic() < deadline:
            if process.poll() is not None:
                raise AssertionError(process.communicate())
            time.sleep(.05)
        assert control.status()['phase'] == 'paused'
        assert not marker.exists()
        # Reopening durable records does not resume anything implicitly.
        reopened = Control(control.path, control.token)
        assert reopened.status()['checkpoint'] == 'next-stage'
        assert not marker.exists()
        reopened.request('running')
        stdout, stderr = process.communicate(timeout=10)
        assert process.returncode == 0, (stdout, stderr)
        assert marker.read_text() == 'continued'
    finally:
        if process.poll() is None:
            control.request('cancel')
            process.communicate(timeout=10)


def test_gui_pause_and_cancel_remain_independent(monkeypatch, control, tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    import main
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'automatic'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    window = main.MainWindow()
    worker = main.PackageWorker([sys.executable, '-c', 'pass'])
    worker.control = control
    worker.cancel_file = tmp_path / 'cancel'
    window.worker = worker
    window._operation_control = control
    window._operation_pause_requested = False
    try:
        window._set_operation_controls(False)
        assert window.pause_button.isEnabled()
        assert window.cancel_button.isEnabled() is False  # Startup state is preserved.
        window._toggle_operation_pause()
        assert window.pause_button.text() == 'Devam Et'
        assert not worker.cancel_file.exists()
        window._toggle_operation_pause()
        assert window.pause_button.text() == 'Duraklat'
        assert not worker.cancel_requested.is_set()
        worker.request_cancel()
        assert worker.cancel_file.exists()
        assert control._action() == 'cancel'
    finally:
        window.worker = None
        window.thread = None
        window._operation_control = None
        window.close()
        app.processEvents()


def test_corrupted_control_cannot_disable_existing_cancel_path(control, tmp_path):
    import main
    worker = main.PackageWorker([sys.executable, '-c', 'pass'])
    worker.control = control
    worker.cancel_file = tmp_path / 'cancel'
    control.path.write_text('{}')
    worker.request_cancel()
    assert worker.cancel_requested.is_set() and worker.cancel_file.exists()
