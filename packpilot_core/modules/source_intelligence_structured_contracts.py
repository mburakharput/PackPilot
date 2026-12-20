"""Literal cross-family policy/release declarations; no tools or source execution."""
import json
from pathlib import PurePosixPath
import plistlib
import re
import xml.etree.ElementTree as ET

NAMES = {'capacitor.config.json', 'AndroidManifest.xml', 'network_security_config.xml',
         'dotnet-tools.json', 'NuGet.Config', 'nuget.config', 'vcpkg-configuration.json',
         'CPackConfig.cmake', 'CPackSourceConfig.cmake', 'deny.toml', 'audit.toml',
         'dist-workspace.toml', 'verification-metadata.xml', 'jpackage.properties',
         'ExportOptions.plist', 'Package.resolved', 'pubspec_overrides.yaml',
         'flutter_launcher_icons.yaml', 'flutter_native_splash.yaml', 'dart_test.yaml',
         'Packages/packages-lock.json', 'packages-lock.json', 'composer.json'}


def _literal(value, limit=200):
    return value if (isinstance(value, str) and 0 < len(value) <= limit and value.isprintable()
        and not any(char in value for char in ('${', '$(', '{{', '<', '>', '\x00'))) else None


def _xml(raw):
    if not isinstance(raw, str) or len(raw) > 128 * 1024 or re.search(r'<!\s*(DOCTYPE|ENTITY)', raw, re.I):
        return None
    try:
        root = ET.fromstring(raw)
        if sum(1 for _ in root.iter()) > 4000:
            return None
        return root
    except (ValueError, ET.ParseError, RecursionError):
        return None


def _tag(element):
    return element.tag.rsplit('}', 1)[-1]


