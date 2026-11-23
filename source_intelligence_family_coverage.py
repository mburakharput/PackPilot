"""Fourteen-family scope inventory. Reader availability and observed evidence are independent."""

GROUPS = ('identity', 'visuals', 'architecture', 'structure', 'dependencies', 'quality',
          'build', 'installer', 'security', 'source', 'release', 'rules')
FAMILIES = {
    'python': ('Python', ('pyproject.toml', 'setup.cfg', 'requirements*.txt', '*.py', '*.spec')),
    'javascript': ('JavaScript / TypeScript', ('package.json', '*config.js/ts', 'tsconfig.json', 'yarn.lock')),
    'dotnet': ('.NET', ('*.csproj', '*.fsproj', '*.vbproj', '*.props', '*.appxmanifest')),
    'cpp': ('C / C++', ('CMakeLists.txt', '*.vcxproj', 'meson.build', '*.pro')),
    'rust': ('Rust', ('Cargo.toml', 'Cargo.lock', 'tauri.conf.json')),
    'jvm': ('Java / Kotlin', ('pom.xml', '*.gradle', '*.gradle.kts')),
    'go': ('Go', ('go.mod', 'go.work', 'wails.json', 'FyneApp.toml')),
    'flutter': ('Flutter / Dart', ('pubspec.yaml', 'pubspec.yml', 'pubspec.lock', 'analysis_options.yaml', 'dart_test.yaml')),
    'apple': ('Swift / Objective-C', ('Info.plist (XML)', 'Package.swift (literal)', 'project.pbxproj (candidate)')),
    'mobile': ('Mobil', ()),
    'web': ('Web', ()),
    'extensions': ('Tarayıcı eklentileri', ('manifest.json',)),
    'games': ('Oyun teknolojileri', ('project.godot', 'export_presets.cfg', '*.uproject',
                                    'Config/DefaultGame.ini', 'ProjectSettings/ProjectSettings.asset',
                                    'Packages/manifest.json', '*.yyp', 'options/windows/options_windows.yy')),
    'other': ('Diğerleri', ()),
}
PREFIXES = {
    'python': ('python.', 'pyside', 'pyqt', 'qt.', 'pyinstaller.', 'nuitka.', 'briefcase.', 'tkinter.', 'kivy.', 'flet.', 'flask.', 'django.', 'fastapi.', 'streamlit.', 'buildozer.'),
    'javascript': ('package.', 'electron', 'typescript.', 'next.', 'react.', 'vue.', 'angular.', 'vite.', 'webpack.', 'js-'),
    'dotnet': ('msbuild.', 'nuget.', 'dotnet.'),
    'cpp': ('cmake.', 'meson.', 'qmake.', 'vcpkg.', 'vcxproj.', 'conan.'),
    'rust': ('cargo.', 'tauri.', 'rust.'),
    'jvm': ('maven.', 'gradle.'),
    'go': ('go.', 'wails.', 'fyne.', 'goreleaser.'),
    'flutter': ('flutter.', 'dart.'),
    'apple': ('apple.', 'swift.'),
    'extensions': ('extension-manifest.', 'manifest.icons.', 'manifest_version', 'extension.'),
    'mobile': ('android.', 'capacitor.', 'mobile.'),
    'web': ('pwa.',),
    'other': ('php.', 'ruby.', 'elixir.', 'zig.', 'other.'),
    'games': ('godot.', 'unity.', 'unreal.', 'gamemaker.'),
}
CAPABILITIES = {
    'dotnet': {'identity', 'visuals', 'architecture', 'structure', 'dependencies', 'quality', 'build', 'installer', 'source'},
    'cpp': {'identity', 'visuals', 'architecture', 'structure', 'dependencies', 'quality', 'build', 'installer', 'source'},
    'rust': {'identity', 'visuals', 'architecture', 'structure', 'dependencies', 'quality', 'build', 'installer', 'release', 'security'},
    'go': {'identity', 'visuals', 'architecture', 'structure', 'dependencies', 'quality', 'build', 'installer', 'release'},
    'jvm': {'identity', 'architecture', 'structure', 'dependencies', 'quality', 'build', 'installer', 'security', 'source'},
    'flutter': {'identity', 'architecture', 'structure', 'dependencies', 'quality', 'build', 'visuals'},
    'apple': {'identity', 'architecture', 'dependencies', 'quality', 'build', 'security', 'visuals'},
    'extensions': {'identity', 'architecture', 'security', 'visuals', 'release'},
    'games': {'identity', 'architecture', 'dependencies', 'quality', 'build', 'security', 'visuals'},
    'mobile': {'architecture', 'build'},
    'web': {'architecture', 'visuals'},
    'other': {'dependencies', 'build'},
}
UNSUPPORTED = {
    'dotnet': ('MSBuild conditions/imports/property expansion', 'generated assembly verification'),
    'cpp': ('CMake/Make/Meson evaluation and computed targets', 'binary output verification'),
    'rust': ('Cargo build.rs/macros/workspace inheritance evaluation', 'generated binary verification'),
    'go': ('Go build tags/cgo/runtime evaluation', 'generated binary verification'),
    'jvm': ('Gradle execution/version interpolation/profile activation', 'generated JAR verification'),
    'flutter': ('computed Dart expressions', 'generated build output verification'),
    'apple': ('binary plist', 'computed Swift expressions', 'Xcode build-setting expansion'),
    'mobile': ('Android/iOS/RN/Capacitor/Ionic runtime and build output unverified',),
    'web': ('PWA/SSR/SSG/WebAssembly dedicated family assessment',),
    'games': ('dynamic engine scripts', 'Unity icon GUID resolution', 'Unreal packaging settings',
              'generated installer verification', 'engine signature verification'),
    'other': ('Delphi/Lazarus/Pascal/Lua/Haskell unsupported; Ruby/PHP/Elixir/Zig only filename candidates',),
}


