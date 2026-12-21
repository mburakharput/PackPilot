"""Run the PackPilot test collection with isolated per-test state."""
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from src._paths import ensure_paths as _ensure_pp_paths
_ensure_pp_paths()
sys.path.insert(0, str(root / "packpilot_core" / "modules"))
# An explicit basetemp inherits the test workspace ACL. Never override os.mkdir
# or grant broad permissions on every directory created by application code.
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

    @pytest.fixture(autouse=True)
    def isolated_queue_state(self, tmp_path, monkeypatch):
        import tempfile
        import stat
        # Resolve every home-scoped preference below a test-owned directory;
        # no test may inspect or mutate the operator's real release settings.
        monkeypatch.setattr(Path, 'home', lambda: tmp_path)
        temporary = tmp_path.parent / ('_system-temp-' + tmp_path.name)
        temporary.mkdir()
        monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
        # Only unlink links this test actually created; never follow their targets.
        original_symlink = os.symlink
        created_links = []
        base = tmp_path.parent.absolute()
        def symlink(source, destination, *args, **kwargs):
            target = Path(os.path.abspath(destination))
            if not target.is_relative_to(base) or kwargs.get('dir_fd') is not None:
                raise ValueError('Test bağlantısı ayrılmış test alanında olmalı')
            result = original_symlink(source, destination, *args, **kwargs)
            info = target.lstat()
            created_links.append((target, info.st_dev, info.st_ino, os.readlink(target)))
            return result
        monkeypatch.setattr(os, 'symlink', symlink)
        # UI creation must not rewrite the user's real persistent queue.
        try:
            import operation_queue_dialog
        except ImportError:
            # A generator fixture MUST yield once, even if optional Qt is
            # unavailable; otherwise unrelated pure-Python tests error.
            yield
            return
        monkeypatch.setattr(operation_queue_dialog, 'QUEUE_FILE', tmp_path / 'ui-queue.json')
        # A real bundled trust policy must not start live network checks in UI tests.
        import app_update_panel
        monkeypatch.setattr(app_update_panel.AppUpdatePanel, 'automatic_check', lambda self: None)
        # Headless tests must explicitly mock expected prompts, not wait forever.
        if os.environ.get('QT_QPA_PLATFORM') == 'offscreen':
            from PySide6.QtWidgets import QFileDialog, QMessageBox
            def unexpected_dialog(parent, title, *args, **kwargs):
                pytest.fail('Beklenmeyen arayüz iletişim kutusu: ' + str(title))
            for name in ('warning', 'information', 'critical', 'question'):
                monkeypatch.setattr(QMessageBox, name, unexpected_dialog)
            def unexpected_file_dialog(*args, **kwargs):
                pytest.fail('Beklenmeyen dosya seçici: test seçimi taklit etmeli')
            for name in ('exec', 'getOpenFileName', 'getExistingDirectory', 'getSaveFileName'):
                monkeypatch.setattr(QFileDialog, name, unexpected_file_dialog)

        original_popen = subprocess.Popen
        def popen(command, *args, **kwargs):
            if isinstance(command, (list, tuple)) and command and Path(str(command[0])).name.lower() in {'git', 'git.exe'}:
                directory = kwargs.get('cwd')
                if '-C' in command:
                    directory = command[command.index('-C') + 1]
                if directory is not None:
                    candidate = Path(os.path.abspath(directory))
                    if candidate.is_relative_to(tmp_path.absolute()) or candidate.is_relative_to(temporary.absolute()):
                        # Only this generated repository, only this child process.
                        command = [command[0], '-c', 'core.longpaths=true',
                                   '-c', 'safe.directory=' + str(candidate), *command[1:]]
            return original_popen(command, *args, **kwargs)
        monkeypatch.setattr(subprocess, 'Popen', popen)
        yield
        from local_source_prepare import _path_has_link_component
        for link, device, inode, destination in reversed(created_links):
            try:
                info = link.lstat()
            except FileNotFoundError:
                continue
            if (stat.S_ISLNK(info.st_mode) and (info.st_dev, info.st_ino) == (device, inode)
                    and os.readlink(link) == destination
                    and not _path_has_link_component(link.parent)):
                link.unlink()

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
    print(f'PACKPILOT_SUITE={profile.lower()}; modules={len(selected) if selected != ["."] else "all"}', flush=True)
# A failed test must stop the run immediately; no more 30-minute sweeps.
# Retain a real nonzero exit code and never produce a successful test receipt.
arguments = list(sys.argv[1:])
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
