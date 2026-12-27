import pytest

from approved_setup import read
from package_customization_panel import install_panel


def test_plain_windows_script_uses_version_and_checks_application_exe(tmp_path, monkeypatch):
    from project_windows_payload import build, discover

    script = tmp_path / 'build-windows.ps1'
    script.write_text('param([string]$Version)\n')
    plan = discover(tmp_path)
    monkeypatch.setattr('shutil.which', lambda name: name)
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _path: None)
    checked = []
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information',
                        lambda path, plan, **kwargs: checked.append((path, plan, kwargs)))

    def run(command, cwd, *, env, timeout):
        assert command[-3:] == [str(script), '-Version', '3.0.0']
        assert not env
        dist = cwd / 'dist'
        dist.mkdir()
        (dist / 'Demo.exe').write_bytes(b'payload')

    exe, dist = build(tmp_path, plan, '3.0.0', {}, run=run)
    assert exe == dist / 'Demo.exe'
    assert checked == [(exe, {'version': '3.0.0'}, {'app_executable': True})]


def test_approval_button_writes_settings_for_every_tab(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget

    app = QApplication.instance() or QApplication([])

    class Host(QWidget):
        config = {}
        _expert_source_detected_profile = {
            '_discovered_build_plan': 'PackPilot Setup · build-windows.ps1',
            'app_id': 'gh-mburakharput-packpilot',
        }

        def _expert_profile_context(self):
            return '', 'computer', str(tmp_path)

        def _save_config(self):
            pass

    host = Host()
    host.version = QLineEdit(host)
    host.expert_package_output_folder = QLineEdit(host)
    host._output_destination = lambda _app: tmp_path
    warnings = []
    monkeypatch.delenv('PILOTAGE_BUILD_PYTHON', raising=False)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args: warnings.append(args[-1]))
    monkeypatch.setattr('expert_stage_layout.refresh_context', lambda _host: None)
    layout = QVBoxLayout(host)
    primary = QHBoxLayout()
    layout.addLayout(primary)
    install_panel(host, layout, primary)

    controls = {widget.objectName().removeprefix('packageCustomize_'): widget for widget in host.findChildren(QWidget)
                if widget.objectName().startswith('packageCustomize_')}
    assert controls['setup_name'].text() == ''
    assert 'özgün simgesi' in controls['icon'].placeholderText()
    for key, value in {
        'name': 'Demo', 'publisher': 'Company', 'version': '3.0.0',
    }.items():
        controls[key].setText(value)
    import struct
    assert controls['setup_name'].text() == f'Demo-3.0.0-{struct.calcsize("P") * 8}bit.exe'
    controls['version'].setText('3.1.0')
    assert '3.1.0' in controls['setup_name'].text()
    controls['setup_name'].setText('Ozel.exe')
    controls['version'].setText('3.0.0')
    assert controls['setup_name'].text() == 'Ozel.exe'
    for key, value in {'installation': 'appdata', 'desktop_shortcut': 'yes',
                       'uninstall_data': 'remove', 'compression': 'zip', 'setup_language': 'en'}.items():
        control = controls[key]
        assert isinstance(control, QComboBox)
        control.setCurrentIndex(control.findData(value))

    host.findChild(QPushButton, 'packageCustomizeSave').click()
    assert warnings == []
    _, path, digest = host._expert_approved_setup
    form, _ = read(path, digest)
    assert form == host.package_customization_read()
    assert path.suffix == '.iss'
    path.write_bytes(path.read_bytes() + b'; changed')
    with pytest.raises(ValueError, match='onaydan sonra'):
        read(path, digest)

    host._expert_source_detected_profile = {'_version_editable': False, 'version': '0.4.0-rc1'}
    host.package_customization_refresh()
    warning = host.findChild(QLabel, 'packageCustomizeVersionWarning')
    assert controls['version'].isReadOnly()
    assert controls['version'].text() == '0.4.0-rc1'
    assert not warning.isHidden()
    assert '-Version' in warning.toolTip()

    host._expert_source_detected_profile = {'_version_editable': True, 'version': '0.4.0-rc1'}
    host.package_customization_version_refresh()
    assert not controls['version'].isReadOnly()
    assert warning.isHidden()
