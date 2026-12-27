from pathlib import Path
import pytest
from artifact_guard import resolve_candidate, snapshot, freshly_built, ArtifactError, WINDOWS_OUTPUTS


def test_every_declared_windows_recipe_has_pinned_filename(tmp_path):
    for app in WINDOWS_OUTPUTS:
        assert resolve_candidate(tmp_path, app, '1.2.3').suffix == '.exe'


def test_unknown_and_bad_version_fail(tmp_path):
    with pytest.raises(ArtifactError): resolve_candidate(tmp_path, 'video-rip-studio', '1.0.0')
    with pytest.raises(ArtifactError): resolve_candidate(tmp_path, 'rundows', '../oops')


def test_missing_output_fails(tmp_path):
    with pytest.raises(ArtifactError, match='bulunamadı'):
        freshly_built(tmp_path, 'rundows', '1.0.0', None)


def test_old_output_rejected(tmp_path):
    f = resolve_candidate(tmp_path, 'rundows', '1.0.0')
    f.parent.mkdir(parents=True)
    f.write_bytes(b'old')
    before = snapshot(f)
    with pytest.raises(ArtifactError, match='eski'):
        freshly_built(tmp_path, 'rundows', '1.0.0', before)


def test_new_output_accepted(tmp_path):
    f = resolve_candidate(tmp_path, 'rundows', '1.0.0')
    f.parent.mkdir(parents=True)
    f.write_bytes(b'new-package')
    p, digest = freshly_built(tmp_path, 'rundows', '1.0.0', None)
    assert p == f and len(digest) == 64


def test_symlink_output_rejected(tmp_path):
    outside = tmp_path.parent / (tmp_path.name+'-outside.exe')
    outside.write_bytes(b'outside')
    p = tmp_path / 'output'
    p.mkdir()
    (p/'RunDows-1.0.0-Setup-x64.exe').symlink_to(outside)
    with pytest.raises(ArtifactError, match='Güvensiz'):
        resolve_candidate(tmp_path, 'rundows', '1.0.0')
    outside.unlink()
