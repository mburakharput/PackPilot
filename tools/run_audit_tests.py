"""Run the PackPilot test collection with isolated per-test state."""
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / "packpilot_core" / "modules"))
# An explicit basetemp inherits the test workspace ACL. Never override os.mkdir
# or grant broad permissions on every directory created by application code.
from src._paths import ensure_paths
ensure_paths()
import pytest
from pytest_workspace_policy import disable_current_aliases
disable_current_aliases()
disposable_tests = '--pilotage-disposable-tests' in sys.argv
if disposable_tests:
    sys.argv.remove('--pilotage-disposable-tests')
    # Test fixtures create independent jobs. The parent worker still owns
    # cancellation and must keep its control record for the real operation.
    os.environ.pop('PILOTAGE_CONTROL_FILE', None)
    os.environ.pop('PILOTAGE_CONTROL_TOKEN', None)

class IsolatedUIState:
    def pytest_runtest_setup(self, item):
        # A running pytest test is never killed/restarted to simulate pause.
        # A pause request takes effect before the next test begins.
        file = os.environ.get('PILOTAGE_TEST_CONTROL_FILE')
        token = os.environ.get('PILOTAGE_TEST_CONTROL_TOKEN')
        if file and token:
            from operation_control import Control
            control = Control(file, token)
            if not getattr(self, '_bound_test_source', False):
                control.bind(source=root)
                self._bound_test_source = True
            control.checkpoint('Pytest testi öncesi: ' + item.nodeid[:160])

    def pytest_sessionstart(self, session):
        self.test_owner = None
        if disposable_tests:
            from owned_workspace import register
            self.test_root = session.config._tmp_path_factory.getbasetemp()
            self.test_owner = register(self.test_root)

    def pytest_sessionfinish(self, session, exitstatus):
        if self.test_owner is not None:
            from owned_workspace import cleanup
            try:
                # Explicit disposable test mode: these are synthetic signing
                # fixtures in this freshly registered session, not source keys.
                cleanup(self.test_root, self.test_root.parent, self.test_owner,
                        allow_generated_test_keys=True)
                print('PROJECT_TEST_WORKSPACE_CLEANUP=completed', flush=True)
            except (OSError, ValueError) as exc:
                print('PROJECT_TEST_WORKSPACE_CLEANUP=failed;' + str(exc), flush=True)
                session.exitstatus = 1

# A curated profile shortens routine runs, while "full" remains the complete
# pytest collection.  Unknown profiles and missing files abort before testing.
profile_args = [x for x in sys.argv[1:] if x.startswith('--packpilot-suite=')]
if len(profile_args) > 1:
    raise SystemExit('A single --packpilot-suite is allowed')
if profile_args:
    profile = profile_args[0].split('=', 1)[1]
    sys.argv.remove(profile_args[0])
    from test_suites import targets
    try:
        selected = targets(profile)
    except (ValueError, FileNotFoundError) as error:
        raise SystemExit(str(error)) from error
    if any(a.endswith('.py') or a.startswith('tests/') for a in sys.argv[1:]):
        raise SystemExit('Cannot combine a PackPilot suite with test file targets')
    sys.argv.extend(selected)
    print(f'PACKPILOT_SUITE={profile.lower()}; modules={len(selected) if selected != ["tests"] else "all"}', flush=True)
# A failed test must stop the run immediately; no more 30-minute sweeps.
# Retain a real nonzero exit code and never produce a successful test receipt.
from test_suites import PACKAGE_TARGETS
arguments = [PACKAGE_TARGETS.get(arg, arg) for arg in sys.argv[1:]]
if not any(arg in ('-x', '--exitfirst') or arg.startswith('--maxfail=') for arg in arguments):
    arguments.append('--maxfail=1')
# Keep live counters independent from unit tests that deliberately reset the
# public packaging_test_progress module's test fixtures.
import importlib.util
live_path = root / 'src' / 'packaging' / 'packaging_test_progress.py'
live_spec = importlib.util.spec_from_file_location('packaging_test_progress_live', live_path)
live_progress = importlib.util.module_from_spec(live_spec)
live_spec.loader.exec_module(live_progress)
raise SystemExit(pytest.main(arguments, plugins=[IsolatedUIState(), live_progress]))
