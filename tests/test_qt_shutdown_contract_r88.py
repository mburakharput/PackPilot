"""Check that the Qt fixture does not discard a window after rejected close."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_navigation_fixture_awaits_accepted_close():
    source = (ROOT / 'tests/test_navigation_responsive_qt_132.py').read_text(encoding='utf-8')
    assert 'close_window_safely(w, app)' in source
    assert 'w.close()\n    app.processEvents()' not in source


def test_shutdown_guard_checks_visibility_and_drains_deferred_deletes():
    source = (ROOT / 'tests/qt_shutdown_r88.py').read_text(encoding='utf-8')
    for marker in ('monotonic() + timeout_seconds', 'while window.isVisible()',
                   'raise AssertionError(', 'QEvent.DeferredDelete'):
        assert marker in source


def test_powershell_checks_process_exit_codes_for_all_levels():
    source = (ROOT / 'Test-PackPilot.ps1').read_text(encoding='utf-8')
    assert '$LASTEXITCODE' in source
    assert 'if ($exitCode -ne 0)' in source
    for mode in ("'Quick'", "'Module'", "'Full'", "'QtCombined'"):
        assert mode in source
    assert "Invoke-TestGroup 'Qt gezinti testi (ayri surec)'" in source
