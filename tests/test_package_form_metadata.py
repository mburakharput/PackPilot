import json
from package_form_metadata import preview_fields


def test_local_metadata_and_license(tmp_path):
    (tmp_path / 'main.py').write_text('print(42)')
    (tmp_path / 'VERSION.txt').write_text('1.3.3')
    (tmp_path / 'LICENSE.txt').write_text('Sample license')
    (tmp_path / 'pilotage-package.json').write_text(json.dumps({
        'owner': 'owner', 'url': 'https://example.com/app', 'app_id': 'old-app', 'license_file': 'LICENSE.txt'}))
    values = preview_fields(str(tmp_path / 'main.py'))
    assert values['publisher'] == 'owner'
    assert values['version'] == '1.3.3'
    assert values['app_id'] == 'old-app'
    assert values['license_file'] == str(tmp_path / 'LICENSE.txt')


def test_github_preview_does_not_download():
    assert preview_fields('https://github.com/owner/repo') == {
        'publisher': 'owner', 'url': 'https://github.com/owner/repo'}


def test_missing_source_does_not_invent_metadata():
    assert preview_fields('') == {}
