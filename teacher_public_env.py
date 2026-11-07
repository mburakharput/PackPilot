"""Read only the two public Supabase build values from a user-selected .env.local."""
import json
from pathlib import Path

PUBLIC_NAMES = ('NEXT_PUBLIC_SUPABASE_URL', 'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY')


def configured_path(config_path=None):
    config_path = Path(config_path) if config_path is not None else Path.home() / '.paketleme-merkezi.json'
    try:
        data = json.loads(config_path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError):
        return None
    path = data.get('teacher_env_local_path') if isinstance(data, dict) else None
    return Path(path) if isinstance(path, str) and path.strip() else None


def read_public_values(path):
    """Never return unknown/secret variables or echo values on failure."""
    source = Path(path)
    if source.name != '.env.local' or source.is_symlink() or not source.is_file():
        raise ValueError('Öğretmen Asistanı için geçerli bir .env.local dosyası seçin.')
    if source.stat().st_size > 128 * 1024:
        raise ValueError('Öğretmen Asistanı .env.local dosyası beklenenden büyük.')
    values = {}
    try:
        lines = source.read_text(encoding='utf-8-sig').splitlines()
    except (OSError, UnicodeError) as exc:
        raise ValueError('Öğretmen Asistanı .env.local dosyası okunamadı.') from None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if stripped.startswith('export '):
            stripped = stripped[7:].strip()
        if '=' not in stripped:
            continue
        key, value = stripped.split('=', 1)
        key = key.strip()
        if key not in PUBLIC_NAMES:
            continue
        value = value.strip()
        if (len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"')):
            value = value[1:-1]
        if key in values:
            raise ValueError('Öğretmen Asistanı .env.local dosyasında yinelenen genel değişken var: ' + key)
        values[key] = value
    # Validation is deliberately done by application_profiles.build_command.
    return values


def inject_teacher_public_env(env, *, config_path=None):
    """Return a new environment; process and source tree are untouched."""
    result = dict(env)
    path = configured_path(config_path)
    if path:
        values = read_public_values(path)
        # Explicit process environment overrides stored file, e.g. CI.
        for name, value in values.items():
            result.setdefault(name, value)
    return result
