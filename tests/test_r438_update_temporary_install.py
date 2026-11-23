"""Automatic secure update staging and eventual cleanup wiring."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]

def test_no_directory_picker_or_arbitrary_download_location():
    panel = (ROOT / 'app_update_panel.py').read_text(encoding='utf-8')
    assert 'QFileDialog.getExistingDirectory' not in panel
    assert "Path(tempfile.gettempdir()) / 'PackPilot-Updates'" in panel
    assert "self._start('download', Path(tempfile.gettempdir())" in panel

def test_separate_install_approval_after_verified_download():
    panel = (ROOT / 'app_update_panel.py').read_text(encoding='utf-8')
    assert "self.operation == 'download' and self.staged_directory is not None" in panel
    assert 'QTimer.singleShot(0, self.install)' in panel
    assert 'QMessageBox.question(' in panel
    assert 'approved=True' in panel
    assert 'launch_managed_setup(' in panel

def test_cleanup_waits_for_success_and_rechecks_download():
    source = (ROOT / 'secure_update.py').read_text(encoding='utf-8')
    fn = source.split('def launch_managed_setup(', 1)[1]
    assert 'verify_staged(policy_path, current_version, directory)' in fn
    assert 'verify_windows_pe(artifact)' in fn
    assert 'locked_artifact(artifact)' in fn
    assert "directory.parent != temp_root" in fn
    assert 'Get-FileHash -LiteralPath $exe -Algorithm SHA256' in fn
    assert 'Start-Process -FilePath $exe' in fn
    assert 'if ($setup.ExitCode -eq 0)' in fn
    assert 'Remove-Item -LiteralPath $stage' in fn
    assert 'Remove-Item -LiteralPath $stage' not in fn.split('if ($setup.ExitCode -eq 0)', 1)[0]

def test_sources_parse():
    for name in ('secure_update.py', 'app_update_panel.py', 'main.py'):
        ast.parse((ROOT / name).read_text(encoding='utf-8'))
