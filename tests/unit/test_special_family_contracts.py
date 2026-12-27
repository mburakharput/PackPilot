"""r239: conservative static-only family routing and evidence, no execution."""
import pytest
from source_intelligence_router import detect_families
from source_intelligence_catalog import catalogue

@pytest.mark.parametrize('marker,family,rule', [
    ('android/app/src/main/AndroidManifest.xml', 'mobile', 'android.manifest'),
    ('capacitor.config.ts', 'mobile', 'capacitor.config'),
    ('public/manifest.webmanifest', 'web', 'pwa.manifest'),
    ('src/service-worker.js', 'web', 'pwa.service_worker'),
    ('extension/manifest.json', 'extensions', None),
    ('web-ext.config.js', 'extensions', 'extension.webext'),
    ('composer.json', 'other', 'php.composer'),
    ('Gemfile', 'other', 'ruby.bundler'),
    ('mix.exs', 'other', 'elixir.mix'),
    ('build.zig', 'other', 'zig.build'),
    ('analysis_options.yaml', 'flutter', 'dart.analyzer'),
    ('Cargo.toml', 'rust', None),
])
def test_special_family_routing(marker, family, rule):
    # pubspec is needed to establish Flutter, standalone analysis file does not
    paths = {marker, 'pubspec.yaml'} if family == 'flutter' else {marker}
    routed = detect_families(paths)
    assert family in routed
    snapshot = catalogue(paths, lambda _: None)
    if rule:
        matches = [row for group in snapshot['groups'].values() for row in group
                   if row['rule'] == rule]
        assert matches
        assert all(item['confidence'] == 'candidate' for item in matches)
    assert snapshot.get('execution_authorized') is False


def test_generic_node_manifest_not_misidentified_as_extension_or_mobile():
    routed = detect_families({'package.json', 'manifest.json', 'src/app.ts'})
    assert 'extensions' not in routed and 'mobile' not in routed


def test_unrelated_read_callbacks_never_used_for_candidate_filenames():
    paths = {'composer.json', 'Gemfile', 'build.zig'}
    requested = []
    def bounded_reader(path):
        requested.append(path)
        assert path in {'composer.json', 'Gemfile'}  # literal Ruby reader added after r239
        return None
    assert any(row['rule'] == 'php.composer' for group in catalogue(paths, bounded_reader)['groups'].values() for row in group)
    assert set(requested) <= {'composer.json', 'Gemfile'}


def test_pwa_declared_identity_and_relative_icons_only():
    import json
    paths = {'public/manifest.webmanifest'}
    payload = json.dumps({'name': 'Portable App', 'short_name': 'App',
                          'icons': [{'src': 'icons/app.png'}, {'src': '../out.png'},
                                    {'src': 'https://example.com/icon.png'}],
                          'display': 'standalone'})
    observed = catalogue(paths, lambda _: payload)['groups']
    assert any(row['value'] == 'Portable App' and row['confidence'] == 'declared'
               for row in observed['identity'])
    icons = [row['value'] for row in observed['visuals'] if row['rule'] == 'pwa.manifest.icons']
    assert icons == ['icons/app.png']


def test_invalid_pwa_json_does_not_block_other_evidence():
    observed = catalogue({'manifest.webmanifest', 'go.mod'}, lambda _: '{bad')['groups']
    assert any(row['rule'] == 'pwa.manifest' for row in observed['visuals'])


def test_special_family_inventory_does_not_claim_installer_or_execution():
    result = catalogue({'manifest.webmanifest', 'AndroidManifest.xml', 'composer.json'}, lambda _: '{}')
    assert result['publish_authorized'] is False
    assert result['execution_authorized'] is False
    for family in ('web', 'mobile', 'other'):
        fields = result['family_coverage']['families'][family]['groups']
        assert all(not item['runtime_verified'] for item in fields.values())
        assert fields['installer']['status'] in ('unassessed', 'missing')


def test_pwa_json_overlong_identity_ignored():
    import json
    result = catalogue({'site.webmanifest'}, lambda _: json.dumps({'name':'x'*300, 'short_name':'safe'}))
    evidence = result['groups']['identity']
    assert not any(row['field'] == 'pwa_name' for row in evidence)
    assert any(row['field'] == 'pwa_short_name' for row in evidence)
