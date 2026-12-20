"""Fast, manifest-name-only dispatch for technology-specific source readers.

Detection never opens source files or executes project code. A source can match
multiple families (for example Tauri + React); a missing match remains unknown.
"""
from __future__ import annotations
from pathlib import PurePosixPath

FAMILIES = ('python', 'javascript', 'dotnet', 'rust', 'cpp', 'jvm', 'go', 'flutter', 'apple', 'games', 'mobile', 'web', 'extensions', 'other')


def detect_families(paths):
    """Return relevant deep-reader families and the filename evidence for each."""
    hits = {name: set() for name in FAMILIES}
    for path in sorted(paths):
        basename = PurePosixPath(path).name.lower()
        low = path.lower()
        if (basename == 'project.godot' or low.endswith(('.uproject', '.yyp'))
                or low == 'projectsettings/projectsettings.asset'
                or low.endswith('/projectsettings/projectsettings.asset')):
            hits['games'].add(path)
        # Dedicated families are detected only from unmistakable project files.
        # Generic package.json and an arbitrary manifest.json are insufficient.
        if (basename in {'androidmanifest.xml', 'capacitor.config.json',
                         'capacitor.config.ts', 'capacitor.config.js',
                         'app.config.expo.js', 'app.config.expo.ts'}
                or low.endswith('/android/app/src/main/androidmanifest.xml')):
            hits['mobile'].add(path)
        if (basename in {'manifest.webmanifest', 'site.webmanifest',
                         'service-worker.js', 'service-worker.ts', 'sw.js', 'sw.ts'}
                or basename.startswith('workbox-config.')):
            hits['web'].add(path)
        if (basename in {'web-ext.config.js', 'web-ext.config.mjs',
                         'web-ext.config.cjs', 'manifest.chrome.json',
                         'manifest.firefox.json'}
                or low.startswith(('extension/manifest.json', 'browser-extension/manifest.json'))):
            hits['extensions'].add(path)
        if basename in {'composer.json', 'gemfile', 'gemfile.lock', 'mix.exs', 'build.zig',
                        'build.zig.zon', 'package.yaml'} or basename.endswith(('.gemspec', '.dproj', '.lpi', '.cabal', '.rockspec')):
            hits['other'].add(path)
        if basename in {'pubspec.yaml', 'pubspec.yml'}:
            hits['flutter'].add(path)
        if basename in {'package.swift', 'info.plist', 'project.pbxproj'}:
            hits['apple'].add(path)
        if (basename in {'pyproject.toml', 'setup.py', 'setup.cfg', 'pipfile', 'pipfile.lock',
                         'poetry.lock', 'uv.lock', 'tox.ini', 'pytest.ini', 'noxfile.py',
                         'briefcase.toml', 'cxfreeze.toml', 'buildozer.spec', 'main.py', '__main__.py', 'ruff.toml', '.ruff.toml',
                         'mypy.ini', 'environment.yml', 'environment.yaml'}
                or basename.startswith('requirements') and basename.endswith('.txt')
                or basename.endswith('.pyinstaller.spec')):
            hits['python'].add(path)
        if (basename in {'package.json', 'package-lock.json', 'npm-shrinkwrap.json', 'pnpm-lock.yaml',
                         'yarn.lock', 'bun.lock', 'bun.lockb', 'electron-builder.json',
                         'electron-builder.yml', 'electron-builder.yaml', 'manifest.json',
                         'pnpm-workspace.yaml', 'lerna.json', 'nx.json', 'turbo.json',
                         'rush.json'}
                or basename.startswith(('vite.config.', 'next.config.', 'webpack.config.', 'vue.config.', 'forge.config.'))
                or basename in {'tsconfig.json', 'jsconfig.json', 'angular.json'}):
            if not (low == 'packages/manifest.json' or low.endswith('/packages/manifest.json')):
                hits['javascript'].add(path)
        if (basename in {'global.json', 'directory.build.props', 'directory.build.targets',
                         'directory.packages.props', 'nuget.config', 'packages.config'}
                or low.endswith(('.csproj', '.vbproj', '.fsproj', '.sln', '.slnx',
                                 '.appxmanifest', '.pubxml'))):
            hits['dotnet'].add(path)
        if basename in {'cargo.toml', 'cargo.lock', 'tauri.conf.json', 'tauri.conf.json5',
                        'rust-toolchain', 'rust-toolchain.toml', 'slint.toml'}:
            hits['rust'].add(path)
        if (basename in {'cmakelists.txt', 'cmakepresets.json', 'cmakeuserpresets.json',
                         'meson.build', 'meson_options.txt', 'makefile', 'gnumakefile',
                         'configure.ac', 'configure.in', 'vcpkg.json', 'conanfile.py',
                         'conanfile.txt', 'compile_commands.json'}
                or low.endswith(('.vcxproj', '.vcxproj.filters', '.pro', '.pri', '.qbs'))):
            hits['cpp'].add(path)
        if basename in {'go.mod', 'go.work', 'wails.json', 'wails.config.json',
                         'fyneapp.toml', 'fyneapp.yaml', 'fyneapp.yml', 'fyne.toml',
                         '.goreleaser.yaml', '.goreleaser.yml', '.goreleaser.json',
                         'goreleaser.yaml', 'goreleaser.yml', 'goreleaser.json'}:
            hits['go'].add(path)
        if basename in {'pom.xml', 'build.gradle', 'build.gradle.kts', 'settings.gradle',
                        'settings.gradle.kts', 'gradle.properties', 'libs.versions.toml',
                        'gradle-wrapper.properties'}:
            hits['jvm'].add(path)
    # A lone main.py is a weak Python hint. In a mixed repository it can
    # belong to fixtures or tooling of another family; do not launch Python
    # deep readers without a dedicated Python manifest. For a standalone
    # script-only source, the hint enables static stdlib Tk detection.
    if hits['python'] and all(PurePosixPath(p).name.lower() in ('main.py', '__main__.py')
                              for p in hits['python']) and any(
                                  hits[family] for family in FAMILIES if family != 'python'):
        hits['python'].clear()
    return {name: sorted(found) for name, found in hits.items() if found}
