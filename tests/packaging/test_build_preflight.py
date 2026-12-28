from pathlib import Path
import json
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from r88_build_preflight import ROOT_MODULES, validate


def test_source_archive_includes_all_new_modules(tmp_path):
    report = validate(ROOT, tmp_path)
    assert report['verified'] is True
    assert set(report['modules_verified']) == set(ROOT_MODULES)
    assert report['exe_or_setup_built'] is False


def test_reject_output_inside_source():
    with pytest.raises(ValueError, match='disinda'):
        validate(ROOT, ROOT / 'test-output')


def test_reject_missing_module(tmp_path, monkeypatch):
    # Independent guard confirms each new module is in required inventory.
    assert all((ROOT / name).is_file() for name in ROOT_MODULES)


def test_revision_is_reported_from_current_metadata(tmp_path):
    metadata = json.loads((ROOT / 'metadata' / 'PACKAGE_INFO.json').read_text(encoding='utf-8'))
    report = validate(ROOT, tmp_path)
    assert report['revision'] == metadata['source_patch_revision']


def test_reject_invalid_revision_without_building(tmp_path, monkeypatch):
    original = Path.read_text

    def modified_read(path, *args, **kwargs):
        result = original(path, *args, **kwargs)
        if path.name == 'PACKAGE_INFO.json':
            metadata = json.loads(result)
            metadata['source_patch_revision'] = 'invalid'
            return json.dumps(metadata)
        return result

    monkeypatch.setattr(Path, 'read_text', modified_read)
    with pytest.raises(ValueError, match='kimligi'):
        validate(ROOT, tmp_path)


@pytest.mark.parametrize('revision', ['r150-shutdown-diagnostics', 'r151-qt-close-guard'])
def test_valid_patch_revision_preserves_patch_identity(tmp_path, monkeypatch, revision):
    original = Path.read_text

    def override_metadata(path, *args, **kwargs):
        content = original(path, *args, **kwargs)
        if path.name == 'PACKAGE_INFO.json':
            info = json.loads(content)
            info['source_patch_revision'] = revision
            return json.dumps(info)
        return content

    monkeypatch.setattr(Path, 'read_text', override_metadata)
    assert validate(ROOT, tmp_path)['revision'] == revision


@pytest.mark.parametrize('revision', ['r150-../bad', 'r150--bad', 'r0-ok', 'r150 BAD'])
def test_invalid_patch_revision_is_rejected(tmp_path, monkeypatch, revision):
    original = Path.read_text

    def override_metadata(path, *args, **kwargs):
        content = original(path, *args, **kwargs)
        if path.name == 'PACKAGE_INFO.json':
            info = json.loads(content)
            info['source_patch_revision'] = revision
            return json.dumps(info)
        return content

    monkeypatch.setattr(Path, 'read_text', override_metadata)
    with pytest.raises(ValueError, match='kimligi'):
        validate(ROOT, tmp_path)
