"""Cross-technology, non-executing evidence discovery regression."""
from __future__ import annotations
import json
import zipfile
from pathlib import Path

import pytest
from source_intelligence_catalog import catalogue
from source_intelligence import inspect_local_identity, inspect_zip_identity


def scan(mapping):
    return catalogue(set(mapping), lambda name: mapping[name])


def vals(result, group, field):
    return [item['value'] for item in result['groups'][group] if item['field'] == field]


def test_electron_meta_and_explicit_icon():
    data = scan({'package.json': {'name': 'technical-name', 'build': {'win': {'icon': 'assets/app.ico'}},
                                  'scripts': {'test': 'vitest'},
                                  'dependencies': {'electron': '^32.0', 'next': '15.0'}},
                 'assets/app.ico': None, 'electron-builder.yml': None})
    assert vals(data, 'visuals', 'desktop_icon') == ['assets/app.ico']
    assert 'Electron' in vals(data, 'architecture', 'framework')
    assert 'Next.js' in vals(data, 'architecture', 'framework')
    assert 'npm run test' in vals(data, 'quality', 'test')
    assert 'electron@^32.0' in vals(data, 'dependencies', 'dependencies')
    assert 'Electron Builder' in vals(data, 'build', 'system')


def test_python_pyinstaller_inno_distinct_provenance():
    d = scan({'pyproject.toml': {'project': {'name': 'app', 'dependencies': ['PySide6>=6']},
                                     'build-system': {'build-backend': 'setuptools.build_meta'}},
              'app.spec': '', 'MyApp.iss': '', 'assets/app.ico': None,
              'windows-build.json': {'executable': 'MyApp.exe'},
              'tests/test_main.py': None})
    assert vals(d, 'dependencies', 'python') == ['PySide6>=6']
    assert vals(d, 'build', 'expected_executable') == ['MyApp.exe']
    assert 'Inno Setup' in vals(d, 'installer', 'system')
    assert 'pyinstaller' in vals(d, 'build', 'system')
    assert d['execution_authorized'] is False
    assert d['publish_authorized'] is False


@pytest.mark.parametrize('signal,technology', [
    ('a.csproj', '.NET'), ('b.fsproj', '.NET'), ('Cargo.toml', 'Rust'),
    ('go.mod', 'Go'), ('pubspec.yaml', 'Flutter / Dart'),
    ('pom.xml', 'Java / JVM'), ('build.gradle.kts', 'Java / JVM'),
    ('project.godot', 'Godot'), ('game.uproject', 'Unreal'),
    ('Package.swift', 'Swift'), ('composer.json', 'PHP'),
    ('build.zig', 'Zig'), ('src-tauri/tauri.conf.json', 'Rust')
])
def test_technology_families(signal, technology):
    d = scan({signal: {}})
    assert technology in vals(d, 'architecture', 'technology')


def test_nested_workspaces_ci_and_installer():
    d = scan({'apps/desktop/package.json': {}, 'packages/core/Cargo.toml': {},
              'pnpm-workspace.yaml': None, 'compose.yaml': None,
              '.github/workflows/release.yml': None, 'setup/setup.nsi': None,
              'installer/Setup.wxs': None})
    assert 'apps/desktop' in vals(d, 'structure', 'nested_project')
    assert 'pnpm-workspace.yaml' in vals(d, 'structure', 'workspace')
    assert 'compose.yaml' in vals(d, 'structure', 'container')
    assert '.github/workflows/release.yml' in vals(d, 'structure', 'ci_workflow')
    assert 'NSIS' in vals(d, 'installer', 'system')
    assert 'WiX' in vals(d, 'installer', 'system')


def test_unknown_inputs_do_not_grant_permission():
    d = scan({'malware.ps1': None, 'other.exe': None, 'SECURITY.md': None,
              'manifest.json': {'manifest_version': 3, 'icons': {'16': 'icon16.png'}},
              'icon16.png': None, 'update-manifest.json': {}})
    assert 'icon16.png' in vals(d, 'visuals', 'extension_icon')
    assert d['execution_authorized'] is False
    assert d['publish_authorized'] is False
    assert 'update-manifest.json' in vals(d, 'release', 'manifest')


def test_reject_unsafe_inventory_and_limit():
    with pytest.raises(ValueError):
        catalogue(['readme.txt'] * 20001, lambda p: None)
    d = scan({'../outside.ico': None, '/absolute.ico': None, 'C:/drive.ico': None,
              'assets/icon.ico': None})
    assert vals(d, 'visuals', 'candidate') == ['assets/icon.ico']


def test_reader_failure_is_isolated():
    def fail(_):
        raise ValueError('bad config')
    d = catalogue({'package.json', 'build-windows.ps1'}, fail)
    assert d['execution_authorized'] is False
    assert not d['groups']['dependencies']


def test_catalog_provenance_and_coverage():
    d = scan({'a.csproj': None, '.github/workflows/test.yml': None})
    assert d['coverage']['architecture']
    assert not d['coverage']['visuals']
    assert all(item['source'] and item['rule'] for group in d['groups'].values() for item in group)


def test_local_zip_same_catalog(tmp_path: Path):
    payload = {'package.json': {'name': 'Example', 'version': '1.2.3',
                                'dependencies': {'electron': '30.0'},
                                'build': {'productName': 'Sample Desktop', 'win': {'icon': 'assets/icon.ico'}}},
               'windows-build.json': {'executable': 'Sample.exe'},
               'assets/icon.ico': 'fake icon bytes'}
    root = tmp_path / 'source'; root.mkdir()
    for name, value in payload.items():
        p = root / name; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(value) if isinstance(value, dict) else value, encoding='utf-8')
    archive = tmp_path / 'source.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        for p in root.rglob('*'):
            if p.is_file(): z.write(p, p.relative_to(root).as_posix())
    local = inspect_local_identity(root)
    zipped = inspect_zip_identity(archive)
    assert local['identity']['name'] == zipped['identity']['name']
    assert local['capabilities'] == zipped['capabilities']
    assert local['capabilities']['groups']['visuals']


def test_worker_runs_in_background_and_returns_same_profile(tmp_path):
    from source_intelligence_worker import SourceIntelligenceWorker
    root = tmp_path / 'app'; root.mkdir()
    (root / 'package.json').write_text('{"name":"BackgroundApp","version":"1.2.3"}', encoding='utf-8')
    with SourceIntelligenceWorker(max_workers=2) as worker:
        fut = worker.submit(root)
        assert fut.result(timeout=15)['identity']['name'] == 'BackgroundApp'
        cached = worker.submit(root)
        assert cached.result(timeout=15)['capabilities']['execution_authorized'] is False
        assert worker.submit(root, refresh=True).result(timeout=15)['identity']['name'] == 'BackgroundApp'
    with pytest.raises(RuntimeError):
        worker.submit(root)


def test_worker_does_not_execute_project_scripts(tmp_path):
    from source_intelligence_worker import SourceIntelligenceWorker
    root = tmp_path / 'app'; root.mkdir()
    marker = tmp_path / 'executed.txt'
    (root / 'build-windows.ps1').write_text(f'Write-Output "{marker}"', encoding='utf-8')
    (root / 'package.json').write_text('{"name":"SafeApp"}', encoding='utf-8')
    with SourceIntelligenceWorker() as worker:
        result = worker.submit(root).result(timeout=15)
    assert not marker.exists()
    assert result['execution_authorized'] is False
