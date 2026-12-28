"""Bounded non-executing manifest decoders for shared local/ZIP/GitHub profiles."""
import json
import tomllib
from pathlib import PurePosixPath

MAX_BYTES = 128 * 1024


def relevant_manifests(paths):
    from source_intelligence_project_contracts import is_project_manifest
    from source_intelligence_games import game_manifest
    from source_intelligence_flutter import FLUTTER_FILES
    from source_intelligence_apple import APPLE_FILES
    from source_intelligence_electron import BUILDER_FILES, FORGE_FILES
    from source_intelligence_js_config import EXTRA_FILES
    names = {'packpilot-package.json', 'pilotage-package.json', 'metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json', 'README.md', 'app/layout.tsx', 'src/app/layout.tsx', 'app/layout.js', 'src/app/layout.js', 'package.json', 'pyproject.toml', 'manifest.json',
             'electron-builder.json', 'pom.xml', 'gradle.properties', 'RELEASE-INFO.json',
             'release-config.json', 'windows-build.json',
             'src-tauri/tauri.conf.json', 'tauri.conf.json',
             'CMakeLists.txt', 'VERSION', 'metadata/VERSION.txt', 'VERSION.txt', 'Cargo.toml', 'go.mod', 'go.work', 'wails.json', 'wails.config.json', 'FyneApp.toml', 'FyneApp.yaml', 'FyneApp.yml', 'fyne.toml', '.goreleaser.yaml', '.goreleaser.yml', '.goreleaser.json', 'pubspec.yaml', 'Directory.Build.props', 'Directory.Build.targets', 'Directory.Packages.props', 'global.json', 'packages.config', 'NuGet.Config', 'nuget.config', 'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts', 'libs.versions.toml', 'gradle-wrapper.properties', 'setup.cfg', 'Pipfile', 'tox.ini', 'rust-toolchain.toml', 'rust-toolchain', 'Cargo.lock', 'clippy.toml', '.clippy.toml', 'rustfmt.toml', '.rustfmt.toml', 'deny.toml', 'audit.toml', 'nextest.toml', 'config.toml',
             'pytest.ini', 'briefcase.toml', 'cxfreeze.toml', 'ruff.toml', '.ruff.toml', 'mypy.ini'}
    names.update(p for p in paths if isinstance(p, str) and
                 p.split('/')[-1].lower().startswith('requirements') and p.lower().endswith('.txt'))
    names.update(p for p in paths if isinstance(p, str) and
                 p.lower().endswith((
                     '.csproj', '.fsproj', '.vbproj', '.vcxproj', '.sln', '.slnx',
                     '.appxmanifest', '.spec', '.iss', '.rc', '.qrc', '.ui',
                     '.py', '.go', '.qml', '.pro', '.pri', '.kv',
                     '.dproj', '.lpi', '.cabal', '.rockspec', '.nimble',
                 )))
    # Read source text only when a bounded static family reader requests it.
    nested = {
        'package.json', 'manifest.json', 'electron-builder.json',
        'tsconfig.json', 'jsconfig.json', 'angular.json',
        'CMakeLists.txt', 'meson.build', 'build.ninja',
        'Cargo.toml', 'tauri.conf.json', 'rust-toolchain.toml', 'config.toml',
        'pom.xml', 'go.mod', 'go.work', 'wails.json', 'wails.config.json',
        'FyneApp.toml', 'FyneApp.yaml', 'FyneApp.yml', 'fyne.toml',
        '.goreleaser.yaml', '.goreleaser.yml', '.goreleaser.json',
        'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts',
        'gradle.properties', 'libs.versions.toml',
        'composer.json', 'Gemfile', 'build.zig', 'mix.exs', 'stack.yaml',
        'VERSION', 'metadata/VERSION.txt', 'VERSION.txt', 'packpilot-package.json', 'pilotage-package.json',
        'metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json', 'RELEASE-INFO.json', 'windows-build.json',
    }
    names.update(p for p in paths if isinstance(p, str) and
                 p.split('/')[-1] in nested.union(BUILDER_FILES, FORGE_FILES, EXTRA_FILES, FLUTTER_FILES, APPLE_FILES,
                 {'pyproject.toml', 'setup.cfg', 'Pipfile', 'tox.ini', 'pytest.ini', 'briefcase.toml', 'cxfreeze.toml',
                  'buildozer.spec', 'MANIFEST.in', 'Procfile', '.coveragerc', 'ruff.toml', '.ruff.toml', 'mypy.ini'}))
    names.update(path for path in paths if isinstance(path, str) and game_manifest(path))
    names.update(path for path in paths if isinstance(path, str)
                 and PurePosixPath(path).name in ('build-windows.ps1', 'windows-build.json'))
    names.update(path for path in paths if isinstance(path, str) and is_project_manifest(path))
    from source_extra_manifest_formats import extra_format
    names.update(path for path in paths if isinstance(path, str) and extra_format(path))
    return names