def inspect_structured_contracts(files, active, get, add):
    candidates = [path for path in sorted(files) if PurePosixPath(path).name in NAMES
                  or path.endswith('.ruleset')][:160]
    for path in candidates:
        name = PurePosixPath(path).name
        raw = get(path)
        if name == 'capacitor.config.json' and 'mobile' in active and isinstance(raw, dict):
            for field, group in (('appId', 'identity'), ('appName', 'identity'), ('webDir', 'structure')):
                value = _literal(raw.get(field))
                if value and (field != 'webDir' or not PurePosixPath(value).is_absolute()
                              and '..' not in PurePosixPath(value).parts and ':' not in value and '\\' not in value):
                    add(group, 'capacitor_' + field, value, path, 'capacitor.config.' + field, 'declared')
            server = raw.get('server')
            if isinstance(server, dict) and isinstance(server.get('cleartext'), bool):
                add('security', 'cleartext_enabled', str(server['cleartext']).lower(), path, 'capacitor.server.cleartext', 'declared')
        elif name == 'AndroidManifest.xml' and 'mobile' in active:
            root = _xml(raw)
            if root is None or root.tag != 'manifest':
                continue
            android = '{http://schemas.android.com/apk/res/android}'
            for node in root:
                if node.tag == 'uses-sdk':
                    for key in ('minSdkVersion', 'targetSdkVersion', 'maxSdkVersion'):
                        value = node.get(android + key, '')
                        if value.isdigit() and len(value) <= 3:
                            add('build', key, value, path, 'mobile.android.sdk.' + key, 'declared')
                if node.tag == 'uses-permission':
                    value = node.get(android + 'name', '')
                    if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,180}', value):
                        add('security', 'permission', value, path, 'mobile.android.permission', 'declared')
                if node.tag != 'application':
                    continue
                for key in ('debuggable', 'usesCleartextTraffic', 'allowBackup'):
                    value = node.get(android + key)
                    if value in ('true', 'false'):
                        add('security', key, value, path, 'mobile.android.application.' + key, 'declared')
                label = node.get(android + 'label', '')
                if label and not label.startswith('@') and _literal(label):
                    add('identity', 'app_display_name', label, path, 'mobile.android.literal-label', 'declared')
                resource = node.get(android + 'icon', '')
                match = re.fullmatch(r'@(mipmap|drawable)/([A-Za-z_][A-Za-z0-9_]*)', resource)
                module = PurePosixPath(path).parent
                if match and module.name == 'main' and module.parent.name == 'src':
                    images = [item for item in files if PurePosixPath(item).parent.parent == module / 'res'
                              and PurePosixPath(item).parent.name.split('-')[0] == match[1]
                              and PurePosixPath(item).stem == match[2] and item.endswith(('.png', '.webp'))]
                    for image in sorted(images)[:20]:
                        add('visuals', 'android_icon_file', image, path, 'mobile.android.icon-resource', 'declared')
                for child in list(node)[:100]:
                    if child.tag in ('activity', 'activity-alias', 'service', 'receiver', 'provider'):
                        exported = child.get(android + 'exported')
                        if exported in ('true', 'false'):
                            add('security', child.tag + '_exported', exported, path, 'mobile.android.exported', 'declared')
        elif name == 'network_security_config.xml' and 'mobile' in active:
            root = _xml(raw)
            if root is not None and root.tag == 'network-security-config':
                for node in root.iter():
                    value = node.get('cleartextTrafficPermitted')
                    if value in ('true', 'false'):
                        add('security', 'cleartextTrafficPermitted', value, path, 'mobile.network-security.cleartext', 'declared')
        elif name == 'dotnet-tools.json' and 'dotnet' in active and isinstance(raw, dict):
            tools = raw.get('tools')
            for package, definition in list(sorted(tools.items()))[:60] if isinstance(tools, dict) else ():
                if re.fullmatch(r'[A-Za-z0-9_.-]{1,120}', package) and isinstance(definition, dict):
                    version = _literal(definition.get('version'), 80)
                    if version and re.fullmatch(r'[0-9][0-9A-Za-z.*+-]*', version):
                        add('source', 'dotnet_tool', package + '@' + version, path, 'dotnet.tools.literal', 'declared')
        elif (name.endswith('.ruleset') or name.lower() == 'nuget.config') and 'dotnet' in active:
            root = _xml(raw)
            if root is None:
                continue
            for node in root.iter():
                if name.endswith('.ruleset') and _tag(node) == 'Rule':
                    rule, action = node.get('Id', ''), node.get('Action', '')
                    if re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', rule) and action in ('Error', 'Warning', 'Info', 'Hidden', 'None'):
                        add('security', 'analyzer_rule', rule + ':' + action, path, 'dotnet.ruleset.rule', 'declared')
                # Source names only. Credentials and private feed URLs are never copied.
                if name.lower() == 'nuget.config' and _tag(node) == 'packageSources':
                    for child in list(node)[:40]:
                        key = child.get('key', '')
                        if _tag(child) == 'add' and re.fullmatch(r'[A-Za-z0-9_. -]{1,100}', key):
                            add('source', 'package_source_name', key, path, 'nuget.source.name', 'declared')
        elif name == 'vcpkg-configuration.json' and 'cpp' in active and isinstance(raw, dict):
            registries = [raw.get('default-registry')] + (raw.get('registries') if isinstance(raw.get('registries'), list) else [])
            for registry in registries[:40]:
                if not isinstance(registry, dict):
                    continue
                kind, baseline = registry.get('kind'), registry.get('baseline')
                if kind in ('builtin', 'filesystem', 'git', 'artifact'):
                    add('source', 'registry_kind', kind, path, 'vcpkg.registry.kind', 'declared')
                if isinstance(baseline, str) and re.fullmatch(r'[0-9a-fA-F]{40}', baseline):
                    add('source', 'registry_baseline', baseline.lower(), path, 'vcpkg.registry.baseline', 'declared')
        elif name in ('CPackConfig.cmake', 'CPackSourceConfig.cmake') and 'cpp' in active and isinstance(raw, str):
            for match in re.finditer(r'(?m)^\s*set\(\s*(CPACK_PACKAGE_NAME|CPACK_PACKAGE_VERSION|CPACK_GENERATOR)\s+"([A-Za-z0-9_. +;-]{1,160})"\s*\)\s*$', raw):
                add('release', match[1].lower(), match[2], path, 'cpp.cpack.literal', 'declared')
        elif name in ('deny.toml', 'audit.toml', 'dist-workspace.toml') and 'rust' in active and isinstance(raw, dict):
            for section, key in (('licenses', 'allow'), ('advisories', 'ignore'), ('dist', 'targets')):
                value = raw.get(section)
                value = value.get(key) if isinstance(value, dict) else None
                if isinstance(value, list):
                    for item in value[:60]:
                        if isinstance(item, str) and re.fullmatch(r'[A-Za-z0-9_.+*-]{1,100}', item):
                            add('release' if section == 'dist' else 'security', section + '_' + key,
                                item, path, 'cargo.policy.' + section + '.' + key, 'declared')
        elif name == 'verification-metadata.xml' and 'jvm' in active:
            root = _xml(raw)
            if root is not None:
                for node in root.iter():
                    if _tag(node) in ('sha256', 'sha512'):
                        digest = node.get('value', '')
                        length = 64 if _tag(node) == 'sha256' else 128
                        if re.fullmatch(r'[0-9a-fA-F]{' + str(length) + '}', digest):
                            add('security', 'declared_' + _tag(node), digest.lower(), path, 'gradle.verification.digest', 'declared')
        elif name == 'jpackage.properties' and 'jvm' in active and isinstance(raw, str):
            for line in raw.splitlines()[:1000]:
                match = re.fullmatch(r'\s*(name|app-version|main-class|type)\s*=\s*([A-Za-z0-9_. -]{1,160})\s*', line)
                if match:
                    add('release', 'jpackage_' + match[1], match[2].strip(), path, 'jvm.jpackage.literal', 'declared')
        elif name == 'ExportOptions.plist' and 'apple' in active and isinstance(raw, str):
            if re.search(r'<!\s*(DOCTYPE|ENTITY)', raw, re.I):
                # Apple's fixed public plist DTD is not fetched by plistlib;
                # remove only that exact declaration, never an internal subset.
                raw = re.sub(r'<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">', '', raw)
            if re.search(r'<!\s*(DOCTYPE|ENTITY)', raw, re.I):
                continue
            try:
                document = plistlib.loads(raw.encode())
            except (ValueError, ET.ParseError, plistlib.InvalidFileException):
                continue
            if isinstance(document, dict):
                for key in ('method', 'destination', 'signingStyle'):
                    value = _literal(document.get(key), 100)
                    if value and re.fullmatch(r'[A-Za-z0-9_-]+', value):
                        add('release' if key != 'signingStyle' else 'security', 'export_' + key,
                            value, path, 'apple.export.' + key, 'declared')
        elif name == 'Package.resolved' and 'apple' in active and isinstance(raw, dict):
            pins = raw.get('pins')
            if not isinstance(pins, list):
                pins = raw.get('object', {}).get('pins', []) if isinstance(raw.get('object'), dict) else []
            for pin in pins[:60] if isinstance(pins, list) else ():
                state = pin.get('state') if isinstance(pin, dict) else None
                version = _literal(state.get('version'), 80) if isinstance(state, dict) else None
                identity = pin.get('identity') or pin.get('package') if isinstance(pin, dict) else None
                if version and isinstance(identity, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,120}', identity):
                    add('dependencies', 'swift_locked_package', identity + '@' + version, path, 'apple.swiftpm.pin', 'declared')
        elif name == 'packages-lock.json' and 'games' in active and path.lower().endswith('packages/packages-lock.json') and isinstance(raw, dict):
            dependencies = raw.get('dependencies')
            for package, info in list(sorted(dependencies.items()))[:80] if isinstance(dependencies, dict) else ():
                version = _literal(info.get('version'), 80) if isinstance(info, dict) else None
                if (re.fullmatch(r'com\.[A-Za-z0-9_.-]{1,100}', package) and version
                        and re.fullmatch(r'[0-9][A-Za-z0-9_.+-]*', version)):
                    add('source', 'unity_locked_package', package + '@' + version, path, 'unity.lock.package', 'declared')
        elif name in ('flutter_launcher_icons.yaml', 'flutter_native_splash.yaml', 'pubspec_overrides.yaml', 'dart_test.yaml') and 'flutter' in active and isinstance(raw, str):
            for line in raw.splitlines()[:2000]:
                match = re.fullmatch(r'''\s*(image_path|image|android|ios|test_on|concurrency):\s*["']?([A-Za-z0-9_./ -]{1,160})["']?\s*''', line)
                if match and not PurePosixPath(match[2]).is_absolute() and '..' not in PurePosixPath(match[2]).parts:
                    group = 'quality' if name == 'dart_test.yaml' else 'visuals'
                    add(group, match[1], match[2], path, 'flutter.literal.' + name, 'declared')
        elif name == 'composer.json' and 'other' in active and isinstance(raw, dict):
            for group in ('require-dev', 'scripts'):
                values = raw.get(group)
                if isinstance(values, dict):
                    for key in sorted(values)[:50]:
                        if re.fullmatch(r'[A-Za-z0-9_./:@-]{1,100}', key):
                            add('quality' if group == 'require-dev' else 'build', 'composer_' + group,
                                key, path, 'other.composer.' + group, 'declared')
