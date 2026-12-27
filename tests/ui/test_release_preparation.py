"""The Setup result exposes the precise next release step."""
from hashlib import sha256
import json

import pytest

from release_from_result import inspect_setup, recent_setup
from release_preparation_dialog import draft_command


def delivered_setup(output, name, url):
    folder = output / 'build-example'
    folder.mkdir(parents=True)
    exe = folder / name
    exe.write_bytes(b'example payload')
    receipts = output / '.pilotage-receipts'
    receipts.mkdir()
    (receipts / 'build-example.json').write_text(json.dumps({
        'schema': 2, 'artifact': name, 'sha256': sha256(exe.read_bytes()).hexdigest(),
        'source_sha256': 'a' * 64, 'version': '1.0.17', 'tests_passed': True,
        'delivery': {'url': url, 'format': 'setup', 'name': name.split('-')[0]},
    }), encoding='utf-8')
    return exe


def test_recent_setup_surfaces_unsupported_updater_before_asking_for_a_job(tmp_path):
    exe = delivered_setup(tmp_path, 'OgretmenAsistani-1.0.17-Setup-x64.exe',
                          'https://github.com/mburakharput/Ogretmen-Asistani')
    selected = recent_setup(tmp_path, 'ogretmen-asistani')
    assert selected['artifact'] == exe and selected['tested']
    assert selected['app'] == 'ogretmen-asistani'
    assert 'güncelleyici sözleşmesi' in selected['problem']
    exe.write_bytes(b'changed')
    with pytest.raises(ValueError, match='eşleşmiyor'):
        inspect_setup(exe)
    assert recent_setup(tmp_path) is None


def test_draft_command_reuses_exact_verified_job(tmp_path, monkeypatch):
    import ready_package_pipeline
    exe = delivered_setup(tmp_path, 'RunDows-1.0.17-Setup-x64.exe',
                          'https://github.com/mburakharput/RunDows')
    selected = inspect_setup(exe)
    assert selected['problem'] == ''
    monkeypatch.setattr(ready_package_pipeline, 'candidate_for_package',
                        lambda *a, **kw: {'job': 'exact-job'})
    command, _ = draft_command(tmp_path, 'settings.json', selected, {'key': 'trusted.pem'})
    assert command[0] == 'ready_package_pipeline.py'
    assert command[-2:] == ['--job', 'exact-job']
    assert '--source' not in command


def test_existing_exe_never_rebuilds_when_job_is_missing(tmp_path, monkeypatch):
    import ready_package_pipeline
    exe = delivered_setup(tmp_path, 'RunDows-1.0.17-Setup-x64.exe',
                          'https://github.com/mburakharput/RunDows')
    selected = inspect_setup(exe)
    def no_job(*args, **kwargs):
        raise ValueError('Eşleşen iş bulunamadı')
    monkeypatch.setattr(ready_package_pipeline, 'candidate_for_package', no_job)
    with pytest.raises(ValueError, match='yeniden derlemez'):
        draft_command(tmp_path, 'settings.json', selected, {'key': 'trusted.pem', 'source': str(tmp_path)})


def test_unsupported_profile_dialog_has_no_upload_button(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QPushButton
    from release_preparation_dialog import ReleasePreparationDialog
    app = QApplication.instance() or QApplication([])
    exe = delivered_setup(tmp_path, 'OgretmenAsistani-1.0.17-Setup-x64.exe',
                          'https://github.com/mburakharput/Ogretmen-Asistani')
    dialog = ReleasePreparationDialog(None, inspect_setup(exe), {},
                                      key_registered=False, draft_verified=False)
    assert len(dialog.findChildren(QPushButton)) == 1
    assert not dialog.fields
def test_expert_release_button_automatically_uses_previous_output(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QDialog, QPushButton
    import main
    import release_preparation_dialog

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'manual'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    exe = delivered_setup(tmp_path, 'OgretmenAsistani-1.0.17-Setup-x64.exe',
                          'https://github.com/mburakharput/Ogretmen-Asistani')
    seen = []
    class InspectDialog:
        def __init__(self, host, package, context, **options):
            seen.append((package, context))
        def exec(self):
            return QDialog.Rejected

    monkeypatch.setattr(release_preparation_dialog, 'ReleasePreparationDialog', InspectDialog)
    from PySide6.QtCore import QTimer
    def reject_unexpected_modal():
        dialog = app.activeModalWidget()
        if isinstance(dialog, QDialog):
            dialog.reject()
    watchdog = QTimer()
    watchdog.timeout.connect(reject_unexpected_modal)
    watchdog.start(1000)
    window = main.MainWindow()
    try:
        window.expert_package_output_folder.setText(str(tmp_path))
        window._open_expert_section('expert-release')
        button = next(b for b in window.stage_stack.currentWidget().findChildren(QPushButton)
                      if b.text() == 'Bu paketle yayına hazırlan')
        button.click()
        assert seen[0][0]['artifact'] == exe
        assert 'güncelleyici sözleşmesi' in seen[0][0]['problem']
        assert seen[0][1]['artifact'] == str(exe)
    finally:
        watchdog.stop()
        window.close()
        app.processEvents()
