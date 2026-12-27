import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest
import workflow


def test_every_supported_auto_package_has_explicit_test_gate(tmp_path):
    from catalog import SELF_APP, VERIFIED_BUILD
    for app in VERIFIED_BUILD:
        local = {'local_source': tmp_path / 'original', 'local_entrypoint': tmp_path / 'original/main.py',
                 'output': tmp_path / 'output'} if app == SELF_APP else {}
        stages = workflow.commands(app, tmp_path, **local)
        titles = [title for title, _ in stages]
        assert titles.index('Uygulama testlerini çalıştır') < titles.index('Yerel test paketini oluştur')


def _self_source(tmp_path, monkeypatch):
    from catalog import SELF_APP
    import local_source_prepare
    source = tmp_path / 'original'
    source.mkdir()
    entry = source / 'main.py'
    entry.write_text('print("safe test")', encoding='utf-8')
    monkeypatch.setattr(local_source_prepare, 'verify_prepared_project',
                        lambda *_args: {'source_sha256': 'a' * 64,
                                        'commit_verified': False})
    return {'app': SELF_APP, 'local_source': source, 'local_entrypoint': entry,
            'output': tmp_path / 'output'}


def test_failed_test_prevents_build_sign_and_readiness(tmp_path, monkeypatch):
    kwargs = _self_source(tmp_path, monkeypatch)
    calls, messages = [], []
    def runner(command, **kwargs):
        calls.append(command)
        code = 9 if Path(command[1]).name == 'profile_test_cli.py' else 0
        return SimpleNamespace(returncode=code, stdout='', stderr='')
    assert workflow.execute(kwargs.pop('app'), tmp_path / 'checkout',
                            runner=runner, emit=messages.append, **kwargs) == 9
    assert not any('--package' in c for c in calls)
    assert not any(m.startswith('AUTO_RELEASE_READINESS=') for m in messages)


def test_cooperative_cancel_stops_before_next_stage(tmp_path, monkeypatch):
    kwargs = _self_source(tmp_path, monkeypatch)
    calls = []
    def runner(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    assert workflow.execute(kwargs.pop('app'), tmp_path / 'checkout', runner=runner,
        emit=lambda _: None, cancelled=lambda: bool(calls), **kwargs) == 130
    assert len(calls) == 1


def test_workflow_worker_requests_marker_without_killing_process(tmp_path):
    pytest.importorskip('PySide6')
    from main import PackageWorker
    worker = PackageWorker(['unused'])
    worker.cancel_file = tmp_path / 'cancel-marker'
    worker._process = SimpleNamespace(poll=lambda: pytest.fail('workflow process polled'))
    worker.request_cancel()
    assert worker.cancel_file.exists()


def test_cleanup_refuses_private_key_and_preserves_neighbors(tmp_path):
    root = tmp_path / 'owned'
    root.mkdir()
    owner = workflow._create_workspace_owner(root, 'izrota')
    (root / 'key.pem').write_text('PRIVATE KEY')
    neighbor = tmp_path / 'personal.txt'
    neighbor.write_text('keep')
    with pytest.raises(ValueError, match='Anahtar'):
        workflow._cleanup_owned_workspace(root, owner)
    assert (root / 'key.pem').exists() and neighbor.read_text() == 'keep'


def test_profile_runner_rejects_empty_recipe(tmp_path, monkeypatch):
    import profile_test_cli
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *_: {'commands': [], 'fingerprints': {}})
    with pytest.raises(ValueError, match='Boş test'):
        profile_test_cli.execute('rundows', tmp_path, '1.0.0')


def test_second_desktop_instance_cannot_recover_active_queue(tmp_path):
    pytest.importorskip('PySide6')
    from instance_lock import acquire
    first = acquire(tmp_path / 'instance.lock')
    try:
        with pytest.raises(RuntimeError, match='zaten açık'):
            acquire(tmp_path / 'instance.lock')
    finally:
        first.unlock()
    second = acquire(tmp_path / 'instance.lock')
    second.unlock()


def test_windows_python_tests_do_not_require_node(tmp_path, monkeypatch):
    import profile_test_cli
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *_: {
        'commands': [[sys.executable, '-m', 'pytest']], 'fingerprints': {}, 'mode': 'pytest'})
    result = profile_test_cli.execute('rundows', tmp_path, '1.0.0', windows=True,
        which=lambda _: None, runner=lambda *a, **kw: SimpleNamespace(returncode=0, stdout='', stderr=''))
    assert result['command_count'] == 1


def test_history_rejects_link_before_resolving(tmp_path, monkeypatch):
    import operation_history
    target = tmp_path / 'artifact.exe'
    target.write_bytes(b'data')
    original = Path.is_symlink
    monkeypatch.setattr(Path, 'is_symlink', lambda p: p == target or original(p))
    with pytest.raises(ValueError, match='bağlantı'):
        operation_history._regular_path(target)


def test_live_pages_settings_and_busy_controls(tmp_path, monkeypatch):
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    import main
    from PySide6.QtWidgets import QApplication, QPushButton
    monkeypatch.setattr(main, 'CONFIG_PATH', tmp_path / 'settings.json')
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path))
    import operation_queue_dialog
    monkeypatch.setattr(operation_queue_dialog, 'QUEUE_FILE', tmp_path / 'queue.json')
    monkeypatch.setattr(main, 'connection_status', lambda: {'connected': False, 'message': 'offline'})
    import release_center_panel
    monkeypatch.setattr(release_center_panel.ReleaseCenterPanel,
                        '_refresh_github_repositories', lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = main.MainWindow()
    window._set_usage_mode('manual', persist=False)
    # Selecting a stage is permitted; moving forward without source approval
    # must not bypass the current Expert Mode evidence gate.
    window._navigation_activate_primary('manual')
    window._navigation_activate_route('expert-source')
    assert window._navigation_current == ('manual', 'expert-source')
    current_page = window.stage_stack.currentWidget()
    window._navigation_activate_route('expert-test')
    assert window._navigation_current == ('manual', 'expert-source')
    assert window.stage_stack.currentWidget() is current_page
    window.settings_button.click()
    assert window.stage_stack.currentWidget() is not None
    window.config['usage_mode'] = 'manual'
    window._save_config()
    assert json.loads(main.CONFIG_PATH.read_text(encoding='utf-8'))['usage_mode'] == 'manual'
    window._set_usage_mode('automatic', persist=False)
    assert window.stage_stack.currentIndex() == window.home_page_index
    window.candidate_sign_button.setEnabled(False)
    window._set_operation_controls(False)
    navigation = set(window.primary_nav_buttons.values()) | {window.compact_navigation_button, window.settings_button, window.theme_toggle, window.github_status_button, window.tools_check_button}
    for button in window.findChildren(QPushButton):
        if button not in navigation and not button.property('navigationOnly') and button.text() != '← Ana Sayfaya dön' and button not in (window.cancel_button, window.pause_button, window.detail_log_toggle, window.log_copy, window.log_clear, window.log_toggle):
            assert not button.isEnabled(), button.text()
    window._set_operation_controls(True)
    assert not window.candidate_sign_button.isEnabled()
    assert window.app_choice.isEnabled()
    for button in window.findChildren(QPushButton):
        menu = button.menu()
        if menu is not None:
            assert menu.actions(), button.text()
        elif button.property('navigationAvailable') is False:
            assert not button.isEnabled(), button.text()
        else:
            assert button.receivers('2clicked(bool)') or button.receivers('2toggled(bool)'), button.text()
    window.close()
    window.deleteLater()
    app.processEvents()
