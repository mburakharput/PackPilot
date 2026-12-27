"""r337: ephemeral, read-only delta preflight and UI wiring."""
import hashlib
import tempfile
from pathlib import Path

import pytest

from delta_preflight import preview_delta_candidate
from delta_update import verify_delta_manifest
from tests.packaging.test_delta_builder import setup, generate


def candidate_from_generated(tmp_path):
    parts = setup(tmp_path)
    archive, manifest, sig = generate(parts)
    record = {'raw': manifest.read_bytes(), 'signature': sig.read_bytes()}
    return parts, record, archive.read_bytes()


def run_preview(parts, record, archive):
    return preview_delta_candidate(parts[3], '1.3.24', record, parts[0],
                                   fetch=lambda url, maximum: archive)


def test_preflight_verifies_and_removes_temporary_files(tmp_path, monkeypatch):
    parts, candidate, archive = candidate_from_generated(tmp_path)
    scratch = tmp_path / 'scratch'
    scratch.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(scratch))
    result = run_preview(parts, candidate, archive)
    assert result == {'version': '1.3.25', 'base_version': '1.3.24',
                      'file_count': 1, 'archive_size': len(archive), 'installable': False}
    assert list(scratch.iterdir()) == []
    assert (parts[0] / 'themes/main.qss').read_bytes() == b'before'


def test_bad_archive_rejected_without_staging_leftovers(tmp_path, monkeypatch):
    parts, candidate, archive = candidate_from_generated(tmp_path)
    scratch = tmp_path / 'scratch'
    scratch.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(scratch))
    with pytest.raises(ValueError, match='SHA-256|boyutu'):
        run_preview(parts, candidate, archive + b'bad')
    assert list(scratch.iterdir()) == []
    assert (parts[0] / 'themes/main.qss').read_bytes() == b'before'


def test_wrong_base_is_rejected_before_download(tmp_path):
    parts, candidate, archive = candidate_from_generated(tmp_path)
    (parts[0] / 'themes/main.qss').write_bytes(b'tampered')
    def unexpected_download(*args):
        pytest.fail('Do not download when installed base fails')
    with pytest.raises(ValueError, match='değişmiş'):
        preview_delta_candidate(parts[3], '1.3.24', candidate, parts[0], fetch=unexpected_download)


def test_wrong_signature_fails_before_download(tmp_path):
    parts, candidate, archive = candidate_from_generated(tmp_path)
    candidate['signature'] = b'0' * 64
    with pytest.raises(ValueError, match='imzası'):
        run_preview(parts, candidate, archive)


def test_invalid_candidate_is_rejected(tmp_path):
    parts, candidate, archive = candidate_from_generated(tmp_path)
    with pytest.raises(ValueError, match='aday'):
        preview_delta_candidate(parts[3], '1.3.24', {'raw': b'x'}, parts[0])


def test_ui_preview_is_explicit_and_does_not_install():
    source = Path(__file__).resolve().parents[2].joinpath('src/ui/app_update_panel.py').read_text('utf-8')
    assert "self.delta_preview_button.clicked.connect(self.preview_delta)" in source
    assert "DeltaPreviewWorker(self.root, self.delta_candidate, self)" in source
    assert "'delta-preview'" in source
    assert "'Windows güvenli kurulum bağlantısı henüz etkin değil" in source
    assert 'self.delta_preview_button.setEnabled(self.delta_candidate is not None and' in source
    assert 'not self.delta_recovery_blocked)' in source
