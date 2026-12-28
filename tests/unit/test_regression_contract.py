"""r305: source/revision identity, no legacy privilege escalation, safe Qt smoke."""
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_semantic_app_version_is_separate_from_development_revision():
    from packpilot_package import check_identity
    version = (ROOT / 'metadata' / 'VERSION.txt').read_text(encoding='utf-8').strip()
    info = json.loads((ROOT / 'metadata' / 'PACKAGE_INFO.json').read_text(encoding='utf-8'))
    assert tuple(int(p) for p in version.split('.')) >= (1, 3, 29)
    assert info['version'] == info['application_version'] == version
    assert info['source_patch_revision'].startswith(info['development_revision'])
    assert check_identity(version, info, version) is None


def test_legacy_route_does_not_use_registered_projects_as_build_permission(registered_test_apps, tmp_path):
    from workflow import commands
    with pytest.raises(ValueError, match='eski iş akışında çalıştırılamaz'):
        commands('rundows', tmp_path, package=True)


def test_schema1_installer_receipt_cannot_grant_registered_app_build(tmp_path):
    from build_receipt import receipt, ReceiptError
    artifact = tmp_path / 'RunDows-1.2.3-Setup-x64.exe'
    from tests.fixtures.pe_structure_fixture import structured_pe
    data = bytearray(structured_pe())
    artifact.write_bytes(data)
    with pytest.raises(ReceiptError, match='schema=2'):
        receipt(artifact, 'rundows', '1.2.3', kind='windows')


def test_smoke_avoids_github_worker_and_checks_qt_close_blockers():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    smoke = source[source.index('def _frozen_smoke_test():'):]
    assert "patch.object(MainWindow, '_github_check', lambda self: None)" in smoke
    assert "patch.object(RecoveryPanel, '_queue_metadata_warmup', lambda self: None)" in smoke
    assert 'active_close_blockers(window)' in smoke
    assert 'while not window.close():' in smoke
    assert 'time.monotonic() >= deadline' in smoke
