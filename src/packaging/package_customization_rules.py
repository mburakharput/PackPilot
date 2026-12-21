"""Pure, fail-closed package preference schema.

Preferences are requests, not proof that a build adapter applied them.
"""

DEFAULT_SETUP_NAME_PATTERN = '{name}-{version}-{bit}.exe'

DEFAULTS = {
    'setup_name': '', 'icon': '', 'installation': 'default',
    'desktop_shortcut': 'recipe', 'start_shortcut': 'recipe',
    'launch_after_install': 'recipe', 'uninstall_data': 'recipe',
    'setup_language': 'recipe', 'compression': 'recipe',
}


INNO_SUPPORTED = frozenset((
    'setup_name', 'icon', 'installation', 'desktop_shortcut',
    'start_shortcut', 'launch_after_install', 'compression', 'setup_language',
))


def validate_settings(settings, *, adapter='none'):
    """Reject override values that the selected backend cannot implement."""
    if not isinstance(settings, dict):
        return ['Paket tercihi geçerli değil.']
    allowed = INNO_SUPPORTED if adapter in ('inno', 'inno-payload') else frozenset()
    if adapter == 'inno-payload':
        allowed |= {'uninstall_data'}
    return [f'{key}: Seçilen derleme tarifi bu özelleştirmeyi desteklemiyor.'
            for key, default in DEFAULTS.items()
            if settings.get(key, default) != default and key not in allowed]



def merged_preferences(global_preferences, application_preferences, operation_preferences=None):
    """Explicit three-level precedence; never mutate any caller-owned dictionary."""
    values = dict(DEFAULTS)
    for scope in (global_preferences, application_preferences, operation_preferences):
        if scope is None:
            continue
        if not isinstance(scope, dict):
            raise ValueError('Paket tercihleri geçersiz.')
        values.update(scope)
    return values


def parse_preferences(encoded):
    """CLI boundary: reject unknown keys, invalid values and oversized input."""
    import json
    if not encoded:
        return {}
    if not isinstance(encoded, str) or len(encoded) > 4096:
        raise ValueError('Paket tercihi JSON boyutu geçersiz.')
    try:
        preferences = json.loads(encoded)
    except (TypeError, ValueError) as exc:
        raise ValueError('Paket tercihi JSON okunamadı.') from exc
    if not isinstance(preferences, dict) or preferences.keys() - DEFAULTS.keys():
        raise ValueError('Paket tercihi bilinmeyen alan içeriyor.')
    choices = {'installation': ('default','program-files','appdata'),
               'desktop_shortcut': ('recipe','yes','no'),
               'start_shortcut': ('recipe','yes','no'),
               'launch_after_install': ('recipe','yes','no'),
               'uninstall_data': ('recipe','keep','remove'),
               'setup_language': ('recipe','tr','en'),
               'compression': ('recipe','lzma2','zip')}
    for key, val in preferences.items():
        if not isinstance(val, str) or len(val)>1024 or '\x00' in val or '\r' in val or '\n' in val:
            raise ValueError('Paket tercihi alanı geçersiz: '+key)
        if key in choices and val not in choices[key]:
            raise ValueError('Paket tercihi değeri geçersiz: '+key)
    return preferences
