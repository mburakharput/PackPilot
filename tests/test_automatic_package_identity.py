"""Automatic Mode consumes the same source and package validation as Expert."""
import json
from zipfile import ZipFile

import pytest

from expert_project_profile import inspect_profile
from tests.test_expert_source_r60 import ICON, populate
from tests.test_r255_unified_card_adapters import SHA, _github


FILES = {
    'release-config.json': json.dumps({'version': '2026.10.28.2'}),
    'windows-build.json': json.dumps({'application': 'MediAsist', 'executable': 'MediAsist.exe'}),
    'requirements.txt': 'PySide6',
    'app.py': '',
    'packaging/setup.iss': '[Setup]\nAppName=MediAsist\nAppPublisher=mburakharput\n',
    'paketleme/MediAsist-Setup.iss': '#include "..\\packaging\\setup.iss"\n',
    'assets/app.png': ICON,
}


def test_github_fetches_setup_when_only_publisher_is_missing(tmp_path, monkeypatch):
    root = tmp_path / 'source'
    populate(root, FILES)
    archive_path = tmp_path / 'source.zip'
    with ZipFile(archive_path, 'w') as archive:
        for path, data in FILES.items():
            archive.writestr(path, data)
    calls = _github(monkeypatch, FILES)
    github = inspect_profile('test/product', mode='github', include_icon=True)
    assert github['_commit'] == SHA
    assert any(f'/contents/packaging/setup.iss?ref={SHA}' in call for call in calls)
    for source in (root, archive_path):
        expert = inspect_profile(str(source))
        for field in ('name', 'version', 'publisher'):
            assert github[field] == expert[field]
    assert github['publisher'] == 'mburakharput'


@pytest.mark.parametrize('known_publisher', [True, False])
def test_automatic_package_validation_and_retry(tmp_path, monkeypatch, known_publisher):
    from PySide6.QtWidgets import QApplication, QMessageBox
    import main
    from automatic_workflow_state import new_automatic_plan

    app = QApplication.instance() or QApplication([])
    files = dict(FILES)
    if not known_publisher:
        files['packaging/setup.iss'] = '[Setup]\nAppName=MediAsist\n'
    _github(monkeypatch, files)
    profile = inspect_profile('test/product', mode='github', include_icon=True)
    monkeypatch.setattr('source_inspection_worker.start_source_inspection', lambda **kwargs: True)
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {'usage_mode': 'automatic'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda self: None)
    output = tmp_path / 'packages'
    output.mkdir()
    monkeypatch.setattr('output_paths.configured_output_root', lambda **kwargs: output)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *a, **k: pytest.fail(str(a[1:])))
    window = main.MainWindow()
    try:
        context = ('', 'github', 'test/product')
        monkeypatch.setattr(window, '_expert_profile_context', lambda: context)
        monkeypatch.setattr(window, '_remember_automatic_build', lambda pending: None)
        monkeypatch.setattr(window, '_expert_execution_ready', lambda: True)
        calls = []
        monkeypatch.setattr(window, '_run_expert_action',
                            lambda action: calls.append((action, window._automatic_stages['phase'])))
        window._expert_profile_key = context
        window._expert_source_pending = False
        window._expert_source_error = False
        window._source_component_required = False
        window._expert_source_commit = SHA
        window._expert_source_detected_profile = profile
        for key, field in window.expert_profile_inputs.items():
            field.setText(profile.get(key, ''))
        window._automatic_stages = new_automatic_plan(
            context, release=True, target_version='10.29.1')
        window._automatic_source_ready(context)
        if not known_publisher:
            assert calls == []
            assert not window._expert_package_customization_verified
            assert window._automatic_stages['phase'] == 'source'
            assert not window.automatic_package_correction.isHidden()
            assert window.automatic_package_identity_inputs['name'].isHidden()
            assert 'Yayıncı' in window.automatic_package_issue.text()
            window.automatic_version_input.setText('10.29.1')
            window.automatic_package_identity_inputs['publisher'].setText('mburakharput')
            # A draft identity from another commit must not contaminate this job.
            window._expert_source_commit = 'b' * 40
            window.automatic_package_continue.click()
            assert calls == []
            assert not window.automatic_package_identity_inputs['publisher'].text()
            window.automatic_package_identity_inputs['publisher'].setText('mburakharput')
            window.automatic_package_continue.click()
        window.automatic_package_continue.click()
        assert calls == [('test', 'test')]
        assert window.automatic_package_correction.isHidden()
        approved_context, values = window._expert_package_customization_verified
        assert approved_context == context
        assert values['name'] == 'MediAsist'
        assert values['publisher'] == 'mburakharput'
        assert values['version'] == '10.29.1'
        assert window._expert_package_approval_commit == window._expert_source_commit
    finally:
        window._automatic_stages = None
        window.close()
        app.processEvents()


