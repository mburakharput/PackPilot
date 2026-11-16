import json
import stat
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest
from draft_source_selection import describe, choose


@pytest.fixture
def project(tmp_path):
    source = tmp_path / 'project'
    source.mkdir()
    (source / 'requirements.txt').write_text('')
    (source / 'main.py').write_text('print("source")')
    return source


def archive_project(source, target, prefix='delivery/project/'):
    with ZipFile(target, 'w') as archive:
        for file in source.rglob('*'):
            if file.is_file():
                archive.write(file, prefix + file.relative_to(source).as_posix())
    return target


def test_folder_zip_and_explicit_file_share_entry_choice(project, tmp_path):
    archive = archive_project(project, tmp_path / 'project.zip')
    for selected in (project, archive, project / 'main.py'):
        info = describe(selected)
        assert choose(info) == 'main.py'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['project', 'project.zip']


def test_wrapped_folder_and_zip_agree_with_worker_root(project, tmp_path):
    wrapper = tmp_path / 'wrapper'
    wrapper.mkdir()
    project.rename(wrapper / 'project')
    info = describe(wrapper)
    assert Path(info['source']) == wrapper / 'project'
    assert choose(info) == 'main.py'


def test_ambiguous_entry_requires_selection_and_explicit_file_is_preserved(project, tmp_path):
    (project / 'app.py').write_text('print("second")')
    archive = archive_project(project, tmp_path / 'project.zip')
    for selected in (project, archive):
        info = describe(selected)
        with pytest.raises(ValueError, match='açık seçim'):
            choose(info)
        assert choose(info, 'app.py') == 'app.py'
    assert choose(describe(project / 'app.py')) == 'app.py'


@pytest.mark.parametrize('entry', ['../outside.py', '/absolute.py', 'C:/run.py',
                                  'src\\main.py', 'src/../main.py', './main.py'])
def test_explicit_entry_cannot_escape(project, entry):
    with pytest.raises(ValueError):
        choose(describe(project), entry)


@pytest.mark.parametrize('names', [
    ['../outside.py'], ['C:/run.py'], ['CON.py'], ['a/main.py', 'A/app.py'],
    ['main.py', 'main.py'], ['folder', 'folder/main.py'], ['folder/main.py', 'folder']])
def test_preview_and_extraction_reject_same_unsafe_inventory(tmp_path, names):
    path = tmp_path / 'bad.zip'
    with ZipFile(path, 'w') as archive:
        for name in names:
            archive.writestr(name, 'untrusted')
    from generic_exe import unpack_project
    with pytest.raises(ValueError):
        describe(path)
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(ValueError):
        unpack_project(path, work)
    assert not any((work / 'archive').iterdir())


def test_archive_link_member_is_rejected_without_extracting(tmp_path):
    path = tmp_path / 'link.zip'
    entry = ZipInfo('main.py')
    entry.create_system = 3
    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
    with ZipFile(path, 'w') as archive:
        archive.writestr(entry, '../outside')
    with pytest.raises(ValueError):
        describe(path)


@pytest.mark.parametrize('kind', ['folder', 'zip', 'entry'])
def test_worker_dispatches_local_source_to_existing_candidate_engine(project, tmp_path, monkeypatch, kind):
    import automatic_draft_pipeline as pipeline
    import local_delivery
    import managed_full_draft_pipeline
    calls = []
    monkeypatch.setattr(managed_full_draft_pipeline, 'preflight_signing', lambda *a: None)
    def candidate(jobs, app, version, source, entry):
        calls.append((source, entry.relative_to(source).as_posix()))
        assert (source / 'main.py').read_text() == 'print("source")'
        return Path(jobs) / 'job-dispatch-fixture'
    monkeypatch.setattr(local_delivery, 'prepare', candidate)
    monkeypatch.setattr(pipeline, 'continue_draft', lambda *a, **k: {'dispatch_only': True})
    source = (archive_project(project, tmp_path / 'project.zip') if kind == 'zip'
              else project / 'main.py' if kind == 'entry' else project)
    result = pipeline.prepare(tmp_path / 'Jobs', 'rundows', '1.2.3', 'config', 'trusted',
                              source=source, authorized=True)
    assert result == {'dispatch_only': True} and len(calls) == 1
    assert calls[0][1] == 'main.py'
    if kind == 'zip':
        assert not calls[0][0].exists()  # Owned unpack workspace is cleaned.
    assert (project / 'main.py').read_text() == 'print("source")'


def test_worker_rechecks_changed_archive_before_candidate(project, tmp_path, monkeypatch):
    import automatic_draft_pipeline as pipeline
    import managed_full_draft_pipeline
    import local_delivery
    archive = archive_project(project, tmp_path / 'source.zip')
    assert choose(describe(archive)) == 'main.py'
    with ZipFile(archive, 'w') as z:
        z.writestr('../outside.py', 'changed')
    monkeypatch.setattr(managed_full_draft_pipeline, 'preflight_signing', lambda *a: None)
    monkeypatch.setattr(local_delivery, 'prepare', lambda *a: pytest.fail('unsafe source ran'))
    with pytest.raises(ValueError):
        pipeline.prepare(tmp_path / 'Jobs', 'rundows', '1.2.3', 'config', 'trusted',
                         source=archive, entrypoint='main.py', authorized=True)


