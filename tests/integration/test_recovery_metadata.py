"""Recovery regression: one corrupt optional manifest must not erase identity."""
import json
from zipfile import ZipFile

from archive_metadata import preview_archive
from package_form_metadata import preview_fields
from project_icon_discovery import discover


def test_zip_optional_manifest_corrupt_keeps_package_name(tmp_path):
    target = tmp_path / 'sample.zip'
    with ZipFile(target, 'w') as archive:
        archive.writestr('packpilot-package.json', '{ malformed')
        archive.writestr('package.json', json.dumps({'name': 'Working desktop', 'version': '2.1.0'}))
    result = preview_archive(target)
    assert result['name'] == 'Working desktop'
    assert result['version'] == '2.1.0'


def test_local_optional_manifest_corrupt_keeps_pyproject_name(tmp_path):
    (tmp_path / 'packpilot-package.json').write_text('{ malformed', encoding='utf-8')
    (tmp_path / 'pyproject.toml').write_text('[project]\nname = "Real desktop"\nversion = "1.4.0"\n', encoding='utf-8')
    result = preview_fields(str(tmp_path))
    assert result['name'] == 'Real desktop'
    assert result['version'] == '1.4.0'


def test_logo_tied_heuristics_refuse_random_choice():
    names = {'assets/icon.svg', 'public/icon.svg'}
    try:
        discover(names, lambda name: b'')
    except ValueError as exc:
        assert 'birden fazla' in str(exc)
    else:
        raise AssertionError('Equal-strength icon candidates must require a choice')
