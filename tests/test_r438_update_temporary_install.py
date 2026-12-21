"""Automatic secure update staging and eventual cleanup wiring."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]

def test_no_directory_picker_or_arbitrary_download_location():
    panel = (ROOT / 'src/ui/app_update_panel.py').read_text(encoding='utf-8')
    assert 'QFileDialog.getExistingDirectory' not in panel
    assert "Path(tempfile.gettempdir()) / 'PackPilot-Updates'" in panel
    assert "self._start('download', Path(tempfile.gettempdir())" in panel

def test_separate_install_approval_after_verified_download(monkeypatch, tmp_path):
    from unittest.mock import Mock
    import app_update_panel as ui

    monkeypatch.setattr(ui.sys, 'frozen', True, raising=False)
    timer = Mock()
    monkeypatch.setattr(ui, 'QTimer', timer)
    view = Mock(operation='download', candidate={'manifest': {}}, pending_install=None,
                staged_directory=None, delta_candidate=None)
    stage = tmp_path / 'pilotage-update-example'
    ui.AppUpdatePanel._completed(view, stage, '')
    ui.AppUpdatePanel._finished(view)
    assert view.staged_directory == stage
    view.install_button.setEnabled.assert_called_once_with(True)
    view.download_button.setEnabled.assert_called_once_with(False)
    view.install.assert_not_called()
    timer.singleShot.assert_not_called()
    panel = (ROOT / 'src/ui/app_update_panel.py').read_text(encoding='utf-8')
    assert 'QMessageBox.question(' in panel
    assert 'approved=True' in panel
    assert 'launch_managed_setup(' in panel

def test_cleanup_waits_for_success_and_rechecks_download():
    source = (ROOT / 'src/publishing/secure_update.py').read_text(encoding='utf-8')
    fn = source.split('def launch_managed_setup(', 1)[1]
    assert 'verify_staged(policy_path, current_version, directory)' in fn
    assert 'verify_windows_pe(artifact)' in fn
    assert 'locked_artifact(artifact)' in fn
    assert "directory.parent != temp_root" in fn
    assert 'Get-FileHash -LiteralPath $exe -Algorithm SHA256' in fn
    assert 'Start-Process -FilePath $exe' in fn
    assert 'if ($setup.ExitCode -eq 0)' in fn
    before, after = fn.split('if ($setup.ExitCode -eq 0)', 1)
    assert '[IO.File]::Delete' not in before
    assert '[IO.Directory]::Delete($stage, $false)' in after
    assert '[IO.File]::Delete($path)' in after
    assert 'cwd=str(temp_root)' in fn

def test_sources_parse():
    for name in ('src/publishing/secure_update.py', 'src/ui/app_update_panel.py', 'main.py'):
        ast.parse((ROOT / name).read_text(encoding='utf-8'))