def decode_manifest(name, raw):
    if len(raw) > MAX_BYTES:
        raise ValueError('Metadata dosyası boyut sınırını aşıyor')
    text = raw.decode('utf-8-sig')
    basename = name.rsplit('/', 1)[-1]
    from source_extra_manifest_formats import extra_format
    format_name = extra_format(name)
    if format_name:
        return json.loads(text) if format_name == 'json' else tomllib.loads(text) if format_name == 'toml' else text
    if name in ('app/layout.tsx', 'src/app/layout.tsx', 'app/layout.js', 'src/app/layout.js'):
        return text
    if basename.casefold() == 'readme.md':
        return text
    if name.lower().endswith(('.py', '.go', '.qml', '.pro', '.pri', '.kv')) or basename in ('MANIFEST.in', 'Procfile', 'buildozer.spec', '.coveragerc'):
        return text
    from source_intelligence_project_contracts import is_project_manifest
    if is_project_manifest(name):
        return text if name.startswith('.github/workflows/') or name.endswith(('.nsi', '.wxs')) else json.loads(text)
    from source_intelligence_games import game_manifest
    if game_manifest(name):
        return text
    from source_intelligence_flutter import FLUTTER_FILES
    from source_intelligence_apple import APPLE_FILES
    if basename in FLUTTER_FILES.union(APPLE_FILES):
        return text
    from source_intelligence_electron import BUILDER_FILES, FORGE_FILES
    from source_intelligence_js_config import EXTRA_FILES
    if basename in EXTRA_FILES:
        return json.loads(text) if basename in ('package-lock.json', 'npm-shrinkwrap.json') else text
    if basename in BUILDER_FILES + FORGE_FILES:
        if basename.endswith('.json'):
            return json.loads(text)
        return text
    if name.endswith('.toml') or name == 'Pipfile':
        return tomllib.loads(text)
    if name.lower().endswith(('.cfg', '.ini')) or name.split('/')[-1].lower().startswith('requirements') and name.lower().endswith('.txt'):
        return text
    if basename in ('rust-toolchain', 'Cargo.lock', 'CMakeLists.txt', 'meson.build', 'build.ninja', 'build.zig', 'Gemfile', 'mix.exs', 'stack.yaml', 'VERSION', 'VERSION.txt', 'go.mod', 'go.work', 'FyneApp.yaml', 'FyneApp.yml', '.goreleaser.yaml', '.goreleaser.yml', 'pubspec.yaml', 'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts') or name.lower().endswith(
            ('.xml', '.csproj', '.fsproj', '.vbproj', '.vcxproj', '.sln', '.props', '.targets', '.appxmanifest', '.spec', '.iss', '.ps1', '.rc', '.qrc', '.ui', '.dproj', '.lpi', '.cabal', '.rockspec', '.nimble')):
        return text
    if name.endswith('.properties'):
        return {key.strip(): value.strip() for line in text.splitlines()
                if '=' in line and not line.lstrip().startswith(('#', '!'))
                for key, value in [line.split('=', 1)]}
    return json.loads(text)


def local_profile(root, paths):
    from pathlib import Path
    from local_source_prepare import _path_has_link_component
    root = Path(root)
    allowed = relevant_manifests(paths)
    def read(name):
        if name not in allowed or name not in paths:
            raise KeyError(name)
        target = root / name
        if _path_has_link_component(target) or not target.is_file() or target.stat().st_size > MAX_BYTES:
            raise ValueError('Unsafe manifest')
        return decode_manifest(name, target.read_bytes())
    from source_profile_core import resolve_card_profile
    return resolve_card_profile(paths, read)
