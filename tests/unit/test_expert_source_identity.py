from pathlib import Path
from unittest.mock import patch
from expert_source_identity import safe_project_icon


def test_source_icon_can_be_read_from_verified_project(tmp_path):
    icon = tmp_path / 'app.ico'
    icon.write_bytes(b'icon')
    with patch('package_form_metadata.preview_fields', return_value={'icon': str(icon)}):
        assert safe_project_icon(tmp_path) == icon.resolve()


def test_source_icon_rejects_path_outside_project(tmp_path):
    src = tmp_path / 'src'
    src.mkdir()
    outside = tmp_path / 'elsewhere.ico'
    outside.write_bytes(b'icon')
    with patch('package_form_metadata.preview_fields', return_value={'icon': str(outside)}):
        assert safe_project_icon(src) is None


def test_source_icon_skips_archives(tmp_path):
    file = tmp_path / 'source.zip'
    file.write_bytes(b'fake archive')
    assert safe_project_icon(file) is None


def test_source_icon_rejects_oversized_files(tmp_path):
    icon = tmp_path / 'big.png'
    with open(icon, 'wb') as stream:
        stream.truncate(5*1024*1024+1)
    with patch('package_form_metadata.preview_fields', return_value={'icon': str(icon)}):
        assert safe_project_icon(tmp_path) is None
