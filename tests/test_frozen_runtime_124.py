from pathlib import Path
import os
import pytest
from frozen_cli import adapt_child_command, dispatch_child


def test_frozen_dispatch_rewrites_own_child_script(tmp_path):
    cmd = ['pilotage.exe', str(tmp_path / 'generic_exe.py'), '--source', 'x']
    assert adapt_child_command(cmd, frozen=True, executable='pilotage.exe', root=tmp_path) == [
        'pilotage.exe', '--pilotage-cli', 'generic_exe.py', '--source', 'x']
    assert adapt_child_command(cmd, frozen=False, executable='pilotage.exe', root=tmp_path) == cmd


def test_dispatch_rejects_traversal_and_main(tmp_path):
    for filename in ('../outside.py', 'main.py', '_private.py', 'not-python.txt'):
        with pytest.raises((ValueError, FileNotFoundError)):
            dispatch_child([filename], tmp_path)


def test_generic_pyinstaller_bundles_runtime_and_smoke_checks():
    text = (Path(__file__).resolve().parents[1] / 'packpilot_core/adapters/python_builder.py').read_text('utf-8')
    assert "'--add-data'" in text
    assert "'--pilotage-smoke-test'" in text
    assert 'WINDOWS_RUNTIME_SMOKE_VERIFIED=' in text


def test_frozen_smoke_disables_network_workers_and_drains_qt_deletion(tmp_path):
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, 'main.py', '--pilotage-smoke-test'],
                            cwd=root, env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen',
                                           'USERPROFILE': str(tmp_path), 'HOME': str(tmp_path)},
                            capture_output=True, text=True, timeout=45)
    assert result.returncode == 0, result.stdout + result.stderr
