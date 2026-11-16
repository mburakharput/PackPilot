import pytest
from package_output_folder import ensure_output_folder


def test_archive_sibling_output_is_allowed(tmp_path):
    archive = tmp_path / 'source.zip'
    archive.write_bytes(b'archive placeholder')
    target = tmp_path / 'Package-Pilotage-Ciktilar'
    assert ensure_output_folder(target, archive) == target
    assert archive.read_bytes() == b'archive placeholder'


def test_output_directory_is_created_automatically_and_reusable(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    target = tmp_path / 'desktop' / 'Package-Pilotage-Ciktilar'
    target.parent.mkdir()
    assert ensure_output_folder(target, source) == target
    (target / 'previous.exe').write_bytes(b'previous output')
    ensure_output_folder(target, source)
    assert (target / 'previous.exe').read_bytes() == b'previous output'


def test_generated_delivery_folder_must_be_outside_source(tmp_path):
    with pytest.raises(ValueError, match='dışında'):
        ensure_output_folder(tmp_path / 'output', tmp_path)
    assert not (tmp_path / 'output').exists()
