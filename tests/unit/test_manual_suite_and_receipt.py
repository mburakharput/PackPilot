"""r290: manual CI trigger and generic test evidence must retain security boundaries."""
from pathlib import Path
from tests.windows.test_windows_test_executor import fixture
from build_receipt import verify_receipt

ROOT = Path(__file__).resolve().parents[2]

def test_manual_suite_has_three_explicit_modes_and_no_automatic_trigger():
    content = (ROOT / '.github/workflows/manual-tests.yml').read_text(encoding='utf-8')
    assert 'workflow_dispatch:' in content
    assert 'default: standard' in content
    assert '          - quick' in content
    assert '          - standard' in content
    assert '          - full' in content
    assert 'tools/run_audit_tests.py --packpilot-suite=${{ inputs.suite }}' in content
    assert not any(line.strip().startswith(('push:', 'pull_request:', 'schedule:', 'workflow_run:'))
                   for line in content.splitlines())

def test_registered_windows_fixture_is_modern_schema_two(tmp_path):
    artifact, signed_candidate, _steps = fixture(tmp_path)
    checked = verify_receipt(artifact, signed_candidate)
    assert checked['schema'] == 2
    assert checked['app'] == 'rundows'
    assert checked['status'] == 'candidate'
    assert checked['published'] is False
