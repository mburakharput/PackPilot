import json
import zipfile
from pathlib import Path
import pytest
from extension_zip_review import verify_extension_zip, latest_extension_zip, ExtensionReviewError


def package(path, manifest=None, extras=None):
    manifest = manifest or {'manifest_version': 3, 'name': 'Izrota', 'version': '2.3.6'}
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('manifest.json', json.dumps(manifest))
        for key, value in (extras or {'popup.html': '<html></html>'}).items():
            z.writestr(key, value)
    return path


def test_valid_zip(tmp_path):
    result = verify_extension_zip(package(tmp_path / 'izrota.zip'))
    assert result['valid'] and result['version'] == '2.3.6' and not result['published']


def test_select_latest_zip(tmp_path):
    p = package(tmp_path / 'izrota.zip')
    assert latest_extension_zip(tmp_path) == p


def test_no_zip(tmp_path):
    with pytest.raises(ExtensionReviewError):
        latest_extension_zip(tmp_path)


def test_reject_old_manifest(tmp_path):
    with pytest.raises(ExtensionReviewError, match='Manifest V3'):
        verify_extension_zip(package(tmp_path / 'old.zip', {'manifest_version':2,'name':'a','version':'1.0'}))


def test_reject_bad_version(tmp_path):
    with pytest.raises(ExtensionReviewError, match='sürümü'):
        verify_extension_zip(package(tmp_path / 'bad.zip', {'manifest_version':3,'name':'a','version':'1.0-alpha'}))


def test_reject_traversal(tmp_path):
    with pytest.raises(ExtensionReviewError, match='güvensiz'):
        verify_extension_zip(package(tmp_path / 'unsafe.zip', extras={'../evil.exe': 'x'}))


def test_reject_missing_manifest(tmp_path):
    with zipfile.ZipFile(tmp_path / 'empty.zip','w') as z:
        z.writestr('popup.html','hi')
    with pytest.raises(ExtensionReviewError, match='manifest.json'):
        verify_extension_zip(tmp_path / 'empty.zip')


def test_category_specific_workflow_in_gui():
    source = ("\n".join((
    Path(__file__).resolve().parents[1].joinpath('main.py').read_text(encoding='utf-8'),
    Path(__file__).resolve().parents[1].joinpath('src/ui/main_workflow_actions.py').read_text(encoding='utf-8'),
)))
    assert 'def _update_category_workflow' in source
    assert "button.setVisible(False)" in source
    assert "self.local_extension_verify.setVisible(extension)" in source
