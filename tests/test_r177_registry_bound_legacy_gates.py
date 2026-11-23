"""Prevent application slugs from granting legacy build or receipt authority."""
import pytest
import release_flow
import queue_local_runner
from build_receipt import ReceiptError, receipt, verify_extension_zip


def test_registry_type_not_slug(monkeypatch):
    monkeypatch.setattr('project_registry.load', lambda _: [
        {'id': 'rundows', 'kind': 'extension', 'enabled': True},
        {'id': 'new-desktop', 'kind': 'windows', 'enabled': True},
    ])
    assert release_flow.kind_for('rundows') == 'extension'
    assert release_flow.kind_for('new-desktop') == 'windows'
    with pytest.raises(ValueError, match='Uygulamalarım'):
        release_flow.kind_for('mizansen')


def test_disabled_project_never_gets_kind(monkeypatch):
    monkeypatch.setattr('project_registry.load', lambda _: [
        {'id': 'disabled-project', 'kind': 'windows', 'enabled': False},
    ])
    with pytest.raises(ValueError):
        release_flow.kind_for('disabled-project')


def test_legacy_queue_must_not_run_registered_app(monkeypatch):
    # A slug alone is never an execution grant; use the actual empty registry.
    monkeypatch.setattr(queue_local_runner, '_registered_project', lambda app: None)
    called = []
    with pytest.raises(ValueError, match='etkin kayıt bulunamadı'):
        queue_local_runner.local_callback(
            {'id': 'test', 'app': 'new-desktop', 'operation': 'local-test-package'},
            'source-check-and-local-package',
            runner=lambda *args, **kwargs: called.append(args))
    assert called == []


def test_legacy_receipt_never_authorizes_new_project(monkeypatch, tmp_path):
    monkeypatch.setattr('project_registry.load', lambda _: [
        {'id': 'new-desktop', 'kind': 'windows', 'enabled': True},
    ])
    artifact = tmp_path / 'new-desktop.exe'
    artifact.write_bytes(b'not a real PE')
    with pytest.raises(ReceiptError, match='schema=2'):
        receipt(artifact, 'new-desktop', '1.0.0', kind='windows')
