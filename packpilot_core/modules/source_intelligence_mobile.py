"""Bounded Android XML metadata evidence. Static declarations are not install proof."""
import re
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath

_ANDROID = '{http://schemas.android.com/apk/res/android}'


def inspect_mobile(files, read, add):
    for path in sorted(files):
        if PurePosixPath(path).name != 'AndroidManifest.xml':
            continue
        raw = read(path)
        if not isinstance(raw, str) or len(raw) > 128 * 1024 or '<!DOCTYPE' in raw.upper() or '<!ENTITY' in raw.upper():
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        if root.tag != 'manifest':
            continue
        for field, value in (
            ('package_name', root.attrib.get('package')),
            ('version_name', root.attrib.get(_ANDROID + 'versionName')),
            ('version_code', root.attrib.get(_ANDROID + 'versionCode')),
        ):
            if isinstance(value, str) and 0 < len(value) <= 160 and value.isprintable():
                add('identity', field, value, path, 'mobile.android_manifest.' + field, 'declared')
        for child in root:
            if child.tag != 'application':
                continue
            for field, attr, group in (
                ('app_label_reference', _ANDROID + 'label', 'identity'),
                ('app_icon_reference', _ANDROID + 'icon', 'visuals'),
                ('app_round_icon_reference', _ANDROID + 'roundIcon', 'visuals'),
            ):
                value = child.attrib.get(attr)
                if isinstance(value, str) and value.startswith('@') and len(value) < 160 and value.isprintable():
                    # Android resource refs are not resolved here: no imaginary icon path.
                    add(group, field, value, path, 'mobile.android_manifest.' + field, 'declared')
            break

        # Resolve only an explicitly referenced string from the same Android
        # module. Never search sibling applications or evaluate resource expressions.
        application = next((node for node in root if node.tag == 'application'), None)
        label = application.attrib.get(_ANDROID + 'label', '') if application is not None else ''
        if not re.fullmatch(r'@string/[A-Za-z_][A-Za-z0-9_]*', label):
            continue
        module = PurePosixPath(path).parent
        if module.name != 'main' or module.parent.name != 'src':
            continue
        string_path = (module / 'res' / 'values' / 'strings.xml').as_posix()
        if string_path not in files:
            continue
        strings = read(string_path)
        if not isinstance(strings, str) or len(strings) > 128 * 1024 or any(
                marker in strings.upper() for marker in ('<!DOCTYPE', '<!ENTITY')):
            continue
        try:
            resources = ET.fromstring(strings)
        except ET.ParseError:
            continue
        if resources.tag != 'resources':
            continue
        wanted = label.split('/', 1)[1]
        matching = [node for node in resources if node.tag == 'string' and node.get('name') == wanted]
        if len(matching) != 1 or list(matching[0]):
            continue
        text_value = matching[0].text
        if (isinstance(text_value, str) and 0 < len(text_value.strip()) <= 160
                and text_value.strip().isprintable() and not text_value.strip().startswith('@')):
            add('identity', 'app_display_name', text_value.strip(), string_path,
                'mobile.android_strings.app_label', 'declared')
