"""Bounded Flutter/Dart declarations, shared by local, archive and GitHub readers."""
from pathlib import PurePosixPath
import re

from source_intelligence_electron import config_object

FLUTTER_FILES = {'pubspec.yaml', 'pubspec.yml', 'pubspec.lock', 'analysis_options.yaml', 'dart_test.yaml'}


def _relative(base, value, files):
    if not isinstance(value, str) or not value or any(c in value for c in '\\:\x00'):
        return ''
    path = PurePosixPath(value)
    if path.is_absolute() or '..' in path.parts:
        return ''
    target = (PurePosixPath(base) / path).as_posix()
    return target if target in files else ''


def inspect_flutter(files, get, add):
    for source in sorted(path for path in files if PurePosixPath(path).name in ('pubspec.yaml', 'pubspec.yml'))[:80]:
        document = config_object(source, get(source))
        if not document:
            continue
        base = PurePosixPath(source).parent
        dependencies = document.get('dependencies')
        flutter = isinstance(dependencies, dict) and isinstance(dependencies.get('flutter'), dict) and dependencies['flutter'].get('sdk') == 'flutter'
        prefix = 'flutter.' if flutter else 'dart.'
        add('architecture', 'framework', 'Flutter' if flutter else 'Dart', source, prefix + 'pubspec', 'declared')
        for key in ('name', 'version', 'description'):
            value = document.get(key)
            if isinstance(value, str):
                add('architecture', 'declared_' + key, value, source, prefix + key, 'declared')
        for key in ('environment', 'dependencies', 'dev_dependencies', 'dependency_overrides'):
            entries = document.get(key)
            if not isinstance(entries, dict):
                continue
            for name, value in list(entries.items())[:100]:
                if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9.-]{0,99}', name):
                    continue
                if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_^~<>=.*+| -]{1,120}', value):
                    add('dependencies', key, name + '@' + value, source, prefix + key, 'declared')
                elif isinstance(value, dict):
                    # Dependency kind is useful without exposing private Git URLs.
                    kind = next((item for item in ('sdk', 'git', 'path', 'hosted') if item in value), None)
                    if kind:
                        add('dependencies', key, name + ' (' + kind + ')', source, prefix + key, 'declared')
                if key == 'dev_dependencies' and name in ('flutter_test', 'test', 'flutter_lints', 'lints', 'integration_test'):
                    add('quality', 'tool', name, source, prefix + key, 'declared')
        flutter_config = document.get('flutter')
        if isinstance(flutter_config, dict):
            for key in ('uses-material-design', 'generate'):
                if isinstance(flutter_config.get(key), bool):
                    add('build', key, str(flutter_config[key]).lower(), source, prefix + key, 'declared')
            assets = flutter_config.get('assets')
            if isinstance(assets, list):
                for asset in assets[:64]:
                    target = _relative(base, asset, files)
                    if target:
                        add('visuals', 'declared_asset', target, source, prefix + 'assets', 'declared')
        launchers = document.get('flutter_launcher_icons')
        if isinstance(launchers, dict):
            for key in ('image_path', 'image_path_android', 'image_path_ios'):
                target = _relative(base, launchers.get(key), files)
                if target:
                    add('visuals', 'declared_icon', target, source, prefix + 'launcher_icons.' + key, 'declared')
        for platform, marker in (('Windows', 'windows/CMakeLists.txt'), ('Linux', 'linux/CMakeLists.txt'),
                                 ('macOS', 'macos/Runner/Info.plist'), ('iOS', 'ios/Runner/Info.plist'),
                                 ('Android', 'android/app/src/main/AndroidManifest.xml'), ('Web', 'web/index.html')):
            path = (base / marker).as_posix()
            if flutter and path in files:
                add('structure', 'platform_scaffold', platform, path, prefix + 'platform-scaffold', 'candidate')
        entry = _relative(base, 'lib/main.dart', files)
        if entry:
            add('architecture', 'entry_candidate', entry, source, prefix + 'entry-filename', 'candidate')
        for name, group in (('analysis_options.yaml', 'quality'), ('dart_test.yaml', 'quality'), ('pubspec.lock', 'dependencies')):
            path = (base / name).as_posix()
            if path in files:
                settings = config_object('pubspec.yaml' if name == 'pubspec.lock' else path, get(path))
                if settings:
                    add(group, 'configuration', name, path, prefix + name, 'declared')
        lock_path = (base / 'pubspec.lock').as_posix()
        lock = config_object('pubspec.yaml', get(lock_path)) if lock_path in files else {}
        packages = lock.get('packages')
        if isinstance(packages, dict):
            for name, package in list(packages.items())[:100]:
                version = package.get('version') if isinstance(package, dict) else None
                if isinstance(version, str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}(?:[+-][A-Za-z0-9.-]+)?', version):
                    add('dependencies', 'locked_package', name + '@' + version, lock_path, prefix + 'pubspec.lock.version', 'declared')
