"""Display identity comes from source manifests, not repository slugs."""
from project_display_names import readable_name, automatic_name_allowed, sourced_name
from github_application_registry import sync_discovered
from project_registry import load
from registered_project_sync import source_facts


def test_repository_slug_prettified_until_native_manifest_arrives(tmp_path):
    path = tmp_path / 'projects.json'
    registered = sync_discovered(path, [{'repository': 'teacher/ogretmen-asistani',
                                         'name': 'ogretmen-asistani', 'private': True}])
    assert registered[0]['name'] == 'Öğretmen Asistanı'
    assert registered[0]['auto_name'] is True
    assert sourced_name(registered[0], {'name': 'Öğretmen Asistanı'}) is None
    assert source_facts({'name': 'Öğretmen Asistanı'})['name'] == 'Öğretmen Asistanı'


def test_old_slug_records_upgrade_without_overriding_custom_names():
    project = {'name': 'ogretmen-asistani', 'repository': 'me/ogretmen-asistani'}
    assert automatic_name_allowed(project)
    assert sourced_name(project, {'name': 'Öğretmen Asistanı'}) == 'Öğretmen Asistanı'
    project['name'] = 'Kendi Adım'
    assert sourced_name(project, {'name': 'Öğretmen Asistanı'}) is None
    project['auto_name'] = True
    project['name_customized'] = True
    assert sourced_name(project, {'name': 'Öğretmen Asistanı'}) is None


def test_no_name_collision_or_empty_metadata_override():
    p = {'name': 'Repo', 'repository': 'me/repo', 'auto_name': True}
    assert sourced_name(p, {'name': 'Ürün'}, ['Ürün']) is None
    assert sourced_name(p, {'name': ''}) is None
    assert readable_name('MyGreatApp') == 'My Great App'
    assert readable_name('my-good_app') == 'My Good App'


def test_electron_build_product_name_is_preferred_to_npm_slug():
    from tests.helpers.legacy_card_expectations import legacy_card
    from source_manifest_profile import declared_profile
    paths = {'package.json', 'desktop/main.js'}
    package = {'name': 'ogretmen-asistani', 'version': '1.0.3',
               'build': {'productName': 'Öğretmen Asistanı'},
               'dependencies': {'electron': '^35.0.0'}}
    read = lambda filename: package if filename == 'package.json' else {}
    assert legacy_card('owner/ogretmen-asistani', paths, read)['name'] == 'Öğretmen Asistanı'
    assert declared_profile(paths, read)['name'] == 'Öğretmen Asistanı'
