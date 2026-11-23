"""Read-only Windows binary update readiness cannot grant install rights."""
import subprocess
import sys
from pathlib import Path
import pytest
from windows_binary_patch_preflight import classify_observations, observe_known_process_exit

ROOT = Path(__file__).resolve().parents[1]
GOOD = {'status': 'no-lock-owner-reported', 'processes': []}


def test_only_verified_exited_process_with_explicit_unlocked_files_passes():
    result = classify_observations(process_identity_verified=True, process_exited=True,
                                   lock_reports=[GOOD, GOOD])
    assert result == {'ready': True, 'reason': 'read-only-preflight-passed'}


@pytest.mark.parametrize('identity,exited,locks', [
    (False, True, [GOOD]),
    (None, True, [GOOD]),
    (True, False, [GOOD]),
    (True, None, [GOOD]),
    (True, True, []),
    (True, True, [{'status': 'not-determined', 'processes': []}]),
    (True, True, [{'status': 'unavailable', 'processes': []}]),
    (True, True, [{'status': 'observed', 'processes': [{'pid': 9}]}]),
    (True, True, [{'status': 'no-lock-owner-reported', 'processes': [9]}]),
    (True, True, [GOOD, {'status': 'not-determined', 'processes': []}]),
])
def test_unverified_or_unknown_observations_block(identity, exited, locks):
    assert classify_observations(process_identity_verified=identity,
                                process_exited=exited, lock_reports=locks)['ready'] is False


def test_non_windows_process_observation_rejected():
    if sys.platform == 'win32':
        pytest.skip('Windows-specific live process test requires a controlled PackPilot fixture')
    with pytest.raises(OSError, match='Windows'):
        observe_known_process_exit(42, '/tmp/PackPilot.exe')


def test_cli_does_not_allow_install_switch():
    result = subprocess.run([sys.executable, str(ROOT / 'tools/check_windows_binary_patch_r390.py'), '--install'],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode != 0
    assert 'unrecognized arguments' in result.stderr or 'required' in result.stderr
