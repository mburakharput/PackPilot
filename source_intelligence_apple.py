"""Static Apple property lists and literal Swift package declarations."""
from pathlib import PurePosixPath
import plistlib
import re

APPLE_FILES = {'Package.swift', 'Package.resolved', 'Info.plist', 'project.pbxproj', 'Contents.json'}


def inspect_apple(files, get, add):
    for source in sorted(path for path in files if PurePosixPath(path).name in APPLE_FILES)[:100]:
        raw = get(source)
        if not isinstance(raw, str) or len(raw) > 128 * 1024:
            continue
        name = PurePosixPath(source).name
        if name == 'Info.plist':
            if '<!ENTITY' in raw.upper() or '<!DOCTYPE' in raw.upper() and not re.search(
                    r'<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1\.0//EN" "http://www.apple.com/DTDs/PropertyList-1\.0.dtd">', raw):
                continue
            try:
                document = plistlib.loads(raw.encode('utf-8'))
            except (ValueError, TypeError, plistlib.InvalidFileException, OverflowError):
                continue
            if not isinstance(document, dict):
                continue
            add('architecture', 'framework', 'Apple Bundle', source, 'apple.plist', 'declared')
            for key, field in (('CFBundleDisplayName', 'declared_name'), ('CFBundleName', 'bundle_name'),
                               ('CFBundleShortVersionString', 'declared_version'), ('CFBundleVersion', 'build_version'),
                               ('CFBundleIdentifier', 'application_id'), ('CFBundleExecutable', 'bundle_executable'),
                               ('MinimumOSVersion', 'minimum_os')):
                value = document.get(key)
                if isinstance(value, str) and not any(token in value for token in ('$(','${')):
                    add('architecture', field, value, source, 'apple.plist.' + key, 'declared')
            for key in ('NSAppTransportSecurity', 'NSCameraUsageDescription', 'NSMicrophoneUsageDescription'):
                if key in document:
                    add('security', 'privacy_declaration', key, source, 'apple.plist.' + key, 'declared')
            # Bundle icon names may refer to compiled asset catalogues.
            for key in ('CFBundleIconFile', 'CFBundleIconName'):
                if isinstance(document.get(key), str):
                    add('visuals', 'bundle_icon_declaration', document[key], source, 'apple.plist.' + key, 'declared')
        elif name == 'Package.swift':
            match = re.search(r'(?m)^\s*//\s*swift-tools-version:\s*([0-9.]+)\s*$', raw)
            if match:
                add('dependencies', 'swift_tools_version', match[1], source, 'swift.tools-version', 'declared')
            # Only an anchored Package initializer with a literal name is read.
            package = re.search(r'\blet\s+package\s*=\s*Package\s*\(\s*name\s*:\s*"([^"\\\r\n]{1,160})"', raw)
            if package:
                add('architecture', 'declared_name', package[1], source, 'swift.package.name', 'declared')
                add('build', 'system', 'Swift Package Manager', source, 'swift.package', 'declared')
            if re.search(r'\.testTarget\s*\(\s*name\s*:\s*"[^"\\\r\n]+"', raw):
                add('quality', 'test_target_declared', True, source, 'swift.testTarget', 'candidate')
        elif name == 'project.pbxproj':
            add('build', 'system', 'Xcode', source, 'apple.xcode-project', 'candidate')
