"""Static safety contract for Windows regression diagnostics."""
from pathlib import Path


def test_regression_launcher_records_current_case_and_exposes_timeout():
    root = Path(__file__).resolve().parents[2]
    launcher = (root / 'tools' / 'tests' / 'Test-Windows.ps1').read_text(encoding='utf-8-sig')
    assert "'tools/run_audit_tests.py'" in launcher and "'-vv'" in launcher and '--packpilot-suite=' in launcher
    assert 'faulthandler_timeout=120' in launcher
    assert '$IdleLimit = 300' in launcher
    assert 'TEST_WATCHDOG=NO_PROGRESS_300_SECONDS' in launcher
    assert 'Stop-Process -Id $Process.Id' in launcher
    assert '--ignore' not in launcher and '--deselect' not in launcher
    assert 'if ($Code -ne 0)' in launcher