@pytest.mark.parametrize('layout', ['compact', 'wide'])
@pytest.mark.parametrize('theme', [0, 1], ids=['dark', 'light'])
def test_automatic_correction_layout_and_resume(tmp_path, monkeypatch, layout, theme):
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    from automatic_workflow_state import new_automatic_plan
    from package_customization_panel import _app_id
    import main
    import output_paths

    app = QApplication.instance() or QApplication([])
    source = tmp_path / 'source'
    source.mkdir()
    files = dict(FILES, **{'packaging/setup.iss': '[Setup]\nAppName=MediAsist\n'})
    populate(source, files)
    profile = inspect_profile(str(source))
    output = tmp_path / 'output'
    output.mkdir()
    preference = tmp_path / 'build-output.json'
    missing_output = tmp_path / 'deleted'
    if layout == 'compact':
        preference.write_text(json.dumps({'schema': 1, 'directory': str(missing_output)}))
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', preference)
    monkeypatch.setattr('source_inspection_worker.start_source_inspection', lambda **kwargs: True)
    monkeypatch.setattr(main.MainWindow, '_load_config',
                        lambda self: {'usage_mode': 'automatic', 'window_layout': layout})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda self: None)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *a, **k: pytest.fail(str(a[1:])))
    window = main.MainWindow()
    try:
        window.theme.setCurrentIndex(theme)
        window._set_usage_mode('automatic', persist=False)
        window.show()
        app.processEvents()
        context = ('', 'computer', str(source))
        monkeypatch.setattr(window, '_expert_profile_context', lambda: context)
        if layout == 'wide':
            window.config.setdefault('package_profiles', {})[_app_id(window)] = {
                'output': str(missing_output)}
        monkeypatch.setattr(window, '_remember_automatic_build', lambda pending: None)
        monkeypatch.setattr(window, '_expert_execution_ready', lambda: True)
        events = []
        monkeypatch.setattr(window, '_check_expert_source', lambda: events.append('source'))
        monkeypatch.setattr(window, '_append_detailed_log', lambda message: events.append(message))
        monkeypatch.setattr(window, '_run_expert_action', lambda action: events.append(action))
        window._expert_profile_key = context
        window._expert_source_pending = False
        window._expert_source_error = False
        window._source_component_required = False
        window._expert_source_commit = ''
        window._expert_source_detected_profile = profile
        for key, field in window.expert_profile_inputs.items():
            field.setText(profile.get(key, ''))
        plan = new_automatic_plan(context, release=True, target_version='10.29.1', setup=True)
        window._automatic_stages = plan
        window._automatic_source_ready(context)
        app.processEvents()

        panel = window.automatic_package_correction
        publisher = window.automatic_package_identity_inputs['publisher']
        output_field = window.automatic_package_output
        proceed = window.automatic_package_continue
        assert window.width() == (900 if layout == 'compact' else 1280)
        assert window.theme.currentIndex() == theme
        assert panel.isVisible()
        for widget in (publisher, output_field, proceed, window.automatic_package_output_browse):
            assert widget.isVisible() and widget.isEnabled()
            assert panel.rect().contains(widget.geometry().translated(
                widget.parentWidget().mapTo(panel, widget.parentWidget().rect().topLeft())))
        publisher.setText('Eski yayıncı')
        output_field.setText(str(source))  # Existing but inside the source.
        proceed.click()
        assert window._automatic_stages is plan and plan['phase'] == 'source'
        assert 'dışında' in window.automatic_package_issue.text()
        assert publisher.text() == 'Eski yayıncı'
        assert events == []

        (source / 'app.py').write_text('# Same folder, new content')
        proceed.click()
        assert events[-1] == 'source' and 'değişti' in events[-2]
        assert publisher.text() == ''
        window._automatic_source_ready(context)  # Completion of the new inspection.
        assert plan['phase'] == 'source' and publisher.text() == ''

        monkeypatch.setattr(QFileDialog, 'getExistingDirectory', lambda *args: str(output))
        window.automatic_package_output_browse.click()
        publisher.setText('Yeni yayıncı')
        proceed.click()
        proceed.click()
        assert events[-1] == 'test' and events.count('test') == 1
        assert 'bekleyen işlem sürdürülüyor' in events[-2]
        assert plan['phase'] == 'test' and plan['release'] and plan['setup']
        assert panel.isHidden()
        if layout == 'compact':
            assert output_paths.configured_output_root() == output
        else:
            assert output_paths.configured_output_root() is None
            assert window.config['output_dirs'][_app_id(window)] == str(output)
        _, values = window._expert_package_customization_verified
        assert values['publisher'] == 'Yeni yayıncı' and values['output'] == str(output)
        assert 'publisher' not in window.config['package_profiles'][_app_id(window)]
        assert 'publisher' not in window._expert_profile_edits.get(context, {})
    finally:
        window._automatic_stages = None
        window.close()
        app.processEvents()


def test_local_fingerprint_checks_contents_and_bounds(tmp_path):
    import os
    from source_discovery_fingerprint import local_fingerprint

    item = tmp_path / 'source.py'
    item.write_bytes(b'abc')
    original_stat = item.stat()
    original = local_fingerprint(tmp_path)
    assert original and original == local_fingerprint(tmp_path)
    item.write_bytes(b'xyz')
    os.utime(item, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    assert local_fingerprint(tmp_path) != original
    assert local_fingerprint(tmp_path, max_bytes=2) is None
    assert local_fingerprint(tmp_path, max_files=0) is None


def test_local_fingerprint_rejects_symlink(tmp_path):
    from source_discovery_fingerprint import local_fingerprint

    original = tmp_path / 'source.py'
    original.write_text('source')
    link = tmp_path / 'other.py'
    link.symlink_to(original)
    assert local_fingerprint(link) is None
    assert local_fingerprint(tmp_path) is None
