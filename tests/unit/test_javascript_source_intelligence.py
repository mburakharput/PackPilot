"""JS/TS/Electron ecosystem is discovered as evidence, never executed."""
import json
from pathlib import Path
from zipfile import ZipFile

from source_intelligence_catalog import catalogue
from source_intelligence import inspect_local_identity, inspect_zip_identity


def scan(mapping):
    return catalogue(mapping, lambda path: mapping[path])


def items(data, group, field):
    return [x for x in data['groups'][group] if x['field'] == field]


def test_nested_electron_and_frontend_are_distinct():
    d = scan({
        'apps/desktop/package.json': {'name': 'technical-name', 'version': '1.0.0',
            'build': {'productName': 'Real Desktop', 'win': {'icon': 'assets/windows.ico'}},
            'dependencies': {'electron': '30.1', 'next': '15'},
            'scripts': {'test': 'node -e "throw new Error()"', 'build': 'a-command'}},
        'apps/desktop/assets/windows.ico': None,
        'apps/web/package.json': {'name': '@workspace/web', 'dependencies': {'next': '15'}},
        'pnpm-workspace.yaml': None,
    })
    assert any(x['value'] == 'apps/desktop/assets/windows.ico' for x in items(d,'visuals','desktop_icon'))
    assert any(x['value'] == 'Real Desktop' for x in items(d,'architecture','desktop_productName'))
    assert any(x['value'] == 'desktop' and x['source'] == 'apps/desktop/package.json'
               for x in items(d,'architecture','target'))
    assert not any(x['value'] == 'desktop' and x['source'] == 'apps/web/package.json'
                   for x in items(d,'architecture','target'))
    assert any(x['value'] == 'test' for x in items(d,'quality','script'))
    assert not any('throw new Error' in str(v) for g in d['groups'].values() for v in g)
    assert not d['execution_authorized']


def test_browser_extension_without_package():
    d = scan({'extension/manifest.json': {'manifest_version': 3, 'name': 'Example',
                                          'icons': {'16': 'icons/16.png'}},
              'extension/icons/16.png': None})
    assert any(x['value'] == 'browser-extension' for x in items(d,'architecture','target'))
    assert any(x['value'] == 'extension/icons/16.png' for x in items(d,'visuals','extension_icon'))


def test_path_escape_and_untrusted_icon_not_used():
    d = scan({'package.json': {'build': {'win': {'icon': '../secret.ico'}}},
              'secret.ico': None, 'assets/logo.ico': None,
              'manifest.json': {'manifest_version': 3, 'icons': {'16': 'https://other/icon.png'}}})
    assert not items(d,'visuals','desktop_icon')
    assert not items(d,'visuals','extension_icon')


def test_builder_external_config_and_optional_dependencies():
    d = scan({'apps/ui/package.json': {'name': 'ui', 'optionalDependencies': {'electron-builder': '24'},
                                      'engines': {'node': '>=20'}},
              'apps/ui/electron-builder.json': {'productName': 'UI Tool',
                                               'win': {'icon': 'assets/icon.ico'}},
              'apps/ui/assets/icon.ico': None,
              'apps/ui/tsconfig.json': {}})
    assert any(x['value'] == 'UI Tool' for x in items(d, 'architecture', 'desktop_productName'))
    assert any(x['value'] == 'apps/ui/assets/icon.ico' for x in items(d, 'visuals', 'desktop_icon'))
    assert any(x['value'] == 'node@>=20' for x in items(d, 'dependencies', 'runtime_engine'))
    assert any(x['value'] == 'TypeScript' for x in items(d, 'architecture', 'language_configuration'))


def test_local_zip_nested_manifest_equivalence(tmp_path: Path):
    root = tmp_path/'project'; (root/'apps'/'desktop'/'assets').mkdir(parents=True)
    (root/'package.json').write_text(json.dumps({'name': 'workspace-root', 'workspaces': ['apps/*']}))
    (root/'apps'/'desktop'/'package.json').write_text(json.dumps({
        'name': 'nested-desktop', 'dependencies': {'electron': '^32'},
        'build': {'productName': 'Nested Desktop', 'win': {'icon': 'assets/icon.ico'}}}))
    (root/'apps'/'desktop'/'assets'/'icon.ico').write_bytes(b'ico')
    archive = tmp_path/'project.zip'
    with ZipFile(archive, 'w') as z:
        for p in root.rglob('*'):
            if p.is_file(): z.write(p, p.relative_to(root).as_posix())
    local = inspect_local_identity(root)
    zipped = inspect_zip_identity(archive)
    assert local['capabilities'] == zipped['capabilities']
    assert any(x['value'] == 'apps/desktop/assets/icon.ico'
               for x in items(local['capabilities'], 'visuals', 'desktop_icon'))