def assess_families(groups, active):
    output = {}
    for family, (label, formats) in FAMILIES.items():
        records = {group: [] for group in GROUPS}
        prefixes = PREFIXES.get(family, ())
        for group, items in groups.items():
            for item in items:
                if prefixes and item['rule'].startswith(prefixes):
                    records[group].append(item)
                    if item['field'] in ('declared_name', 'declared_version', 'application_id',
                                         'bundle_name', 'extension_name', 'extension_version'):
                        records['identity'].append(item)
        # Existing family-specific assessments retain their own authority.
        # Unscoped observations never become evidence for an unrelated family.
        records['rules'] = [item for group, items in records.items() if group != 'identity'
                            for item in items][:120]
        for group in GROUPS:
            specific = (group in CAPABILITIES.get(family, set())
                        or group == 'rules' and family in CAPABILITIES)
            observed = records[group]
            fields = {}
            for item in observed:
                fields.setdefault((item['source'], item['field']), set()).add(item['value'])
            conflicts = any(len(values) > 1 for values in fields.values())
            records[group] = {
                'reader_implemented': True if specific or observed else None if family in (
                    'python', 'javascript', 'dotnet', 'cpp', 'rust', 'jvm', 'go') else False,
                'reader_status': 'partial' if specific or observed else 'existing-family-assessment' if family in (
                    'python', 'javascript', 'dotnet', 'cpp', 'rust', 'jvm', 'go') else 'not-implemented',
                'evidence_found': bool(observed),
                'scope': 'source-component' if observed else 'unassigned',
                'status': 'conflicting' if conflicts else 'candidate' if observed and all(
                    item.get('confidence') == 'candidate' for item in observed) else 'declared' if observed else
                    'missing' if specific else 'unassessed',
                'evidence': observed,
                'runtime_verified': False,
                'applicability': 'unassessed',
                'rules': sorted({item['rule'] for item in observed}),
                'supported_formats': list(formats),
                'unsupported_formats': list(UNSUPPORTED.get(family, ('full format coverage not assessed',))),
            }
        if family in ('dotnet', 'cpp', 'rust', 'go', 'jvm'):
            owners = {item.get('component', '.') for items in records.values() for item in items.get('evidence', [])}
            for group, record in records.items():
                shared = [item for item in groups.get(group, [])
                          if item.get('component', '.') in owners
                          and (item['rule'].startswith('project.') or item['rule'] in (
                              'security-policy', 'github-workflow', 'asset-filename'))]
                record['specific_evidence'] = record['evidence']
                record['project_shared_evidence'] = shared
                if shared and not record['evidence']:
                    record['reader_implemented'] = True
                    record['reader_status'] = 'shared_only'
                    record['scope'] = 'project-shared'
                    record['evidence_found'] = True
                    record['status'] = 'candidate' if all(item['confidence'] == 'candidate' for item in shared) else 'declared'
                    record['rules'] = sorted({item['rule'] for item in shared})
        output[family] = {'label': label, 'detected': family in active or any(
            record['evidence_found'] for record in records.values()), 'groups': records}
    from source_intelligence_games_coverage import assess_games
    return {'schema': 1, 'group_names': list(GROUPS), 'families': output,
            'game_subtechnologies': assess_games(groups),
            'execution_authorized': False}
