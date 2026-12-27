"""Source version UI hints must not bypass packaging identity verification."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import json
from pathlib import Path
from zipfile import ZipFile
import pytest
from source_version_hint import preview_version


def make_zip(path, values):
    with ZipFile(path, 'w') as z:
        for name, value in values.items():
            z.writestr(name, value)
    return path


def test_selected_packpilot_zip_detects_version_without_extraction(tmp_path):
    target = make_zip(tmp_path / 'src.zip', {
        'main.py': 'print(1)', 'VERSION.txt': '1.3.24\n',
        'PACKAGE_INFO.json': json.dumps({'name':'PackPilot','version':'1.3.24'})})
    assert preview_version(target) == '1.3.24'
    assert list(tmp_path.iterdir()) == [target]


def test_zip_metadata_version(tmp_path):
    target = make_zip(tmp_path / 'src.zip', {
        'package.json': json.dumps({'name': 'sample','version':'2.4.1'}),
        'main.js': 'console.log(1)'})
    assert preview_version(target) == '2.4.1'


def test_missing_version_stays_unknown(tmp_path):
    target = make_zip(tmp_path / 'src.zip', {'main.py': 'print(1)'})
    assert preview_version(target) == ''


def test_duplicate_manifest_is_rejected(tmp_path):
    path = tmp_path / 'src.zip'
    with ZipFile(path, 'w') as z:
        z.writestr('VERSION.txt', '1.0.0')
        with pytest.warns(UserWarning, match=r"Duplicate name: 'VERSION\.txt'"):
            z.writestr('VERSION.txt', '9.9.9')
    with pytest.raises(ValueError):
        preview_version(path)


def test_main_source_picker_applies_version_only_for_matching_selection():
    main = read_window_sources(contract_anchor(__file__))
    assert 'self._request_local_version_hint(str(entrypoint), app)' in main
    assert 'request_id != self._local_version_request_id' in main
    assert 'not self.version.text().strip()' in main
    assert 'self._profile_inspection_signals.version_hint.connect' in main