@pytest.fixture
def window(tmp_path, monkeypatch):
    import main
    import release_center_panel
    from PySide6.QtWidgets import QApplication
    from catalog import APPLICATIONS
    monkeypatch.setattr(main, 'CONFIG_PATH', tmp_path / 'settings.json')
    monkeypatch.setattr('output_paths.desktop_path', lambda: tmp_path)
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {
        'saved_project_profiles': list(APPLICATIONS.values()), 'window_layout': 'wide'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda self: None)
    monkeypatch.setattr(release_center_panel.RepositoryListWorker, 'run',
                        lambda self: self.completed.emit([], ''))
    app = QApplication.instance() or QApplication([])
    from PySide6.QtGui import QFontDatabase, QFont
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
    app.setFont(QFont('Segoe UI', 9))
    widget = main.MainWindow()
    widget.show()
    widget.app_choice.setCurrentText('RunDows')
    widget._set_source_mode('computer')
    widget.version.setText('1.2.3')
    app.processEvents()
    yield widget
    widget.close()
    app.processEvents()


@pytest.mark.parametrize('kind', ['folder', 'zip'])
def test_gui_launches_same_pipeline_with_explicit_source(window, project, tmp_path, monkeypatch, kind, qtbot):
    import main
    (project / 'pilotage-package.json').write_text(json.dumps({
        'name': 'Fixture', 'version': '1.2.3', 'owner': 'sample-owner',
    }), encoding='utf-8')
    path = archive_project(project, tmp_path / 'project.zip') if kind == 'zip' else project
    if kind == 'folder':
        monkeypatch.setattr(main.QFileDialog, 'getExistingDirectory', lambda *a: str(path))
        window._choose_local_folder()
    else:
        monkeypatch.setattr(main.QFileDialog, 'exec', lambda self: main.QDialog.Accepted)
        monkeypatch.setattr(main.QFileDialog, 'selectedFiles', lambda self: [str(path)])
        window.automatic_source_browse.click()
    calls = []
    monkeypatch.setattr(window, '_launch', lambda command, *a, **k: calls.append(command))
    window._automatic_build()
    qtbot.waitUntil(lambda: bool(calls), timeout=8000)
    assert len(calls) == 1
    command = calls[0]
    assert Path(command[1]).name == 'generic_exe.py'
    assert command[command.index('--source') + 1] == str(path)
    assert '--test-only' in command and '--preflight-build' in command


def test_gui_cancel_ambiguous_entry_starts_no_work(window, project, monkeypatch):
    import main
    (project / 'app.py').write_text('print("second")')
    window._local_source_entries['rundows'] = str(project)
    window._local_source_folders['rundows'] = str(project)
    monkeypatch.setattr(main.QInputDialog, 'getItem', lambda *a: ('app.py', False))
    monkeypatch.setattr(window, '_launch', lambda *a, **k: pytest.fail('cancelled source ran'))
    window._prepare_full_draft()


def test_gui_ambiguous_choice_reaches_same_worker_and_draft_approval_remains_required(window, project, monkeypatch):
    import main
    import signing_manager
    (project / 'app.py').write_text('print("second")')
    window._local_source_entries['rundows'] = str(project)
    window._local_source_folders['rundows'] = str(project)
    monkeypatch.setattr(main.QInputDialog, 'getItem', lambda *a: ('app.py', True))
    # Selecting a new source may clear the previously displayed version hint.
    # Explicit user version is supplied after the new source was selected.
    window.version.setText('1.2.3')
    monkeypatch.setattr(signing_manager, 'key_status', lambda *a: {'fingerprint': 'fixture'})
    monkeypatch.setattr(window, '_release_public_key', lambda: 'trusted.pem')
    launches = []
    monkeypatch.setattr(window, '_launch', lambda command, *a, **k: launches.append(command))
    monkeypatch.setattr(main.QMessageBox, 'question', lambda *a: main.QMessageBox.No)
    window._prepare_full_draft()
    assert launches == []
    monkeypatch.setattr(main.QMessageBox, 'question', lambda *a: main.QMessageBox.Yes)
    window._prepare_full_draft()
    assert len(launches) == 1
    command = launches[0]
    assert command[command.index('--entrypoint') + 1] == 'app.py'


@pytest.mark.parametrize('width,height', [(800, 600), (1280, 850)])
def test_local_source_choices_render(window, width, height, tmp_path):
    from PySide6.QtWidgets import QApplication
    window.resize(width, height)
    window._set_usage_mode('automatic', persist=False)
    QApplication.processEvents()
    assert window.automatic_source_browse.isVisible()
    assert window.automatic_source_path.isVisible()
    assert window.automatic_source_path.acceptDrops()
    assert not hasattr(window, 'automatic_folder_browse')
    target = tmp_path / f'gui-1.3.20-source-{width}.png'
    assert window.grab().save(str(target))


def test_busy_folder_button_is_disabled_and_direct_call_is_safe(window, monkeypatch):
    from types import SimpleNamespace
    import main
    marker = SimpleNamespace(isRunning=lambda: False)
    window.thread = marker
    monkeypatch.setattr(main.QFileDialog, 'getExistingDirectory', lambda *a: pytest.fail('busy dialog'))
    try:
        window._set_operation_controls(False)
        assert not window.automatic_source_browse.isEnabled()
        window._choose_local_folder()
    finally:
        window.thread = None
        window._set_operation_controls(True)
