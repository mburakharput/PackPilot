"""Discover declared public build settings without reading project secrets."""
import re
from pathlib import Path

TEMPLATES = {
    '.env.local.example': '.env.local',
    '.env.example': '.env',
    '.env.sample': '.env',
    '.env.template': '.env',
}
PUBLIC_PREFIXES = ('NEXT_PUBLIC_', 'VITE_', 'REACT_APP_', 'VUE_APP_', 'PUBLIC_')
ASSIGNMENT = re.compile(r'(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=\s*(.*)')


def assignments(path):
    path = Path(path)
    if path.is_symlink() or path.is_junction() or not path.is_file():
        raise ValueError('Geçerli bir yapılandırma dosyası seçin.')
    with path.open('rb') as stream:
        raw = stream.read(128 * 1024 + 1)
    if len(raw) > 128 * 1024:
        raise ValueError('Yapılandırma dosyası çok büyük.')
    for line in raw.decode('utf-8-sig').splitlines():
        match = ASSIGNMENT.fullmatch(line.strip())
        if match:
            name, value = match.groups()
            yield name, value.strip().strip('"\'')


def required_public_settings(root, technology):
    if technology not in {'web', 'node', 'electron', 'browser-extension'}:
        return None, ()
    for template, filename in TEMPLATES.items():
        path = root / template
        if path.is_file():
            names = tuple(sorted({key for key, _ in assignments(path)
                                  if key.startswith(PUBLIC_PREFIXES)
                                  and not any(word in key for word in ('SECRET', 'PASSWORD', 'PRIVATE', 'SERVICE_ROLE'))}))
            if names:
                return filename, names
    if technology == 'electron':
        from electron_project import inspect_project
        desktop = inspect_project(root)
        if desktop and desktop['nextjs']:
            from next_electron_adapter import public_fields
            names = public_fields(root)
            if names:
                return '.env.local', names
    return None, ()


def selected_values(path, names):
    allowed = set(names)
    values = {}
    for key, value in assignments(path):
        if key in allowed:
            if key in values:
                raise ValueError('Yapılandırma dosyasında yinelenen alan var: ' + key)
            values[key] = value
    return values


def validate_selected_config(path, required_names=()):
    """Check allowed public fields before retry; never return or log values.

    `selected_values` itself filters to approved keys. Unexpected fields can be
    present in user files, but are not forwarded to the child environment.
    """
    names = tuple(required_names)
    if any(not isinstance(key, str) or not key.startswith(PUBLIC_PREFIXES)
           or any(word in key for word in ('SECRET', 'PASSWORD', 'PRIVATE', 'SERVICE_ROLE'))
           for key in names):
        raise ValueError('Gerekli alan bildirimi güvenli değil.')
    values = selected_values(path, names)
    missing = [key for key in names if not values.get(key)]
    if missing:
        raise ValueError('Seçilen dosyada gerekli alanlar eksik: ' + ', '.join(missing))
    return tuple(sorted(values))
