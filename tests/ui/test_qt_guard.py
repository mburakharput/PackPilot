"""Regression tests for supervised Qt pytest and fixture diagnostics."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from qt_test_guard import run


def test_guard_keeps_success_and_failure_exit_codes():
    assert run([sys.executable, '-c', 'print("success")'], timeout=5) == 0
    assert run([sys.executable, '-c', 'raise SystemExit(7)'], timeout=5) == 7


def test_guard_times_out_stuck_child():
    assert run([sys.executable, '-c', 'import time; time.sleep(8)'], timeout=0.3) == 124


def test_navigation_disables_only_background_update_timer():
    content = (ROOT / 'tests/ui/test_navigation_responsive_qt.py').read_text(encoding='utf-8')
    assert 'w.app_update_panel.startup_check_timer.stop()' in content
    production = (ROOT / 'src/ui/app_update_panel.py').read_text(encoding='utf-8')
    assert 'self.startup_check_timer.start()' in production


def test_combined_has_time_limit_and_stack_traces():
    script = (ROOT / 'tools' / 'tests' / 'Test-Windows.ps1').read_text(encoding='utf-8')
    assert 'qt_test_guard.py' in script
    assert '--timeout 90' in script
    assert 'faulthandler_timeout=20' in script
    assert '$LASTEXITCODE' in script


def test_thread_diagnostics_mirror_close_event_roots():
    content = (ROOT / 'tests/helpers/qt_shutdown.py').read_text(encoding='utf-8')
    assert 'active_window_threads(window)' in content
    inventory = (ROOT / 'src/ui/qt_close_state.py').read_text(encoding='utf-8')
    assert 'active_close_blockers(window)' in content
    assert '_logo_workers' in inventory
    assert '_repository_worker' in inventory
    assert '_source_pr_list_worker' in inventory
    assert '_inspection_threads' in inventory


def test_navigation_fixture_awaits_accepted_close():
    source = (ROOT / 'tests/ui/test_navigation_responsive_qt.py').read_text(encoding='utf-8')
    assert 'close_window_safely(w, app)' in source
    assert 'w.close()\n    app.processEvents()' not in source


def test_shutdown_guard_checks_visibility_and_drains_deferred_deletes():
    source = (ROOT / 'tests/helpers/qt_shutdown.py').read_text(encoding='utf-8')
    for marker in ('monotonic() + timeout_seconds', 'while window.isVisible()',
                   'raise AssertionError(', 'QEvent.DeferredDelete'):
        assert marker in source


def test_powershell_checks_process_exit_codes_for_all_levels():
    source = (ROOT / 'tools' / 'tests' / 'Test-Windows.ps1').read_text(encoding='utf-8')
    assert '$LASTEXITCODE' in source
    assert 'if ($exitCode -ne 0)' in source
    for mode in ("'Quick'", "'Module'", "'Full'", "'QtCombined'"):
        assert mode in source
    assert "Invoke-TestGroup 'Qt gezinti testi (ayri surec)'" in source
