import json
import pytest
from pathlib import Path
from build_receipt import receipt, verify_receipt
from common_artifact_receipt import create, verify
from common_release_layout import layout
from common_updater_compatibility import required_assets
from release_flow import kind_for
from update_manifest import manifest_bytes


def test_source_delivery_stays_default_while_desktop_has_exact_windows_contract(tmp_path):
    assert kind_for('packpilot') == 'source-zip'
    path = tmp_path / 'PackPilot-1.3.22-64bit.exe'
    data = bytearray(256)
    data[:2] = b'MZ'
    data[60:64] = (128).to_bytes(4, 'little')
    data[128:132] = b'PE\x00\x00'
    path.write_bytes(data)
    info = create(path, 'packpilot', '1.3.22', kind='windows')
    assert verify(path, info) == info
    assert verify_receipt(path, info)['kind'] == 'windows'
    expected = required_assets('packpilot', '1.3.22')
    assert path.name == expected[0]
    manifest = json.loads(manifest_bytes(path, 'packpilot', '1.3.22'))
    assert manifest['app'] == 'Package-Pilotage'
    assert manifest['tag'] == 'Package-Pilotage-v1.3.22'
    with pytest.raises(ValueError):
        receipt(path, 'packpilot', '1.3.23', kind='windows')
    with pytest.raises(ValueError):
        receipt(path, 'generic-project', '1.3.22', kind='windows')


def test_self_release_keeps_source_separate_from_public_target(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path))
    info = layout('packpilot', '1.3.22')
    assert info.tag == 'Package-Pilotage-v1.3.22'
    assert info.source_repository == 'mburakharput/PackPilot'
    assert info.release_repository != info.source_repository
