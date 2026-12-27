"""Untrusted framework config must never turn secrets or path escapes into evidence."""
from source_intelligence_catalog import catalogue
from source_intelligence_js_config import inspect_configuration


def facts(report, field):
    return [item['value'] for items in report['groups'].values() for item in items
            if item.get('field') == field]


def test_framework_paths_reject_traversal_urls_and_template_expansion():
    data = {'vite.config.ts': "export default { root:'../secrets', build:{outDir:'https://token@example.invalid/out', assetsDir:'${process.env.SECRET}', target:'es2022'}};"}
    report = catalogue(data, data.__getitem__)
    serialized = str(report)
    assert 'token@example.invalid' not in serialized
    assert '${process.env.SECRET}' not in serialized
    assert '../secrets' not in serialized
    assert 'es2022' in serialized


def test_valid_framework_paths_still_reported():
    data = {'vite.config.ts': "export default { root:'src/client', build:{outDir:'dist/app', assetsDir:'assets', target:'es2022'}};"}
    report = catalogue(data, data.__getitem__)
    assert 'src/client' in facts(report, 'root')
    assert 'dist/app' in facts(report, 'outDir')
    assert 'assets' in facts(report, 'assetsDir')


def test_angular_project_identifiers_are_bounded_and_public():
    data = {'angular.json': {'projects': {'safe-app': {'root':'apps/app', 'projectType':'application'},
        'https://token@example.invalid': {'root':'apps/private'},
        'oversized' * 20: {'root':'apps/large'},
        'escape': {'root':'../../private'}}}}
    results = []
    inspect_configuration('angular.json', data['angular.json'], lambda *args: results.append(args))
    assert [item[2] for item in results if item[1] == 'angular_project'] == ['safe-app', 'escape']
    assert '../../private' not in str(results)
    assert 'apps/app' in str(results)
    assert 'token@example.invalid' not in str(results)


def test_typescript_paths_are_scoped_and_types_preserved():
    data = {'tsconfig.json': {'compilerOptions': {'target':'ES2022', 'outDir':'../escape', 'rootDir':'src',
            'strict':True, 'moduleResolution':'bundler', 'jsx':'react-jsx'}}}
    report = catalogue(data, data.__getitem__)
    assert 'ES2022' in facts(report,'typescript_target')
    assert 'true' in facts(report,'typescript_strict')
    assert 'src' in facts(report,'typescript_rootDir')
    assert not facts(report,'typescript_outDir')


def test_dynamic_javascript_still_not_evaluated():
    data={'vite.config.ts': 'export default {build:loadSecrets()};'}
    report=catalogue(data, data.__getitem__)
    assert not facts(report, 'outDir')
