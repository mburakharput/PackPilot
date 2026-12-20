"""Report missing Windows link privileges as unsupported capability, not success."""
import os
from pathlib import Path
import pytest


@pytest.fixture(autouse=True)
def isolated_regression_network(monkeypatch):
    """Test Center defaults cannot use real remote services or publisher sessions."""
    if os.environ.get('PACKPILOT_OFFLINE_TESTS') != '1':
        return
    import socket
    original = socket.socket.connect
    def connect(sock, address):
        if isinstance(address, tuple) and address[0] not in ('127.0.0.1', '::1', 'localhost'):
            raise OSError('Test Merkezi: canlı ağ erişimi kapalı; sahte bağımlılık kullanın.')
        return original(sock, address)
    monkeypatch.setattr(socket.socket, 'connect', connect)


@pytest.fixture(autouse=True)
def windows_symlink_capability(request, tmp_path):
    needs_link = ('symlink' in request.node.name or request.node.name in {
        'test_package_scan_rejects_link', 'test_unsafe_source_link_denied',
        'test_empty_output_and_links_are_rejected', 'test_python_link_is_rejected'})
    if os.name != 'nt' or not needs_link:
        return
    target = tmp_path / '.symlink-capability-target'
    link = tmp_path / '.symlink-capability-link'
    target.write_bytes(b'probe')
    try:
        link.symlink_to(target)
    except OSError as exc:
        if getattr(exc, 'winerror', None) == 1314:
            pytest.skip('Windows symbolic-link privilege is unavailable; run this security test with link support')
        raise
    finally:
        link.unlink(missing_ok=True)
        target.unlink(missing_ok=True)


@pytest.fixture
def registered_test_apps(tmp_path_factory, monkeypatch):
    """Real isolated user registry for legacy multi-app security regression cases.

    Only opted-in tests see these projects; production catalog stays empty and
    authorization checks still require actual validated registration.
    """
    import project_registry
    import github_sync
    import release_flow
    registry = tmp_path_factory.mktemp('registered-test-apps') / 'projects.json'
    monkeypatch.setattr(project_registry, 'registry_path', lambda *args, **kwargs: registry)
    monkeypatch.setattr(github_sync, 'registry_path', lambda *args, **kwargs: registry)
    monkeypatch.setattr(release_flow, 'registry_path', lambda *args, **kwargs: registry)
    # Modules importing registry_path by value must see the same isolated
    # registry as modules resolving it dynamically. Keep this strictly opt-in.
    import sys
    for module_name in ('common_build_adapter', 'common_local_build', 'application_profiles',
                        'workflow', 'release_from_result', 'setup_integration'):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, 'registry_path'):
            monkeypatch.setattr(module, 'registry_path', lambda *args, **kwargs: registry)
    projects = {}
    for app in ('packpilot', 'mizansen', 'rundows', 'izrota', 'kanalizasyon', 'mediasist', 'ogretmen-asistani', 'playlist-studio', 'e-okul-yardimcisi'):
        repository = 'test-owner/' + app
        project_registry.save_project(registry, {
            'id': app, 'name': app, 'repository': repository,
            'kind': 'windows', 'source_type': 'github', 'enabled': True,
        })
        monkeypatch.setitem(github_sync.REPOSITORIES, app, repository)
        projects[app] = repository
    return projects
