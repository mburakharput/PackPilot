"""Use the existing Windows test ACL workaround only for newly created test dirs."""
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
if os.name == 'nt':
    original = os.mkdir
    def mkdir(path, mode=0o777, *, dir_fd=None):
        original(path, 0o777, dir_fd=dir_fd)
        subprocess.run(['icacls', os.fspath(path), '/grant',
                        os.environ['USERDOMAIN'] + '\\' + os.environ['USERNAME'] + ':(OI)(CI)F', '/Q'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    os.mkdir = mkdir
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

raise SystemExit(pytest.main(sys.argv[1:], plugins=[IsolatedUIState()]))
