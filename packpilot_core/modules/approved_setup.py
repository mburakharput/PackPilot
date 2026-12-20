"""Capture the Expert Mode form as a separate, immutable installer input."""

import hashlib
import json
from pathlib import Path

from package_customization_rules import DEFAULTS, parse_preferences


def render(values):
    from generic_exe import package_name
    from generic_windows_setup import valid_version
    from inno_package_customization import safe_setup_basename

    form = {key: values[key] for key in ('name', 'publisher', 'version', 'output', *DEFAULTS)}
    if not all(isinstance(value, str) for value in form.values()):
        raise ValueError('Paket yapılandırması geçersiz.')
    form['name'] = package_name(form['name'])
    if not valid_version(form['version']) or not form['publisher']:
        raise ValueError('Paket sürümü ve yayıncı gerekli.')
    if any(char in form['publisher'] + form['name'] for char in '\r\n\x00"{};'):
        raise ValueError('Paket adı veya yayıncı geçersiz.')
    parse_preferences(json.dumps({key: form[key] for key in DEFAULTS}, ensure_ascii=False))
    safe_setup_basename(form['setup_name'], form['name'], form['version'])
    if form['icon']:
        from local_source_prepare import _path_has_link_component
        icon = Path(form['icon']).expanduser()
        if (_path_has_link_component(icon) or not icon.is_file() or icon.suffix.lower() != '.ico'
                or not 0 < icon.stat().st_size <= 1024 * 1024):
            raise ValueError('Kurulum simgesi mevcut ve 1 MB altında bir ICO dosyası olmalı.')
        form['icon'] = str(icon.resolve())
        icon_hash = hashlib.sha256(icon.read_bytes()).hexdigest()
    else:
        icon_hash = ''
    payload = json.dumps({'form': form, 'icon_sha256': icon_hash}, ensure_ascii=False, sort_keys=True)
    return ('; PackPilot approved installer settings\n; ' + payload + '\n'
            + f'#define PackPilotApprovedName "{form["name"]}"\n'
            + f'#define PackPilotApprovedPublisher "{form["publisher"]}"\n'
            + f'#define PackPilotApprovedVersion "{form["version"]}"\n').encode('utf-8')


def read(path, digest):
    from local_source_prepare import _path_has_link_component

    file = Path(path)
    if _path_has_link_component(file) or not file.is_file() or file.stat().st_size > 16384:
        raise ValueError('Onaylanan paket betiği okunamadı.')
    content = file.read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError('Paket betiği onaydan sonra değişti.')
    try:
        text = content.decode('utf-8')
        record = json.loads(text.splitlines()[1][2:])
        form = record['form']
        expected = render(form)
    except (IndexError, KeyError, TypeError, UnicodeError) as exc:
        raise ValueError('Onaylanan paket betiğinin biçimi geçersiz.') from exc
    if expected != content:
        raise ValueError('Paket ayarları veya kurulum simgesi onaydan sonra değişti.')
    return form, text


def bind_identity(script, approved):
    """Use the approved identity in the actual Setup section."""
    from inno_package_customization import _set_key

    for key, macro in (('AppName', 'Name'), ('AppPublisher', 'Publisher'), ('AppVersion', 'Version')):
        script = _set_key(script, key, '{#PackPilotApproved' + macro + '}')
    return approved + '\n' + script
