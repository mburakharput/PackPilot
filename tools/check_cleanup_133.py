"""Exercise the real test/cleanup lifecycle without compiling or installing."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src._paths import ensure_paths
ensure_paths()

from generic_exe import workspace
from path_safety import resolve_existing
from process_tree import run_owned_command


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--report-dir', type=Path, required=True)
    args = parser.parse_args()
    args.report_dir.mkdir(parents=True, exist_ok=True)
    status = {}
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8',
           'QT_QPA_PLATFORM': 'offscreen'}
    with workspace(resolve_existing(tempfile.gettempdir()), status=status) as work:
        print('CHECK_WORKSPACE=' + str(work), flush=True)
        result = run_owned_command([
            sys.executable, str(ROOT / 'tools' / 'run_audit_tests.py'),
            'tests/security/test_pytest_workspace_policy.py', 'tests/packaging/test_packaging_contract.py',
            'tests/integration/test_generic_test_cleanup.py', 'tests/integration/test_transfer_inbox.py',
            '-q', '--tb=short', '--basetemp', str(work / 'project-test-temp'),
            '--pilotage-disposable-tests', '--junitxml', str(args.report_dir / 'testler.xml'),
        ], cwd=ROOT, env=env, timeout=180, check=False)
    complete = status.get('status') == 'completed' and not work.exists()
    print('CHECK_RESULT=' + ('passed' if result.returncode == 0 and complete else 'failed'), flush=True)
    return result.returncode or (0 if complete else 2)


if __name__ == '__main__':
    raise SystemExit(main())
