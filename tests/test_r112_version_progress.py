"""Release label preservation, test progress and crisp graphical checkmarks."""
from pathlib import Path
from generic_windows_setup import resolve_version, valid_version, version_numbers, write_version_info
from common_setup_template import generate_setup
from common_job_workspace import GENERIC_VERSION

ROOT = Path(__file__).resolve().parents[1]


def test_explicit_prerelease_version_takes_priority(tmp_path):
    (tmp_path / 'VERSION').write_text('7.0.0', encoding='utf-8')
    assert resolve_version(tmp_path, '0.4.0-rc1') == '0.4.0-rc1'
    assert resolve_version(tmp_path, '1.2.3-beta.2') == '1.2.3-beta.2'
    assert valid_version('2026.11.15')
    assert GENERIC_VERSION.fullmatch('1.2.3-beta.2')
    assert version_numbers('0.4.0-rc1') == (0, 4, 0, 0)


def test_windows_metadata_retains_display_version_with_numeric_filever(tmp_path):
    text = write_version_info(tmp_path / 'v.txt', 'Demo', '1.2.3-beta.2', 'Maker').read_text()
    assert '1.2.3-beta.2' in text
    assert 'filevers=(1, 2, 3, 0)' in text
    setup = generate_setup('Demo', '1.2.3-beta.2', 'demo.exe')
    assert 'AppVersion={#AppVersion}' in setup
    assert 'VersionInfoVersion=1.2.3.0' in setup


def test_expert_progress_uses_success_exit_code_and_vectors():
    layout = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    # Actual test success comes from the source/commit-bound evidence gate.
    gate = (ROOT / 'src/packaging/expert_stage_gate.py').read_text(encoding='utf-8')
    from core_workflow_evidence import classify_test, TestState
    assert classify_test(0) is TestState.PASSED
    assert classify_test(False) is TestState.FAILED
    assert classify_test(130) is TestState.CANCELLED
    assert 'bound_test_state(last_test, context, commit,' in gate
    assert 'TestState.PASSED:' in layout
    # r441 moved the shared widget into the UI package; verify both wiring and drawing.
    chrome = (ROOT / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf-8')
    assert 'CrispProgressDot' in layout
    assert 'class CrispProgressDot(QPushButton)' in chrome
    assert 'painter.drawPath(path)' in chrome
    assert "dot.setText('' if evidence else str(step_no))" in layout


def test_source_owned_recipe_preserves_explicit_version():
    source = (ROOT / 'src/packaging/generic_exe.py').read_text(encoding='utf-8')
    assert "args.version = args.version or custom_recipe['version']" in source
