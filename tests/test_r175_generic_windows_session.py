"""Regression: app-independent schema=2 Windows test planning."""
import hashlib
from pathlib import Path

import pytest
from common_windows_test_center import plan
from windows_install_test_session import prepare


def _pe(path):
    data = bytearray(128)
    data[:2] = b'MZ'
    data[0x3c:0x40] = (64).to_bytes(4, 'little')
    data[64:68] = b'PE\x00\x00'
    path.write_bytes(data)


def _receipt(path):
    return {
        'schema': 2, 'version': '2.3.4', 'artifact': path.name,
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'delivery': {'app_id': 'sample-github-project', 'name': 'SampleTool',
                     'architecture': 'x64', 'format': 'setup', 'version': '2.3.4'},
    }


def test_generic_setup_creates_unexecuted_windows_checklist(tmp_path):
    path = tmp_path / 'SampleTool-2.3.4-Setup-x64.exe'
    _pe(path)
    data = plan(path, _receipt(path))
    assert data['app'] == 'sample-github-project'
    assert data['version'] == '2.3.4'
    assert len(data['checklist']) == 6
    assert all(item['status'] == 'not_run' for item in data['checklist'])
    assert not data['publish_allowed']
    assert not data['independently_verified']


def test_generic_setup_rejects_modified_file(tmp_path):
    path = tmp_path / 'SampleTool-2.3.4-Setup-x64.exe'
    _pe(path)
    receipt = _receipt(path)
    path.write_bytes(path.read_bytes() + b'bad')
    with pytest.raises(ValueError):
        prepare(path, receipt)


def test_generic_setup_rejects_wrong_installer_name(tmp_path):
    path = tmp_path / 'Other-2.3.4-Setup-x64.exe'
    _pe(path)
    with pytest.raises(ValueError):
        prepare(path, _receipt(path))
