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

class IsolatedUIState:
    @pytest.fixture(autouse=True)
    def isolated_queue_state(self, tmp_path, monkeypatch):
        import tempfile
        temporary = tmp_path.parent / ('_system-temp-' + tmp_path.name)
        temporary.mkdir()
        monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
        # UI creation must not rewrite the user's real persistent queue.
        try:
            import operation_queue_dialog
        except ImportError:
            return
        monkeypatch.setattr(operation_queue_dialog, 'QUEUE_FILE', tmp_path / 'ui-queue.json')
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
                        command = [command[0], '-c', 'safe.directory=' + str(candidate), *command[1:]]
            return original_popen(command, *args, **kwargs)
        monkeypatch.setattr(subprocess, 'Popen', popen)

raise SystemExit(pytest.main(sys.argv[1:], plugins=[IsolatedUIState()]))
